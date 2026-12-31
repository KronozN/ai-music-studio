from typing import Protocol
from urllib.parse import quote

import httpx


class StorageError(Exception):
    """The file store could not complete the request. Details are for logs, not for users."""


def _already_gone(response: httpx.Response) -> bool:
    """Supabase answers 400 for a missing file. A missing bucket must stay an error."""
    if response.status_code not in (400, 404):
        return False
    try:
        return response.json().get("message") == "Object not found"
    except (ValueError, AttributeError):
        return False


class EvidenceStorage(Protocol):
    def put(self, path: str, data: bytes, content_type: str) -> None: ...

    def get(self, path: str) -> bytes: ...

    def delete(self, path: str) -> None: ...


class SupabaseStorage:
    def __init__(
        self, base_url: str, key: str, bucket: str, client: httpx.Client | None = None
    ) -> None:
        self._base = f"{base_url.rstrip('/')}/storage/v1/object/{bucket}/"
        self._headers = {"apikey": key}
        if key.startswith("eyJ"):  # legacy JWT-style keys are also sent as a bearer token
            self._headers["Authorization"] = f"Bearer {key}"
        self._client = client or httpx.Client(timeout=30.0)

    def _send(
        self, method: str, path: str, *, content: bytes | None = None, extra: dict | None = None
    ) -> httpx.Response:
        url = self._base + quote(path, safe="/")
        try:
            response = self._client.request(
                method, url, content=content, headers={**self._headers, **(extra or {})}
            )
        except httpx.HTTPError as exc:
            raise StorageError(f"{method} failed: {exc.__class__.__name__}") from exc
        if method == "DELETE" and _already_gone(response):
            return response
        if response.status_code >= 400:
            raise StorageError(f"{method} failed: HTTP {response.status_code}")
        return response

    def put(self, path: str, data: bytes, content_type: str) -> None:
        self._send(
            "POST", path, content=data, extra={"Content-Type": content_type, "x-upsert": "false"}
        )

    def get(self, path: str) -> bytes:
        return self._send("GET", path).content

    def delete(self, path: str) -> None:
        self._send("DELETE", path)
