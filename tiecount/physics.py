"""Seven signed density integrals in the registered Paris 4 field.

The caller supplies hashed sparse blocks. No kernel reads a file, target label or model weight.
"""

import itertools
import numpy as np


def rays(a, b):
    """Return seven parallel rays in fractional ZYX coordinates on the G4 field."""
    d = b - a
    n = np.linalg.norm(d)
    perp = np.array([-d[1], d[0], 0.0])
    length = np.linalg.norm(perp)
    perp = perp / length if length > 1e-9 else np.array([1.0, 0, 0])
    t = np.linspace(0.0, 1.0, max(2, int(np.ceil(n / 2)) + 1))
    shift = np.arange(-6, 7, 2)[:, None] * perp
    return ((a + shift)[:, None, :] * (1 - t[:, None]) + (b + shift)[:, None, :] * t[:, None])[
        :, :, ::-1
    ] / 4


def axis(z, control):
    ctr = sorted(control, key=lambda p: p["z"])
    return np.stack(
        [np.interp(z, [q["z"] for q in ctr], [q[j] for q in ctr]) for j in ["x", "y"]], axis=1
    )


def unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=1)[:, None], 1e-12)


def measure(a, b, control, arrays):
    """For each pair, return 7 rays x (unsigned count, norm-projected count,
    average |cos|, normal coverage, oriented count, |radial normal|,
    projected std, unprojected std, signed alignment, nonzero density, cos^2 count).
    Angle projection is performed before interpolation to respect unoriented axes.
    """
    a = np.asarray(a, dtype=np.float64)
    b = np.asarray(b, dtype=np.float64)
    center = (a + b) / 2
    radial = unit(center[:, :2] - axis(center[:, 2], control))
    out = []
    for start in range(0, len(a), 128):
        x = a[start : start + 128]
        y = b[start : start + 128]
        R = [rays(u, v) for u, v in zip(x, y)]
        lens = np.array([q.shape[1] for q in R])
        index = np.repeat(np.arange(len(x)), lens * 7)
        pts = np.concatenate([q.reshape(-1, 3) for q in R])
        lo = np.floor(pts).astype(int)
        frac = pts - lo
        dx, dy, dz = unit(y - x)[index].T
        rx, ry = radial[start + index].T
        result = np.zeros((len(pts), 11))
        for off in itertools.product([0, 1], repeat=3):
            zi, yi, xi = (lo + off).T
            idx = (zi % 32 * 32 + yi % 32) * 32 + xi % 32
            w = np.prod(np.where(off, frac, 1 - frac), axis=1)
            v = []
            for tab, values in arrays:
                ix = tab[zi // 32, yi // 32, xi // 32]
                if np.any(ix[w > 0] < 0):
                    raise ValueError("Missing brick")
                v.append(values[ix, idx].astype(float))
            den, nx, ny = v
            valid = (nx != 0) | (ny != 0)
            nx = (nx - 128.0) / 127.0
            ny = (ny - 128.0) / 127.0
            norm2 = nx * nx + ny * ny
            nz = np.sqrt(np.maximum(0, 1.0 - norm2))
            norm = np.sqrt(np.maximum(norm2, 1))
            radial_dot = (nx * rx + ny * ry) / norm
            dot = (nx * dx + ny * dy + nz * dz) / norm
            signed = np.where(valid, np.sign(radial_dot) * dot, 0.0)
            cosine = np.where(valid, np.abs(dot), 1.0)
            result[:, 0] += w * den
            result[:, 1] += w * den * cosine
            result[:, 2] += w * cosine
            result[:, 3] += w * valid
            result[:, 4] += w * den * signed
            result[:, 5] += w * valid * np.abs(radial_dot)
            result[:, 8] += w * signed
            result[:, 9] += w * (den > 0)
            result[:, 10] += w * den * cosine**2
        result[:, 0] = np.floor(result[:, 0] + 0.5)
        starts = np.r_[0, np.cumsum(lens * 7)[:-1]]
        for j, n in enumerate(lens):
            signal = result[starts[j] : starts[j] + 7 * n].reshape(7, n, 11)
            val = np.trapezoid(signal, axis=1) / (n - 1)
            val[:, 6] = signal[:, :, 1].std(1) / 255
            val[:, 7] = signal[:, :, 0].std(1) / 255
            val[:, [0, 1, 4, 10]] *= np.linalg.norm(y[j] - x[j]) * 2.773 / 4000.0
            out.append(val)
    return np.asarray(out)


def radial(a, b, control):
    z = (a[:, 2] + b[:, 2]) * 0.5
    ctr = sorted(control, key=lambda row: row["z"])
    axis = np.stack(
        [np.interp(z, [q["z"] for q in ctr], [q[j] for q in ctr]) for j in ["x", "y"]], axis=1
    )
    return np.linalg.norm(b[:, :2] - axis, axis=1) - np.linalg.norm(a[:, :2] - axis, axis=1)


def estimate(f, transfer):
    """Combine the signed field path integral and available short crossing-profile observations."""
    med = np.median(f, axis=1)
    proj = med[:, 4] * 1.20
    coverage = med[:, 3]
    t = transfer["local"]
    available = np.isfinite(t[:, 3])
    alpha = 0.20 + 0.40 * (1.0 - med[:, 2])
    # Avoid voting with a physical zero from a brick without support.
    alpha *= np.clip((coverage - 0.50) * 2.0, 0, 1)
    signed = np.where(available, alpha * proj + (1 - alpha) * t[:, 0], proj)
    valid = (coverage >= 0.95) | (available & (np.min(transfer["normal_support"], axis=1) > 0.35))
    return signed, valid
