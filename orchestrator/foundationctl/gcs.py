"""Google Cloud requests with a short-lived access token, and the three storage calls we need."""

import json
import time
from dataclasses import dataclass, field
from http.client import HTTPException
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

RETRYABLE = {408, 429, 500, 502, 503, 504}


class CloudError(Exception):
    """A request to Google failed. The message never contains content."""


class AlreadyExistsError(CloudError):
    """The object exists, and the caller asked not to overwrite it."""


def send(
    token: str, method: str, url: str, body: bytes | None, what: str, attempts: int = 4
) -> bytes | None:
    """One request, repeated after temporary errors. None means that Google answered 404."""
    headers = {"Authorization": f"Bearer {token}"}
    if body is not None:
        headers["Content-Type"] = "application/octet-stream"
    for attempt in range(1, attempts + 1):
        try:
            request = Request(url, data=body, headers=headers, method=method)  # noqa: S310
            with urlopen(request, timeout=60) as response:  # noqa: S310 - fixed endpoint
                content: bytes = response.read()
                return content
        except HTTPError as error:
            if error.code == 404:
                return None
            if error.code == 412:
                raise AlreadyExistsError(f"{what} already exists") from None
            if error.code not in RETRYABLE or attempt == attempts:
                raise CloudError(f"{method} {what} failed: HTTP {error.code}") from None
        except (URLError, TimeoutError, ConnectionError, HTTPException) as error:
            if attempt == attempts:
                kind = type(error).__name__
                raise CloudError(f"{method} {what} failed: {kind}") from None
        time.sleep(2 ** (attempt - 1))
    raise AssertionError("unreachable")


@dataclass(frozen=True)
class Storage:
    token: str = field(repr=False)
    endpoint: str = "https://storage.googleapis.com"
    attempts: int = 4

    def _send(self, method: str, url: str, body: bytes | None, what: str) -> bytes | None:
        return send(self.token, method, url, body, what, self.attempts)

    def read(self, bucket: str, name: str) -> bytes | None:
        """The object's content, or None if it does not exist."""
        url = f"{self.endpoint}/storage/v1/b/{bucket}/o/{quote(name, safe='')}?alt=media"
        return self._send("GET", url, None, f"gs://{bucket}/{name}")

    def names(self, bucket: str, prefix: str) -> list[str]:
        """Names of all objects that start with the prefix."""
        found: list[str] = []
        page = ""
        while True:
            query = {"prefix": prefix, "fields": "items(name),nextPageToken"}
            query |= {"pageToken": page} if page else {}
            url = f"{self.endpoint}/storage/v1/b/{bucket}/o?{urlencode(query)}"
            body = self._send("GET", url, None, f"gs://{bucket}/{prefix}*")
            if body is None:
                raise CloudError(f"bucket {bucket} does not exist")
            document = json.loads(body)
            found += [item["name"] for item in document.get("items", [])]
            page = document.get("nextPageToken", "")
            if not page:
                return found

    def write(self, bucket: str, name: str, body: bytes, *, overwrite: bool = False) -> None:
        query = {"uploadType": "media", "name": name}
        if not overwrite:
            query["ifGenerationMatch"] = "0"
        url = f"{self.endpoint}/upload/storage/v1/b/{bucket}/o?{urlencode(query)}"
        if self._send("POST", url, body, f"gs://{bucket}/{name}") is None:
            raise CloudError(f"bucket {bucket} does not exist")
