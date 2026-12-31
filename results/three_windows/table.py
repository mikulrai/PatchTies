"""Recompute the numbers of the three-window test from the two CSV files in this folder. Needs only NumPy.

    python results/three_windows/table.py

Score: the plain mean of three shares of points that villa's own rule calls satisfied, on same-turn marks (arcs), hand-made
fibre traces and winding marks. Intervals: whole marks drawn again within each kind and window, 10,000 times; for the marked
pairs whole groups, 20,000 times. The rule is in RULE.txt.
"""

import csv
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
KINDS, SEEDS = ("arcs", "fibres", "marks"), ("101", "211")


def read(name):
    with (HERE / name).open(newline="") as f:
        rows = list(csv.DictReader(f))
    return {k: np.array([r[k] for r in rows]) for k in rows[0]}


def line(name, value, draws):
    lo, hi = np.percentile(draws, [2.5, 97.5])
    print(f"  {name:44s} {value:+6.2f}  95 % {lo:+.2f} to {hi:+.2f}")


points, pairs = read("satisfied_points.csv"), read("pairs.csv")
rng = np.random.default_rng(0)
gains, draws = {}, {}
for window in dict.fromkeys(points["window"]):
    print(f"\nz {window}")
    size, good, pick = {}, {}, {}
    for kind in KINDS:
        use = (points["window"] == window) & (points["kind"] == kind)
        size[kind] = points["points"][use].astype(float)
        good[kind] = {f"{a}_{s}": points[f"{a}_{s}"][use].astype(float) for a in ("none", "links") for s in SEEDS}
        pick[kind] = rng.integers(0, len(size[kind]), (10000, len(size[kind])))
    use = pairs["window"] == window
    names, index = np.unique(pairs["group"][use].astype(int), return_inverse=True)
    marked, number = pairs["marked_turns"][use].astype(int), np.bincount(index).astype(float)
    right = {f: np.bincount(index, np.rint(pairs[f][use].astype(float)) == marked) for f in good["arcs"]}
    for fit in good["arcs"]:
        share = [100 * good[k][fit].sum() / size[k].sum() for k in KINDS]
        each = ", ".join(f"{k} {v:.1f}" for k, v in zip(KINDS, share))
        print(f"  {fit:10s} score {np.mean(share):5.1f} ({each}), marked pairs right {right[fit].sum():5,.0f} of {number.sum():,.0f}"
              f" = {100 * right[fit].sum() / number.sum():.1f} %")  # fmt: skip
    for seeds in (SEEDS, *((s,) for s in SEEDS)):
        value, many = [], []
        for k in KINDS:
            gain = np.mean([good[k]["links_" + s] - good[k]["none_" + s] for s in seeds], axis=0)
            value.append(100 * gain.sum() / size[k].sum())
            many.append(100 * gain[pick[k]].sum(1) / size[k][pick[k]].sum(1))
            if len(seeds) == 2:
                line(f"links minus none, {k}", value[-1], many[-1])
        line("links minus none, score, " + ("both seeds" if len(seeds) == 2 else "seed " + seeds[0]), np.mean(value), np.mean(many, axis=0))
        if len(seeds) == 2:
            gains[window], draws[window] = np.mean(value), np.mean(many, axis=0)
    off = points["on_given_patch"][(points["window"] == window) & (points["kind"] == "fibres")] == "0"
    gain = np.mean([good["fibres"]["links_" + s] - good["fibres"]["none_" + s] for s in SEEDS], axis=0)[off]
    many = np.random.default_rng(0).integers(0, off.sum(), (10000, off.sum()))
    line(f"the {off.sum()} of {len(off)} fibres on no given patch", 100 * gain.sum() / size["fibres"][off].sum(),
         100 * gain[many].sum(1) / size["fibres"][off][many].sum(1))  # fmt: skip
    gain = np.mean([right["links_" + s] - right["none_" + s] for s in SEEDS], axis=0)
    again = np.random.default_rng(0).integers(0, len(number), (20000, len(number)))
    line("links minus none, marked pairs", 100 * gain.sum() / number.sum(), 100 * gain[again].sum(1) / number[again].sum(1))

print("\nWindows together, score, links minus none")
line("mean of the three windows", np.mean(list(gains.values())), np.mean(list(draws.values()), axis=0))
two = [w for w in gains if w != "9900-10900"]
line("without z 9,900 to 10,900", np.mean([gains[w] for w in two]), np.mean([draws[w] for w in two], axis=0))
