"""Bind TieCount predictions to named surface vertices and a specific review session."""

from __future__ import annotations

import math
import shutil
import subprocess
import uuid
import sys

from contract import (
    COORDS,
    DECISIONS,
    FRAME,
    ORIGIN,
    VERTEX_COLUMNS,
    need,
    read_csv,
    read_obj,
    write_csv,
    write_obj,
    digest,
    encode,
    sha,
    stage,
    pins,
)
from surfaces import bind


def bridge_command(args, pairs, out):
    """Run the installed CLI in its own interpreter process, always with fresh output."""
    cmd = [
        sys.executable,
        "-m",
        "tiecount",
        "run",
        str(pairs.resolve()),
        "--models",
        "parameters",
        "--no-html",
        "--out",
        str(out.resolve()),
        "--threshold",
        str(args.threshold),
    ]
    for key in ("cache", "project", "release", "wsm"):
        location = getattr(args, key)
        if location is not None:
            cmd.extend(["--" + key, str(location.resolve())])
    if args.fetch:
        need(args.cache is not None, "Fetching requires --cache")
        cmd.extend(["--fetch", "--max-mib", str(args.max_mib)])
    if args.method:
        cmd.extend(["--method", args.method])
    proc = subprocess.run(cmd, cwd=args.kit.resolve(), stdout=subprocess.DEVNULL)
    need(proc.returncode == 0, "TieCount did not produce a measurement")


def copy_measurements(source, out):
    out.mkdir()
    for name in ("run.json", "predictions.npz"):
        p = source / name
        need(p.is_file() and not p.is_symlink(), "Missing original " + name)
        shutil.copyfile(p, out / name)


def read_measured(kit, folder, pairs, *, practice=False):
    from tiecount.pins import PARAMETERS, RELEASE_SHA256, RANGES_SHA256
    import numpy as np

    result = read_obj(folder / "run.json")
    need(result["schema"] == 1 and result["version"] == "1.0.0", "Different TieCount schema")
    need(
        result["sample"] == "PHercParis4"
        and result["volume"] == ORIGIN
        and result["frame"] == "L2 XYZ, 9.6 um",
        "Wrong scan or frame",
    )
    need(
        result["pairs"] == len(pairs) and result["order_sha256"] == pairs.digest,
        "TieCount order or coordinates differ from nominated vertices",
    )
    need(
        result.get("practice", False) is practice,
        "A practice run cannot authorize real constraints",
    )
    need(
        result["release_sha256"] == RELEASE_SHA256
        and result["spatial_index_sha256"] == RANGES_SHA256,
        "Unexpected TieCount data release",
    )
    need(
        result["parameters"]
        in [PARAMETERS, {k: v for k, v in PARAMETERS.items() if k != "dense_rankers.json"}],
        "Use the ranked TieCount CLI with --models parameters",
    )
    metadata = result["review"]
    method = metadata["method"]
    threshold = metadata["threshold"]
    need(
        method in kit.METHOD_LABELS and type(threshold) in (float, int) and 0 <= threshold <= 1,
        "Unknown method or threshold",
    )
    archive = folder / "predictions.npz"
    code = digest(archive)
    need(result["files"]["predictions.npz"] == code, "Changed TieCount predictions")
    need(
        metadata["run_sha256"] == kit.identity(method, pairs.digest, code)
        and metadata["order_sha256"] == pairs.digest,
        "TieCount run binding mismatch",
    )
    with np.load(archive, allow_pickle=False) as d:
        data = {key: d[key] for key in d.files}
    for k, x in (("a", pairs.a), ("b", pairs.b)):
        need(np.array_equal(x, data[k]), "Measurement endpoint mismatch")
    for k in ("raw_", "valid_", "steps_", "rank_"):
        need(data[k + method].shape == (len(pairs),), "Unexpected TieCount array shape")
    need(
        data["valid_" + method].dtype.kind == "b" and data["steps_" + method].dtype.kind in "iu",
        "Invalid TieCount support or integer type",
    )
    valid, suggested = kit.selectors(data, method, threshold)
    need(
        metadata["supported"] == int(valid.sum()) and metadata["suggested"] == int(suggested.sum()),
        "Changed review statistics",
    )
    eligible = data["rank_" + method][suggested]
    need(
        np.all((eligible >= 0) & (eligible <= 1))
        and np.all(np.isfinite(data["raw_" + method][suggested])),
        "Invalid rank or winding",
    )
    need(
        np.array_equal(
            np.rint(data["raw_" + method][suggested]), data["steps_" + method][suggested]
        ),
        "The primary integer disagrees with its continuous estimate",
    )
    return data, metadata, method, threshold


