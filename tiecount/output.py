"""Portable measurements, offline review and explicit approval of point collections."""

from __future__ import annotations

import csv
import hashlib
import json
import math
from pathlib import Path
import tempfile
import uuid
import numpy as np

from .catalog import file_hash
from .pairs import FIELDS, Pairs

METHOD_LABELS = {
    "bridge": "CPU TieCount",
    "bridge_full": "TieCount with geometry fallback",
    "v3_ranked": "WSM v3 with its own ranker",
    "v3_check": "WSM v3 checked by TieCount",
    "bridge_v3": "WSM v3 + TieCount",
    "v3_agree": "WSM v3 with integer agreement",
}
DECISION_FIELDS = ["row", "decision", "steps", "run_sha256"]
NAMESPACE = uuid.UUID("c4a069a6-ca57-52e7-b958-d74d97148754")
DOC_ID = "PHercParis4:20260411134726:9.6um:WindingBridge:v1"


def csv_safe(value):
    return "'" + value if value.lstrip().startswith(("=", "+", "@", "-")) else value


def identity(method, order, predictions):
    payload = "winding-bridge-1\n" + method + "\n" + order + "\n" + predictions
    return hashlib.sha256(payload.encode()).hexdigest()


def selectors(data, method, threshold):
    if method not in METHOD_LABELS or "valid_" + method not in data:
        raise ValueError("Unavailable primary method")
    if not math.isfinite(threshold) or not 0 <= threshold <= 1:
        raise ValueError("Review threshold must lie in [0, 1]")
    valid = data["valid_" + method]
    steps = data["steps_" + method]
    scores = data["rank_" + method]
    # Rank -1 marks geometry fallback. No score is inferred where the ranker is absent.
    selected = (
        valid & np.isfinite(scores) & (scores >= threshold) & (abs(steps) >= 1) & (abs(steps) <= 6)
    )
    return valid, selected


def number(value):
    return float(value) if np.isfinite(value) else None


def row_data(data, pairs, method, threshold):
    valid, candidate = selectors(data, method, threshold)
    score = data["rank_" + method]
    for i in range(len(pairs)):
        ok = bool(valid[i])
        fallback = bool(method == "bridge_full" and not data["valid_bridge"][i])
        step = int(data["steps_" + method][i]) if ok else None
        raw = number(data["raw_" + method][i]) if ok else None
        rank = number(score[i]) if ok and not fallback else None
        status = (
            "unsupported"
            if not ok
            else "fallback"
            if fallback
            else "suggestion"
            if candidate[i]
            else "same turn"
            if step == 0
            else "outside 1–6"
            if abs(step) > 6
            else "unranked"
            if rank is None
            else "below cutoff"
        )
        row = dict(row=i, id=pairs.ids[i] if pairs.ids else "")
        row.update(zip(FIELDS, map(float, [*pairs.a[i], *pairs.b[i]])))
        row.update(
            status=status,
            supported=ok,
            steps=step,
            continuous=raw,
            rank=rank,
            review_first=bool(candidate[i]),
            cpu_signed=number(data["raw_bridge"][i]) if data["valid_bridge"][i] else None,
            v3_signed=number(data["raw_v3"][i])
            if "valid_v3" in data and data["valid_v3"][i]
            else None,
        )
        for key in (
            "distance",
            "gradient",
            "profile",
            "profile_mad",
            "normal_coverage",
            "axis_strength",
            "ray_distance",
            "ray_support",
            "alignment",
            "radial_delta",
        ):
            row[key] = number(data[key][i])
        yield row


