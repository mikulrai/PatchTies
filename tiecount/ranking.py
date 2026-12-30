"""Numerical evaluation of the frozen TieCount rankers and optional WSM fusion.

All decision trees are data-only numerical arrays from checksum-pinned JSON.
"""

import numpy as np

from .physics import unit, estimate


def mix(q1, q2, present, alpha):
    return np.where(present, q1 * alpha + (1.0 - alpha) * q2, q2)


def features(a, b, f, r, tr):
    diff = b - a
    norm = np.linalg.norm(diff, axis=1)
    median = np.median(f, axis=1)
    proj = median[:, 4] * 1.20
    support = median[:, 3]
    net = tr["local"]
    local = net[:, 0]
    present = np.isfinite(net[:, 3])
    # No profile crossing vote: return the physically signed estimate if available.
    blend = mix(local, proj, present, 0.75)
    # Polarity depends on evidence, never input order. Absolute confidence features are symmetric.
    pred = blend
    sign = np.sign(pred)
    for alt in [blend, proj, r, diff[:, 2], diff[:, 1], diff[:, 0]]:
        sign = np.where(sign != 0, sign, np.sign(alt))
    sign = np.where(sign == 0, 1.0, sign)
    ref = sign * pred
    direction = unit(diff)
    ua, ub = tr["axis_a"], tr["axis_b"]
    end_ang = np.stack([abs(np.sum(ua * direction, 1)), abs(np.sum(ub * direction, 1))], axis=1)
    X = {
        "prediction": ref,
        "residual": ref - np.rint(ref),
        "distance": norm / 19.0,
        "radial": r * sign / 19.0,
        "radial_ratio": abs(r) / np.maximum(norm, 0.01),
        "support": support,
        "support_min": np.min(f[:, :, 3], 1),
        "projected": proj * sign,
        "p_error": proj * sign - ref,
        "alignment": median[:, 2],
        "radial_conf": median[:, 5],
        "polarity": median[:, 8] * sign,
        "density": median[:, 0] / (norm + 0.01) * 19.0,
        "cancelled": median[:, 1] - abs(median[:, 4]),
        "cos2": median[:, 10],
        "angle_drift": median[:, 1] - median[:, 10],
        "proj_sd": f[:, :, 4].std(1),
        "disp_min": np.min(f[:, :, 4] * sign[:, None], axis=1),
        "disp_max": np.max(f[:, :, 4] * sign[:, None], axis=1),
        "proj_cross_sd": median[:, 6],
        "unsigned_cross_sd": median[:, 7],
        "axis_coherence": abs(np.sum(ua * ub, 1)),
        "axis_a_min": np.min(tr["normal_support"], 1),
        "alignment_min": end_ang.min(1),
        "alignment_max": end_ang.max(1),
    }
    for typ in ["local", "direct"]:
        q = tr[typ]
        ok = np.isfinite(q[:, 3])
        X.update(
            {
                typ + name: np.where(ok, val, np.nan)
                for name, val in [
                    ("_estimate", q[:, 0] * sign),
                    ("_error", q[:, 0] * sign - ref),
                    ("_median_error", q[:, 1] * sign - ref),
                    ("_spread", q[:, 2]),
                    ("_perp", q[:, 3]),
                    ("_support", q[:, 4]),
                ]
            }
        )
    mat = np.column_stack(list(X.values()))
    mat[~np.isfinite(mat)] = np.nan
    return mat, list(X), sign, ref, blend


def predict_flat(model, x):
    values = np.full(len(x), model["base"], dtype=float)
    for tree in model["trees"]:
        todo = [(0, np.arange(len(x)))]
        while todo:
            j, i = todo.pop()
            if len(i) == 0:
                continue
            node = tree[j]
            if node[0] < 0:
                values[i] += node[1]
                continue
            col, th, left_id, right_id, nan_left = node
            v = x[i, col]
            left = np.where(np.isnan(v), bool(nan_left), v <= th)
            todo.append((left_id, i[left]))
            todo.append((right_id, i[~left]))
    return values


def quality_input(a, b, f, r, transfer):
    q, good = estimate(f, transfer)
    x, cols, _, _, _ = features(a, b, f, r, transfer)
    physical = np.median(f[:, :, 4], axis=1) * 1.2
    local = transfer["local"]
    robust = np.where(np.isfinite(local[:, 3]), local[:, 0], physical)
    diff = np.abs(physical - robust)
    extra = np.column_stack(
        [
            abs(q - np.rint(q)),
            abs(q),
            diff,
            abs(np.rint(physical) - np.rint(robust)),
            abs(np.rint(q) - physical),
            abs(np.rint(q) - robust),
        ]
    )
    return (
        np.column_stack([x, extra]),
        cols
        + ["ambiguity", "magnitude", "delta", "class_delta", "physical_error", "profile_error"],
        q,
        good,
    )


