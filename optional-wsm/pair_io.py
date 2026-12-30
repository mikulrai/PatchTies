"""All pair coordinates are XYZ in PHercParis4's 9.6 µm frame. Emitted order equals input."""

import hashlib
import json
from pathlib import Path

import numpy as np

AXIS_SHA = "c5f30b0d135c1d333f8170e592079a3d5a636e0071c0dcce560eecebb0ee2602"


def array_hash(*arrays):
    h = hashlib.sha256()
    for x in arrays:
        q = np.asarray(x, "<f8", order="C")
        h.update(str(q.shape).encode())
        h.update(q.tobytes())
    return h.hexdigest()


def axis_read(path):
    blob = Path(path).read_bytes()
    if hashlib.sha256(blob).hexdigest() != AXIS_SHA:
        raise ValueError("Use the unmodified umbilicus.json from this spiral release")
    ctl = json.loads(blob)["control_points"]
    return np.array(sorted([[r["x"], r["y"], r["z"]] for r in ctl], key=lambda p: p[2]), float)


def center(z, axis):
    return np.stack([np.interp(z, axis[:, 2], axis[:, i]) for i in (0, 1)], axis=-1)


def radial(a, b, axis):
    c = center((a[:, 2] + b[:, 2]) * 0.5, axis)
    return np.linalg.norm(b[:, :2] - c, axis=1) - np.linalg.norm(a[:, :2] - c, axis=1)


def read(args):
    if getattr(args, "out", None) and args.out.exists():
        raise FileExistsError("Choose a new --out file")
    if getattr(args, "device", "cuda").startswith("cpu") and not args.fp32:
        raise ValueError("CPU runs require --fp32")
    with np.load(args.pairs, allow_pickle=False) as f:
        a, b = [f[k].astype(float) for k in ("a", "b")]
    if a.shape != b.shape or a.ndim != 2 or a.shape[1] != 3 or not len(a):
        raise ValueError("Need nonempty (N,3) arrays a,b")
    if not np.all(np.isfinite(a + b)):
        raise ValueError("Non-finite points")
    if args.limit is not None:
        if args.limit < 1:
            raise ValueError("Expected a positive --limit")
        a, b = a[: args.limit], b[: args.limit]
    axis = axis_read(args.axis)
    return a, b, axis, radial(a, b, axis)


def common(p):
    p.add_argument(
        "--pairs",
        type=Path,
        required=True,
        help="NPZ arrays a,b of shape N by 3 in 9.6 um XYZ",
    )
    p.add_argument("--axis", type=Path, required=True)
    p.add_argument("--cache", type=Path, default=Path("cache"))
    p.add_argument(
        "--out",
        type=Path,
        required=True,
        help="Output .npz including a,b,q,pred,signed,valid",
    )
    p.add_argument("--limit", type=int, help="Restrict to first N pairs, for smoke tests")


def save(args, a, b, dr, q, signed, valid, **extra):
    valid = np.asarray(valid, bool) & np.isfinite(q) & np.isfinite(signed)
    pred = np.where(valid, np.rint(q) * np.sign(dr), np.nan)
    orient = np.where(valid, np.rint(signed), np.nan)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("xb") as f:
        np.savez_compressed(
            f,
            a=a,
            b=b,
            dr=dr,
            q=q,
            pred=pred,
            signed=signed,
            pred_oriented=orient,
            valid=valid,
            order_sha256=array_hash(a, b),
            **extra,
        )
    print(
        f"Wrote {args.out} ({valid.sum()}/{len(a)} valid). Order {array_hash(a, b)}",
        flush=True,
    )
