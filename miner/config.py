import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    github_token: str | None
    github_per_page: int
    github_min_stars: int
    poll_interval_seconds: float
    repo_timeout_seconds: int
    max_file_bytes: int
    redis_host: str
    redis_port: int
    redis_stream_name: str
    redis_processed_set: str
    postgres_host: str
    postgres_port: int
    postgres_db: str
    postgres_user: str
    postgres_password: str
    stopwords: str | None
    log_level: str


    @staticmethod
    def from_env() -> "Settings":
        return Settings(
            github_token=os.getenv("GITHUB_TOKEN"),
            github_per_page=int(os.getenv("GITHUB_PER_PAGE", "20")),
            github_min_stars=int(os.getenv("GITHUB_MIN_STARS", "100")),
            poll_interval_seconds=float(os.getenv("POLL_INTERVAL_SECONDS", "2")),
            repo_timeout_seconds=int(os.getenv("REPO_TIMEOUT_SECONDS", "30")),
            max_file_bytes=int(os.getenv("MAX_FILE_BYTES", str(400 * 1024))),
            redis_host=os.getenv("REDIS_HOST", "redis"),
            redis_port=int(os.getenv("REDIS_PORT", "6379")),
            redis_stream_name=os.getenv("REDIS_STREAM_NAME", "word_occurrences"),
            redis_processed_set=os.getenv("REDIS_PROCESSED_SET", "processed_repositories"),
            postgres_host=os.getenv("POSTGRES_HOST", "postgres"),
            postgres_port=int(os.getenv("POSTGRES_PORT", "5432")),
            postgres_db=os.getenv("POSTGRES_DB", "github_miner"),
            postgres_user=os.getenv("POSTGRES_USER", "postgres"),
            postgres_password=os.getenv("POSTGRES_PASSWORD", "postgres"),
            stopwords=os.getenv("STOPWORDS"),
            log_level=os.getenv("LOG_LEVEL", "INFO"),
        )
