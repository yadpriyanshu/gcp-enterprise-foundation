"""GitHub API requests with a short-lived token, and the reports we show there."""

import json
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

SHOWN = 200  # GitHub limits the size of an issue.

Call = Callable[..., Any]


class GitHubError(Exception):
    """GitHub refused the request or could not be reached."""

    def __init__(self, message: str, status: int = 0) -> None:
        super().__init__(message)
        self.status = status


@dataclass(frozen=True)
class GitHub:
    token: str = field(repr=False)
    api_url: str = "https://api.github.com"
    attempts: int = 3

    def __call__(self, path: str, method: str = "GET", body: dict[str, Any] | None = None) -> Any:
        """The answer, or None if it has no content. Only reads are repeated after an error."""
        headers = {
            "Authorization": f"Bearer {self.token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        data = None if body is None else json.dumps(body).encode()
        attempts = self.attempts if method == "GET" else 1
        for attempt in range(1, attempts + 1):
            try:
                request = Request(f"{self.api_url}{path}", data, headers, method=method)  # noqa: S310
                with urlopen(request, timeout=30) as response:  # noqa: S310 - fixed endpoint
                    content = response.read()
                    return json.loads(content) if content else None
            except HTTPError as error:
                if error.code < 500 or attempt == attempts:
                    message = f"{method} {path} failed: HTTP {error.code}"
                    raise GitHubError(message, error.code) from None
            except (URLError, TimeoutError, ConnectionError) as error:
                if attempt == attempts:
                    message = f"{method} {path} failed: {type(error).__name__}"
                    raise GitHubError(message) from None
            except ValueError:
                raise GitHubError(f"{method} {path} failed: the answer is not JSON") from None
            time.sleep(attempt)
        raise AssertionError("unreachable")


def find(github: Call, path: str) -> Any:
    """The answer, or None if it does not exist, may not be seen, or the repository is empty."""
    try:
        return github(path)
    except GitHubError as error:
        if error.status in {404, 409}:
            return None
        raise


def code_block(lines: list[str]) -> list[str]:
    """Names come from outside, so they must not be able to act as Markdown."""
    shown = [line.replace("`", "'").replace("\r", " ").replace("\n", " ") for line in lines]
    if len(shown) > SHOWN:
        shown = [*shown[:SHOWN], f"and {len(shown) - SHOWN} more"]
    return ["```text", *shown, "```", ""]


def keep_issue(github: Call, repository: str, title: str, body: str, *, done: str | None) -> None:
    """Keep one open issue while something needs attention, and close it when it is done."""
    issues = f"/repos/{repository}/issues"
    query = "?state=open&creator=github-actions%5Bbot%5D&per_page=100"
    mine = [item["number"] for item in github(issues + query) if item["title"] == title]
    if done is not None:
        for number in mine:
            github(f"{issues}/{number}/comments", "POST", {"body": done})
            github(f"{issues}/{number}", "PATCH", {"state": "closed"})
    elif mine:
        github(f"{issues}/{mine[0]}", "PATCH", {"body": body})
    else:
        github(issues, "POST", {"title": title, "body": body})
