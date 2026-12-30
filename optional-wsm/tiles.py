"""Plan deterministic same-tile pair reads and fetch only the required chunks.
The original 2.4 um Zarr is addressed at pyramid L2 (9.6 um per voxel).
"""

import argparse
import itertools
import json
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from pair_io import read
from sources import CT, fetch

SHAPE = np.array([18946, 8174, 8174], dtype=np.int64)
SIDE = 192
CHUNK = 128


def plan(a, b, shape=SHAPE):
    """Return segment-to-input indices, tile origin ZYX and two global segment endpoints XYZ."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    if np.any(np.minimum(a, b) < 0) or np.any(np.maximum(a, b) > np.asarray(shape)[::-1] - 1):
        raise ValueError("XYZ endpoints outside PHercParis4 9.6 um frame")
    n = np.maximum(1, np.ceil(np.max(abs(b - a), axis=1) / 156).astype(int))
    idx = np.repeat(np.arange(len(a)), n)
    j = np.arange(len(idx)) - np.repeat(np.cumsum(n) - n, n)
    u = a[idx] + (b[idx] - a[idx]) * (j / n[idx])[:, None]
    v = a[idx] + (b[idx] - a[idx]) * ((j + 1) / n[idx])[:, None]
    lo = np.minimum(u, v)
    hi = np.maximum(u, v)
    middle = (lo + hi) * 0.5
    origins = np.full_like(u, np.nan)
    for pitch in [128, 64, 32, 16, 1]:
        # Per-axis quantization shares tiles without using other rows' coordinates.
        candidate = np.rint((middle - 95.5) / pitch) * pitch
        use = np.isnan(origins) & (np.minimum(lo - candidate, candidate + 191 - hi) >= 16)
        origins[use] = candidate[use]
    if not np.all(np.isfinite(origins)):
        raise AssertionError("Planner failed to cover endpoints")
    # Reflection near physical boundaries is avoided. Instead slide within the volume.
    origins = np.clip(origins, 0, np.asarray(shape)[::-1] - SIDE).astype(np.int64)
    return idx, origins[:, ::-1], u, v


def chunk_ids(origin):
    return itertools.product(
        *(range(int(c) // CHUNK, (int(c) + SIDE - 1) // CHUNK + 1) for c in origin)
    )


def cache_root(cache):
    return Path(cache) / "paris4-20260411134726-L2"


def path_for(root, key):
    return root / ("_".join(map(str, key)) + ".u8")


def metadata(root, remote=True):
    path = root / ".zarray"
    if remote:
        fetch(
            CT + ".zarray",
            path,
            expected="9d2c4fb65b5cb83aa9bfa88ed3af2a7c790531c109dd4ffddcbd9c8ff853cc11",
        )
    m = json.loads(path.read_text())
    expected = dict(
        zarr_format=2,
        shape=SHAPE.tolist(),
        chunks=[128] * 3,
        dtype="|u1",
        order="C",
        compressor=None,
        filters=None,
        fill_value=0,
        dimension_separator="/",
    )
    for key, value in expected.items():
        if m[key] != value:
            raise ValueError((key, m[key], value))
    return m


def download(root, keys, workers):
    metadata(root)

    def get(key):
        p = path_for(root, key)
        if p.with_suffix(".zero").is_file():
            return True
        got = fetch(
            CT + "/".join(map(str, key)),
            p,
            size=CHUNK**3,
            empty_404=True,
            retries=6,
            timeout=55,
        )
        if got is None:
            p.with_suffix(".zero").touch()
        return got is None

    empty = 0
    t0 = time.monotonic()
    with ThreadPoolExecutor(workers) as ex:
        for i, miss in enumerate(ex.map(get, keys), 1):
            empty += int(miss)
            if i % 100 == 0 or i in (1, len(keys)):
                print(
                    f"{i}/{len(keys)} chunks, {empty} confirmed HTTP 404, {time.monotonic() - t0:.1f}s",
                    flush=True,
                )


def load_tile(root, origin):
    out = np.zeros((SIDE,) * 3, np.uint8)
    for k in chunk_ids(origin):
        p = path_for(root, k)
        if p.with_suffix(".zero").is_file():
            if p.is_file():
                raise ValueError(f"Both an observed and a fill block at {k}")
            continue
        if not p.is_file():
            raise FileNotFoundError(f"CT cache missing {p}. Run tiles.py --fetch first.")
        if p.stat().st_size != CHUNK**3:
            raise ValueError(f"Unexpected CT block length at {k}")
        data = np.fromfile(p, np.uint8).reshape((CHUNK,) * 3)
        base = np.asarray(k) * CHUNK
        lo = np.maximum(origin, base)
        hi = np.minimum(origin + SIDE, base + CHUNK)

        def region(start):
            return tuple(slice(low, high) for low, high in zip(lo - start, hi - start))

        out[region(origin)] = data[region(base)]
    return out


def from_zarr(source, root, keys, allow_sparse_fill=False):
    """Copy the required uncompressed chunks only. Never change the source tree."""
    import os
    import tempfile

    metadata(source, remote=False)
    missing = []
    for key in keys:
        path = source.joinpath(*map(str, key))
        if not path.is_file():
            missing.append(key)
        elif path.stat().st_size != CHUNK**3:
            raise ValueError(f"Unexpected Zarr chunk length at {key}")
    if missing and not allow_sparse_fill:
        raise FileNotFoundError(
            f"{len(missing)} missing Zarr chunks starting at {missing[0]}. Only use --allow-sparse-fill with a complete sparse volume."
        )
    if root.exists() and any(root.iterdir()):
        raise FileExistsError("Use a fresh --cache for local Zarr imports")
    root.mkdir(parents=True, exist_ok=True)
    (root / ".zarray").write_bytes((source / ".zarray").read_bytes())
    absent = set(missing)
    for key in keys:
        target = path_for(root, key)
        if key in absent:
            target.with_suffix(".zero").touch()
            continue
        data = source.joinpath(*map(str, key)).read_bytes()
        if len(data) != CHUNK**3:
            raise IOError(f"Truncated Zarr chunk {key}")
        with tempfile.NamedTemporaryFile(delete=False, dir=root) as f:
            tmp = Path(f.name)
            try:
                f.write(data)
                f.close()
                os.replace(tmp, target)
            finally:
                tmp.unlink(missing_ok=True)
    print(f"Staged {len(keys) - len(absent)} uncompressed chunks and {len(absent)} fill markers")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pairs", type=Path, required=True)
    p.add_argument("--axis", type=Path, required=True)
    p.add_argument("--cache", type=Path, required=True)
    p.add_argument("--workers", type=int, default=2)
    p.add_argument("--limit", type=int)
    p.add_argument(
        "--max-mib",
        type=int,
        default=128,
        help="Maximum uncompressed CT footprint, including any cached chunks",
    )
    g = p.add_mutually_exclusive_group()
    g.add_argument(
        "--fetch", action="store_true", help="Contact the pinned public CT volume over HTTPS"
    )
    g.add_argument(
        "--zarr-l2", type=Path, help="Local 9.6 µm .zarr/2 directory for read-only import"
    )
    p.add_argument(
        "--allow-sparse-fill",
        action="store_true",
        help="Interpret absent local chunks as zeros. Use only with a complete sparse Zarr.",
    )
    args = p.parse_args()
    if args.allow_sparse_fill and not args.zarr_l2:
        p.error("--allow-sparse-fill requires --zarr-l2")
    if not 1 <= args.workers <= 8:
        p.error("Expected between 1 and 8 HTTP workers")
    a, b, axis, dr = read(args)
    idx, org, _, _ = plan(a, b)
    unique, first = np.unique(org, axis=0, return_index=True)
    keys = list(dict.fromkeys(k for o in unique[np.argsort(first)] for k in chunk_ids(o)))
    mib = len(keys) * CHUNK**3 // 2**20
    print(
        f"{len(a)} pairs, {len(idx)} segments in {len(unique)} cubes, {len(keys)} chunks ({mib} MiB if dense).",
        flush=True,
    )
    if not (args.fetch or args.zarr_l2):
        print("Planning only. No network access or writes.")
        return
    if mib > args.max_mib:
        p.error(
            "Chunk footprint exceeds --max-mib. Increase it explicitly after reviewing the plan."
        )
    root = cache_root(args.cache)
    if args.fetch:
        download(root, keys, args.workers)
    else:
        from_zarr(args.zarr_l2, root, keys, args.allow_sparse_fill)


if __name__ == "__main__":
    main()
