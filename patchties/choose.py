"""Keep a link only if separate places on the same two patches agree, and drop contradictions.

A measured pair says how many turns lie between two points. Subtracting each point's own
unwrapped angle turns this into one whole number per pair of patches, so several places on
the same two patches vote on the same number. Accepted links are then added strongest first,
and a link that contradicts the ones already in is left out.
"""

from __future__ import annotations

from collections import Counter, defaultdict
import math


class Potentials:
    """Union-find that also stores the whole-number offset to the root."""

    def __init__(self):
        self.parent, self.offset, self.size = {}, {}, {}

    def find(self, k):
        if k not in self.parent:
            self.parent[k], self.offset[k], self.size[k] = k, 0, 1
        p = self.parent[k]
        if k != p:
            root, value = self.find(p)
            self.parent[k] = root
            self.offset[k] += value
        return self.parent[k], self.offset[k]

    def link(self, a, b, delta):
        ra, va = self.find(a)
        rb, vb = self.find(b)
        if ra == rb:
            return "redundant" if vb - va == delta else "contradiction"
        shift = delta + va - vb
        if self.size[ra] < self.size[rb]:
            ra, rb, shift = rb, ra, -shift
        self.parent[rb] = ra
        self.offset[rb] = shift
        self.size[ra] += self.size.pop(rb)
        return "new"


def ends(row):
    a = (row["patch_a"], int(row["comp_a"]))
    b = (row["patch_b"], int(row["comp_b"]))
    k = int(row["offset"])
    return (a, b, k) if a <= b else (b, a, -k)


def strength(row):
    """Log-odds style weight of the score, clipped so that no single row dominates."""
    return min(6.0, -math.log(max(1e-9, 1.0 - float(row["quality"]))))


def resolve(rows, *, support=0.90, export=0.99, min_votes=2, min_ratio=0.80, min_sep=45, limit=2):
    """Return (kept rows, counts of what happened to each pair of patches)."""
    if not (
        0 < support <= export <= 1 and 0.5 < min_ratio <= 1 and min_votes > 0 and limit > 0
    ):
        raise ValueError("Invalid limits")
    by_edge = defaultdict(list)
    for row in rows:
        if int(row["supported"]) != 1 or float(row["quality"]) < support:
            continue
        a, b, k = ends(row)
        if abs(int(row["steps"])) > 6 or a == b:
            continue
        by_edge[(a, b)].append((k, row))
    accepted, counts = [], Counter()
    for (a, b), seen in by_edge.items():
        weights, groups = Counter(), defaultdict(list)
        for k, row in seen:
            weights[k] += strength(row)
            groups[k].append(row)
        winner, weight = weights.most_common(1)[0]
        ratio = weight / sum(weights.values())
        ordered = sorted(groups[winner], key=lambda r: (-float(r["quality"]), int(r["row"])))
        kept, middles = [], []
        for row in ordered:
            c = tuple(0.5 * (float(row["a" + q]) + float(row["b" + q])) for q in "xyz")
            if all(math.dist(c, m) >= min_sep for m in middles):
                kept.append(row)
                middles.append(c)
        if float(ordered[0]["quality"]) < export:
            counts["score too low"] += 1
        elif ratio < min_ratio:
            counts["places disagree"] += 1
        elif len(kept) < min_votes:
            counts["only one place"] += 1
        else:
            power = ratio * sum(strength(r) for r in kept[:4])
            accepted.append((power, a, b, winner, kept))
    chosen, tree = [], Potentials()
    for _, a, b, delta, kept in sorted(accepted, key=lambda v: (-v[0], v[1], v[2])):
        status = tree.link(a, b, delta)
        counts[status] += 1
        if status == "contradiction":
            continue
        good = [
            r for r in kept if 1 <= abs(int(r["steps"])) <= 6 and float(r["quality"]) >= export
        ]
        chosen.extend(good[:limit])
    for row in chosen:
        a, b, k = ends(row)
        (ra, va), (rb, vb) = tree.find(a), tree.find(b)
        if ra != rb or vb - va != k:
            raise AssertionError("The accepted links are not consistent")
    return sorted(chosen, key=lambda r: (-float(r["quality"]), int(r["row"]))), dict(counts)
