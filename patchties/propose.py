"""Propose point pairs between neighbouring patches from geometry alone."""

from __future__ import annotations

import numpy as np
from scipy.spatial import cKDTree


def propose(d, max_per_pair=8, k=36, max_links=300000, max_distance=88, min_cos=0.48):
    """Pick vertex pairs on different patches that face each other across the sheets.

    The line between the two points must run roughly along both patch normals, and the
    normals must agree. Each pair of patches gets at most `max_per_pair` places, spread
    over 90-voxel cells.
    """
    x, n, g = d["x"], d["n"], d["patch"]
    tree = cKDTree(x)
    blocks = []
    for start in range(0, len(x), 10000):
        y = x[start : start + 10000]
        distance, j = tree.query(y, k=k, distance_upper_bound=max_distance)
        i = np.repeat(np.arange(start, start + len(y)), k)
        j = j.ravel()
        distance = distance.ravel()
        usable = (j < len(x)) & (distance > 9)
        i, j, dist = i[usable], j[usable], distance[usable]
        other = (g[i] != g[j]) & (abs(x[i, 2] - x[j, 2]) <= 46)
        i, j, dist = i[other], j[other], dist[other]
        if not len(i):
            continue
        delta = (x[j] - x[i]) / dist[:, None]
        ca = np.abs(np.sum(delta * n[i], axis=1))
        cb = np.abs(np.sum(delta * n[j], axis=1))
        cc = np.abs(np.sum(n[i] * n[j], axis=1))
        take = (ca >= min_cos) & (cb >= min_cos) & (cc >= 0.74)
        if not take.any():
            continue
        merit = 0.36 * ca + 0.36 * cb + 0.28 * cc - 0.0028 * np.abs(dist - 23.0)
        blocks.append(
            (np.minimum(i[take], j[take]), np.maximum(i[take], j[take]), merit[take])
        )
    if not blocks:
        return None
    i, j, merit = [np.concatenate(col) for col in zip(*blocks)]
    cell = np.floor((x[i] + x[j]) / 180).astype(np.int64) @ np.array([1, 128, 16384], np.int64)
    pair = g[i].astype(np.int64) * 100000 + g[j]
    order = np.lexsort((j, i, -merit, cell, pair))
    same = (np.diff(pair[order]) == 0) & (np.diff(cell[order]) == 0)
    u = order[np.r_[True, ~same]]
    w = u[np.lexsort((j[u], i[u], -merit[u], pair[u]))]
    first = np.flatnonzero(np.r_[True, np.diff(pair[w]) != 0])
    rank = np.arange(len(w)) - np.repeat(first, np.diff(np.r_[first, len(w)]))
    order = np.lexsort((j[w], i[w], -merit[w], rank))
    chosen = w[order[rank[order] < max_per_pair][:max_links]]
    a, b = i[chosen], j[chosen]
    out = {"a": x[a].astype(float), "b": x[b].astype(float), "merit": merit[chosen]}
    for name in ("patch", "ij", "comp", "phase"):
        out["a_" + name] = d[name][a]
        out["b_" + name] = d[name][b]
    return out
