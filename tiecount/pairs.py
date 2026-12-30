"""Explicit source frame handling and row-checked WSM v3 predictions."""

from __future__ import annotations

from dataclasses import dataclass
import csv
import hashlib
from pathlib import Path
import numpy as np

from .pins import CHECKPOINT, WSM_ADAPTER

FIELDS = ("ax", "ay", "az", "bx", "by", "bz")
DENSE_FIELDS = (
    "signed",
    "valid",
    "segments",
    "min_alignment",
    "min_endpoint_band",
    "orientation_strength",
)


def order_hash(a, b):
    """Fingerprint in the WSM pair adapter's shape + little-endian float64 format."""
    h = hashlib.sha256()
    for values in (a, b):
        x = np.asarray(values, dtype="<f8", order="C")
        h.update(str(x.shape).encode("ascii"))
        h.update(x.tobytes())
    return h.hexdigest()


@dataclass(frozen=True)
class Pairs:
    """Ordered positions in the PHercParis4 9.6 μm frame, XYZ columns."""

    a: np.ndarray
    b: np.ndarray
    ids: tuple[str, ...] = ()

    def __post_init__(self):
        a, b = self.a, self.b
        if a.shape != b.shape or a.ndim != 2 or a.shape[1] != 3 or not len(a):
            raise ValueError("Expected nonempty arrays a and b of shape (N, 3)")
        if self.ids and len(self.ids) != len(a):
            raise ValueError("Pair ID count does not match endpoints")
        if a.dtype != np.dtype(float) or b.dtype != np.dtype(float):
            raise ValueError("Use Pairs.from_arrays to convert endpoints to float64")
        bad = (~np.isfinite(a) | ~np.isfinite(b)).any(1)
        bounds = ((np.minimum(a, b) < 8) | (np.maximum(a, b) > [8160, 8160, 18936])).any(1)
        for mask, reason in [
            (bad, "nonfinite coordinates"),
            (bounds, "outside the interior XYZ box [8, 8, 8] to [8160, 8160, 18936] in L2"),
        ]:
            if mask.any():
                raise ValueError(f"Pair row {np.flatnonzero(mask)[0]} has {reason}")
        dist = np.linalg.norm(a - b, axis=1)
        bad = (dist <= 0) | (dist > 320)
        if bad.any():
            raise ValueError(
                f"Pair row {np.flatnonzero(bad)[0]} must span more than zero and at most 320 L2 voxels"
            )

    @classmethod
    def from_arrays(cls, a, b, ids=(), frame="l2"):
        if frame not in {"l2", "l0"}:
            raise ValueError("Frame must be l2 or l0")
        arrays = []
        for value in (a, b):
            raw = np.asarray(value)
            if raw.dtype.kind not in "fiu":
                raise ValueError("Coordinate arrays must be real numeric arrays")
            arr = np.array(value, dtype=np.float64, order="C", copy=True)
            if frame == "l0":
                arr /= 4.0
            arr.flags.writeable = False
            arrays.append(arr)
        return cls(*arrays, tuple(ids))

    @property
    def digest(self):
        return order_hash(self.a, self.b)

    def __len__(self):
        return len(self.a)


def read_pairs(path, frame="l2"):
    """Read only the two endpoints, with an optional CSV identifier for review."""
    path = Path(path)
    if path.suffix.lower() == ".npz":
        with np.load(path, allow_pickle=False) as d:
            if not {"a", "b"}.issubset(d.files):
                raise ValueError("Expected NPZ arrays a and b")
            return Pairs.from_arrays(d["a"], d["b"], frame=frame)
    if path.suffix.lower() != ".csv":
        raise ValueError("Supply a .csv or .npz file")
    coords = []
    labels = []
    with path.open(encoding="utf-8-sig", newline="") as f:
        data = csv.DictReader(f)
        names = data.fieldnames or []
        if len(set(names)) != len(names) or not set(FIELDS) <= set(names):
            raise ValueError("Expected distinct CSV headers including " + ",".join(FIELDS))
        for i, row in enumerate(data):
            try:
                coords.append([float(row[k]) for k in FIELDS])
            except (TypeError, ValueError) as exc:
                raise ValueError(f"Expected six numbers on CSV data row {i}") from exc
            identifier = row.get("id") or ""
            if len(identifier) > 200 or any(ord(c) < 32 for c in identifier):
                raise ValueError(
                    f"Pair ID at row {i} must be a single line of at most 200 characters"
                )
            labels.append(identifier)
    if not coords:
        raise ValueError("Empty pair CSV")
    x = np.asarray(coords, dtype=float)
    return Pairs.from_arrays(x[:, :3], x[:, 3:], labels, frame=frame)


def load_dense(path, pairs):
    """Reject foreign checkpoints, wrong coordinate frames, stale ordering and incomplete rows."""
    with np.load(path, allow_pickle=False) as d:
        required = {
            "a",
            "b",
            "order_sha256",
            "checkpoint",
            "source_digest",
            "precision",
            *DENSE_FIELDS,
        }
        if not required.issubset(d.files):
            raise ValueError("WSM archive is missing " + ", ".join(sorted(required - set(d.files))))
        if str(d["checkpoint"].item()) != CHECKPOINT:
            raise ValueError("WSM checkpoint does not match the pinned v3 weights")
        if str(d["source_digest"].item()) != WSM_ADAPTER:
            raise ValueError("WSM measurements require the pinned v3 pair adapter")
        precision = str(d["precision"].item())
        if precision not in {"bf16", "fp32"}:
            raise ValueError("Unknown WSM precision")
        if (
            str(d["order_sha256"].item()) != pairs.digest
            or not np.array_equal(d["a"], pairs.a)
            or not np.array_equal(d["b"], pairs.b)
        ):
            raise ValueError("WSM endpoints differ from these normalized L2 pairs or their order")
        values = {k: d[k] for k in DENSE_FIELDS}
    if any(v.shape != (len(pairs),) for v in values.values()):
        raise ValueError("Expected one WSM measurement per pair")
    if values["valid"].dtype.kind != "b":
        raise ValueError("WSM valid must be a Boolean vector")
    for name, value in values.items():
        if name == "valid":
            continue
        if value.dtype.kind not in "fiu" or not np.isfinite(value[values["valid"]]).all():
            raise ValueError("Invalid WSM measurement " + name)
    if np.any(values["segments"][values["valid"]] < 1):
        raise ValueError("Missing WSM segments")
    return values, precision
