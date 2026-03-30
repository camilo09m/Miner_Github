import logging
from collections import Counter
from datetime import datetime, timezone

import psycopg2
from psycopg2.extras import execute_values

logger = logging.getLogger(__name__)


class Database:
    def __init__(self, host: str, port: int, dbname: str, user: str, password: str):
        self.conn = psycopg2.connect(
            host=host,
            port=port,
            dbname=dbname,
            user=user,
            password=password,
        )
        self.conn.autocommit = False
        self.word_cache: dict[str, int] = {}

    def close(self) -> None:
        self.conn.close()

    def upsert_repository(self, repo: dict) -> int:
        with self.conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO repositories (github_id, name, language, stars, created_at)
                VALUES (%s, %s, %s, %s, NOW())
                ON CONFLICT (github_id)
                DO UPDATE SET
                    name = EXCLUDED.name,
                    language = EXCLUDED.language,
                    stars = EXCLUDED.stars
                RETURNING id
                """,
                (
                    repo["id"],
                    repo["full_name"],
                    repo.get("language"),
                    repo.get("stargazers_count", 0),
                ),
            )
            repo_id = cur.fetchone()[0]
        return repo_id

    def get_or_create_word_id(self, word: str) -> int:
        if word in self.word_cache:
            return self.word_cache[word]

        with self.conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO words (word)
                VALUES (%s)
                ON CONFLICT (word)
                DO UPDATE SET word = EXCLUDED.word
                RETURNING id
                """,
                (word,),
            )
            word_id = cur.fetchone()[0]
            self.word_cache[word] = word_id
            return word_id

    def save_raw_functions(self, repository_id: int, raw_functions: list[tuple[str, str]]) -> None:
        if not raw_functions:
            return

        rows = [
            (repository_id, function_name, language, datetime.now(timezone.utc))
            for function_name, language in raw_functions
        ]
        with self.conn.cursor() as cur:
            execute_values(
                cur,
                """
                INSERT INTO raw_functions (repository_id, function_name, language, extracted_at)
                VALUES %s
                """,
                rows,
            )

    def save_occurrences(self, repository_id: int, occurrences: Counter[str]) -> None:
        if not occurrences:
            return

        extracted_at = datetime.now(timezone.utc)
        rows = [
            (self.get_or_create_word_id(word), repository_id, count, extracted_at)
            for word, count in occurrences.items()
        ]

        with self.conn.cursor() as cur:
            execute_values(
                cur,
                """
                INSERT INTO occurrences (word_id, repository_id, count, extracted_at)
                VALUES %s
                ON CONFLICT (word_id, repository_id, extracted_at)
                DO UPDATE SET count = EXCLUDED.count
                """,
                rows,
            )

    def commit(self) -> None:
        self.conn.commit()

    def rollback(self) -> None:
        self.conn.rollback()
