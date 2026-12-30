"""Find the verified patches that each hand-marked point lies on, and write marks_on_patches.csv.

    python links/place_marks.py --patches verified_patches/ --release FOLDER --out marks.csv

FOLDER holds `relative_windings.json` and `umbilicus.json` of the October 2026 spiral release.
All 22,563 verified patches are needed for the full table (about 90,000 small files).
A point lies on a patch if the nearest interior vertex is at most 14.5 voxels away along the
patch and at most 5 voxels along its normal. `angle` is the unwrapped angle of that vertex around
the scroll axis, in turns. Points on no patch keep one row without a patch name.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import math
from pathlib import Path
import sys

import numpy as np
from scipy import ndimage as nd
from scipy.spatial import cKDTree
import tifffile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from patchties import grids  # noqa: E402

ALONG, ACROSS, STEP = 14.5, 5.0, 44.0
REACH = math.hypot(ALONG, ACROSS)


def marked_points(path):
    """Points with a whole-number winding: (group, number in the group, winding, xyz)."""
    groups = json.loads(path.read_bytes())["collections"]
    out = []
    for g in sorted(groups):
        n = 0
        for p in groups[g]["points"].values():
            w = p.get("wind_a")
            if w is not None and abs(w - round(w)) < 1e-6:
                out.append((g, n, round(w), p["p"]))
                n += 1
    return out


def interior(fetch, files, control, tree):
    """Interior vertices of one patch, their normals, part labels and angles. None if out of reach."""
    planes = [tifffile.imread(io.BytesIO(fetch(c + ".tif"))) for c in "xyz"]
    grid = np.stack(planes, axis=-1).astype(np.float32)
    ok = np.isfinite(grid).all(-1) & (grid > 0).all(-1) & np.all(grid < grids.SHAPE_XYZ, axis=2)
    if "mask.tif" in files:
        mask = tifffile.imread(io.BytesIO(fetch("mask.tif")))
        if mask.shape == ok.shape:
            ok &= mask != 0
    if not ok.any() or not np.isfinite(tree.query(grid[ok], distance_upper_bound=REACH)[0]).any():
        return None
    grid[~ok] = 0
    try:
        angle, part, _ = grids.lift(grid, ok, control, max_step=STEP)
    except RuntimeError:  # the patch contradicts itself
        return None
    i, j = np.where(nd.binary_erosion(part > 0, iterations=1))
    if not len(i):
        return None
    dx, dy = grid[i, j + 1] - grid[i, j - 1], grid[i + 1, j] - grid[i - 1, j]
    normal = np.cross(dx, dy)
    size = np.linalg.norm(normal, axis=1)
    good = (size > 1e-8) & (np.linalg.norm(dx, axis=1) < 2 * STEP)
    good &= np.linalg.norm(dy, axis=1) < 2 * STEP
    i, j = i[good], j[good]
    return grid[i, j].astype(float), normal[good] / size[good, None], part[i, j], angle[i, j]


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--patches", type=Path, required=True)
    p.add_argument("--release", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args(argv)
    marks = marked_points(args.release / "relative_windings.json")
    control = json.loads((args.release / "umbilicus.json").read_bytes())["control_points"]
    xyz = np.array([m[3] for m in marks], float)
    tree = cKDTree(xyz)
    found = [[] for _ in marks]
    for count, (_, name, files, fetch) in enumerate(grids.sources(args.patches), 1):
        if count % 2000 == 0:
            print("read", count, "patches", file=sys.stderr, flush=True)
        data = interior(fetch, files, control, tree)
        if data is None:
            continue
        x, normal, part, angle = data
        best = {}
        for v, near in enumerate(tree.query_ball_point(x, REACH)):
            for q in near:
                key, d = (q, int(part[v])), float(np.linalg.norm(xyz[q] - x[v]))
                if key not in best or d < best[key][0]:
                    best[key] = d, v
        for (q, c), (d, v) in best.items():
            across = abs(float((xyz[q] - x[v]) @ normal[v]))
            if across <= ACROSS and math.sqrt(max(d * d - across * across, 0)) <= ALONG:
                found[q].append((name, c, f"{angle[v]:.6f}"))
    with args.out.open("x", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow("group point winding x y z patch part angle".split())
        for (g, n, winding, at), places in zip(marks, found, strict=True):
            for place in sorted(places) or [("", "", "")]:
                w.writerow([g, n, winding, *at, *place])
    print(f"{len(marks):,} marked points, {sum(map(bool, found)):,} on at least one patch")


if __name__ == "__main__":
    main()
