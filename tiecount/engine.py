"""Inference-only implementation of the frozen Paris 4 estimators."""

from __future__ import annotations

from pathlib import Path
import json
import numpy as np

from . import ranking
from .catalog import checked_bytes, file_hash
from .pairs import Pairs, load_dense
from .physics import estimate, measure, radial
from .profiles import Profiles
from .storage import Store
from .pins import CHECKPOINT, PARAMETERS, WSM_ADAPTER, RELEASE_SHA256, RANGES_SHA256


def read_parameters(folder, dense=False):
    """Only checksum-matched JSON from this release can enter the flat tree evaluator."""
    if folder is None:
        return {}
    keys = ["models.json", "ranker.json"]
    if dense:
        keys.append("dense_rankers.json")
    return {name: json.loads(checked_bytes(Path(folder) / name, PARAMETERS[name])) for name in keys}


def methods(features, transfer, a, b, radius_diff, models, dense):
    """Return raw, valid, integer and ranking score arrays in the original row order."""
    data = {}

    def add(name, raw, valid, rank=None, steps=None):
        if not np.isfinite(raw[valid]).all():
            raise ValueError(f"Nonfinite {name} estimate")
        if steps is None:
            steps = np.rint(raw)
        if rank is None:
            rank = np.full(len(a), np.nan)
        if rank.shape != raw.shape or valid.shape != raw.shape:
            raise ValueError("Output shape mismatch")
        data["raw_" + name] = raw
        data["valid_" + name] = valid
        # Match the original array conventions. CSV and HTML hide invalid predictions.
        data["steps_" + name] = np.where(valid, steps, 0).astype(np.int64)
        data["rank_" + name] = np.where(valid, rank, -np.inf)

    q, ok = estimate(features, transfer)
    score = None
    if models:
        x, names, _, _ = ranking.quality_input(a, b, features, radius_diff, transfer)
        score = ranking.apply_ranker(models["ranker.json"], x, names)
    add("bridge", q, ok, score)
    if models:
        raw, steps = ranking.fallback(a, b, radius_diff, features, models["models.json"])
        add(
            "bridge_full",
            np.where(ok, q, raw),
            np.ones(len(a), bool),
            np.where(ok, score, -1.0),
            np.where(ok, np.rint(q), steps),
        )
    if dense is not None:
        if not models:
            raise ValueError("WSM fusion needs --models with the frozen JSON parameters")
        raw = dense["signed"]
        add("v3", raw, dense["valid"], -np.abs(raw - np.rint(raw)))
        extended = ranking.apply(
            a, b, features, radius_diff, transfer, dense, q, ok, score, models["dense_rankers.json"]
        )
        for name, (raw, valid, rank) in extended.items():
            add(name, raw, valid, rank)
    return data


def predict(pairs: Pairs, store: Store, *, models=None, wsm=None, batch=256, progress=None):
    """Compute local estimates from measured inputs only. Returns (arrays, audit)."""
    if not 1 <= batch <= 2048:
        raise ValueError("Batch size must be between 1 and 2048")
    params = read_parameters(models, dense=wsm is not None)
    details = {}
    dense = None
    if wsm is not None:
        if not params:
            raise ValueError("WSM fusion needs the separate --models directory")
        dense, precision = load_dense(wsm, pairs)
        details = dict(
            checkpoint=CHECKPOINT,
            source_digest=WSM_ADAPTER,
            precision=precision,
            predictions_sha256=file_hash(wsm),
        )
    a, b = pairs.a, pairs.b
    store.prepare(a, b)
    profiles = Profiles(store.crossing_arrays(), store.control, store.catalog.radius)
    fields = []
    parts = {}
    for i in range(0, len(a), batch):
        left, right = a[i : i + batch], b[i : i + batch]
        bank = store.bank(left, right)
        fields.append(measure(left, right, store.control, bank))
        batch_result = profiles.predict(left, right, bank, segment=24)
        for name, values in batch_result.items():
            parts.setdefault(name, []).append(values)
        del bank
        if progress:
            progress(i + len(left), len(a))
    del profiles
    f = np.concatenate(fields)
    transport = {key: np.concatenate(values) for key, values in parts.items()}
    r = radial(a, b, store.control)
    predictions = methods(f, transport, a, b, r, params, dense)
    med = np.median(f, axis=1)
    local = transport["local"]
    has_profile = np.isfinite(local[:, 3])
    diagnostics = dict(
        distance=np.linalg.norm(a - b, axis=1),
        gradient=med[:, 4] * 1.20,
        profile=np.where(has_profile, local[:, 0], np.nan),
        normal_coverage=med[:, 3],
        profile_mad=np.where(has_profile, local[:, 2], np.nan),
        ray_distance=local[:, 3],
        ray_support=local[:, 4].astype(int),
        axis_strength=transport["normal_support"].min(1),
        alignment=med[:, 2],
        radial_delta=r,
    )
    output = {"a": a, "b": b, **predictions, **diagnostics}
    audit = dict(
        schema=1,
        sample="PHercParis4",
        volume="20260411134726",
        frame="L2 XYZ, 9.6 um",
        pairs=len(pairs),
        order_sha256=pairs.digest,
        release_sha256=RELEASE_SHA256,
        spatial_index_sha256=RANGES_SHA256,
        inputs=store.audit(),
        parameters={k: PARAMETERS[k] for k in params},
        wsm=details,
        available=[k[4:] for k in predictions if k.startswith("raw_")],
    )
    return output, audit
