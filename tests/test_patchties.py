"""Links from patches: angle lifting, proposals, voting and the export. Synthetic grids only,
except for the released link file, which is checked against its own CSV."""

# ruff: noqa: E402
from __future__ import annotations

import csv
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

import numpy as np
import tifffile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from patchties import __main__ as cli
from patchties import choose, grids, propose
from patchties.__main__ import document

CONTROL = [dict(x=4000, y=4000, z=0), dict(x=4000, y=4000, z=18000)]


def cylinder(radius, start, stop, rows=30, z0=8600):
    """A sheet wound around the axis, as an (rows, cols, 3) grid with about 10-voxel cells."""
    angle = np.arange(start, stop, 10 / radius)
    z = z0 + 10 * np.arange(rows, dtype=float)
    out = np.empty((rows, len(angle), 3), np.float32)
    out[..., 0] = 4000 + radius * np.cos(angle)
    out[..., 1] = 4000 + radius * np.sin(angle)
    out[..., 2] = z[:, None]
    return out


def save(folder, grid):
    folder.mkdir(parents=True)
    for k, name in enumerate("xyz"):
        tifffile.imwrite(folder / (name + ".tif"), grid[..., k])
    box = [grid.reshape(-1, 3).min(0).tolist(), grid.reshape(-1, 3).max(0).tolist()]
    (folder / "meta.json").write_text(json.dumps(dict(scale=[0.1, 0.1], bbox=box)))


def vote(row, a, b, offset, at, quality=0.995, steps=1):
    return dict(row=row, ax=at, ay=0, az=0, bx=at, by=20, bz=0, steps=steps, quality=quality,
                supported=1, patch_a=a, patch_b=b, comp_a=1, comp_b=1, offset=offset)  # fmt: skip


class Lift(unittest.TestCase):
    def test_angle_runs_on_through_the_branch_cut(self):
        g = cylinder(600, np.pi - 0.6, np.pi + 0.6)
        turns, part, bad = grids.lift(g, np.ones(g.shape[:2], bool), CONTROL)
        self.assertEqual(bad, 0)
        self.assertEqual(len(np.unique(part)), 1)
        self.assertAlmostEqual(float(np.ptp(turns)), 1.2 / (2 * np.pi), delta=0.005)

    def test_a_closed_ring_contradicts_itself(self):
        g = cylinder(600, 0, 2 * np.pi + 0.01)
        g[:, -1] = g[:, 0]
        turns, _, _ = grids.lift(g, np.ones(g.shape[:2], bool), CONTROL)
        self.assertAlmostEqual(float(turns[0, -1] - turns[0, 0]), 1.0, places=4)


