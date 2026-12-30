"""Sign-invariant tangent-plane transport of the published sparse crossing profiles."""

import itertools
import numpy as np
from scipy.spatial import cKDTree

from .physics import axis, unit


def interpolation(ray, targ, t, y, off):
    # A query up to four voxels outside the supported interval extrapolates
    # the outermost segment. Keep both vertices even after other rows converge.
    left = off[ray].copy()
    right = off[ray + 1] - 1
    while np.any(right - left > 1):
        active = right - left > 1
        mid = (left + right) // 2
        below = t[mid] <= targ
        left = np.where(active & below, mid, left)
        right = np.where(active & ~below, mid, right)
    if not np.all(right - left == 1):
        raise ValueError("Incomplete crossing bracket")
    gap = t[right].astype(float) - t[left]
    if np.any(gap <= 0):
        raise ValueError("Non-increasing sparse crossings")
    return y[left] + (targ - t[left]) * (y[right] - y[left]) / gap


def dot(a, b):
    return np.einsum("ij,ij->i", a, b)


def normals(points, arrays):
    """Return the principal axis and its strength, with no arbitrary polarity convention."""
    frac = points[:, ::-1] / 4
    lo = np.floor(frac).astype(int)
    frac -= lo
    tensor = np.zeros((len(points), 3, 3))
    for off in itertools.product([0, 1], repeat=3):
        z, y, x = (lo + off).T
        idx = (z % 32 * 32 + y % 32) * 32 + x % 32
        w = np.prod(np.where(off, frac, 1 - frac), axis=1)
        channels = []
        for tab, values in arrays[1:]:
            rows = tab[z // 32, y // 32, x // 32]
            if np.any((rows < 0) & (w > 1e-9)):
                raise ValueError("Missing direction brick")
            channels.append(values[rows, idx].astype(float))
        nx, ny = channels
        valid = (nx != 0) | (ny != 0)
        nx = (nx - 128.0) / 127.0
        ny = (ny - 128.0) / 127.0
        nz = np.sqrt(np.maximum(0, 1 - nx * nx - ny * ny))
        n = unit(np.stack((nx, ny, nz), axis=1))
        tensor += (valid * w)[:, None, None] * n[:, :, None] * n[:, None, :]
    strength, basis = np.linalg.eigh(tensor)
    return basis[:, :, -1], strength[:, -1] - strength[:, -2]


def wmedian(v, w):
    if not (np.isfinite(v).all() and (w >= 0).all()):
        raise ValueError("Invalid transfer votes")
    perm = np.argsort(v, axis=1, kind="stable")
    weights = np.take_along_axis(w, perm, axis=1)
    half = weights.sum(1) * 0.5
    inds = (np.cumsum(weights, axis=1) < half[:, None]).sum(1)
    return v[np.arange(len(v)), perm[np.arange(len(v)), inds]]


def reduce_votes(v, d, align):
    # Gaussian spatial weighting times endpoint alignment. No dependence on label or source collection.
    weight = np.exp(-0.5 * (np.minimum(d, 150) / 27) ** 2) * np.where(
        np.isfinite(d), np.maximum(align, 0.1), 0
    )
    total = weight.sum(1)
    ok = total > 0
    center = wmedian(v, weight)
    mad = wmedian(abs(v - center[:, None]), weight)
    # One robust residual pass. Keeps a continuous magnitude to expose half-turn ambiguities.
    wt = weight / np.maximum(1, abs(v - center[:, None]) / (0.12 + mad[:, None]))
    avg = np.divide((v * wt).sum(1), wt.sum(1), out=center.copy(), where=ok)
    return avg, center, mad, np.where(ok, d.min(1), np.inf), np.isfinite(d).sum(1)


class Profiles:
    def __init__(self, arrays, control, query_radius):
        self.o, self.u, self.t, self.y, self.off = arrays
        self.c = control
        self.query_radius = query_radius
        if not len(self.o):
            self.tree = None
            return
        self.first = self.t[self.off[:-1]]
        self.last = self.t[self.off[1:] - 1]
        c = (self.first + self.last) * 0.5
        self.tree = cKDTree(self.o + c[:, None] * self.u)

    def transfer(self, a, b, na, nb, floor=0.55, window=68, top=15, offset=4.0):
        """Project endpoint planes to sparse scan rays. Return local robust continuous counts."""
        mid = (a + b) * 0.5
        radial = unit(mid[:, :2] - axis(mid[:, 2], self.c))
        radius = self.query_radius
        if self.tree is None:
            return np.tile([0.0, 0.0, 0.0, np.inf, 0.0], (len(a), 1))
        votes = np.zeros((len(a), top))
        dist = np.full_like(votes, np.inf)
        align = np.zeros_like(votes)
        for start in range(0, len(a), 128):
            ctr = mid[start : start + 128]
            group = self.tree.query_ball_point(ctr, radius, return_sorted=False)
            if not sum(map(len, group)):
                continue
            rid = np.concatenate(group).astype(np.int64)
            row = np.repeat(np.arange(start, start + len(ctr)), [len(v) for v in group])
            # Distance from midpoint to the bounded support of each candidate line.
            vec = mid[row] - self.o[rid]
            dn = dot(vec, self.u[rid])
            keep = (
                (dn >= self.first[rid] - offset)
                & (dn <= self.last[rid] + offset)
                & (dot(vec, vec) - dn**2 < window**2)
            )
            row = row[keep]
            rid = rid[keep]
            if not len(rid):
                continue
            u = self.u[rid]
            o = self.o[rid]

            def foot(x, n):
                c = dot(u, n[row])
                s = dot(x[row] - o, n[row]) / np.where(np.abs(c) >= floor, c, 1.0)
                residual = x[row] - o - s[:, None] * u
                return s, dot(residual, residual), abs(c)

            lo, d1, c1 = foot(a, na)
            hi, d2, c2 = foot(b, nb)
            score = np.maximum(d1, d2)
            q = np.minimum(c1, c2)
            mask = (
                (q >= floor)
                & (np.minimum(lo, hi) >= self.first[rid] - offset)
                & (np.maximum(lo, hi) <= self.last[rid] + offset)
                & (score <= window**2)
            )
            ix = np.flatnonzero(mask)
            if not len(ix):
                continue
            order = ix[np.lexsort((rid[ix], score[ix], row[ix]))]
            _, first, count = np.unique(row[order], return_index=True, return_counts=True)
            rank = np.arange(len(order)) - np.repeat(first, count)
            yes = rank < top
            ix = order[yes]
            pos = row[ix], rank[yes]
            r = rid[ix]
            signed = np.sign(dot(radial[row[ix]], u[ix, :2]))
            v = interpolation(r, hi[ix], self.t, self.y, self.off) - interpolation(
                r, lo[ix], self.t, self.y, self.off
            )
            votes[pos] = signed * v
            dist[pos] = np.sqrt(score[ix])
            align[pos] = q[ix]
        return np.stack(reduce_votes(votes, dist, align), axis=1)

    def predict(self, a, b, arrays, segment=24):
        # Deterministically integrate adjacent local observations for non-straight paths.
        n = np.maximum(np.ceil(np.linalg.norm(b - a, axis=1) / segment).astype(int), 1)
        index = np.repeat(np.arange(len(a)), n)
        i = np.arange(len(index)) - np.repeat(np.cumsum(n) - n, n)
        r = i / n[index]
        s = (i + 1) / n[index]
        u = a[index] * (1.0 - r[:, None]) + b[index] * r[:, None]
        v = a[index] * (1.0 - s[:, None]) + b[index] * s[:, None]
        endpoints, inv = np.unique(np.concatenate((a, b, u, v)), axis=0, return_inverse=True)
        N, confidence = normals(endpoints, arrays)
        na, nb, nu, nv = np.split(N[inv.ravel()], [len(a), 2 * len(a), 2 * len(a) + len(u)])
        ca, cb, _, _ = np.split(confidence[inv.ravel()], [len(a), 2 * len(a), 2 * len(a) + len(u)])
        t0 = self.transfer(a, b, na, nb)
        part = self.transfer(u, v, nu, nv)

        # Use the exact summation order of the frozen 24-voxel evaluation.
        # A generic row bin can differ by a final bit for three or more pieces.
        starts = np.cumsum(n) - n

        def add(z):
            return np.add.reduceat(z, starts)

        t1 = np.column_stack(
            [
                add(part[:, 0]),
                add(part[:, 1]),
                add(part[:, 2]),
                np.maximum.reduceat(part[:, 3], starts),
                np.minimum.reduceat(part[:, 4], starts),
            ]
        )
        return {
            **{"direct": t0, "local": t1},
            "normal_support": np.column_stack([ca, cb]),
            "axis_a": na,
            "axis_b": nb,
        }
