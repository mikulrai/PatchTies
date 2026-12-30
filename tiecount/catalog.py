"""Pinned input descriptors and conservative access planning. No network calls."""

from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path
import numpy as np

from .pins import RELEASE_SHA256, RANGES_SHA256

ROOT = Path(__file__).resolve().parent / "data"
CHANNELS = ("bricks", "normal0", "normal1")
TABLES = ("density_index", "normal_index")
FIXED = ("axis", *TABLES)
GRID = (149, 64, 64)
CELLS = 32**3


def sha(data):
    return hashlib.sha256(data).hexdigest()


def file_hash(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for data in iter(lambda: f.read(1 << 20), b""):
            h.update(data)
    return h.hexdigest()


def checked_bytes(path, digest):
    data = Path(path).read_bytes()
    if sha(data) != digest:
        raise ValueError(f"Checksum mismatch in {Path(path).name}")
    return data


def runs(indices, max_count=32):
    """Group consecutive sorted IDs without downloading unrelated gaps."""
    ids = sorted(set(int(x) for x in indices))
    start = 0
    while start < len(ids):
        end = start + 1
        while end < len(ids) and ids[end] == ids[end - 1] + 1 and end - start < max_count:
            end += 1
        yield ids[start:end]
        start = end


def field_cells(a, b):
    """Enclose seven jittered integration rays and every interpolated endpoint."""
    # This is the same bounding computation as the original estimator. The field
    # table IDs can repeat between regions, so gather coordinates before indexing.
    from .physics import rays

    ids = set()
    for x, y in zip(a, b):
        points = rays(x, y)
        lo = np.floor(points.min((0, 1))).astype(int) // 32
        hi = np.ceil(points.max((0, 1))).astype(int) // 32
        if np.any(lo < 0) or np.any(hi >= GRID):
            raise ValueError("An integration ray leaves the indexed field")
        for z in range(lo[0], hi[0] + 1):
            for yy in range(lo[1], hi[1] + 1):
                for xx in range(lo[2], hi[2] + 1):
                    ids.add((z, yy, xx))
    return tuple(np.array(sorted(ids), dtype=np.int32).T)


def field_keys(cells, tables):
    density, normal = (set(map(int, t[cells])) - {0} for t in tables)
    return density, normal, normal


class Catalog:
    """A coarse envelope index and fixed object identifiers for the October release."""

    def __init__(self):
        self.config = json.loads(checked_bytes(ROOT / "release.json", RELEASE_SHA256))
        self.objects = self.config["resources"]
        self.shards = self.config["shards"]
        self.radius = self.config["ray_radius"]
        data = checked_bytes(ROOT / "ranges.npz", RANGES_SHA256)
        with np.load(io.BytesIO(data), allow_pickle=False) as d:
            self.spans = d["spans"]
            self.boxes = d["boxes"]
            self.hashes = d["ray_sha256"]
            self.brick_digests = {
                (int(c), int(k)): h.tobytes() for (c, k), h in zip(d["brick_id"], d["brick_sha256"])
            }
        if self.spans.shape != (4486, 5) or self.boxes.shape != (4486, 32, 6):
            raise ValueError("Incompatible metadata index")
        self.order = np.flatnonzero(self.boxes[:, :, 0].ravel() != 255)
        self.bounds = self.boxes.reshape(-1, 6)[self.order].astype(np.int16)

    def relevant(self, a, b):
        """Return crossing blocks that could reach at least one endpoint plane.

        Every virtual segment endpoint lies in the axis-aligned box [min(A,B),max(A,B)].
        A vote needs both projected feet to be within 68 voxels of the endpoints, and
        their ray parameters to stay within four of the measured interval. Each
        indexed box encloses eight such extended ray segments. A disjoint box cannot
        contribute, regardless of its normal. The numeric test still runs in full.
        """
        cell = self.config["cell"]
        lo = np.floor((np.minimum(a, b) - 68.00001) / cell)
        hi = np.floor((np.maximum(a, b) + 68.00001) / cell)
        queries = np.unique(np.column_stack((lo, hi)).astype(np.int16), axis=0)
        touched = np.zeros(len(self.spans), bool)
        by_z = {}
        for x, y, z, X, Y, Z in queries:
            key = int(z), int(Z)
            if key not in by_z:
                bins = np.flatnonzero((self.bounds[:, 2] <= Z) & (self.bounds[:, 5] >= z))
                by_z[key] = (self.bounds[bins].T, self.order[bins] // self.boxes.shape[1])
            (xx, yy, _, xx2, yy2, _), indices = by_z[key]
            hit = (xx <= X) & (yy <= Y) & (xx2 >= x) & (yy2 >= y)
            touched[indices[hit]] = True
        return np.flatnonzero(touched)

    def intervals(self, first, last=None):
        """Five half-open byte ranges for one block or a complete contiguous run."""
        last = first if last is None else last
        si, i, _, p, _ = map(int, self.spans[first])
        sj, _, j, _, q = map(int, self.spans[last])
        if si != sj or first > last:
            raise ValueError("A crossing range cannot cross shards")
        cuts = [(i, j), (i, j), (p, q), (p, q), (i, j + 1)]
        for resource, (start, stop) in zip(self.shards[si], cuts):
            unit = np.dtype(resource["dtype"]).itemsize * resource["columns"]
            head = resource["header"]
            yield resource, head + start * unit, head + stop * unit

    def ray_runs(self, ids):
        for si in range(len(self.shards)):
            parts = [int(idx) for idx in ids if self.spans[idx, 0] == si]
            yield from runs(parts)

    def grouped_size(self, ids):
        return sum(
            stop - start
            for group in self.ray_runs(ids)
            for _, start, stop in self.intervals(group[0], group[-1])
        )

    def ray_digest(self, index):
        return self.hashes[index].tobytes()

    def allocate(self, ids):
        """Exact upstream dtypes preserve the original interpolation and tie order."""
        spans = self.spans[np.array(ids, dtype=np.int64)]
        n = int(np.sum(spans[:, 2] - spans[:, 1]))
        count = int(np.sum(spans[:, 4] - spans[:, 3]))
        return (
            np.empty((n, 3), dtype="<f4"),
            np.empty((n, 3), dtype="<f4"),
            np.empty(count, dtype="<f4"),
            np.empty(count, dtype="<i2"),
            np.empty(n + 1, dtype="<i8"),
        )

    def assemble(self, ids, read_block):
        ids = sorted(set(map(int, ids)))
        o, u, t, y, off = self.allocate(ids)
        i = j = 0
        off[0] = 0
        for idx in ids:
            raw = read_block(idx)
            if hashlib.sha256(raw).digest() != self.ray_digest(idx):
                raise ValueError(f"Crossing block {idx} failed SHA-256 verification")
            view = memoryview(raw)
            cursor = 0
            arrays = []
            for meta, lo, hi in self.intervals(idx):
                a = np.frombuffer(view[cursor : cursor + hi - lo], dtype=meta["dtype"])
                if meta["columns"] == 3:
                    a = a.reshape(-1, 3)
                arrays.append(a)
                cursor += hi - lo
            if cursor != len(raw):
                raise ValueError("Unexpected crossing block size")
            aa, bb, tt, yy, oo = arrays
            n, c = len(aa), len(tt)
            o[i : i + n] = aa
            u[i : i + n] = bb
            t[j : j + c] = tt
            y[j : j + c] = yy
            off[i : i + n + 1] = oo - oo[0] + j
            i += n
            j += c
        if off[-1] != len(t) or np.any(np.diff(off) < 2):
            raise ValueError("Malformed crossing offsets")
        return o[:, ::-1], u[:, ::-1], t, y, off
