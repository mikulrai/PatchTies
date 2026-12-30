"""Make winding links for one height window of PHercParis4, from verified patches.

  python -m patchties patches --window 8500 9000 --out PATCHES
  python -m patchties make --patches PATCHES --window 8500 9000 --cache CACHE --fetch --out OUT
  python -m patchties json LINKS.csv --out LINKS.json
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
import sys
import uuid

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from patchties import choose, fetch, grids, propose  # noqa: E402
from tiecount import Pairs, Store, predict  # noqa: E402
from tiecount.catalog import checked_bytes  # noqa: E402
from tiecount.download import atomic_bytes  # noqa: E402
from tiecount.output import collections  # noqa: E402

COLUMNS = (
    "row ax ay az bx by bz steps signed quality supported "
    "patch_a i_a j_a patch_b i_b j_b comp_a comp_b offset"
).split()


def say(*text):
    print(*text, file=sys.stderr, flush=True)


def axis_points(store):
    """The scroll axis of the release, fetched first if the cache is new."""
    path, meta = store.fixed_path("axis"), store.catalog.objects["axis"]
    if not path.is_file() and store.fetcher:
        atomic_bytes(path, store.fetcher.get(meta))
    return json.loads(checked_bytes(path, meta["sha256"]))["control_points"]


def table(pairs, names, data):
    """One row per measured pair. `offset` is what the pair says about its two patches."""
    offset = data["steps_bridge"] - np.rint(pairs["b_phase"] - pairs["a_phase"]).astype(int)
    ok = data["valid_bridge"]
    rows = []
    for i in range(len(pairs["a"])):
        values = [
            i, *pairs["a"][i], *pairs["b"][i], int(data["steps_bridge"][i]),
            data["raw_bridge"][i], data["rank_bridge"][i] if ok[i] else 0.0, int(ok[i]),
            names[int(pairs["a_patch"][i])], *map(int, pairs["a_ij"][i]),
            names[int(pairs["b_patch"][i])], *map(int, pairs["b_ij"][i]),
            int(pairs["a_comp"][i]), int(pairs["b_comp"][i]), int(offset[i]),
        ]  # fmt: skip
        rows.append(dict(zip(COLUMNS, values, strict=True)))
    return rows


def write_csv(path, rows):
    with path.open("x", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def document(rows):
    """VC point collections, version 1: two points per link, windings 0 and n, inner point first.

    The collection name `between_surfaces__A__B` tells villa which two patches are meant.
    """
    pairs = Pairs.from_arrays(
        np.array([[float(r["a" + q]) for q in "xyz"] for r in rows]),
        np.array([[float(r["b" + q]) for q in "xyz"] for r in rows]),
    )
    doc = collections(pairs, [int(r["steps"]) for r in rows], range(len(rows)), 1)
    source = list(doc["collections"].values())
    if len(source) != len(rows):
        raise ValueError("The same link is listed twice")
    out = {}
    for row, c in zip(rows, source, strict=True):
        slot = uuid.UUID(c["uuid"]).int % 250_000_000
        while str(1_200_000_000 + slot) in out:  # a large window can hit the same slot twice
            slot = (slot + 1) % 250_000_000
        cid, start = str(1_200_000_000 + slot), 1_600_000_000 + 2 * slot
        c["points"] = {str(start + n): p for n, p in enumerate(c["points"].values())}
        a, b = (row["patch_" + q].removesuffix(".tifxyz") for q in "ab")
        c["name"] = f"between_surfaces__{a}__{b}"
        c["color"] = [0.92, 0.58, 0.10]
        out[cid] = c
    doc["collections"] = out
    return doc


def make(args):
    source = "cache" if args.cache else "release" if args.release else "project"
    args.out.mkdir(parents=True)
    with Store(
        args.cache or args.release or args.project, source, fetch=args.fetch, max_mib=args.max_mib
    ) as store:
        control = axis_points(store)
        data, names = grids.load(
            args.patches, args.window, control, args.hold_out,
            progress=lambda n: say("read", n, "patches"),
        )  # fmt: skip
        say(f"{len(names):,} patches, {len(data['x']):,} vertices in the window")
        pairs = propose.propose(data, max_links=args.max_links)
        if pairs is None:
            raise ValueError("No two patches face each other in this window")
        say(f"{len(pairs['a']):,} point pairs proposed")
        answer, _ = predict(
            Pairs.from_arrays(pairs["a"], pairs["b"]), store, models=ROOT / "parameters"
        )
        if store.fetcher:
            say(f"{store.fetcher.bytes / 1e6:,.1f} MB downloaded")
    rows = table(pairs, names, answer)
    kept, counts = choose.resolve(rows)
    write_csv(args.out / "measured.csv", rows)
    if not kept:
        raise ValueError(f"No link passed the checks, see measured.csv. Pairs of patches: {counts}")
    write_csv(args.out / "links.csv", kept)
    (args.out / "links.json").write_text(json.dumps(document(kept), indent=1) + "\n")
    summary = dict(
        window=args.window, patches=len(names), proposed=len(rows), links=len(kept),
        pairs_of_patches=counts,
    )  # fmt: skip
    (args.out / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    print(json.dumps(summary))


def main(argv=None):
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    commands = p.add_subparsers(dest="action", required=True)
    m = commands.add_parser("make", help="patches in, links out")
    m.add_argument("--patches", type=Path, required=True,
                   help="folder of tifxyz patches, or of patches-*.zip files")  # fmt: skip
    m.add_argument("--window", type=int, nargs=2, required=True, metavar=("START", "STOP"),
                   help="heights in 9.6 um voxels")  # fmt: skip
    src = m.add_mutually_exclusive_group(required=True)
    src.add_argument("--cache", type=Path, help="folder for the blocks of the public release")
    src.add_argument("--release", type=Path, help="local copy of the October 2026 spiral release")
    src.add_argument("--project", type=Path, help=argparse.SUPPRESS)
    m.add_argument("--fetch", action="store_true", help="allow downloads into --cache")
    m.add_argument("--max-mib", type=int, default=64, help="download limit (default 64)")
    m.add_argument("--max-links", type=int, default=300000, help="most pairs to measure")
    m.add_argument("--hold-out", type=int, nargs=2, metavar=("FOLD", "FOLDS"),
                   help="leave out one fold of the patches; the fits used 0 5")  # fmt: skip
    m.add_argument("--out", type=Path, required=True, help="new folder")
    g = commands.add_parser("patches", help="download the verified patches of a window")
    g.add_argument("--window", type=int, nargs=2, required=True, metavar=("START", "STOP"),
                   help="heights in 9.6 um voxels")  # fmt: skip
    g.add_argument("--out", type=Path, required=True, help="folder, filled up if it exists")
    j = commands.add_parser("json", help="turn a links CSV into VC point collections")
    j.add_argument("links", type=Path)
    j.add_argument("--out", type=Path, required=True)
    args = p.parse_args(argv)
    try:
        if args.action == "make":
            make(args)
        elif args.action == "patches":
            print(f"{fetch.patches(args.window, args.out, say=say):,} patches in {args.out}")
        else:
            with args.links.open(newline="") as f:
                rows = list(csv.DictReader(f))
            with args.out.open("x") as f:
                f.write(json.dumps(document(rows), indent=1) + "\n")
            print(f"{len(rows):,} links")
    except (OSError, ValueError, KeyError) as exc:
        p.exit(2, f"patchties: {exc}\n")


if __name__ == "__main__":
    main()
