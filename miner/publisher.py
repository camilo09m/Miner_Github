import redis


class RedisPublisher:
    def __init__(self, host: str, port: int, stream_name: str, processed_set: str):
        self.client = redis.Redis(host=host, port=port, decode_responses=True)
        self.stream_name = stream_name
        self.processed_set = processed_set

    def is_processed(self, repo_full_name: str) -> bool:
        return bool(self.client.sismember(self.processed_set, repo_full_name))

    def mark_processed(self, repo_full_name: str) -> None:
        self.client.sadd(self.processed_set, repo_full_name)

    def publish_word(self, word: str, count: int, language: str, repository: str, stars: int) -> None:
        self.client.xadd(
            self.stream_name,
            {
                "word": word,
                "count": str(count),
                "language": language,
                "repository": repository,
                "stars": str(stars),
            },
            maxlen=50000,
            approximate=True,
        )