def apply_ranker(rank, mat, cols):
    if rank["features"] != cols:
        raise ValueError("wrong ranking model")
    values = np.mean([predict_flat(m, mat) for m in rank["models"]], axis=0)
    return 1.0 / (1.0 + np.exp(-values))


def dense_inputs(a, b, r, v):
    d = b - a
    length = np.linalg.norm(d, axis=1)
    w = v["signed"]
    x = abs(w)
    q = x - np.rint(x)
    fields = {
        "phase": x,
        "ambiguity": abs(q),
        "phase_residual": q,
        "extent": length / 19.0,
        "delta_z": abs(d[:, 2]) / 19.0,
        "radial": np.sign(w) * r / 19.0,
        "cos_radial": abs(r) / (length + 0.01),
        "local_density": x / (length + 0.01) * 19.0,
        "endpoint_band": v["min_endpoint_band"],
        "orientation_strength": v["orientation_strength"],
        "min_alignment": v["min_alignment"],
        "segments": v["segments"],
    }
    return np.column_stack(list(fields.values())), list(fields)


def combine_inputs(a, b, f, r, tr, v):
    xx, nx, q, ok = quality_input(a, b, f, r, tr)
    x, n = dense_inputs(a, b, r, v)
    w = v["signed"]
    delta = abs(w - q)
    physical = np.median(f[:, :, 4], axis=1) * 1.2
    extra = {
        "delta": delta,
        "class_delta": abs(np.rint(q) - np.rint(w)),
        "distance_to_w": abs(np.rint(w) - q),
        "distance_to_q": abs(np.rint(q) - w),
        "integral_difference": abs(w - physical),
        "supports": ok.astype(float),
    }
    return (
        np.column_stack([x, xx, *extra.values()]),
        ["v3/" + k for k in n] + ["cpu/" + k for k in nx] + list(extra),
        q,
        ok,
    )


def blend(w, q, s, ok):
    # The two cutoffs and this family were explored on human replay.
    t = np.clip((s - 0.8) / 0.17, 0.0, 1.0)
    return w + np.where(ok, t, 0.0) * (q - w)


def apply(a, b, f, r, tr, v, q, ok, score, rankers):
    valid = v["valid"]
    raw = v["signed"]
    x, names = dense_inputs(a, b, r, v)
    rank = apply_ranker(rankers["v3_ranked"], x, names)
    both, cols, check, c_ok = combine_inputs(a, b, f, r, tr, v)
    if not np.array_equal(q, check) or not np.array_equal(ok, c_ok):
        raise ValueError("Inconsistent CPU and fusion inputs")
    combined = blend(raw, q, score, ok)
    s = apply_ranker(rankers["bridge_v3"], both, cols)
    maybe = apply_ranker(rankers["v3_check"], both, cols)
    certificate = valid & ok & (np.rint(raw) == np.rint(q))
    # A disagreement gets a low rank, never an automatic certificate.
    return {
        "v3_ranked": (raw, valid, rank),
        "v3_check": (raw, valid, maybe),
        "bridge_v3": (combined, valid, s),
        "v3_agree": (raw, certificate, np.minimum(rank, score)),
    }


def design(a, b, r, v):
    baseline, projected, alignment, validity = v.transpose(2, 0, 1)
    m = np.median(baseline, axis=1)
    p = np.median(projected, axis=1)
    d = np.linalg.norm(a - b, axis=1) / 19.0
    t = np.abs(r) / 19.0

    def rayset(y):
        return np.column_stack((np.median(y, axis=1), y.min(1), y.max(1), y.std(1), y[:, 3]))

    geom = np.column_stack((d, t, d - t))
    f0 = np.column_stack((rayset(baseline), geom, m / (d + 0.1), m * t / (d + 0.1)))
    f1 = np.column_stack(
        (
            f0,
            rayset(projected),
            np.median(alignment, axis=1),
            p / (d + 0.1),
            p / (m + 0.1),
            p * t / (d + 0.1),
        )
    )
    return {
        "Base affine": m[:, None],
        "Projected affine": p[:, None],
        "Geometry": geom[:, :2],
        "Base geometry": f0,
        "Projected geometry": f1,
    }


def fallback(a, b, r, f, models):
    """The prior signed geometry-only control, used only for TieCount-full abstentions."""
    g = models["Projected geometry both"]
    x = design(a, b, r, f[:, :, :4])[g["form"]]
    beta = np.array(g["beta"])
    x = (x - np.array(g["center"])) / np.array(g["scale"])
    value = x @ beta[1:] + beta[0]
    return value * np.sign(r), np.maximum(0, np.rint(value)) * np.sign(r)
