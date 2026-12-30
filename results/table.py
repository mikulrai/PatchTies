"""Recompute the numbers of the comparison tables from the CSV files in this folder.

    python results/table.py                          the main test, z 8,500 to 9,000
    python results/table.py results/second_section   another test, one folder each

A column is called ARM_SEED: none = without links, links = with my links, other names are explained in the
README of this folder. The 95 % intervals resample whole annotation groups, patches or traces, 20,000 times.
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent


def read(path):
    with path.open(newline="") as f:
        rows = list(csv.DictReader(f))
    return {k: np.array([r[k] for r in rows]) for k in rows[0]}


def interval(gain, size, draws=20000):
    rng = np.random.default_rng(0)
    pick = rng.integers(0, len(size), (draws, len(size)))
    share = 100 * gain[pick].sum(1) / size[pick].sum(1)
    return np.percentile(share, [2.5, 97.5])


def contrasts(fits):
    """(title, new fits, old fits): every arm against the fits without links, my links against every other arm."""
    seeds = {}
    for k in fits:
        arm, seed = k.rsplit("_", 1)
        seeds.setdefault(arm, []).append(seed)
    pairs = [(a, "none") for a in seeds if a != "none"] + [("links", a) for a in seeds if a not in ("none", "links")]
    for new, old in pairs:
        if new not in seeds or old not in seeds:
            continue
        both = [s for s in seeds[new] if s in seeds[old]]
        for use in [[s] for s in both] + ([both] if len(both) > 1 else []):
            name = "both seeds" if len(use) > 1 else "seed " + use[0]
            yield f"{name}, {new} minus {old}", [f"{new}_{s}" for s in use], [f"{old}_{s}" for s in use]


def report(title, right, size):
    print(f"\n{title} ({len(size)} units, {size.sum():,.0f} in all)")
    for k in right:
        print(f"  {k:14s} {right[k].sum():12,.0f}  {100 * right[k].sum() / size.sum():6.2f} %")
    for name, new, old in contrasts(right):
        gain = np.mean([right[k] for k in new], axis=0) - np.mean([right[k] for k in old], axis=0)
        lo, hi = interval(gain, size)
        up, down = int((gain > 0).sum()), int((gain < 0).sum())
        print(f"  {name:38s} {100 * gain.sum() / size.sum():+6.2f}  95 % {lo:+.2f} to {hi:+.2f}"
              f"  up {up}, down {down}, same {len(size) - up - down}")  # fmt: skip


def three_kinds(d, fits):
    """The measure of OneSheet and sheetvote: the plain mean of three shares of points that villa's own rule calls
    satisfied, on same-winding marks (arcs), fibre traces and relative winding marks. Intervals: 10,000 draws of
    whole marks within each kind."""
    kinds = [k for k in ("arcs", "fibres", "marks") if (d["kind"] == k).any()]
    size = {t: d["points"][d["kind"] == t].astype(float) for t in kinds}
    good = {k: {t: d[k][d["kind"] == t].astype(float) for t in kinds} for k in fits}
    print(f"\nMean of the shares of satisfied points on {', '.join(kinds)} (the measure of OneSheet and sheetvote)")
    for k in fits:
        share = [100 * good[k][t].sum() / size[t].sum() for t in kinds]
        each = ", ".join(f"{t} {s:.1f}" for t, s in zip(kinds, share))
        print(f"  {k:14s} {np.mean(share):6.2f}   ({each})")
    for name, new, old in contrasts(fits):
        rng = np.random.default_rng(0)
        point, draws = [], []
        for t in kinds:
            gain = np.mean([good[k][t] for k in new], axis=0) - np.mean([good[k][t] for k in old], axis=0)
            pick = rng.integers(0, len(gain), (10000, len(gain)))
            point.append(100 * gain.sum() / size[t].sum())
            draws.append(100 * gain[pick].sum(1) / size[t][pick].sum(1))
        lo, hi = np.percentile(np.mean(draws, axis=0), [2.5, 97.5])
        print(f"  {name:38s} {np.mean(point):+6.2f}  95 % {lo:+.2f} to {hi:+.2f}")


def against_main(folder):
    """For a test on the marks of the main test: its fits without links minus the main fits without and with links."""
    if folder.resolve() == HERE:
        return
    if not (folder / "held_out_patches.csv").exists():
        return
    here, base = read(folder / "pairs.csv"), read(HERE / "pairs.csv")
    if not np.array_equal(here["group"], base["group"]) or np.allclose(here["none_101"].astype(float), base["none_101"].astype(float), atol=0.01):
        return
    seeds, group, marked = ("101", "211"), base["group"], base["marked_turns"].astype(int)
    names = np.unique(group)
    rows = [("pairs right, points", [(group == g).sum() for g in names],
             lambda d, k: [(np.rint(d[k].astype(float)) == marked)[group == g].sum() for g in names], "pairs.csv")]
    rows += [("held-out patch area, points", read(HERE / "held_out_patches.csv")["area"].astype(float),
              lambda d, k: d[k].astype(float), "held_out_patches.csv"),
             ("fibre points, points", read(HERE / "fibre_traces.csv")["points"].astype(float),
              lambda d, k: d["right_" + k].astype(float), "fibre_traces.csv"),
             ("jumps along the fibres", None, lambda d, k: d["jumps_" + k].astype(float), "fibre_traces.csv")]  # fmt: skip
    print("\nThis test without links minus the main test, mean of both seeds (95 %)")
    for title, size, get, name in rows:
        here, base = read(folder / name), read(HERE / name)
        for arm in ("none", "links"):
            gain = np.mean([np.subtract(get(here, "none_" + s), get(base, f"{arm}_{s}")) for s in seeds], axis=0)
            if size is None:
                pick = np.random.default_rng(0).integers(0, len(gain), (20000, len(gain)))
                value, (lo, hi) = gain.sum(), np.percentile(gain[pick].sum(1), [2.5, 97.5])
            else:
                value, (lo, hi) = 100 * gain.sum() / np.sum(size), interval(gain, np.asarray(size))
            print(f"  {title:28s} minus main {arm:5s} {value:+8.2f} ({lo:+.2f} to {hi:+.2f})")


def main():
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE
    d = read(folder / "pairs.csv")
    fits = [k for k in d if k not in ("group", "marked_turns")]
    marked, group = d["marked_turns"].astype(int), d["group"]
    names = np.unique(group)
    hit = {k: np.rint(d[k].astype(float)) == marked for k in fits}
    size = np.array([(group == g).sum() for g in names])
    right = {k: np.array([hit[k][group == g].sum() for g in names]) for k in fits}
    report("Hand-marked pairs with the right number of turns, by annotation group", right, size)

    if (folder / "held_out_patches.csv").exists():
        d = read(folder / "held_out_patches.csv")
        report("Held-out patch area satisfied", {k: d[k].astype(float) for k in fits}, d["area"].astype(float))

    if (folder / "fibre_traces.csv").exists():
        d = read(folder / "fibre_traces.csv")
        report("Hand-traced fibre points satisfied",
               {k: d["right_" + k].astype(float) for k in fits}, d["points"].astype(float))  # fmt: skip
        print("\nSteps along the fibres that jump by half a turn or more, of", d["steps"].astype(int).sum())
        for k in fits:
            print(f"  {k:14s} {d['jumps_' + k].astype(int).sum()}")

    if (folder / "satisfied_points.csv").exists():
        three_kinds(read(folder / "satisfied_points.csv"), fits)
    against_main(folder)


if __name__ == "__main__":
    main()
