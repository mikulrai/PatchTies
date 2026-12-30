"""Explicit approval is required and verified against saved measurements."""

from __future__ import annotations

import csv
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np

from tiecount import Pairs
from tiecount.output import collections, export_reviewed, write_results


class Review(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.run = self.root / "example"
        self.file = self.root / "decisions.csv"
        self.vc = self.root / "relative.json"
        self.p = Pairs.from_arrays(
            [[30, 50, 50], [80, 50, 50], [20, 50, 70], [30, 50, 50]],
            [[80, 50, 50], [30, 50, 50], [72, 50, 70], [32, 50, 50]],
            ["=2+2", "</script><x-fixture>", "unknown", "same-turn"],
        )
        data = dict(
            a=self.p.a,
            b=self.p.b,
            raw_bridge=np.array([2.04, -2.04, 0.0, 0.1]),
            steps_bridge=np.array([2, -2, 0, 0]),
            valid_bridge=np.array([True, True, False, True]),
            rank_bridge=np.array([0.999, 0.999, -np.inf, 0.997]),
        )
        for key in [
            "distance",
            "gradient",
            "profile",
            "profile_mad",
            "normal_coverage",
            "axis_strength",
            "ray_distance",
            "ray_support",
            "alignment",
            "radial_delta",
        ]:
            data[key] = np.ones(4)
        self.data = data
        self.record = write_results(self.run, self.p, data, {}, "bridge")
        with (self.run / "decisions-template.csv").open() as src:
            self.rows = list(csv.reader(src))

    def submit(self, frame="l2"):
        with self.file.open("w", newline="") as dst:
            csv.writer(dst).writerows(self.rows)
        return export_reviewed(self.run, self.file, self.vc, frame)

    def test_display_and_escaping(self):
        self.assertEqual(self.record["review"]["suggested"], 2)
        self.assertEqual(self.record["review"]["supported"], 3)
        html = (self.run / "review.html").read_text()
        self.assertNotIn("<x-fixture>", html)
        self.assertNotIn("<script src=", html)
        with (self.run / "predictions.csv").open() as src:
            records = list(csv.DictReader(src))
        self.assertEqual(records[0]["id"], "'=2+2")
        self.assertEqual(records[2]["steps"], "")
        self.assertEqual(records[2]["supported"], "False")
        self.assertEqual(records[3]["steps"], "0")

    def test_no_auto_keep(self):
        with self.assertRaisesRegex(ValueError, "explicit keep"):
            self.submit()
        self.assertFalse(self.vc.exists())
        self.rows[3][1] = "keep"
        with self.assertRaisesRegex(ValueError, "unsupported"):
            self.submit()
        self.assertFalse(self.vc.exists())

    def test_canonical_reversal_and_scaling(self):
        self.rows[1][1] = self.rows[2][1] = "keep"
        self.rows[4][1] = "drop"
        self.assertEqual(self.submit("l0"), 1)
        vc = json.loads(self.vc.read_text())
        self.assertEqual(vc["vc_pointcollections_json_version"], "1")
        group = next(iter(vc["collections"].values()))
        self.assertFalse(group["winding_is_absolute"])
        self.assertEqual(
            list(group["points"].values()),
            [dict(p=[120.0, 200.0, 200.0], wind_a=0.0), dict(p=[320.0, 200.0, 200.0], wind_a=2.0)],
        )
        with self.assertRaises(FileExistsError):
            self.submit("l0")

    def test_same_turn_and_reversed_negative(self):
        self.rows[2][1] = "keep"
        self.rows[4][1] = "keep"
        self.assertEqual(self.submit(), 2)
        doc = json.loads(self.vc.read_text())
        p, q = [list(item["points"].values()) for item in doc["collections"].values()]
        self.assertEqual([v["wind_a"] for v in p], [0.0, 2.0])
        self.assertEqual([v["p"][0] for v in p], [30.0, 80.0])
        self.assertEqual([v["wind_a"] for v in q], [0.0, 0.0])

    def test_conflicting_or_repeated(self):
        with self.assertRaisesRegex(ValueError, "Conflicting"):
            collections(self.p, [1, 1, 0, 0], [0, 1], 1)
        self.rows[1][1] = "keep"
        self.rows.append(self.rows[1])
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            self.submit()

    def test_binding_and_decision_integrity(self):
        self.rows[1][1] = "keep"
        for col, value in [(0, "-1"), (1, "accept"), (2, "99"), (3, "x")]:
            before = self.rows[1][col]
            self.rows[1][col] = value
            with self.assertRaises(ValueError):
                self.submit()
            self.rows[1][col] = before
        (self.run / "predictions.npz").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "changed"):
            self.submit()

    def test_unranked_and_overwrite(self):
        with self.assertRaises(FileExistsError):
            write_results(self.run, self.p, self.data, {}, "bridge")
        self.data["rank_bridge"][:] = np.nan
        rec = write_results(self.root / "fresh", self.p, self.data, {}, "bridge", 0, html=False)
        self.assertEqual(rec["review"]["suggested"], 0)
        self.assertFalse((self.root / "fresh/review.html").exists())


if __name__ == "__main__":
    unittest.main()
