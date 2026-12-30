"""Create a practice-only review page for the constructed example coordinates."""

# ruff: noqa: E402
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tiecount import read_pairs
from tiecount.catalog import file_hash
from tiecount.output import row_data, html_review


def preview(run, dest):
    pairs = read_pairs(ROOT / "examples/pairs.csv")
    if pairs.digest != "9ab5a10b8f30c4d9a782f64538911abf4ee8411e4075de26113aa8841970fae0":
        raise ValueError("The example positions changed")
    record = json.loads((run / "run.json").read_text())
    meta = record["review"]
    if (
        meta["method"] != "bridge"
        or meta["order_sha256"] != pairs.digest
        or meta["threshold"] != 0.99
    ):
        raise ValueError("Use CPU TieCount with the default threshold on examples/pairs.csv")
    archive = run / "predictions.npz"
    if file_hash(archive) != record["files"]["predictions.npz"]:
        raise ValueError("Changed predictions")
    with np.load(archive, allow_pickle=False) as src:
        data = {k: src[k] for k in src.files}
    np.testing.assert_array_equal(data["a"], pairs.a)
    np.testing.assert_array_equal(data["b"], pairs.b)
    np.testing.assert_array_equal(data["steps_bridge"], [-4, 4, -4, 0, 8, -1, 2, 6])
    # A separate binding keeps practice decisions out of a production export.
    meta["practice"] = True
    meta["run_sha256"] = hashlib.sha256(("practice:" + meta["run_sha256"]).encode()).hexdigest()
    text = html_review(meta, list(row_data(data, pairs, "bridge", 0.99)))
    with dest.open("x", encoding="utf-8") as f:
        f.write(text)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("run", type=Path)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    preview(args.run, args.out)
