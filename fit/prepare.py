"""Download what a fit of one window of PHerc. Paris 4 needs from the public spiral release.

    python fit/prepare.py --window 8500 9000 --out inputs

Needs only NumPy. Every whole file is checked against the size and the MD5 sum that the server
states. The largest ray files have no such sum; villa checks them itself against their SHA-256.
The normals are read by byte range: only the blocks that the window touches. Files that are
already there are kept, so an interrupted download can be started again.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import http.client
import json
import os
from pathlib import Path
import threading
import time
from urllib.parse import quote
import xml.etree.ElementTree as ET

import numpy as np

HOST = "vesuvius-challenge-open-data.s3.us-east-1.amazonaws.com"
ROOT = "PHercParis4/representations/spiral/20260411134726-spiral-dataset-20261019084150/"
PACK = ROOT + "lasagna_inputs/las_008_nx.ome.zarr.respool_g4_pair/"
BLOCK = 32**3  # bytes of one block of 32^3 voxels
LEVEL = 4  # the normals are stored at a quarter of the fit's resolution
LOCAL = threading.local()


def get(target, headers=()):
    """One HTTPS request on a connection kept open per thread, tried again when it fails."""
    for trial in range(6):
        try:
            if not hasattr(LOCAL, "conn"):
                LOCAL.conn = http.client.HTTPSConnection(HOST, timeout=60)
            LOCAL.conn.request("GET", target, headers=dict(headers))
            reply = LOCAL.conn.getresponse()
            data = reply.read()
            if reply.status not in (200, 206):
                raise OSError(f"HTTP {reply.status} for {target}")
            return data
        except (OSError, http.client.HTTPException):
            if hasattr(LOCAL, "conn"):
                LOCAL.conn.close()
                del LOCAL.conn
            if trial == 5:
                raise
            time.sleep(1 + 2**trial)


def listing(prefix):
    """{path below the release: (bytes, MD5)} of all files below a folder of the release."""
    out, token = {}, ""
    while True:
        page = ET.fromstring(get(f"/?list-type=2&prefix={quote(ROOT + prefix, safe='')}{token}"))
        ns = page.tag.split("}")[0] + "}"
        for item in page.iter(ns + "Contents"):
            key, size, tag = (item.find(ns + k).text for k in ("Key", "Size", "ETag"))
            out[key.removeprefix(ROOT)] = int(size), tag.strip('"')
        more = page.find(ns + "NextContinuationToken")
        if more is None:
            return out
        token = "&continuation-token=" + quote(more.text, safe="")


def fetch(path, size, md5, target):
    if target.exists() and target.stat().st_size == size:
        return
    data = get("/" + quote(ROOT + path))
    known = "-" in md5 or hashlib.md5(data, usedforsecurity=False).hexdigest() == md5
    if len(data) != size or not known:
        raise SystemExit(f"{path} does not match its checksum")
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".part")
    part.write_bytes(data)
    part.replace(target)


def fetch_all(pool, title, files, folder, strip):
    """files: {path: (bytes, MD5)}; the part `strip` of each path is left out locally."""
    print(f"{title}: {len(files)} files, {sum(s for s, _ in files.values()) / 1e6:.0f} MB", flush=True)
    list(pool.map(lambda kv: fetch(kv[0], *kv[1], folder / kv[0].removeprefix(strip)), files.items()))


def patches(pool, window, out):
    """The verified patches whose bounding box meets the window."""
    files = listing("verified_patches/")
    metas = [k for k in files if k.endswith("/meta.json") and k.count("/") == 2]
    print(f"reading the bounding boxes of {len(metas)} patches", flush=True)

    def meets(key):
        box = json.loads(get("/" + quote(ROOT + key))).get("bbox")
        return box is None or not (box[0][2] >= window[1] or box[1][2] < window[0])

    keep = {k.split("/")[1] for k, ok in zip(metas, pool.map(meets, metas), strict=True) if ok}
    wanted = {k: v for k, v in files.items() if k.count("/") == 2 and k.split("/")[1] in keep
              and k.split("/")[2] in ("meta.json", "x.tif", "y.tif", "z.tif", "mask.tif")}  # fmt: skip
    fetch_all(pool, f"{len(keep)} patches", wanted, out / "patches", "verified_patches/")


def normals(pool, window, out):
    """villa's packed normals. The two block files keep their full length but are empty (sparse)
    outside the window, so villa's reader finds every block at its published position."""
    folder = out / "normals_z{}-{}".format(*window)
    name = "phercparis4-oct2026-normals-z{}-{}".format(*window)
    pack = folder / "lasagna" / name / "normals_g4"
    done = folder / f"lasagna-{name}.json"
    if done.exists():
        return
    size = listing(PACK.removeprefix(ROOT))
    small = {PACK.removeprefix(ROOT) + k: size[PACK.removeprefix(ROOT) + k]
             for k in ("meta.json", "brick_coords.npy", "table.npy")}  # fmt: skip
    fetch_all(pool, "index of the normals", small, pack, PACK.removeprefix(ROOT))
    z = np.load(pack / "brick_coords.npy")[:, 0] * 32
    rows = np.flatnonzero((z < -(-window[1] // LEVEL)) & (z + 32 > window[0] // LEVEL))
    rows = np.union1d(rows, [0])  # block 0 is the empty one
    runs = [r[i:i + 128] for r in np.split(rows, np.flatnonzero(np.diff(rows) != 1) + 1)
            for i in range(0, len(r), 128)]  # fmt: skip
    print(f"normals: {len(rows)} blocks, {2 * len(rows) * BLOCK / 1e6:.0f} MB", flush=True)
    for channel in ("channel_0.u8", "channel_1.u8"):
        with (pack / channel).open("wb") as f:
            f.truncate(size[PACK.removeprefix(ROOT) + channel][0])

            def one(run, channel=channel, fd=f.fileno()):
                lo, hi = int(run[0]) * BLOCK, (int(run[-1]) + 1) * BLOCK
                data = get("/" + quote(PACK + channel), {"Range": f"bytes={lo}-{hi - 1}"})
                if len(data) != hi - lo:
                    raise SystemExit(f"short answer for {channel}")
                os.pwrite(fd, data, lo)

            list(pool.map(one, runs))
    web = f"https://{HOST}/{ROOT}lasagna_inputs/"
    done.write_text(json.dumps({
        "format": "spiral-lasagna-source", "version": 1, "identity": name, "group": "4",
        "location": f"https://{HOST}/{PACK}meta.json", "base_shape_zyx": [75784, 32693, 32693],
        "source_to_base": 1.0, "scaledown": 4,
        "stores": {"normal_x": web + "las_008_nx.ome.zarr", "normal_y": web + "las_008_ny.ome.zarr"},
    }, indent=1) + "\n")  # fmt: skip


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--window", type=int, nargs=2, default=(8500, 9000), metavar=("Z0", "Z1"))
    p.add_argument("--out", type=Path, default=Path("inputs"))
    p.add_argument("--workers", type=int, default=16)
    a = p.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(a.workers) as pool:
        for name in ("umbilicus.json", "relative_windings.json"):
            fetch_all(pool, name, listing(name), a.out, "")
        fetch_all(pool, "outer shell", listing("outer_shell/"), a.out, "")
        rays = {k: v for k, v in listing("winding_inference/").items() if "/filter_audit/" not in k}
        fetch_all(pool, "winding rays", rays, a.out, "")
        fetch_all(pool, "fibre traces for the score", listing("eval_fibers/"), a.out, "")
        normals(pool, a.window, a.out)
        patches(pool, a.window, a.out)
    print("ready:", a.out)


if __name__ == "__main__":
    main()
