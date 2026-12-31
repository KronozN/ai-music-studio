import json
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

    def signed_url(self, path: str, seconds: int) -> str: ...

    def signed_upload_url(self, path: str) -> str: ...


class SupabaseStorage:
    def __init__(
        self, base_url: str, key: str, bucket: str, client: httpx.Client | None = None
    ) -> None:
        self._root = f"{base_url.rstrip('/')}/storage/v1"
        self._bucket = bucket
        self._base = f"{base_url.rstrip('/')}/storage/v1/object/{bucket}/"
        self._headers = {"apikey": key}
        if key.startswith("eyJ"):  # legacy JWT-style keys are also sent as a bearer token
            self._headers["Authorization"] = f"Bearer {key}"
        self._client = client or httpx.Client(timeout=30.0)

    def _send(
        self, method: str, path: str, *, content: bytes | None = None, extra: dict | None = None
    ) -> httpx.Response:
        return self._request(method, self._base + quote(path, safe="/"), content, extra)

    def _request(
        self, method: str, url: str, content: bytes | None = None, extra: dict | None = None
    ) -> httpx.Response:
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

    def signed_url(self, path: str, seconds: int) -> str:
        """A link that lets anyone who has it read this one file until it expires."""
        url = f"{self._root}/object/sign/{self._bucket}/{quote(path, safe='/')}"
        body = json.dumps({"expiresIn": seconds}).encode()
        response = self._request("POST", url, body, {"Content-Type": "application/json"})
        return self._link(response, "signedURL", "/object/sign/")

    def signed_upload_url(self, path: str) -> str:
        """A link that lets anyone who has it write this one file. Supabase allows two hours."""
        url = f"{self._root}/object/upload/sign/{self._bucket}/{quote(path, safe='/')}"
        # Upsert, so that a repeated upload of the same file succeeds.
        extra = {"Content-Type": "application/json", "x-upsert": "true"}
        return self._link(self._request("POST", url, b"{}", extra), "url", "/object/upload/sign/")

    def _link(self, response: httpx.Response, field: str, prefix: str) -> str:
        try:
            signed = response.json()[field]
        except (ValueError, KeyError, TypeError) as exc:
            raise StorageError("sign failed: unexpected answer") from exc
        if not isinstance(signed, str) or not signed.startswith(prefix):
            raise StorageError("sign failed: unexpected answer")
        return self._root + signed
