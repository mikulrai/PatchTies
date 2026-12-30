"""Estimate signed local winding differences between Paris 4 endpoint pairs."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import platform
import sys
import time
import numpy as np
import scipy

from . import Store, predict, read_pairs, __version__
from .catalog import Catalog, file_hash
from .engine import read_parameters
from .output import write_results, export_reviewed, METHOD_LABELS


def arguments():
    parser = argparse.ArgumentParser(prog="python -m tiecount", description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    doctor = commands.add_parser(
        "check", help="Verify the included index and optional parameter hashes"
    )
    doctor.add_argument("--models", type=Path)
    for name, help_text in [
        ("plan", "Inspect coverage and missing input bytes without downloading"),
        ("run", "Measure pairs and create an offline review folder"),
    ]:
        p = commands.add_parser(name, help=help_text)
        p.add_argument("pairs", type=Path, help="CSV ax,ay,az,bx,by,bz or NPZ with a and b")
        p.add_argument(
            "--frame",
            choices=["l2", "l0"],
            default="l2",
            help="Input coordinates in L2 (9.6 um) or native L0 (2.4 um)",
        )
        loc = p.add_mutually_exclusive_group(required=True)
        loc.add_argument(
            "--project", type=Path, help=argparse.SUPPRESS
        )
        loc.add_argument(
            "--release",
            type=Path,
            help="Local spiral release containing lasagna_inputs/ and winding_inference/",
        )
        loc.add_argument(
            "--cache",
            type=Path,
            help="Dedicated range cache. Local reads only unless --fetch is supplied",
        )
        if name == "run":
            p.add_argument(
                "--out", type=Path, required=True, help="New directory, never overwritten"
            )
            p.add_argument(
                "--fetch",
                action="store_true",
                help="Opt in to bounded HTTPS downloads with --cache",
            )
            p.add_argument(
                "--max-mib",
                type=int,
                default=64,
                help="Limit successful response bodies for this call (default 64 MiB)",
            )
            p.add_argument(
                "--verify-full",
                action="store_true",
                help="Stream SHA-256 over all selected monolithic release objects, including large channels",
            )
            p.add_argument(
                "--models",
                type=Path,
                help="Optional JSON parameter directory for quality scores and joint inference",
            )
            p.add_argument(
                "--wsm", type=Path, help="Existing row-matched v3 NPZ from the pinned adapter"
            )
            p.add_argument(
                "--method",
                choices=tuple(METHOD_LABELS),
                help="Primary review method, defaults to bridge_v3 with WSM or bridge otherwise",
            )
            p.add_argument(
                "--threshold",
                type=float,
                default=0.99,
                help="Review-first cutoff, never automatic acceptance",
            )
            p.add_argument(
                "--batch", type=int, default=256, help="CPU measurement batch size, from 1 to 2048"
            )
            p.add_argument(
                "--no-html", action="store_true", help="Export CSV, NPZ and receipts only"
            )
    approve = commands.add_parser(
        "export",
        help="Write explicitly accepted rows as relative Volume Cartographer point collections",
    )
    approve.add_argument("run", type=Path, help="Unmodified output directory")
    approve.add_argument(
        "decisions", type=Path, help="CSV from review.html or edited decisions-template.csv"
    )
    approve.add_argument("--out", type=Path, required=True, help="New JSON file, never overwritten")
    approve.add_argument(
        "--frame",
        choices=["l2", "l0"],
        default="l2",
        help="Output coordinates, independent of the input frame",
    )
    return parser


def execute(args):
    if args.action == "check":
        catalog = Catalog()
        models = read_parameters(args.models, dense=True)
        print(f"TieCount {__version__} · NumPy {np.__version__} · SciPy {scipy.__version__}")
        print(
            f"Verified {len(catalog.spans):,} crossing block descriptors, {len(catalog.brick_digests):,} reference block hashes, {len(models)} parameter files."
        )
        return
    if args.action == "export":
        count = export_reviewed(args.run, args.decisions, args.out, args.frame)
        print(f"Wrote {count} reviewed relative collections in {args.frame.upper()} XYZ.")
        return
    source = next(k for k in ("cache", "project", "release") if getattr(args, k) is not None)
    folder = getattr(args, source)
    pairs = read_pairs(args.pairs, args.frame)
    if args.action == "plan":
        with Store(folder, source) as store:
            p = store.plan(pairs.a, pairs.b)
        print(json.dumps(p, indent=2))
        qualifier = "up to " if p["field_upper_bound"] else ""
        print(
            f"Missing {qualifier}{p['missing_bytes'] / 2**20:.2f} MiB in {qualifier}{p['missing_requests']:,} HTTPS requests. No network calls made.",
            file=sys.stderr,
        )
        return
    if args.out.exists() or args.out.is_symlink():
        raise FileExistsError("Choose a new --out directory")
    if not 0 <= args.threshold <= 1:
        raise ValueError("The review threshold must be between 0 and 1")
    if args.wsm and not args.models:
        raise ValueError("--wsm requires --models")
    primary = args.method or ("bridge_v3" if args.wsm else "bridge")
    if primary == "bridge_full" and not args.models:
        raise ValueError("bridge_full requires --models")
    if primary not in {"bridge", "bridge_full"} and not args.wsm:
        raise ValueError("The selected review method requires --wsm")

    def report(done, total):
        if done == total or done % 2048 == 0:
            print(f"Measured {done:,} / {total:,} pairs", file=sys.stderr)

    start = time.monotonic()
    with Store(
        folder, source, fetch=args.fetch, max_mib=args.max_mib, verify_full=args.verify_full
    ) as store:
        if args.fetch:
            plan = store.plan(pairs.a, pairs.b)
            print(
                f"Missing at most {plan['missing_bytes'] / 2**20:.2f} MiB. Download limit {args.max_mib} MiB.",
                file=sys.stderr,
                flush=True,
            )
        data, record = predict(
            pairs, store, models=args.models, wsm=args.wsm, batch=args.batch, progress=report
        )
    record.update(
        input_frame=args.frame,
        input_sha256=file_hash(args.pairs),
        version=__version__,
        software=dict(
            numpy=np.__version__, scipy=scipy.__version__, python=platform.python_version()
        ),
        batch=args.batch,
        measurement_seconds=round(time.monotonic() - start, 4),
    )
    log = write_results(
        args.out, pairs, data, record, primary, args.threshold, html=not args.no_html
    )
    print(
        f"{METHOD_LABELS[primary]} · {log['review']['supported']:,} / {len(pairs):,} supported · {log['review']['suggested']:,} flagged for review"
    )
    print("Open", args.out / ("predictions.csv" if args.no_html else "review.html"))


def main(argv=None):
    parser = arguments()
    try:
        execute(parser.parse_args(argv))
    except (ValueError, KeyError, OSError) as exc:
        parser.exit(2, "TieCount · " + str(exc) + "\n")


if __name__ == "__main__":
    main()
