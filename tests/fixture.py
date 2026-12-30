"""Construct three artificial TIFXYZ surfaces and simulated scores. No dataset needed."""

# ruff: noqa: E402
from __future__ import annotations

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "handoff"))

from contract import VERTEX_COLUMNS, DECISIONS, write_csv, read_csv, write_obj
from surfaces import bind
import queueio


WINDOW = (8500, 9000)
PATCHES = ("Demo-inner.tifxyz", "Demo-middle.tifxyz", "Demo-outer.tifxyz")
SELECTION = [
    (PATCHES[2], 5, 5, PATCHES[1], 5, 5),
    (PATCHES[1], 5, 5, PATCHES[0], 5, 5),
    (PATCHES[0], 5, 5, PATCHES[2], 5, 5),
    (PATCHES[0], 4, 5, PATCHES[1], 4, 5),
    (PATCHES[0], 6, 5, PATCHES[2], 6, 5),
    (PATCHES[0], 5, 6, PATCHES[1], 5, 6),
]


def input_files(root, choices=SELECTION):
    import numpy as np
    import tifffile

    root.mkdir()
    for n, name in enumerate(PATCHES):
        folder = root / "patches" / name
        folder.mkdir(parents=True)
        meta = dict(name=Path(name).stem, uuid=name, type="seg", format="tifxyz", scale=[1, 1])
        write_obj(folder / "meta.json", meta)
        i, j = np.indices((11, 11), dtype=np.float32)
        for source, grid in [
            ("x", 2000 + 40 * n + j),
            ("y", 1000 + i),
            ("z", np.full_like(i, 8600)),
        ]:
            tifffile.imwrite(folder / (source + ".tif"), grid.astype(np.float32), metadata=None)
    write_csv(
        root / "source.csv",
        VERTEX_COLUMNS,
        [dict(zip(VERTEX_COLUMNS, row, strict=True)) for row in choices],
    )


def registered(root, kit, choices=SELECTION):
    import numpy as np
    from tiecount.pins import PARAMETERS, RELEASE_SHA256, RANGES_SHA256

    input_files(root, choices)
    request, pairs = bind(root / "source.csv", root / "patches", WINDOW)
    if len(pairs) != 6:
        raise ValueError("Six synthetic rows required for the score fixture")
    folder = root / "queue"
    folder.mkdir()
    queueio.render_inputs(folder, request)
    measured = folder / "measurements"
    fake = dict(
        schema=1,
        version="1.0.0",
        sample="PHercParis4",
        volume="20260411134726",
        frame="L2 XYZ, 9.6 um",
        pairs=len(pairs),
        order_sha256=pairs.digest,
        release_sha256=RELEASE_SHA256,
        spatial_index_sha256=RANGES_SHA256,
        practice=True,
        parameters={k: v for k, v in PARAMETERS.items() if k != "dense_rankers.json"},
    )
    raw = np.asarray([-1.05, -1.98, 3.02, 2.16, 3.12, 0.11])
    data = dict(
        a=pairs.a,
        b=pairs.b,
        raw_bridge=raw,
        valid_bridge=np.asarray([True, True, True, True, False, True]),
        steps_bridge=np.asarray([-1, -2, 3, 2, 0, 0]),
        rank_bridge=np.asarray([0.998, 0.997, 0.996, 0.88, -np.inf, 0.994]),
        distance=np.linalg.norm(pairs.a - pairs.b, axis=1),
        gradient=raw - 0.02,
        profile=raw + 0.02,
    )
    for name in [
        "profile_mad",
        "normal_coverage",
        "axis_strength",
        "ray_distance",
        "ray_support",
        "alignment",
        "radial_delta",
    ]:
        data[name] = np.ones(len(pairs))
    kit.write_results(measured, pairs, data, fake, "bridge", html=False)
    queueio.create_review(kit, folder, request, pairs, practice=True)
    decide(root, range(3))
    return request, pairs


def decide(root, indices):
    votes = read_csv(root / "queue/decisions-template.csv", DECISIONS)
    for idx in indices:
        votes[idx]["decision"] = "keep"
    path = root / "demo-choices.csv"
    if path.exists():
        path.unlink()
    write_csv(path, DECISIONS, votes)


def authorized(root, kit):
    request, pairs, seal, rows, chosen = queueio.authorized(
        kit, root / "queue", root / "patches", root / "demo-choices.csv", practice=True
    )
    doc, anchors = queueio.official(kit, request, pairs, rows, chosen)
    return request, doc, anchors


def axis(z):
    import numpy as np

    return np.zeros((len(z), 2))
