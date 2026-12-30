#!/usr/bin/env python3
"""Turn named Paris 4 vertices into a TieCount review, then verify explicit keeps in a scratch VILLA fit."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from contract import (
    ROOT,
    digest,
    need,
    write_obj,
    read_obj,
    write_csv,
    load_native,
    load_kit,
    stage,
    pins,
)


def arguments():
    p = argparse.ArgumentParser(description=__doc__)
    commands = p.add_subparsers(dest="action", required=True)
    prepare = commands.add_parser(
        "prepare", help="Bind vertices and measure them or attach an existing ranked TieCount run"
    )
    prepare.add_argument(
        "vertices", type=Path, help="CSV containing patch_a,i_a,j_a,patch_b,i_b,j_b"
    )
    prepare.add_argument(
        "--window",
        nargs=2,
        type=int,
        required=True,
        metavar=("START", "STOP"),
        help="Half-open fit window in 9.6 µm voxels",
    )
    src = prepare.add_mutually_exclusive_group(required=True)
    src.add_argument(
        "--run",
        type=Path,
        help="Existing ranked TieCount 1.0.0 run with these exact ordered endpoints",
    )
    src.add_argument("--cache", type=Path, help="TieCount input cache. Downloads require --fetch")
    src.add_argument("--project", type=Path, help=argparse.SUPPRESS)
    src.add_argument("--release", type=Path, help="October spiral release root, read only")
    prepare.add_argument(
        "--fetch",
        action="store_true",
        help="Explicit opt-in to the TieCount CLI range downloader with --cache",
    )
    prepare.add_argument("--max-mib", type=int, default=64)
    prepare.add_argument(
        "--wsm", type=Path, help="Already computed WSM v3 measurements for exactly these endpoints"
    )
    prepare.add_argument(
        "--threshold", type=float, help="TieCount review-first rank cutoff. Defaults to 0.99"
    )
    prepare.add_argument(
        "--method",
        choices=("bridge", "bridge_full", "bridge_v3", "v3_check", "v3_ranked", "v3_agree"),
    )
    prepare.add_argument("--out", type=Path, required=True, help="New queue directory")
    verify = commands.add_parser(
        "verify", help="Check all kept rows using VILLA and release a separate review-only file"
    )
    verify.add_argument("queue", type=Path, help="Unchanged named review directory")
    verify.add_argument("decisions", type=Path, help="CSV saved by this named review page")
    verify.add_argument(
        "--axis",
        type=Path,
        required=True,
        help="Original public umbilicus.json in the 9.6 µm fit frame",
    )
    verify.add_argument("--villa", type=Path, required=True, help="VILLA checkout at 521da2e")
    verify.add_argument(
        "--build",
        type=Path,
        required=True,
        help="Matching build with bin/vc_object_ingest and python/vc_object_store",
    )
    mode = verify.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path, help="New review-only output directory")
    mode.add_argument(
        "--against", type=Path, help="Recompute and compare to this handoff, never modifying it"
    )
    for cmd in (prepare, verify):
        cmd.add_argument(
            "--kit",
            type=Path,
            default=ROOT.parent,
            help="Folder that holds tiecount/, normally this repository",
        )
        cmd.add_argument(
            "--patches",
            type=Path,
            required=True,
            help="TIFXYZ root, release archive or directory of patches-*.zip",
        )
    return p


def produce(args, kit, deps, root):
    import native
    import queueio
    import seams

    axis = seams.axis_function(args.axis)
    vote_hash = digest(args.decisions)
    request, pairs, seal, rows, chosen = queueio.authorized(
        kit, args.queue, args.patches, args.decisions
    )
    need(vote_hash == digest(args.decisions), "Decision file changed while reading it")
    doc, anchors = queueio.official(kit, request, pairs, rows, chosen)
    print(f"Checking {len(chosen):,} explicit keeps in a new temporary VILLA store", flush=True)
    report, audit = native.verify(deps, args.patches, request, doc, anchors, axis)
    need(vote_hash == digest(args.decisions), "Decision file changed during native validation")
    need(digest(args.axis) == pins()["axis"], "The axis changed during native validation")
    write_obj(root / "named.json", doc)
    need(
        digest(root / "named.json") == report["named_sha256"],
        "Export differs from the native input",
    )
    write_csv(root / "anchors.csv", list(anchors[0]), anchors)
    write_csv(root / "readback.csv", list(audit[0]), audit)
    write_obj(root / "native-readback.json", report)
    write_obj(
        root / "receipt.json",
        dict(
            version=1,
            purpose="Review-only candidate point collections. No production store was read or changed.",
            review=seal,
            decision_sha256=vote_hash,
            axis_sha256=digest(args.axis),
            files={f.name: digest(f) for f in sorted(root.iterdir())},
        ),
    )
    return report


def execute(args):
    if args.action == "prepare":
        import queueio

        kit = load_kit(args.kit)
        size, eligible = queueio.register(kit, args)
        print(
            f"{size:,} registered pairs · {eligible:,} eligible for review · zero automatic approvals"
        )
        print("Review both vertices and save decisions from", args.out / "review.html")
        return
    deps = load_native(args.villa, args.build)
    kit = load_kit(args.kit)
    if args.against:
        prior = read_obj(args.against / "receipt.json")
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            report = produce(args, kit, deps, root)
            need(prior == read_obj(root / "receipt.json"), "Recomputed handoff differs")
            for path in root.iterdir():
                need(
                    digest(path) == digest(args.against / path.name),
                    "Changed handoff file " + path.name,
                )
        print("Native replay matched all files. No prior directory was changed.")
    else:
        with stage(args.out) as root:
            report = produce(args, kit, deps, root)
        print("Review-only point collection file", args.out / "named.json")
    print(
        f"{report['cross_patch']:,} cross-patch views · {report['verified_endpoints']:,} named endpoints · {report['strips']} strips"
    )


def main():
    os.umask(0o077)
    sys.dont_write_bytecode = True
    p = arguments()
    try:
        execute(p.parse_args())
    except (
        OSError,
        ImportError,
        ValueError,
        TypeError,
        KeyError,
        RuntimeError,
        subprocess.SubprocessError,
    ) as exc:
        p.exit(2, "Handoff stopped. " + str(exc) + "\n")


if __name__ == "__main__":
    main()
