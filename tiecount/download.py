"""Bounded HTTPS reads, enabled only with an explicit fetch request."""

from __future__ import annotations

import hashlib
import http.client
import os
from pathlib import Path
import tempfile
import time
from urllib.parse import quote

HOST = "vesuvius-challenge-open-data.s3.us-east-1.amazonaws.com"


class ProtocolError(ValueError):
    """An upstream response did not identify the declared object and interval."""


def check_reply(reply, resource, start, stop, partial):
    expected_code = 206 if partial else 200
    if reply.status != expected_code:
        raise ProtocolError(f"HTTP {reply.status}, expected {expected_code} for {resource['key']}")
    if reply.getheader("ETag", "").strip('"') != resource["etag"]:
        raise ProtocolError("Unexpected ETag for " + resource["key"])
    if reply.getheader("Content-Length") != str(stop - start):
        raise ProtocolError("Response length does not match the requested range")
    if (
        partial
        and reply.getheader("Content-Range") != f"bytes {start}-{stop - 1}/{resource['size']}"
    ):
        raise ProtocolError("Unexpected Content-Range")
    if reply.getheader("Content-Encoding", "identity") != "identity":
        raise ProtocolError("Unexpected transport encoding")
    body = reply.read(stop - start + 1)
    if len(body) != stop - start:
        raise ProtocolError("Incomplete range response")
    if not partial and hashlib.sha256(body).hexdigest() != resource["sha256"]:
        raise ProtocolError("Unexpected SHA-256 for " + resource["key"])
    return body


class Fetcher:
    def __init__(self, prefix, max_bytes, timeout=45):
        self.prefix = prefix
        self.remaining = max_bytes
        self.bytes = 0
        self.requests = 0
        self.connection = None
        self.timeout = timeout

    def close(self):
        if self.connection:
            self.connection.close()
            self.connection = None

    def get(self, resource, start=None, stop=None):
        partial = start is not None
        start, stop = (start, stop) if partial else (0, resource["size"])
        if not 0 <= start < stop <= resource["size"]:
            raise ValueError("Invalid byte range")
        if stop - start > self.remaining:
            raise ValueError(
                "Download budget reached. Inspect the plan and raise --max-mib explicitly."
            )
        path = "/" + quote(self.prefix + resource["key"], safe="/")
        headers = {
            "If-Match": '"' + resource["etag"] + '"',
            "Accept-Encoding": "identity",
            "User-Agent": "PatchTies/1.0",
        }
        if partial:
            headers["Range"] = f"bytes={start}-{stop - 1}"
        for attempt in range(3):
            try:
                if self.connection is None:
                    self.connection = http.client.HTTPSConnection(HOST, timeout=self.timeout)
                self.requests += 1
                self.connection.request("GET", path, headers=headers)
                reply = self.connection.getresponse()
                if reply.status in (408, 429, 500, 502, 503, 504):
                    raise OSError(f"HTTP {reply.status} for {resource['key']}")
                payload = check_reply(reply, resource, start, stop, partial)
                self.remaining -= len(payload)
                self.bytes += len(payload)
                return payload
            except (OSError, http.client.HTTPException):
                self.close()
                if attempt == 2:
                    raise
                time.sleep(1.6**attempt)
            except Exception:
                self.close()
                raise


def atomic_bytes(path, payload):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        tmp = Path(stream.name)
        try:
            stream.write(payload)
            stream.close()
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)