def describe_review(kit, root, request, pairs, *, practice=False):
    measurements = root / "measurements"
    data, metadata, method, threshold = read_measured(kit, measurements, pairs, practice=practice)
    seal = dict(
        schema=1,
        frame=FRAME,
        practice=practice,
        method=method,
        threshold=threshold,
        registered_sha256=sha(encode(request)),
        bridge_run_sha256=metadata["run_sha256"],
        receipt_sha256=digest(measurements / "run.json"),
        kit_manifest_sha256=pins()["tiecount_manifest"],
    )
    seal["review_sha256"] = sha(b"PatchTies-handoff:1\n" + encode(seal))
    queue_meta = dict(
        metadata,
        run_sha256=seal["review_sha256"],
        title="Named vertices · " + kit.METHOD_LABELS[method],
        practice=False,
    )
    rows = list(kit.row_data(data, pairs, method, threshold))
    for row, vertex in zip(rows, request["rows"], strict=True):
        tokens = []
        for k in "ab":
            name = request["surfaces"][vertex["patch_" + k]]["title"]
            tokens.append(f"{k.upper()} {name} [{vertex['i_' + k]}, {vertex['j_' + k]}]")
        row["id"] = " → ".join(tokens)
    page = kit.html_review(queue_meta, rows)
    changes = [
        (
            "<title>Pair review · TieCount</title>",
            "<title>Named vertices · TieCount</title>",
        ),
        ("<h1>Pair review</h1>", "<h1>Named vertices</h1>"),
        ('$("keep").disabled=!r.supported||', '$("keep").disabled=!r.review_first||'),
        (
            'status==="keep"&&!table[active].supported',
            'status==="keep"&&!table[active].review_first',
        ),
        ('!r.supported&&row[1]==="keep"', '!r.review_first&&row[1]==="keep"'),
        (
            "Check each relation on the registered scroll before keeping it. Scores rank candidates. Save decisions before closing this page.",
            "Practice only. Surfaces and scores are simulated. These decisions cannot become real constraints."
            if practice
            else "Check both named vertices in the registered volume. Only review-first rows can be kept. Save your decisions before closing.",
        ),
    ]
    for old, new in changes:
        need(page.count(old) == 1, "Unknown TieCount review template")
        page = page.replace(old, new)
    return rows, page, seal, data


def create_review(kit, root, request, pairs, *, practice=False):
    rows, page, seal, _ = describe_review(kit, root, request, pairs, practice=practice)
    write_obj(root / "request.json", request)
    (root / "review.html").write_text(page, encoding="utf-8")
    write_csv(
        root / "decisions-template.csv",
        DECISIONS,
        (
            dict(
                row=r["row"], decision="pending", steps=r["steps"], run_sha256=seal["review_sha256"]
            )
            for r in rows
        ),
    )
    write_obj(root / "queue.json", seal)
    return len(rows), sum(r["review_first"] for r in rows)


