"""Create a local WSM runtime from a verified VILLA checkout. No network."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

COMMIT = "521da2e0150349d3cbff46c549b5cec9ed479a37"
BASE = Path(__file__).resolve().parent
MANIFEST = "50794df3fcf0682734c8b683c07f4d9f6ef3da160ada126c8f4edfbc978d7f92"
NOTICES = "41f2b0b5a7ca9848f27c26976e3952ba195bcee0964224d3f58f47d5b77b2a09"
ADAPTER = "f61191ff35cad27dadbe66c03c312ddd78b8731442269f4ac7a587740ae58d57"
PATCHED = "7e29a05061373b4e813b38b729f1f45a6619e3ec945b735b4de3cc7e17f9c714"
NORM = "d56ce8b3598086ee6c2671b0b0fdf0fa62ae2ab152a6eab4227f675f302adfa9"


def verify(blob, expected, name):
    if hashlib.sha256(blob).hexdigest() != expected:
        raise ValueError("SHA-256 mismatch for " + name)
    return blob


def read_local(root, source):
    path = root / source
    if path.is_file():
        return path.read_bytes()
    try:
        return subprocess.check_output(
            ["git", "--no-lazy-fetch", "-C", str(root), "show", COMMIT + ":" + source],
            stderr=subprocess.PIPE,
        )
    except (OSError, subprocess.CalledProcessError) as exc:
        raise ValueError(f"Supply the local VILLA tree at {COMMIT}. Missing {source}") from exc


def prepare(root, out):
    if out.exists() or out.is_symlink():
        raise FileExistsError("Choose an empty, new runtime directory")
    manifest = json.loads(verify((BASE / "vendor-src.json").read_bytes(), MANIFEST, "manifest"))
    notices = json.loads(verify((BASE / "notice-src.json").read_bytes(), NOTICES, "notices"))
    verify((BASE / "wsm.py").read_bytes(), ADAPTER, "wsm.py")
    verify((BASE / "wsm_norm.py").read_bytes(), NORM, "wsm_norm.py")
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        runtime = Path(tmp) / "runtime"
        vendor = runtime / "vendor"
        for source, expected in manifest.items():
            b = verify(read_local(root, source), expected, source)
            rel = source.removeprefix("dinovol/").removeprefix("vesuvius/src/")
            if source.endswith("/atlas_surface/model.py"):
                old = b"from vc_reader import transforms as vc_transforms"
                b = b.replace(old, b"import wsm_norm as vc_transforms")
                verify(b, PATCHED, "model.py with the local z-score import")
            compile(b, source, "exec")
            dest = vendor / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(b)
            parent = dest.parent
            while parent != vendor:
                (parent / "__init__.py").touch()
                parent = parent.parent
        for source, expected in notices.items():
            dest = runtime / "notices" / source
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(verify(read_local(root, source), expected, source))
        for name in (
            "wsm.py",
            "wsm_norm.py",
            "tiles.py",
            "sources.py",
            "pair_io.py",
            "vendor-src.json",
            "notice-src.json",
            "README.md",
        ):
            shutil.copyfile(BASE / name, runtime / name)
        runtime.rename(out)
    print(
        f"Staged {len(manifest)} SHA-verified sources and {len(notices)} notices in {out}."
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--villa", type=Path, required=True, help="Local checkout of ScrollPrize/villa at " + COMMIT
    )
    p.add_argument(
        "--out", type=Path, required=True, help="New working directory outside the repository"
    )
    args = p.parse_args()
    try:
        prepare(args.villa, args.out)
    except (OSError, ValueError) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    main()
