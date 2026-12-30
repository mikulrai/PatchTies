"""Local release tree, read-only experiment cache, or a bounded download cache."""

from __future__ import annotations

from collections import Counter
import hashlib
import io
import json
from pathlib import Path
import numpy as np

from .catalog import (
    Catalog,
    CELLS,
    CHANNELS,
    FIXED,
    GRID,
    TABLES,
    checked_bytes,
    file_hash,
    field_cells,
    field_keys,
    runs,
)
from .download import Fetcher, atomic_bytes

PROJECT_FILES = {
    "axis": "inputs/umbilicus.json",
    "density_index": "table.npy",
    "normal_index": "normal_table.npy",
}
CACHE_FILES = {
    "axis": "umbilicus.json",
    "density_index": "table.npy",
    "normal_index": "normal_table.npy",
}


class Store:
    """The only component that can read upstream data. Read-only unless fetch is explicit."""

    def __init__(
        self, root, kind="cache", *, fetch=False, max_mib=64, verify_full=False, catalog=None
    ):
        if kind not in {"project", "cache", "release"}:
            raise ValueError("Expected a project, release or cache directory")
        if fetch and kind != "cache":
            raise ValueError("Use a separate --cache when enabling --fetch")
        if verify_full and kind != "release":
            raise ValueError("--verify-full is only for a local --release tree")
        if not isinstance(max_mib, int) or not 1 <= max_mib <= 32768:
            raise ValueError("--max-mib must be a positive integer up to 32768")
        self.root = Path(root) if kind != "cache" else Path(root) / "20261019084150"
        self.kind = kind
        self.catalog = catalog or Catalog()
        self.fetcher = (
            Fetcher(self.catalog.config["prefix"], max_mib * (1 << 20)) if fetch else None
        )
        self.verify_full = verify_full
        self.opened = {}
        self.tables = None
        self.control = None
        self.log = {}
        self.groups = None
        self.full_files = set()
        self.brick_hashes = {}

    def close(self):
        for stream in self.opened.values():
            stream.close()
        self.opened.clear()
        if self.fetcher:
            self.fetcher.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def fixed_path(self, name):
        if self.kind == "project":
            return self.root / "pilot" / PROJECT_FILES[name]
        if self.kind == "release":
            return self.root / self.catalog.objects[name]["key"]
        return self.root / "fixed" / CACHE_FILES[name]

    def resource_path(self, meta):
        if self.kind == "project" and meta["key"].startswith("winding_inference/"):
            return self.root / "wsmbench/cache/rays" / meta["key"].split("/", 1)[1]
        if self.kind == "release":
            return self.root / meta["key"]
        raise ValueError("No monolithic object in this cache layout")

    def field_path(self, chan, idx):
        if self.kind == "project":
            return self.root / "pilot" / CHANNELS[chan] / str(idx)
        if self.kind == "release":
            return self.resource_path(self.catalog.objects[CHANNELS[chan]])
        return self.root / "fields" / str(chan) / (str(idx) + ".block")

    def ray_path(self, idx):
        return self.root / "rays" / f"{idx:04d}.block"

    def read_region(self, meta, start, stop):
        path = self.resource_path(meta)
        if path not in self.opened:
            if path.stat().st_size != meta["size"]:
                raise ValueError("Object size mismatch in " + meta["key"])
            if self.verify_full:
                if file_hash(path) != meta["sha256"]:
                    raise ValueError("Full-object SHA-256 mismatch in " + meta["key"])
                self.full_files.add(meta["key"])
            self.opened[path] = path.open("rb")
        file = self.opened[path]
        file.seek(start)
        data = file.read(stop - start)
        if len(data) != stop - start:
            raise ValueError("Truncated object " + meta["key"])
        return data

    def load_fixed(self):
        items = {}
        for key in FIXED:
            meta = self.catalog.objects[key]
            items[key] = checked_bytes(self.fixed_path(key), meta["sha256"])
        self.control = json.loads(items["axis"])["control_points"]
        self.tables = []
        for name, channel in zip(TABLES, CHANNELS):
            table = np.load(io.BytesIO(items[name]), allow_pickle=False)
            if (
                table.shape != GRID
                or table.dtype.str != "<i4"
                or table.min() < 0
                or (int(table.max()) + 1) * CELLS != self.catalog.objects[channel]["size"]
            ):
                raise ValueError("Unexpected sparse lookup table layout")
            self.tables.append(table)

    def missing_rays(self, ids):
        if self.kind == "cache":
            return [i for i in ids if not self.ray_path(i).is_file()]
        missing = set()
        for si in set(self.catalog.spans[ids, 0].tolist()):
            if any(not self.resource_path(meta).is_file() for meta in self.catalog.shards[si]):
                missing.add(si)
        return [i for i in ids if self.catalog.spans[i, 0] in missing]

    def missing_fields(self, keys):
        if self.kind == "release":
            return [set() if self.field_path(c, 1).is_file() else k for c, k in enumerate(keys)]
        return [
            set(i for i in k if not self.field_path(c, i).is_file()) for c, k in enumerate(keys)
        ]

    def plan(self, a, b):
        """Inspect local availability without opening a network connection or writing files."""
        ids = self.catalog.relevant(a, b)
        missing = [name for name in FIXED if not self.fixed_path(name).is_file()]
        fixed_bytes = sum(self.catalog.objects[name]["size"] for name in missing)
        cells = field_cells(a, b)
        selected_rays = self.missing_rays(ids)
        ray_bytes = self.catalog.grouped_size(selected_rays)
        ray_requests = 5 * len(list(self.catalog.ray_runs(selected_rays)))
        if not missing:
            self.load_fixed()
            keys = field_keys(cells, self.tables)
            todo = self.missing_fields(keys)
            field_missing = sum(map(len, todo))
            field_requests = sum(1 for rows in todo for _ in runs(rows))
            field_count = sum(map(len, keys))
        else:
            field_count = field_missing = len(cells[0]) * 3
            field_requests = field_missing
        return dict(
            pairs=len(a),
            source=self.kind,
            field_upper_bound=bool(missing),
            missing_fixed=missing,
            fixed_bytes=fixed_bytes,
            ray_blocks=len(ids),
            missing_ray_blocks=len(selected_rays),
            ray_bytes=ray_bytes,
            field_blocks=field_count,
            missing_field_blocks=field_missing,
            field_bytes=CELLS * field_missing,
            missing_bytes=fixed_bytes + ray_bytes + CELLS * field_missing,
            missing_requests=len(missing) + field_requests + ray_requests,
        )

    def fetch_rays(self, missing):
        for group in self.catalog.ray_runs(missing):
            resources = list(self.catalog.intervals(group[0], group[-1]))
            batch = [self.fetcher.get(meta, start, stop) for meta, start, stop in resources]
            for i in group:
                block = b"".join(
                    data[lo - start : hi - start]
                    for data, (_, start, _), (_, lo, hi) in zip(
                        batch, resources, self.catalog.intervals(i)
                    )
                )
                if hashlib.sha256(block).digest() != self.catalog.ray_digest(i):
                    raise ValueError(f"Downloaded crossing block {i} has the wrong SHA-256")
                atomic_bytes(self.ray_path(i), block)

    def fetch_fields(self, todo):
        for c, keys in enumerate(todo):
            for group in runs(keys):
                first = group[0]
                meta = self.catalog.objects[CHANNELS[c]]
                payload = self.fetcher.get(meta, first * CELLS, (group[-1] + 1) * CELLS)
                for j, i in enumerate(group):
                    raw = payload[j * CELLS : (j + 1) * CELLS]
                    digest = hashlib.sha256(raw).digest()
                    if self.catalog.brick_digests.get((c, i), digest) != digest:
                        raise ValueError(
                            f"Downloaded field block {CHANNELS[c]}/{i} has the wrong SHA-256"
                        )
                    # Each cache block stores its own digest to catch later disk corruption.
                    # An independent reference is only claimed where one is available.
                    atomic_bytes(self.field_path(c, i), digest + raw)

    def prepare(self, a, b):
        """Resolve all required inputs once. Later measurement cannot start a new download."""
        if self.groups is not None:
            self.close()
            self.groups = None
            self.brick_hashes.clear()
            self.full_files.clear()
        before_bytes = self.fetcher.bytes if self.fetcher else 0
        before_requests = self.fetcher.requests if self.fetcher else 0
        plan = self.plan(a, b)
        if plan["missing_bytes"]:
            if not self.fetcher:
                suffix = (
                    "" if self.kind == "cache" else " Alternatively select a dedicated --cache."
                )
                raise FileNotFoundError(
                    f"Missing inputs in the {self.kind} layout. Inspect with plan and use --fetch only with a writable cache."
                    + suffix
                )
            minimum = plan["fixed_bytes"] + plan["ray_bytes"]
            if minimum > self.fetcher.remaining:
                raise ValueError(
                    "Download exceeds --max-mib before field blocks. Inspect with plan first."
                )
            for name in plan["missing_fixed"]:
                raw = self.fetcher.get(self.catalog.objects[name])
                atomic_bytes(self.fixed_path(name), raw)
            if plan["missing_fixed"]:
                self.load_fixed()
        ids = self.catalog.relevant(a, b)
        keys = field_keys(field_cells(a, b), self.tables)
        if self.fetcher:
            missing = self.missing_rays(ids)
            todo = self.missing_fields(keys)
            n = self.catalog.grouped_size(missing) + sum(map(len, todo)) * CELLS
            if n > self.fetcher.remaining:
                raise ValueError(
                    "Remaining ranges exceed --max-mib. Verified fixed inputs are cached. Run plan again."
                )
            self.fetch_rays(missing)
            self.fetch_fields(todo)
        self.groups = ids
        self.log = dict(
            source=self.kind,
            field_blocks=sum(map(len, keys)),
            ray_blocks=len(ids),
            ray_block_ids_sha256=hashlib.sha256(np.asarray(ids, dtype="<i4").tobytes()).hexdigest(),
            requested_bytes=self.fetcher.bytes - before_bytes if self.fetcher else 0,
            http_requests=self.fetcher.requests - before_requests if self.fetcher else 0,
        )

    def ray_block(self, i):
        if self.kind == "cache":
            return self.ray_path(i).read_bytes()
        return b"".join(
            self.read_region(meta, lo, hi) for meta, lo, hi in self.catalog.intervals(i)
        )

    def crossing_arrays(self):
        if self.groups is None:
            raise ValueError("Call prepare before opening ray data")
        arrays = self.catalog.assemble(self.groups, self.ray_block)
        self.log["rays"] = len(arrays[0])
        return arrays

    def field_block(self, chan, i):
        path = self.field_path(chan, i)
        receipt = None
        if self.kind == "release":
            blob = self.read_region(
                self.catalog.objects[CHANNELS[chan]], i * CELLS, (i + 1) * CELLS
            )
        elif self.kind == "project":
            blob = path.read_bytes()
        else:
            data = path.read_bytes()
            receipt, blob = data[:32], data[32:]
        if len(blob) != CELLS:
            raise ValueError(f"Field block length mismatch {CHANNELS[chan]}/{i}")
        digest = hashlib.sha256(blob).digest()
        key = chan, i
        if (receipt is not None and receipt != digest) or self.catalog.brick_digests.get(
            key, digest
        ) != digest:
            raise ValueError(f"Field block SHA-256 mismatch {CHANNELS[chan]}/{i}")
        if self.brick_hashes.setdefault(key, digest) != digest:
            raise ValueError("A field block changed during measurement")
        return blob

    def bank(self, a, b):
        """Expose compact lookup tables and only the requested bricks for this batch."""
        if self.groups is None:
            raise ValueError("Call prepare before reading fields")
        keys = field_keys(field_cells(a, b), self.tables)
        arrays = []
        for c, indices in enumerate(keys):
            table = self.tables[min(c, 1)]
            lut = np.full(int(table.max()) + 1, -1, dtype=np.int32)
            blocks = np.zeros((len(indices) + 1, CELLS), dtype=np.uint8)
            lut[0] = 0
            for j, k in enumerate(sorted(indices), 1):
                lut[k] = j
                blocks[j] = np.frombuffer(self.field_block(c, k), dtype=np.uint8)
            arrays.append((lut[table], blocks))
        return arrays

    def audit(self):
        h = hashlib.sha256()
        status = Counter()
        for (c, i), digest in sorted(self.brick_hashes.items()):
            h.update(f"{c}/{i}:{digest.hex()}\n".encode())
            if (c, i) in self.catalog.brick_digests:
                status["reference_block_sha256"] += 1
            elif self.catalog.objects[CHANNELS[c]]["key"] in self.full_files:
                status["full_object_hash"] += 1
            elif self.kind == "cache":
                status["local_cache_hash"] += 1
            else:
                status["local_bytes_only"] += 1
        return dict(
            **self.log,
            field_integrity=dict(status),
            field_bytes_digest=h.hexdigest(),
            checked_full_payloads=len(self.full_files),
        )
