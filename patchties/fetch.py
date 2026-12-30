"""Download the verified patches that reach into a height window, from the open data bucket.

`patches.csv.gz` lists all 22,563 verified patches of the October 2026 spiral release: heights of
the bounding box, whether there is a mask, size of the files and the start of their SHA-256.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import csv
import gzip
import hashlib
import http.client
import io
from pathlib import Path
import threading
import time
from urllib.parse import quote

from tiecount.download import HOST

FOLDER = (
    "PHercParis4/representations/spiral/20260411134726-spiral-dataset-20261019084150"
    "/verified_patches/"
)
FILES = ("meta.json", "x.tif", "y.tif", "z.tif")
MARGIN = 0.01  # the heights in the list are rounded


def listed(window=None):
    """Rows of the list, only those that reach into the window if one is given."""
    data = gzip.decompress(Path(__file__).with_name("patches.csv.gz").read_bytes())
    rows = list(csv.DictReader(io.StringIO(data.decode())))
    if window is None:
        return rows
    lo, hi = window[0] - MARGIN, window[1] + MARGIN
    return [r for r in rows if float(r["z_low"]) < hi and float(r["z_high"]) >= lo]


def names(row):
    return (*FILES, "mask.tif") if row["mask"] == "1" else FILES


def complete(row, folder):
    h = hashlib.sha256()
    for name in names(row):
        path = folder / row["name"] / name
        if not path.is_file():
            return False
        h.update(path.read_bytes())
    return h.hexdigest()[:16] == row["sha256_start"]


class Client(threading.local):
    """One HTTPS connection per thread."""

    connection = None

    def get(self, key):
        for attempt in range(4):
            try:
                if self.connection is None:
                    self.connection = http.client.HTTPSConnection(HOST, timeout=60)
                self.connection.request("GET", "/" + quote(key), headers={"User-Agent": "PatchTies/1.0"})
                reply = self.connection.getresponse()
                body = reply.read()
                if reply.status != 200:
                    raise OSError(f"HTTP {reply.status} for {key}")
                return body
            except (OSError, http.client.HTTPException):
                if self.connection:
                    self.connection.close()
                self.connection = None
                if attempt == 3:
                    raise
                time.sleep(1.6**attempt)


def patches(window, out, threads=16, say=print):
    """Fetch the patches of a window into one folder each. Complete patches are not fetched again."""
    rows, out = listed(window), Path(out)
    todo = [r for r in rows if not complete(r, out)]
    size = sum(int(r["bytes"]) for r in todo)
    say(f"{len(rows):,} patches reach into the window, {len(todo):,} to fetch, {size / 1e6:,.0f} MB")
    client = Client()

    def one(row):
        folder = out / row["name"]
        folder.mkdir(parents=True, exist_ok=True)
        for name in names(row):
            (folder / name).write_bytes(client.get(FOLDER + row["name"] + "/" + name))
        if not complete(row, out):
            raise ValueError(f"Unexpected content of {row['name']}")

    with ThreadPoolExecutor(threads) as pool:
        for n, _ in enumerate(pool.map(one, todo), 1):
            if n % 250 == 0:
                say(f"fetched {n:,} patches")
    return len(rows)
