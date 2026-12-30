"""Recreate the synthetic practice page. No upstream data, labels or downloads."""

# ruff: noqa: E402
from __future__ import annotations

import argparse
from pathlib import Path
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "handoff"), str(ROOT / "tests")]
from contract import load_kit, stage, write_obj
import fixture


def build(kit, out):
    with tempfile.TemporaryDirectory() as temporary, stage(out) as stage_dir:
        path = Path(temporary) / "synthetic"
        fixture.registered(path, kit)
        _, doc, _ = fixture.authorized(path, kit)
        write_obj(stage_dir / "synthetic-named.json", doc)
        shutil.copyfile(path / "queue/review.html", stage_dir / "Practice-review.html")
        shutil.copyfile(path / "source.csv", stage_dir / "vertices.csv")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--kit", type=Path, default=ROOT)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    build(load_kit(args.kit), args.out)
    print(
        "Created practice HTML, synthetic input columns and a synthetic output. Never import the example."
    )
