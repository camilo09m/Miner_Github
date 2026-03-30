import logging
import shutil
import time
from collections import Counter, defaultdict, deque
from pathlib import Path

from miner.config import Settings
from miner.db import Database
from miner.extractor import extract_functions_from_file
from miner.github_client import GitHubClient
from miner.publisher import RedisPublisher
from shared.text_utils import filter_tokens, normalize_stopwords, split_identifier

logger = logging.getLogger(__name__)
ALLOWED_REPOSITORY_LANGUAGES = {"python", "java"}


def configure_logging(level: str) -> None:
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )


def iter_source_files(repo_path: Path, max_file_bytes: int):
    for file_path in repo_path.rglob("*"):
        if not file_path.is_file():
            continue
        if file_path.suffix.lower() not in {".py", ".java"}:
            continue
        try:
            if file_path.stat().st_size > max_file_bytes:
                continue
        except OSError:
            continue
        yield file_path


def process_repository(
    repo: dict,
    settings: Settings,
    github: GitHubClient,
    db: Database,
    publisher: RedisPublisher,
    stopwords: set[str],
) -> bool:
    full_name = repo["full_name"]
    repo_language = (repo.get("language") or "").strip().lower()

    if repo_language not in ALLOWED_REPOSITORY_LANGUAGES:
        logger.debug(
            "Repositorio descartado por lenguaje principal no permitido: %s (%s)",
            full_name,
            repo.get("language"),
        )
        return False

    if publisher.is_processed(full_name):
        logger.debug("Repositorio ya procesado (cache Redis): %s", full_name)
        return False

    extracted_root = github.download_repository_archive(repo, settings.repo_timeout_seconds)
    if not extracted_root:
        return False

    raw_functions: list[tuple[str, str]] = []
    merged_counter: Counter[str] = Counter()
    by_language_counter: dict[str, Counter[str]] = defaultdict(Counter)

    try:
        for source_file in iter_source_files(extracted_root, settings.max_file_bytes):
            extracted = extract_functions_from_file(source_file)
            if not extracted:
                continue

            language, function_names = extracted
            for function_name in function_names:
                raw_functions.append((function_name, language))
                tokens = filter_tokens(split_identifier(function_name), stopwords)
                if not tokens:
                    continue
                merged_counter.update(tokens)
                by_language_counter[language].update(tokens)

        if not merged_counter:
            publisher.mark_processed(full_name)
            return False

        repository_id = db.upsert_repository(repo)
        db.save_raw_functions(repository_id, raw_functions)
        db.save_occurrences(repository_id, merged_counter)

        for language, language_counter in by_language_counter.items():
            for word, count in language_counter.items():
                publisher.publish_word(
                    word=word,
                    count=count,
                    language=language,
                    repository=full_name,
                    stars=repo.get("stargazers_count", 0),
                )

        db.commit()
        publisher.mark_processed(full_name)
        logger.info(
            "Procesado %s | funciones=%s | palabras_unicas=%s",
            full_name,
            len(raw_functions),
            len(merged_counter),
        )
        return True

    except Exception:
        db.rollback()
        logger.exception("Error procesando repositorio %s", full_name)
        return False
    finally:
        try:
            shutil.rmtree(extracted_root.parent)
        except OSError:
            logger.debug("No se pudo limpiar temporal para %s", full_name)


def main() -> None:
    settings = Settings.from_env()
    configure_logging(settings.log_level)

    stopwords = normalize_stopwords(settings.stopwords)
    logger.info("Stopwords activas: %s", len(stopwords))

    github = GitHubClient(token=settings.github_token, min_stars=settings.github_min_stars)
    db = Database(
        host=settings.postgres_host,
        port=settings.postgres_port,
        dbname=settings.postgres_db,
        user=settings.postgres_user,
        password=settings.postgres_password,
    )
    publisher = RedisPublisher(
        host=settings.redis_host,
        port=settings.redis_port,
        stream_name=settings.redis_stream_name,
        processed_set=settings.redis_processed_set,
    )

    page = 1
    processed_times: deque[float] = deque(maxlen=500)

    try:
        while True:
            repositories = github.search_repositories(page=page, per_page=settings.github_per_page)
            if not repositories:
                page = 1
                time.sleep(settings.poll_interval_seconds)
                continue

            for repo in repositories:
                did_process = process_repository(
                    repo=repo,
                    settings=settings,
                    github=github,
                    db=db,
                    publisher=publisher,
                    stopwords=stopwords,
                )
                if did_process:
                    now = time.time()
                    processed_times.append(now)
                    one_minute_ago = now - 60
                    repos_per_minute = sum(1 for ts in processed_times if ts >= one_minute_ago)
                    logger.info("Metrica repos/minuto: %s", repos_per_minute)

                time.sleep(0.1)

            page += 1
            if page > 50:
                page = 1

            time.sleep(settings.poll_interval_seconds)

    finally:
        db.close()


if __name__ == "__main__":
    main()