class Grids(unittest.TestCase):
    def test_folder_window_and_hold_out(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            save(root / "inner", cylinder(600, 0.2, 0.9))
            save(root / "outer", cylinder(625, 0.2, 0.9))
            save(root / "elsewhere", cylinder(625, 0.2, 0.9, z0=12000))
            data, names = grids.load(root, (8500, 9000), CONTROL)
            self.assertEqual(sorted(names.values()), ["inner", "outer"])
            self.assertTrue(((data["x"][:, 2] >= 8500) & (data["x"][:, 2] < 9000)).all())
            fold = next(k for k in range(5) if grids.in_fold("inner", k, 5))
            _, rest = grids.load(root, (8500, 9000), CONTROL, (fold, 5))
            self.assertNotIn("inner", rest.values())

    def test_only_the_largest_part_is_kept_by_the_fit(self):
        g = cylinder(600, 0.2, 1.2)
        ok = np.ones(g.shape[:2], bool)
        ok[:, 20:23] = False
        kept = grids.kept_by_fit(g, ok, (8500, 9000))
        self.assertFalse(kept[:, :20].any())
        self.assertTrue(kept[5:20, 30:50].all())
        self.assertFalse(kept[0].any())

    def test_fine_mask(self):
        mask = np.full((8, 12), 255, np.uint8)
        mask[0, 0] = 0
        out = grids.full_cells(mask, (4, 6))
        self.assertFalse(out[0, 0])
        self.assertEqual(int(out.sum()), 23)
        with self.assertRaises(ValueError):
            grids.full_cells(mask, (5, 6))


class Propose(unittest.TestCase):
    def test_facing_sheets(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            save(root / "inner", cylinder(600, 0.2, 0.9))
            save(root / "outer", cylinder(625, 0.2, 0.9))
            data, _ = grids.load(root, (8500, 9000), CONTROL)
        p = propose.propose(data)
        self.assertTrue(0 < len(p["a"]) <= 8)
        self.assertTrue((p["a_patch"] != p["b_patch"]).all())
        d = np.linalg.norm(p["a"] - p["b"], axis=1)
        self.assertTrue(((d > 9) & (d <= 88)).all())


class Make(unittest.TestCase):
    def test_whole_command_with_a_stand_in_for_the_measurement(self):
        def measure(pairs, store, models):
            turns = np.sign(np.linalg.norm(pairs.b[:, :2] - 4000, axis=1)
                            - np.linalg.norm(pairs.a[:, :2] - 4000, axis=1)).astype(int)  # fmt: skip
            n = len(turns)
            return dict(steps_bridge=turns, raw_bridge=turns * 1.01, valid_bridge=np.ones(n, bool),
                        rank_bridge=np.full(n, 0.995)), {}  # fmt: skip

        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            save(root / "patches/inner.tifxyz", cylinder(600, 0.2, 0.9))
            save(root / "patches/outer.tifxyz", cylinder(625, 0.2, 0.9))
            with (
                mock.patch.object(cli, "axis_points", lambda store: CONTROL),
                mock.patch.object(cli, "predict", measure),
                mock.patch("sys.stdout", io.StringIO()),
                mock.patch("sys.stderr", io.StringIO()),
            ):
                cli.main(["make", "--patches", str(root / "patches"), "--window", "8500", "9000",
                          "--cache", str(root / "cache"), "--out", str(root / "out")])  # fmt: skip
            rows = list(csv.DictReader(io.StringIO((root / "out/links.csv").read_text())))
            doc = json.loads((root / "out/links.json").read_text())
            self.assertEqual(len(rows), 2)
            names = {c["name"] for c in doc["collections"].values()}
            self.assertEqual(names, {"between_surfaces__inner__outer"})
            for c in doc["collections"].values():
                a, b = c["points"].values()
                self.assertEqual((a["wind_a"], b["wind_a"]), (0.0, 1.0))
                self.assertLess(np.hypot(*(np.array(a["p"][:2]) - 4000)), 612)


class Choose(unittest.TestCase):
    def test_two_places_must_agree(self):
        one = [vote(0, "A", "B", 1, 0)]
        near = one + [vote(1, "A", "B", 1, 10)]
        apart = one + [vote(1, "A", "B", 1, 100)]
        split = apart + [vote(2, "A", "B", 2, 200), vote(3, "A", "B", 2, 300)]
        self.assertEqual([len(choose.resolve(r)[0]) for r in (one, near, apart, split)], [0, 0, 2, 0])

    def test_low_scores_are_not_used(self):
        rows = [vote(0, "A", "B", 1, 0, quality=0.95), vote(1, "A", "B", 1, 100, quality=0.95)]
        self.assertEqual(choose.resolve(rows)[0], [])

    def test_weakest_side_of_a_contradiction_is_dropped(self):
        rows = [vote(k, "A", "B", 1, 100 * k, 0.999) for k in range(2)]
        rows += [vote(2 + k, "B", "C", 1, 100 * k, 0.998) for k in range(2)]
        rows += [vote(4 + k, "A", "C", 3, 100 * k, 0.991, steps=3) for k in range(2)]
        kept, counts = choose.resolve(rows)
        self.assertEqual({r["patch_a"] + r["patch_b"] for r in kept}, {"AB", "BC"})
        self.assertEqual(counts["contradiction"], 1)

    def test_same_turn_links_guide_but_are_not_written(self):
        rows = [vote(k, "A", "B", 0, 100 * k, steps=0) for k in range(2)]
        kept, counts = choose.resolve(rows)
        self.assertEqual((kept, counts), ([], {"new": 1}))


class Document(unittest.TestCase):
    def test_two_links_with_the_same_slot_get_different_ids(self):
        point = dict(p=[0, 0, 0], wind_a=0)
        group = dict(uuid="00000000-0000-0000-0000-000000000007", points={"1": point, "2": point})
        fake = dict(collections={"a": group, "b": dict(group)})
        rows = [vote(0, "A.tifxyz", "B.tifxyz", 1, 0), vote(1, "C", "D", 1, 100)]
        rows = [{**r, "ay": 100, "az": 100, "by": 120, "bz": 100, "ax": 100, "bx": 100} for r in rows]
        with mock.patch.object(cli, "collections", lambda *args: fake):
            doc = document(rows)["collections"]
        self.assertEqual(list(doc), ["1200000007", "1200000008"])
        self.assertEqual([list(c["points"]) for c in doc.values()],
                         [["1600000014", "1600000015"], ["1600000016", "1600000017"]])  # fmt: skip
        self.assertEqual(doc["1200000007"]["name"], "between_surfaces__A__B")


class Released(unittest.TestCase):
    def test_csv_and_json_hold_the_same_links(self):
        rows = list(csv.DictReader(io.StringIO((ROOT / "links/paris4_z8500-9000.csv").read_text())))
        doc = json.loads((ROOT / "links/paris4_z8500-9000.json").read_text())
        self.assertEqual(len(rows), 2468)
        self.assertEqual(document(rows), doc)
        self.assertEqual(sum(len(c["points"]) for c in doc["collections"].values()), 4936)
        for row in rows:
            self.assertTrue(8500 <= float(row["az"]) < 9000 and 8500 <= float(row["bz"]) < 9000)
            self.assertFalse(grids.in_fold(row["patch_a"], 0, 5))
            self.assertFalse(grids.in_fold(row["patch_b"], 0, 5))


if __name__ == "__main__":
    unittest.main()