def register(kit, args):
    if args.run:
        need(
            not (args.fetch or args.wsm or args.method or args.threshold is not None),
            "An existing --run fixes its method, threshold and inputs",
        )
    else:
        args.threshold = 0.99 if args.threshold is None else args.threshold
        need(math.isfinite(args.threshold) and 0 <= args.threshold <= 1, "Bad threshold")
    request, pairs = bind(args.vertices, args.patches, args.window)
    with stage(args.out) as root:
        render_inputs(root, request)
        target = root / "measurements"
        if args.run:
            copy_measurements(args.run, target)
        else:
            bridge_command(args, root / "pairs.csv", target)
        return create_review(kit, root, request, pairs)


def render_inputs(root, request):
    write_csv(
        root / "vertices.csv",
        VERTEX_COLUMNS,
        ({k: r[k] for k in VERTEX_COLUMNS} for r in request["rows"]),
    )
    write_csv(
        root / "pairs.csv",
        COORDS,
        (dict(zip(COORDS, r["a"] + r["b"], strict=True)) for r in request["rows"]),
    )


def authorized(kit, folder, patches, decisions, *, practice=False):
    """Recompute the evidence and refuse anything outside this exact review."""
    from tiecount import read_pairs

    original = read_obj(folder / "request.json")
    request, pairs = bind(folder / "vertices.csv", patches, original["window"])
    need(request == original, "Source files, target names or registered vertices changed")
    need(
        read_pairs(folder / "pairs.csv").digest == pairs.digest,
        "The registered coordinate table changed",
    )
    rows, page, seal, data = describe_review(kit, folder, request, pairs, practice=practice)
    need(seal == read_obj(folder / "queue.json"), "The named review receipt changed")
    need(
        page == (folder / "review.html").read_text(encoding="utf-8"),
        "The named review page changed",
    )
    votes = read_csv(decisions, DECISIONS)
    need(len(votes) == len(rows), "Use a full decision CSV from the named review page")
    for i, v in enumerate(votes):
        need(
            v["row"] == str(i) and v["decision"] in ("keep", "pending", "drop"),
            "Unexpected decision row or value",
        )
    method = seal["method"]
    chosen = kit.approval_rows(
        decisions, seal["review_sha256"], data["valid_" + method], data["steps_" + method]
    )
    for i in chosen:
        need(rows[i]["review_first"], f"Row {i} is outside the reviewed eligibility policy")
    return request, pairs, seal, rows, chosen


def official(kit, request, pairs, rows, chosen):
    """Preserve TieCount's outward point ordering, absolute count, stable identity and frame."""
    doc = kit.collections(pairs, [r["steps"] for r in rows], chosen, 1)
    need(len(doc["collections"]) == len(chosen), "Duplicate approved relation")
    anchors = []
    occupied = set()
    source = tuple(doc["collections"].values())
    doc["collections"] = {}
    for i, c in zip(chosen, source, strict=True):
        # Use the study's UUID-derived slots so reordering rows preserves point IDs.
        slot = uuid.UUID(c["uuid"]).int % 250_000_000
        cid = str(1_200_000_000 + slot)
        need(
            cid not in doc["collections"],
            "Collection ID collision. Review the two rows separately.",
        )
        start = 1_600_000_000 + 2 * slot
        c["points"] = {str(start + n): v for n, v in enumerate(c["points"].values())}
        doc["collections"][cid] = c
        row = request["rows"][i]
        name_a, name_b = [request["surfaces"][row["patch_" + k]]["title"] for k in "ab"]
        c["name"] = "between_surfaces__" + name_a + "__" + name_b
        c["color"] = [0.92, 0.58, 0.10]
        need(c["uuid"] not in occupied, "Duplicate collection UUID")
        occupied.add(c["uuid"])
        anchors.append(
            dict(
                row=i,
                **dict(zip(COORDS, row["a"] + row["b"], strict=True)),
                steps=rows[i]["steps"],
                quality=rows[i]["rank"],
                supported=1,
                **{k: row[k] for k in VERTEX_COLUMNS},
                name_a=name_a,
                name_b=name_b,
                uuid=c["uuid"],
                collection_id=cid,
                point_start=min(map(int, c["points"])),
            )
        )
    return doc, anchors
