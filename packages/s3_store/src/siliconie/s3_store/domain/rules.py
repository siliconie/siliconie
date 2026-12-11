"""Signed links to an S3-compatible store (AWS S3, Cloudflare R2, MinIO, Wasabi, Backblaze B2…), made with AWS
Signature Version 4 in the query string. One kind of link does everything: the platform uses it to put, read,
measure and delete, and hands it to clients to upload and download straight to the store."""
from __future__ import annotations

import hashlib
import hmac
from dataclasses import dataclass
from datetime import datetime
from urllib.parse import quote, urlsplit

ALGORITHM = "AWS4-HMAC-SHA256"
MAX_EXPIRES = 7 * 24 * 3600


@dataclass(frozen=True)
class Account:
    endpoint: str  # https://s3.eu-west-1.amazonaws.com, https://<account>.r2.cloudflarestorage.com…
    region: str
    bucket: str
    access_key: str
    secret_key: str
    path_style: bool = True  # https://host/bucket/key rather than https://bucket.host/key


class BadAccount(ValueError):
    pass


def check(account: Account) -> Account:
    parts = urlsplit(account.endpoint)
    if parts.scheme not in ("https", "http") or not parts.netloc or parts.path not in ("", "/") or parts.query:
        raise BadAccount("endpoint")
    if not (account.region and account.bucket and account.access_key and account.secret_key):
        raise BadAccount("incomplete")
    return account


def _encode(value: str, safe: str = "-_.~") -> str:
    return quote(value, safe=safe)


def _hmac(key: bytes, text: str) -> bytes:
    return hmac.new(key, text.encode(), hashlib.sha256).digest()


def presign(account: Account, method: str, key: str, at: datetime, expires: int,
            query: dict[str, str] | None = None) -> str:
    """A link that lets whoever holds it make one kind of request (``method``) on ``key`` for ``expires``
    seconds from ``at``."""
    parts = urlsplit(account.endpoint)
    if account.path_style:
        host, path = parts.netloc, f"/{_encode(account.bucket)}/{_encode(key, '-_.~/')}"
    else:
        host, path = f"{account.bucket}.{parts.netloc}", f"/{_encode(key, '-_.~/')}"
    stamp, day = at.strftime("%Y%m%dT%H%M%SZ"), at.strftime("%Y%m%d")
    scope = f"{day}/{account.region}/s3/aws4_request"
    params = {"X-Amz-Algorithm": ALGORITHM, "X-Amz-Credential": f"{account.access_key}/{scope}",
              "X-Amz-Date": stamp, "X-Amz-Expires": str(max(1, min(int(expires), MAX_EXPIRES))),
              "X-Amz-SignedHeaders": "host", **(query or {})}
    canonical_query = "&".join(f"{_encode(k)}={_encode(v)}" for k, v in sorted(params.items()))
    request = "\n".join([method.upper(), path, canonical_query, f"host:{host}\n", "host", "UNSIGNED-PAYLOAD"])
    to_sign = "\n".join([ALGORITHM, stamp, scope, hashlib.sha256(request.encode()).hexdigest()])
    signing = _hmac(_hmac(_hmac(_hmac(f"AWS4{account.secret_key}".encode(), day), account.region), "s3"),
                    "aws4_request")
    signature = hmac.new(signing, to_sign.encode(), hashlib.sha256).hexdigest()
    return f"{parts.scheme}://{host}{path}?{canonical_query}&X-Amz-Signature={signature}"


def disposition(filename: str, inline: bool) -> str:
    """A Content-Disposition for a download, with the name readable in any browser."""
    plain = "".join(ch if 32 <= ord(ch) < 127 and ch not in '"\\' else "_" for ch in filename) or "file"
    return f"{'inline' if inline else 'attachment'}; filename=\"{plain}\"; filename*=UTF-8''{quote(filename, safe='')}"
