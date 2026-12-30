"""The link files, their check against the hand marks, the patch list and the demo. Offline."""

# ruff: noqa: E402
from __future__ import annotations

import csv
import gzip
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "links"), str(ROOT / "examples")]
import check_links
import demo
from patchties import fetch

LINKS = ROOT / "links"
WHOLE = LINKS / "whole_scroll"


class HandMarks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.marks = check_links.read_marks(LINKS / "marks_on_patches.csv")

    def text(self, *paths):
        number, points, _ = check_links.read_links(paths)
        rows = check_links.compare(number, points, self.marks)
        return {k: check_links.share([r for r in v if r[0] not in self.marks[3]])
                for k, v in rows.items()}  # fmt: skip

    def test_table_of_marks(self):
        place, on, _, trained = self.marks
        self.assertEqual((len(place), len(on), len(trained)), (2173, 1506, 38))

    def test_published_shares(self):
        one = self.text(LINKS / "paris4_z8500-9000.csv")
        self.assertEqual(one["direct"], "268 of 268 = 100.0 % (41 groups)")
        self.assertEqual(one["near"], "35 of 35 = 100.0 % (15 groups)")
        self.assertEqual(one["chain"], "734 of 766 = 95.8 % (91.9 to 98.2, 61 groups)")
        whole = self.text(WHOLE / "paris4_all_windows.csv.gz")
        self.assertEqual(whole["direct"], "2,321 of 2,371 = 97.9 % (96.8 to 99.0, 188 groups)")
        self.assertEqual(whole["near"], "561 of 565 = 99.3 % (98.4 to 100.0, 138 groups)")
        self.assertEqual(whole["chain"], "3,571 of 3,980 = 89.7 % (86.1 to 92.6, 194 groups)")
        self.assertEqual(whole["same"], "1,125 of 1,128 = 99.7 % (99.3 to 100.0, 55 groups)")

    def test_a_wrong_link_is_found(self):
        number, points, _ = check_links.read_links([LINKS / "paris4_z8500-9000.csv"])
        shifted = {k: {n + 1 for n in v} for k, v in number.items()}
        rows = check_links.compare(shifted, points, self.marks)["direct"]
        self.assertFalse(any(ok for _, ok in rows))


class WholeScroll(unittest.TestCase):
    def test_csv_and_json_hold_the_same_links(self):
        rows = check_links.read(WHOLE / "paris4_all_windows.csv.gz")
        doc = json.loads(gzip.decompress((WHOLE / "paris4_all_windows.json.gz").read_bytes()))
        groups = list(doc["collections"].values())
        self.assertEqual((len(rows), len(groups)), (122423, 122423))
        points = [k for c in groups for k in c["points"]]
        self.assertEqual(len(set(points)), 2 * len(rows))
        for r, c in zip(rows, groups, strict=True):
            a, b = ([float(r[q + k]) for k in "xyz"] for q in "ab")
            n = int(r["steps"])
            p, q = c["points"].values()
            self.assertEqual((p["p"], q["p"]), (a, b) if n > 0 else (b, a))
            self.assertEqual((p["wind_a"], q["wind_a"]), (0, abs(n)))
            names = (r["patch_" + k].removesuffix(".tifxyz") for k in "ab")
            self.assertEqual(c["name"], "between_surfaces__" + "__".join(names))


class PatchList(unittest.TestCase):
    def test_every_linked_patch_of_the_window_is_listed(self):
        self.assertEqual(len(fetch.listed()), 22563)
        window = {r["name"] for r in fetch.listed((8500, 9000))}
        self.assertEqual(len(window), 1959)
        rows = check_links.read(LINKS / "paris4_z8500-9000.csv")
        self.assertLessEqual({r["patch_" + q] for r in rows for q in "ab"}, window)

    def test_fetch_checks_the_content(self):
        files = {n: n.encode() for n in fetch.FILES}
        code = hashlib.sha256(b"".join(files.values())).hexdigest()[:16]
        row = dict(name="P", z_low="1", z_high="2", mask="0", bytes="9", sha256_start=code)
        with (
            tempfile.TemporaryDirectory() as t,
            mock.patch.object(fetch, "listed", lambda window: [row]),
            mock.patch.object(fetch.Client, "get", lambda self, key: files[key.split("/")[-1]]),
        ):
            quiet = dict(say=lambda *text: None)
            self.assertEqual(fetch.patches((1, 2), t, **quiet), 1)
            self.assertEqual((Path(t) / "P/x.tif").read_bytes(), b"x.tif")
            (Path(t) / "P/x.tif").unlink()
            files["x.tif"] = b"other"
            with self.assertRaisesRegex(ValueError, "Unexpected content"):
                fetch.patches((1, 2), t, **quiet)


class Demo(unittest.TestCase):
    def test_list_of_downloads(self):
        listed = json.loads((ROOT / "examples/demo.json").read_text())
        self.assertEqual(len(listed["patches"]), 4 * 14)
        names = {e["path"].split("/")[1] for e in listed["patches"]}
        self.assertLessEqual(names, {r["name"] for r in fetch.listed(demo.WINDOW)})
        self.assertEqual(len(demo.released(names)), 9)

    def test_comparison(self):
        old = list(csv.DictReader(io.StringIO((LINKS / "paris4_z8500-9000.csv").read_text())))[:3]
        self.assertEqual(demo.compare(old, old), ([True] * 3, 0))
        other = [dict(old[0], steps="5"), old[1]]
        self.assertEqual(demo.compare(other, old), ([False, True], 1))

    def test_a_tilted_sheet_is_cut_along_a_line(self):
        i, j = np.indices((6, 5), dtype=float)
        grid = np.stack([100 + 10 * j, 200 + 3 * i, 50 + 10 * i], axis=-1)
        lines = demo.cut(grid, 75)
        self.assertEqual(len(lines), 8)
        np.testing.assert_allclose(lines[..., 1], 207.5)
        self.assertEqual((lines[..., 0].min(), lines[..., 0].max()), (100, 140))


if __name__ == "__main__":
    unittest.main()
