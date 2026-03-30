import re
from typing import Iterable

DEFAULT_STOPWORDS = {
    "get",
    "set",
    "is",
    "to",
    "from",
    "by",
    "of",
    "in",
    "on",
    "at",
    "for",
    "and",
    "or",
    "do",
    "has",
    "have",
    "with",
    "without",
    "new",
    "old",
    "a",
    "an",
    "the",
    "this",
    "that",
    "it",
}

CAMEL_BOUNDARY = re.compile(r"([a-z0-9])([A-Z])")
NON_ALPHA = re.compile(r"[^a-zA-Z]+")


def split_identifier(name: str) -> list[str]:
    """Split snake_case, camelCase and PascalCase names into lowercase tokens."""
    normalized = CAMEL_BOUNDARY.sub(r"\1 \2", name)
    normalized = normalized.replace("_", " ")
    normalized = NON_ALPHA.sub(" ", normalized)
    tokens = [token.strip().lower() for token in normalized.split() if token.strip()]
    return tokens


def normalize_stopwords(raw_stopwords: str | None) -> set[str]:
    if not raw_stopwords:
        return set(DEFAULT_STOPWORDS)

    configured = {
        token.strip().lower()
        for token in raw_stopwords.split(",")
        if token.strip()
    }
    return set(DEFAULT_STOPWORDS).union(configured)


def filter_tokens(tokens: Iterable[str], stopwords: set[str], min_len: int = 2) -> list[str]:
    return [
        token
        for token in tokens
        if len(token) >= min_len and token not in stopwords
    ]
