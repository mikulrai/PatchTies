"""Find where the training patches of a window overlap, with villa's own detector.

    python fit/overlaps.py --window 8500 9000 --inputs inputs --out my_overlaps.csv.gz

The table for z 8,500 to 9,000 is in this folder, so this is needed only for other windows. The
detector gets the whole patches as published, before the fit cuts and erodes them, and never sees
a held-out patch. Run it with the Python of villa's own environment.
"""

from __future__ import annotations

import argparse
import csv
import gzip
from pathlib import Path
import sys
import tempfile

from vc_object_store import ObjectStore  # villa; it must come before numpy
import numpy as np

COLUMNS = ("patch_a", "patch_b", "i_a", "j_a", "ax", "ay", "az", "i_b", "j_b", "bx", "by", "bz")


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--villa", type=Path, default=Path("villa/spiral-fitting"))
    p.add_argument("--inputs", type=Path, default=Path("inputs"))
    p.add_argument("--window", type=int, nargs=2, default=(8500, 9000), metavar=("Z0", "Z1"))
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    sys.path[:0] = [str(a.villa.resolve()), str(Path(__file__).resolve().parent)]
    import fit

    cfg = fit.settings(a.window, 0)
    train, _ = fit.read_patches(a.inputs / "patches", cfg)
    uid = {f"00000000-0000-4000-8000-{k + 1:012d}": n for k, n in enumerate(sorted(train))}
    print(f"{len(uid)} patches", flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        with ObjectStore.create(str(Path(tmp) / "patches.vcobj"), author="local", reader_pool_size=1,
                                history_enabled=False, spatial_index=False) as db:  # fmt: skip
            for key, name in uid.items():
                whole = fit.read_surface(a.inputs / "patches" / name, name)
                grid = np.ascontiguousarray(whole.zyxs.numpy()[..., ::-1], "<f4")
                points = dict(name="points", dtype="<f4", shape=list(grid.shape), data=grid.tobytes())
                db.upsert_object(dict(uuid=key, kind="surface", meta=dict(
                    coordinates=dict(volume_uuid=fit.VOLUME, scale_factor=1.0))))  # fmt: skip
                db.put_geometry(key, dict(kind="surface", arrays=[points],
                                          attributes=dict(scale=whole.scale.tolist())))  # fmt: skip
            report = db.link_surface_overlaps(volume_uuid=fit.VOLUME, workers=1, progress=None)
            print(report, flush=True)
            edges = sorted(db.edges_by_kind("same-surface"), key=lambda e: (e["a"], e["b"]))
            found = db.overlap_correspondences(
                [e["uuid"] for e in edges], fit.VOLUME, float(cfg["pcl_patch_overlap_pair_spacing"]),
                int(cfg["pcl_patch_overlap_max_pairs"]))  # fmt: skip
    rows = []
    for f in found:
        if f["error"] is not None:
            raise SystemExit(f["error"])
        rows += [(uid[f["a"]], uid[f["b"]], *q["a_grid"], *q["a_xyz"], *q["b_grid"], *q["b_xyz"])
                 for q in f["pairs"]]  # fmt: skip
    with gzip.open(a.out, "wt", newline="") as f:
        csv.writer(f).writerows([COLUMNS, *rows])
    print(f"{len(found)} pairs of patches overlap, {len(rows)} point pairs written to {a.out}")


if __name__ == "__main__":
    main()
