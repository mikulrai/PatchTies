"""fit/score.py must print the published comparison when it gets the published results as runs."""

from __future__ import annotations

import contextlib
import csv
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "fit"))
import score  # noqa: E402


def rows(name):
    with (ROOT / "results" / name).open(newline="") as f:
        return list(csv.DictReader(f))


def write(path, head, table):
    with path.open("w", newline="") as f:
        csv.writer(f).writerows([head, *table])


class Score(unittest.TestCase):
    def test_published_table(self):
        with tempfile.TemporaryDirectory() as tmp:
            runs = []
            for seed in (101, 211):
                for arm in ("links", "none"):
                    k = f"{arm}_{seed}"
                    run = Path(tmp) / k
                    run.mkdir()
                    runs.append(str(run))
                    write(run / "pairs.csv", ["group", "marked_turns", "fitted_turns"],
                          [(r["group"], r["marked_turns"], r[k]) for r in rows("pairs.csv")])  # fmt: skip
                    write(run / "held_out_patches.csv", ["patch", "area", "satisfied"],
                          [(r["patch"], r["area"], r[k]) for r in rows("held_out_patches.csv")])  # fmt: skip
                    write(run / "fibre_traces.csv", ["trace", "points", "steps", "satisfied", "jumps"],
                          [(r["trace"], r["points"], r["steps"], r["right_" + k], r["jumps_" + k])
                           for r in rows("fibre_traces.csv")])  # fmt: skip
                    (run / "run.json").write_text(json.dumps(dict(
                        window=[8500, 9000], seed=seed, steps=30000, inputs=dict(links={}),
                        log=[dict(loss=0)], training_seconds=0, device="published")))  # fmt: skip
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                score.main(runs)
        text = " ".join(out.getvalue().split())
        for part in ("1,034 83.12 %", "937 75.32 %", "1,038 83.44 %", "945 75.96 %",
                     "+7.64 points, 95 % +4.19 to +12.22 (up 15, down 3, same 6)",
                     "+4.43 points, 95 % -2.83 to +9.27", "+2.40 points, 95 % -4.42 to +9.72"):  # fmt: skip
            self.assertIn(part, text)


if __name__ == "__main__":
    unittest.main()
