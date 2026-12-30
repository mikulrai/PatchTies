"""Optional CPU-only smoke test against the local VILLA build. All fixtures are synthetic."""

# ruff: noqa: E402
from __future__ import annotations

import argparse
from copy import deepcopy
import json
import os
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "handoff"))

from contract import ROOT, Stop, load_kit, load_native, need, write_obj
import fixture
import native


def check(kit, deps, root):
    base = root / "synthetic"
    fixture.registered(base, kit)
    request, doc, anchors = fixture.authorized(base, kit)

    def run(req, delta, ann):
        return native.verify(deps, base / "patches", req, delta, ann, fixture.axis)

    report, detail = run(request, doc, anchors)
    need(report["pairs"] == report["cross_patch"] == 3, "Unexpected synthetic cross-patch count")
    need(report["verified_endpoints"] == len(detail) == 6, "Wrong synthetic endpoint count")
    need(report["graph"]["independent_cycles"] == 1, "Missing synthetic cycle")
    failures = []

    def refused(label, req, data, rows, expect):
        try:
            run(req, data, rows)
        except Stop as error:
            need(
                any(k in str(error) for k in expect),
                f"{label} failed for an unexpected reason. {error}",
            )
            failures.append(dict(case=label, observed=str(error)))
        else:
            raise AssertionError(f"Accepted invalid fixture {label}")

    # Every collection survives native linking, yet their integer offsets are contradictory.
    data = deepcopy(doc)
    rows = deepcopy(anchors)
    row = rows[2]
    row["steps"] = 4
    data["collections"][row["collection_id"]]["points"][str(row["point_start"] + 1)]["wind_a"] = 4.0
    refused("contradictory three-patch cycle", request, data, rows, ["Conflicting winding cycle"])
    data = deepcopy(doc)
    row = anchors[0]
    data["collections"][row["collection_id"]]["name"] = "unnamed-surface-pair"
    refused(
        "missing name binding",
        request,
        data,
        anchors,
        ["Collection title mismatch", "General fallback"],
    )
    data = deepcopy(doc)
    group = data["collections"][row["collection_id"]]
    first, second = group["points"].values()
    first["wind_a"], second["wind_a"] = second["wind_a"], first["wind_a"]
    refused("reversed winding annotation", request, data, anchors, ["Signed winding mismatch"])
    data = deepcopy(doc)
    group = data["collections"][row["collection_id"]]
    first = next(iter(group["points"].values()))
    first["p"][0] += 0.25
    refused("coordinate drift", request, data, anchors, ["Point coordinates changed"])
    # Both points now lie on one surface. Valid JSON alone would miss it.
    data = deepcopy(doc)
    group = data["collections"][row["collection_id"]]
    first, second = group["points"].values()
    first["p"] = [second["p"][0] + 1.0, second["p"][1], second["p"][2]]
    refused(
        "two points on the same patch",
        request,
        data,
        anchors,
        ["cross-patch", "two different patches", "Point coordinates changed"],
    )
    data = deepcopy(doc)
    group = data["collections"][row["collection_id"]]
    first = next(iter(group["points"].values()))
    first["p"][1] = 1000.0
    refused(
        "vertex in the eroded rim",
        request,
        data,
        anchors,
        ["cross-patch", "unattached", "Point coordinates changed"],
    )
    return dict(
        fixture="Artificial planar surfaces and simulated review scores. No Paris 4 data.",
        positive=report,
        negative=failures,
    )


def main():
    os.umask(0o077)
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--villa", type=Path, required=True)
    p.add_argument("--build", type=Path, required=True)
    p.add_argument("--kit", type=Path, default=ROOT.parent)
    p.add_argument("--out", type=Path, help="Optional new aggregate receipt")
    args = p.parse_args()
    deps = load_native(args.villa, args.build)
    kit = load_kit(args.kit)
    with tempfile.TemporaryDirectory() as t:
        report = check(kit, deps, Path(t))
    if args.out:
        write_obj(args.out, report)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
