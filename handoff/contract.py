"""Pinned interfaces and staging. No remote access and no existing database argument."""

from __future__ import annotations

from contextlib import contextmanager
import csv
import hashlib
import json
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
FRAME = "20260411134726-spiral-dataset-20261019084150"
ORIGIN = "20260411134726"
PIN = "4019ba25592d295f75a5dea3809ed6f52bd1d5ce0e5d272b409da2e0d8805951"
VERTEX_COLUMNS = ("patch_a", "i_a", "j_a", "patch_b", "i_b", "j_b")
COORDS = ("ax", "ay", "az", "bx", "by", "bz")
DECISIONS = ("row", "decision", "steps", "run_sha256")


class Stop(ValueError):
    """An input or native readback failed a required check."""


def need(condition, reason):
    if not condition:
        raise Stop(reason)


def strict(pairs):
    obj = dict(pairs)
    need(len(obj) == len(pairs), "A JSON key was repeated")
    return obj


def parse(data):
    def reject(text):
        raise Stop("Invalid JSON number " + text)

    return json.loads(data, object_pairs_hook=strict, parse_constant=reject)


def read_obj(path):
    return parse(path.read_bytes())


def encode(data):
    return json.dumps(
        data, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    ).encode()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def write_obj(path, obj):
    with path.open("x", encoding="utf-8") as out:
        json.dump(obj, out, ensure_ascii=False, allow_nan=False, indent=2)
        out.write("\n")


def write_csv(path, names, rows):
    with path.open("x", encoding="utf-8", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=names)
        writer.writeheader()
        writer.writerows(rows)


def read_csv(path, header):
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        need(
            tuple(reader.fieldnames or []) == header,
            "Expected these exact columns in order: " + ",".join(header),
        )
        records = list(reader)
    need(records, "Empty input table")
    for n, r in enumerate(records):
        need(None not in r and None not in r.values(), f"Malformed CSV row {n}")
    return records


@contextmanager
def stage(out):
    """A failed operation publishes no final directory or partial candidate JSON."""
    out = Path(out)
    need(not out.exists() and not out.is_symlink(), "Use a new output directory")
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".handoff-", dir=out.parent) as temp:
        target = Path(temp) / "output"
        target.mkdir(mode=0o700)
        yield target
        need(not out.exists() and not out.is_symlink(), "Output appeared during validation")
        target.rename(out)


def pins():
    raw = (ROOT / "data.json").read_bytes()
    need(sha(raw) == PIN, "Changed source pins")
    return parse(raw)


def load_kit(folder):
    """Import the supplied TieCount source tree after reading its shipped manifest."""
    folder = Path(folder).resolve(strict=True)
    sums = (folder / "tiecount.sha256").read_bytes()
    need(sha(sums) == pins()["tiecount_manifest"], "The tiecount folder differs from the tested one")
    checked = 0
    for line in sums.decode().splitlines():
        expected, name = line.split("  ", 1)
        if not name.startswith("tiecount/"):
            continue
        path = folder / name
        need(
            path.resolve().is_relative_to(folder) and digest(path) == expected,
            f"Changed TieCount file {name}",
        )
        checked += 1
    need(checked > 10, "Incomplete TieCount source list")
    sys.path.insert(0, str(folder))
    from tiecount import output

    need(
        Path(output.__file__).resolve() == (folder / "tiecount/output.py").resolve(),
        "Different TieCount module already imported",
    )
    return output


def load_native(villa, build):
    """Load the binding first on macOS so its OpenMP runtime is selected before Torch."""
    villa = Path(villa).resolve(strict=True)
    build = Path(build).resolve(strict=True)
    for key, expected in pins()["source_sha256"].items():
        need(digest(villa / key) == expected, "Unexpected VILLA revision for " + key)
    binary = build / "bin/vc_object_ingest"
    need(binary.is_file(), "No bin/vc_object_ingest under --build")
    sys.path[:0] = [str(build / "python"), str(villa / "spiral-fitting")]
    import vc_object_store

    need(
        Path(vc_object_store.__file__).resolve().is_relative_to(build / "python"),
        "Wrong native binding directory",
    )
    import torch

    torch.set_num_threads(1)
    import object_store_inputs as osi
    from config import Config

    need(
        Path(osi.__file__).resolve() == (villa / "spiral-fitting/object_store_inputs.py").resolve(),
        "Wrong fitter module",
    )
    return vc_object_store.ObjectStore, osi, Config, binary
