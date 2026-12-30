"""Compare finished fits: with links against without, or any other two.

    python fit/score.py runs/links_101 runs/none_101
    python fit/score.py runs/links_101 runs/none_101 runs/links_211 runs/none_211

The runs come in twos, first the new one, then the one it is compared with. With more than one
two, the mean change is printed as well. Needs only NumPy.

A marked pair is right when the fitted number of turns, rounded, is the marked one. The 95 %
intervals draw whole annotation groups (patches, traces) 20,000 times, the same ones for all runs.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
import sys

import numpy as np


def read(run, name):
    path = Path(run) / name
    if not path.exists():
        return None
    with path.open(newline="") as f:
        rows = list(csv.DictReader(f))
    return {k: np.array([r[k] for r in rows]) for k in rows[0]}


def pairs(run):
    d = read(run, "pairs.csv")
    if d is None:
        return None
    hit = np.rint(d["fitted_turns"].astype(float)) == d["marked_turns"].astype(int)
    names, unit = np.unique(d["group"], return_inverse=True)
    return names, np.bincount(unit, hit), np.bincount(unit)


def table(name, unit, right, size):
    def load(run):
        d = read(run, name)
        return d and (d[unit], d[right].astype(float), d[size].astype(float))

    return load


MEASURES = (
    ("Hand-marked pairs with the right number of turns", "groups", pairs),
    ("Held-out patch area satisfied", "patches",
     table("held_out_patches.csv", "patch", "satisfied", "area")),
    ("Fibre trace points satisfied", "traces", table("fibre_traces.csv", "trace", "satisfied", "points")),
    ("Jumps of half a turn or more along the fibre traces, fewer is better", "traces",
     table("fibre_traces.csv", "trace", "jumps", "steps")),
)  # fmt: skip


def change(label, difference, size):
    pick = np.random.default_rng(0).integers(0, len(size), (20000, len(size)))
    lo, hi = np.percentile(100 * difference[pick].sum(1) / size[pick].sum(1), [2.5, 97.5])
    up, down = int((difference > 0).sum()), int((difference < 0).sum())
    print(f"  {label:34s} {100 * difference.sum() / size.sum():+6.2f} points, 95 % {lo:+.2f} to {hi:+.2f}"
          f"  (up {up}, down {down}, same {len(size) - up - down})")  # fmt: skip


def main(runs):
    if not runs or len(runs) % 2:
        raise SystemExit(__doc__)
    info = {r: json.loads((Path(r) / "run.json").read_text()) for r in runs}
    for r in runs:
        i = info[r]
        print(f"{r}: z {i['window'][0]} to {i['window'][1]}, seed {i['seed']}, {i['steps']} steps, "
              f"{i['inputs']['links'].get('used', 0)} links, last loss {i['log'][-1]['loss']:.1f}, "
              f"{i['training_seconds'] / 60:.0f} min on {i['device']}")  # fmt: skip
        if i["window"] != info[runs[0]]["window"] or i["steps"] != info[runs[0]]["steps"]:
            raise SystemExit("these runs do not have the same window and number of steps")
    for title, units, load in MEASURES:
        found = {r: load(r) for r in runs}
        if any(d is None for d in found.values()):
            print(f"\n{title}: none in this window")
            continue
        names, _, size = found[runs[0]]
        if any(list(d[0]) != list(names) or (d[2] != size).any() for d in found.values()):
            raise SystemExit(f"{title}: these runs were not measured on the same {units}")
        print(f"\n{title} ({len(size)} {units}, {size.sum():,.0f} in all)")
        for r in runs:
            print(f"  {r:34s} {found[r][1].sum():12,.0f}  {100 * found[r][1].sum() / size.sum():6.2f} %")
        each = [found[a][1] - found[b][1] for a, b in zip(runs[::2], runs[1::2])]
        for a, b, d in zip(runs[::2], runs[1::2], each):
            change(f"{Path(a).name} minus {Path(b).name}", d, size)
        if len(each) > 1:
            change("mean of these", np.mean(each, axis=0), size)


if __name__ == "__main__":
    main(sys.argv[1:])
