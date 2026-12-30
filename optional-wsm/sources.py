"""Read-only fetches for the PHercParis4 comparison. All paths are local unless given a URL."""

import hashlib
import os
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

S3 = "https://vesuvius-challenge-open-data.s3.us-east-1.amazonaws.com/PHercParis4/"
CT = S3 + "volumes/20260411134726-2.400um-0.2m-78keV-masked.zarr/2/"
WSM_SHA = "f4a8747c12cf499ead3cb25ece58ee812b20f88eb102768046b8b601c720e0d9"


def hash_file(path):
    with open(path, "rb") as f:
        h = hashlib.sha256()
        for blob in iter(lambda: f.read(4 << 20), b""):
            h.update(blob)
        return h.hexdigest()


def fetch(url, path, expected=None, size=None, *, retries=4, timeout=90, empty_404=False):
    if not url.startswith(CT):
        raise ValueError("Expected a PHercParis4 level-two chunk")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if (
        path.exists()
        and (size is None or path.stat().st_size == size)
        and (not expected or hash_file(path) == expected)
    ):
        return path
    tmp = path.with_name(f".{path.name}.part-{os.getpid()}-{threading.get_ident()}")
    for trial in range(retries):
        try:
            with (
                urllib.request.urlopen(url, timeout=timeout) as reply,
                tmp.open("wb") as f,
            ):
                cap = size if size is not None else 4096
                data = reply.read(cap + 1)
                if len(data) > cap:
                    raise ValueError("CT response too large")
                f.write(data)
            if size is not None and tmp.stat().st_size != size:
                raise IOError("length mismatch")
            if expected and hash_file(tmp) != expected:
                raise IOError("SHA256 mismatch")
            tmp.replace(path)
            return path
        except OSError as exc:
            tmp.unlink(missing_ok=True)
            if empty_404 and isinstance(exc, urllib.error.HTTPError) and exc.code == 404:
                return None
            if trial + 1 == retries:
                raise
            time.sleep(1.6**trial)
        finally:
            tmp.unlink(missing_ok=True)