def html_review(metadata, records):
    template = Path(__file__).with_name("review.html").read_text(encoding="utf-8")
    fields = list(records[0])
    data = dict(meta=metadata, fields=fields, rows=[[row[k] for k in fields] for row in records])
    text = json.dumps(data, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    return template.replace(
        "@@DATA@@",
        text.replace("<", r"\u003c").replace("\u2028", r"\u2028").replace("\u2029", r"\u2029"),
    )


def write_results(folder, pairs, data, audit, method, threshold=0.99, html=True):
    """Commit a new run directory only after all files have been written."""
    folder = Path(folder)
    if folder.exists() or folder.is_symlink():
        raise FileExistsError("Choose a new output directory")
    folder.parent.mkdir(parents=True, exist_ok=True)
    valid, suggested = selectors(data, method, threshold)
    with tempfile.TemporaryDirectory(dir=folder.parent) as temp:
        stage = Path(temp) / "measurement"
        stage.mkdir()
        np.savez_compressed(stage / "pairs.npz", a=pairs.a, b=pairs.b, order_sha256=pairs.digest)
        np.savez_compressed(stage / "predictions.npz", **data)
        fingerprint = file_hash(stage / "predictions.npz")
        key = identity(method, pairs.digest, fingerprint)
        metadata = dict(
            method=method,
            title=METHOD_LABELS[method],
            threshold=threshold,
            supported=int(valid.sum()),
            suggested=int(suggested.sum()),
            run_sha256=key,
            order_sha256=pairs.digest,
        )
        records = list(row_data(data, pairs, method, threshold))
        with (stage / "predictions.csv").open("w", encoding="utf-8", newline="") as out:
            writer = csv.DictWriter(out, fieldnames=list(records[0]))
            writer.writeheader()
            for row in records:
                writer.writerow({**row, "id": csv_safe(row["id"])})
        with (stage / "decisions-template.csv").open("w", encoding="utf-8", newline="") as out:
            writer = csv.writer(out)
            writer.writerow(DECISION_FIELDS)
            for row in records:
                writer.writerow([row["row"], "pending", row["steps"], key])
        if html:
            (stage / "review.html").write_text(html_review(metadata, records), encoding="utf-8")
        files = {f.name: file_hash(f) for f in sorted(stage.iterdir())}
        receipt = {**audit, "review": metadata, "files": files}
        (stage / "run.json").write_text(
            json.dumps(receipt, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8"
        )
        stage.rename(folder)
    return receipt


def approval_rows(path, binding, valid, steps):
    """Allow explicit sparse or full review decisions. Never infer approval from rank."""
    keep = []
    seen = set()
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        rows = csv.DictReader(stream)
        if rows.fieldnames != DECISION_FIELDS:
            raise ValueError("Use the supplied decision file headers in order")
        for line, r in enumerate(rows, 2):
            if r["run_sha256"] != binding:
                raise ValueError("Review belongs to a different measurement")
            idx = int(r["row"])
            if idx in seen or not 0 <= idx < len(steps):
                raise ValueError(f"Duplicate or unknown decision row at line {line}")
            seen.add(idx)
            if r["steps"] != (str(int(steps[idx])) if valid[idx] else ""):
                raise ValueError(
                    f"The reviewed winding differs from the saved estimate at row {idx}"
                )
            status = (r["decision"] or "").strip().lower()
            if status not in ("pending", "keep", "drop", ""):
                raise ValueError("Use keep, drop or pending")
            if status == "keep":
                if not valid[idx]:
                    raise ValueError(f"An unsupported row cannot be approved ({idx})")
                keep.append(idx)
    if not keep:
        raise ValueError("No supported pair has an explicit keep decision")
    return sorted(keep)


def collections(pairs, steps, indices, scale):
    """One outward-ordered two-point collection per distinct approved relation."""
    if scale not in (1, 4):
        raise ValueError("Use scale 1 for L2 or 4 for L0")
    groups = {}
    unique = {}
    for i in indices:
        a, b = pairs.a[i], pairs.b[i]
        delta = int(steps[i])
        if delta < 0 or (delta == 0 and tuple(a) > tuple(b)):
            a, b = b, a
        key = (tuple(a.tolist()), tuple(b.tolist()), abs(delta))
        unordered = tuple(sorted((key[0], key[1])))
        if unordered in unique:
            if unique[unordered] != key:
                raise ValueError("Conflicting approvals for the same unordered pair")
            continue
        unique[unordered] = key
        uid = str(uuid.uuid5(NAMESPACE, DOC_ID + "|" + json.dumps(key, separators=(",", ":"))))
        j = len(groups)
        point = 1_600_000_000 + 2 * j
        if point + 1 >= 2**31:
            raise ValueError("Too many point IDs")
        values = {
            str(point + k): dict(p=[float(z) * scale for z in v], wind_a=float(k * abs(delta)))
            for k, v in enumerate((a, b))
        }
        groups[str(1_200_000_000 + j)] = dict(
            uuid=uid,
            name="WB reviewed " + str(i),
            winding_is_absolute=False,
            color=[0.12, 0.72, 0.52],
            metadata={"winding_is_absolute": False},
            autoFillConstant=0.0,
            autoFillMode=1,
            points=values,
        )
    return dict(collections=groups, vc_pointcollections_json_version="1")


def export_reviewed(folder, decisions, out, frame="l2"):
    folder = Path(folder)
    if frame not in ("l2", "l0"):
        raise ValueError("Expected output frame l2 or l0")
    run = json.loads((folder / "run.json").read_text(encoding="utf-8"))
    method = run["review"]["method"]
    if method not in METHOD_LABELS:
        raise ValueError("Unknown run method")
    pred = folder / "predictions.npz"
    digest = file_hash(pred)
    if digest != run["files"]["predictions.npz"]:
        raise ValueError("Prediction archive changed after review")
    with np.load(pred, allow_pickle=False) as f:
        pairs = Pairs.from_arrays(f["a"], f["b"])
        valid = f["valid_" + method]
        steps = f["steps_" + method]
    key = identity(method, pairs.digest, digest)
    if key != run["review"]["run_sha256"]:
        raise ValueError("Review binding mismatch")
    keep = approval_rows(decisions, key, valid, steps)
    doc = collections(pairs, steps, keep, 1 if frame == "l2" else 4)
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    body = json.dumps(doc, indent=2, allow_nan=False) + "\n"
    with out.open("x", encoding="utf-8") as f:
        f.write(body)
    return len(doc["collections"])
