"""The S3 storage provider: every request goes by a signed link, so no SDK is needed."""
from __future__ import annotations

import hashlib
import tempfile
import urllib.error
import urllib.request
from datetime import datetime, timezone
from typing import Any, BinaryIO

from siliconie.kernel import plugin

from siliconie.storage.interface.providers import Direct, Missing, NotSetUp, Provider, Stored, TooLarge

from ..application.accounts import account_for
from ..domain.rules import Account, disposition, presign

CHUNK = 1024 * 1024
TIMEOUT = 60
LINK = 300  # seconds the platform's own requests may take to start


def request(method: str, url: str, body: Any = None, headers: dict[str, str] | None = None) -> Any:
    """Make one request; answers the response, or raises urllib.error.HTTPError."""
    req = urllib.request.Request(url, data=body, method=method, headers=headers or {})
    return urllib.request.urlopen(req, timeout=TIMEOUT)  # noqa: S310 - the endpoint is https or http by check()


@plugin("s3_store")
class S3Store(Provider):
    label = "S3-compatible bucket"
    direct = True

    def _account(self, ctx: Any) -> Account:
        account = account_for(ctx)
        if account is None:
            raise NotSetUp()
        return account

    def _link(self, ctx: Any, method: str, key: str, expires: int = LINK, query: dict[str, str] | None = None) -> str:
        return presign(self._account(ctx), method, key, datetime.now(timezone.utc), expires, query)

    def ready(self, ctx: Any) -> bool:
        return account_for(ctx) is not None

    def put(self, ctx: Any, key: str, stream: BinaryIO, content_type: str, max_bytes: int) -> Stored:
        url = self._link(ctx, "PUT", key)
        digest, size = hashlib.sha256(), 0
        with tempfile.SpooledTemporaryFile(max_size=8 * CHUNK) as held:
            while chunk := stream.read(CHUNK):
                size += len(chunk)
                if size > max_bytes:
                    raise TooLarge()
                digest.update(chunk)
                held.write(chunk)
            held.seek(0)
            request("PUT", url, held, {"Content-Type": content_type, "Content-Length": str(size)}).close()
        return Stored(size=size, sha256=digest.hexdigest())

    def open(self, ctx: Any, key: str) -> BinaryIO:
        try:
            return request("GET", self._link(ctx, "GET", key))
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                raise Missing() from None
            raise

    def size(self, ctx: Any, key: str) -> int | None:
        try:
            with request("HEAD", self._link(ctx, "HEAD", key)) as answer:
                return int(answer.headers.get("Content-Length") or 0)
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return None
            raise

    def delete(self, ctx: Any, key: str) -> None:
        try:
            request("DELETE", self._link(ctx, "DELETE", key)).close()
        except urllib.error.HTTPError as exc:
            if exc.code != 404:
                raise

    def upload_link(self, ctx: Any, key: str, content_type: str, size: int, expires: int) -> Direct:
        return Direct(url=self._link(ctx, "PUT", key, expires), method="PUT", headers={"Content-Type": content_type})

    def download_link(self, ctx: Any, key: str, filename: str, content_type: str, inline: bool,
                      expires: int) -> str:
        return self._link(ctx, "GET", key, expires, {"response-content-type": content_type,
                                                    "response-content-disposition": disposition(filename, inline)})
