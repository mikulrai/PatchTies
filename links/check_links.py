"""Compare the links with the hand-marked windings of the team. Needs only NumPy, no download.

    python links/check_links.py                    # every link file of this folder
    python links/check_links.py my_links/links.csv # your own links

The marks come from `relative_windings.json` of the October 2026 spiral release. Which patch each
mark lies on is stored in `marks_on_patches.csv`; `place_marks.py` makes that table again from the
public files. The marks did not choose any link outside z 10,000 to 11,000, see README.md.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
import csv
import gzip
import io
import itertools
import math
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
MOST_TURNS = 6  # marked pairs further apart are not used
CLEAR = 0.25  # the two angles must differ by a whole number of turns, up to this much
NEAR = 100.0  # voxels
TRAINED = (10000, 11000)  # marks at these heights trained the score of the links
SCORES = {
    "direct": "a link joins the two patches",
    "near": "the same, both marks within 100 voxels of the link",
    "chain": "the two patches hang together through links",
    "same": "both marks on one patch, no link needed",
}


def read(path):
    data = path.read_bytes()
    data = gzip.decompress(data) if path.suffix == ".gz" else data
    return list(csv.DictReader(io.StringIO(data.decode())))


def read_links(paths):
    """Links between two parts of patches: whole number, and the points on both sides."""
    number, points = defaultdict(set), defaultdict(list)
    count = 0
    for path in paths:
        for r in read(path):
            a, b = ((r["patch_" + q], int(r["comp_" + q])) for q in "ab")
            pa, pb = (np.array([float(r[q + c]) for c in "xyz"]) for q in "ab")
            k = int(r["offset"])
            if a > b:
                a, b, k, pa, pb = b, a, -k, pb, pa
            number[a, b].add(k)
            points[a, b].append((pa, pb))
            count += 1
    return number, points, count


def read_marks(path):
    """Marked points, where they lie, all marked pairs, and the groups that trained the score."""
    place, on, groups = {}, defaultdict(list), defaultdict(list)
    for r in read(path):
        key = r["group"], int(r["point"])
        if key not in place:
            place[key] = int(r["winding"]), np.array([float(r[c]) for c in "xyz"])
            groups[r["group"]].append(key)
        if r["patch"]:
            on[key].append(((r["patch"], int(r["part"])), float(r["angle"])))
    pairs, trained = [], set()
    for group, keys in groups.items():
        for u, v in itertools.combinations(keys, 2):
            if place[u][0] > place[v][0]:
                u, v = v, u
            turns = place[v][0] - place[u][0]
            if turns <= MOST_TURNS:
                pairs.append((group, u, v, turns))
                if turns and all(TRAINED[0] <= place[q][1][2] < TRAINED[1] for q in (u, v)):
                    trained.add(group)
    return place, dict(on), pairs, trained


def chains(number):
    """Position of every patch part along the links, for parts that hang together."""
    neighbours = defaultdict(list)
    for (a, b), ks in number.items():
        for k in ks:
            neighbours[a].append((b, k))
            neighbours[b].append((a, -k))
    where = {}
    for start in neighbours:
        if start in where:
            continue
        where[start] = start, 0
        todo = [start]
        while todo:
            a = todo.pop()
            for b, k in neighbours[a]:
                if b not in where:
                    where[b] = start, where[a][1] + k
                    todo.append(b)
    return where


def compare(number, points, marks):
    """For every marked pair and every score: (group, right or wrong)."""
    place, on, pairs, _ = marks
    where = chains(number)
    out = {k: [] for k in SCORES}
    for group, u, v, turns in pairs:
        got = defaultdict(list)
        for a, angle_a in on.get(u, ()):
            for b, angle_b in on.get(v, ()):
                d = angle_b - angle_a
                if abs(d - round(d)) > CLEAR:
                    continue
                k = turns - round(d)
                if a == b:
                    got["same"].append(k == 0)
                    continue
                if a in where and b in where and where[a][0] == where[b][0]:
                    got["chain"].append(where[b][1] - where[a][1] == k)
                key, x, y = ((a, b), u, v) if a < b else ((b, a), v, u)
                if key in number:
                    good = number[key] == {k if a < b else -k}
                    got["direct"].append(good)
                    if any(
                        math.dist(place[x][1], p) <= NEAR and math.dist(place[y][1], q) <= NEAR
                        for p, q in points[key]
                    ):
                        got["near"].append(good)
        for name, seen in got.items():
            out[name].append((group, all(seen)))
    return out


def share(rows):
    """'right of all = percent (95 % interval from resampling whole groups)'

    No interval if every pair is right or if there are fewer than five groups.
    """
    if not rows:
        return "none"
    names = sorted({g for g, _ in rows})
    index = {g: i for i, g in enumerate(names)}
    t = np.zeros((len(names), 2))
    for g, ok in rows:
        t[index[g]] += ok, 1
    right, n = t.sum(0)
    text = f"{right:,.0f} of {n:,.0f} = {100 * right / n:.1f} %"
    if right == n or len(names) < 5:
        return f"{text} ({len(names)} group{'s' * (len(names) > 1)})"
    draws = np.random.default_rng(0).integers(0, len(names), (20000, len(names)))
    s = t[draws].sum(1)
    lo, hi = np.percentile(100 * s[:, 0] / s[:, 1], [2.5, 97.5])
    return f"{text} ({lo:.1f} to {hi:.1f}, {len(names)} groups)"


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("links", type=Path, nargs="*", help="links as CSV or CSV.gz, taken together")
    p.add_argument("--marks", type=Path, default=HERE / "marks_on_patches.csv")
    args = p.parse_args(argv)
    marks = read_marks(args.marks)
    trained = marks[3]
    window = HERE / "paris4_z8500-9000.csv"
    sets = [("Your links", args.links)] if args.links else [
        ("One window, z 8,500 to 9,000: paris4_z8500-9000.csv", [window]),
        ("The links of the fits: the same and left_out.csv", [window, HERE / "left_out.csv"]),
        ("Whole scroll: whole_scroll/paris4_all_windows.csv.gz",
         [HERE / "whole_scroll/paris4_all_windows.csv.gz"]),
    ]  # fmt: skip
    for title, paths in sets:
        number, points, count = read_links(paths)
        print(f"\n{title} ({count:,} links)\nMarked pairs with the right number of turns, 95 % interval")
        for name, rows in compare(number, points, marks).items():
            print(f"  {SCORES[name]:52s} {share([r for r in rows if r[0] not in trained])}")
            if name == "direct":
                print(f"  {'   groups that trained the score':52s} "
                      f"{share([r for r in rows if r[0] in trained])}")  # fmt: skip


if __name__ == "__main__":
    main()
