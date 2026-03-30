import io
import logging
import tempfile
import time
import zipfile
from pathlib import Path

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

logger = logging.getLogger(__name__)


class GitHubClient:
    def __init__(self, token: str | None, min_stars: int):
        self.token = token
        self.min_stars = min_stars
        self.session = requests.Session()
        retries = Retry(
            total=5,
            backoff_factor=1,
            status_forcelist=(429, 500, 502, 503, 504),
            allowed_methods=("GET",),
        )
        self.session.mount("https://", HTTPAdapter(max_retries=retries))
        self.base_url = "https://api.github.com"

    def _headers(self) -> dict[str, str]:
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        return headers

    def _respect_rate_limit(self, response: requests.Response) -> None:
        remaining = response.headers.get("X-RateLimit-Remaining")
        if response.status_code == 403 and remaining == "0":
            reset_at = int(response.headers.get("X-RateLimit-Reset", "0"))
            sleep_seconds = max(1, reset_at - int(time.time()))
            logger.warning("Rate limit alcanzado. Esperando %s segundos.", sleep_seconds)
            time.sleep(sleep_seconds)

    def search_repositories(self, page: int, per_page: int) -> list[dict]:
        query = f"(language:Python OR language:Java) stars:>{self.min_stars}"
        params = {
            "q": query,
            "sort": "stars",
            "order": "desc",
            "page": page,
            "per_page": per_page,
        }

        response = self.session.get(
            f"{self.base_url}/search/repositories",
            headers=self._headers(),
            params=params,
            timeout=20,
        )

        if response.status_code == 403:
            self._respect_rate_limit(response)
            return []

        response.raise_for_status()
        return response.json().get("items", [])

    def download_repository_archive(self, repo: dict, timeout_seconds: int) -> Path | None:
        full_name = repo["full_name"]
        default_branch = repo.get("default_branch") or "main"
        zip_url = f"https://codeload.github.com/{full_name}/zip/refs/heads/{default_branch}"

        try:
            response = self.session.get(zip_url, timeout=timeout_seconds)
            response.raise_for_status()
        except requests.RequestException as exc:
            logger.warning("No se pudo descargar %s: %s", full_name, exc)
            return None

        tmpdir = tempfile.mkdtemp(prefix="repo_")
        try:
            with zipfile.ZipFile(io.BytesIO(response.content)) as zf:
                zf.extractall(tmpdir)
        except zipfile.BadZipFile:
            logger.warning("Archivo ZIP inválido para %s", full_name)
            return None

        extracted_root = Path(tmpdir)
        children = list(extracted_root.iterdir())
        return children[0] if children else extracted_root
