"""Tests that use only simulated scores and synthetic grid geometry."""

# ruff: noqa: E402
from __future__ import annotations

import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "handoff"))
import numpy as np
import tifffile
import contract as c
import fixture
import queueio
import seams
import surfaces


KIT = c.ROOT.parent


class Fixtures(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.kit = c.load_kit(KIT)

    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name) / "case"
        self.request, self.pairs = fixture.registered(self.root, self.kit)
        self.q = self.root / "queue"
        self.first = self.root / "patches" / fixture.PATCHES[0]
        self.ballot = self.root / "demo-choices.csv"

    def accepted(self):
        return fixture.authorized(self.root, self.kit)

    def test_preserves_order_sign_and_study_identity(self):
        request, doc, anchors = self.accepted()
        self.assertEqual(request, self.request)
        self.assertEqual(doc["vc_pointcollections_json_version"], "1")
        self.assertEqual(len(doc["collections"]), 3)
        self.assertEqual([a["steps"] for a in anchors], [-1, -2, 3])
        groups = list(doc["collections"].values())
        self.assertEqual(groups[0]["name"], "between_surfaces__Demo-outer__Demo-middle")
        self.assertEqual([v["wind_a"] for v in groups[0]["points"].values()], [0.0, 1.0])
        self.assertEqual([v["p"][0] for v in groups[0]["points"].values()], [2045.0, 2085.0])
        self.assertFalse(any(g["winding_is_absolute"] for g in groups))
        self.assertEqual(
            self.kit.collections(self.pairs, [-1, -2, 3, 2, 0, 0], [0], 1)["collections"][
                "1200000000"
            ]["uuid"],
            anchors[0]["uuid"],
        )
        fixture.decide(self.root, [2])
        _, one, solo = self.accepted()
        self.assertEqual(solo[0], anchors[2])
        self.assertEqual(next(iter(one["collections"].values())), groups[2])

    def test_no_automatic_approval(self):
        fixture.decide(self.root, [])
        with self.assertRaisesRegex(ValueError, "explicit keep"):
            self.accepted()
        for i in [3, 4, 5]:
            fixture.decide(self.root, [0, i])
            with self.assertRaisesRegex(ValueError, "eligibility|unsupported"):
                self.accepted()

    def test_production_refuses_practice(self):
        with self.assertRaisesRegex(ValueError, "practice"):
            queueio.authorized(self.kit, self.q, self.root / "patches", self.ballot)

    def test_unbound_or_modified_decisions(self):
        rows = c.read_csv(self.ballot, c.DECISIONS)
        baseline = c.read_obj(self.q / "queue.json")["bridge_run_sha256"]
        for k, v in [
            ("run_sha256", baseline),
            ("steps", "5"),
            ("decision", "approved"),
            ("row", "1"),
        ]:
            old = rows[0][k]
            rows[0][k] = v
            self.ballot.unlink()
            c.write_csv(self.ballot, c.DECISIONS, rows)
            with self.assertRaises(ValueError):
                self.accepted()
            rows[0][k] = old
        self.ballot.unlink()
        c.write_csv(self.ballot, c.DECISIONS, rows[:-1])
        with self.assertRaisesRegex(ValueError, "full decision"):
            self.accepted()

    def test_source_change_even_without_vertex_change(self):
        leaf = self.first / "x.tif"
        point = tifffile.imread(leaf)
        point[9, 9] += 1
        tifffile.imwrite(leaf, point, metadata=None)
        with self.assertRaisesRegex(ValueError, "Source files"):
            self.accepted()

    def test_identical_coordinates_new_title_changes_binding(self):
        meta = self.first / "meta.json"
        value = c.read_obj(meta)
        value["name"] = "Revised-inner"
        meta.write_text(json.dumps(value))
        incoming, pairs = surfaces.bind(
            self.q / "vertices.csv", self.root / "patches", fixture.WINDOW
        )
        self.assertEqual(pairs.digest, self.pairs.digest)
        _, _, seal, _ = queueio.describe_review(self.kit, self.q, incoming, pairs, practice=True)
        self.assertNotEqual(
            seal["review_sha256"], c.read_obj(self.q / "queue.json")["review_sha256"]
        )
        with self.assertRaisesRegex(ValueError, "Source files"):
            self.accepted()

    def test_reversed_measurement_order_is_refused(self):
        # A matching row count cannot conceal a changed prediction order.
        from tiecount import Pairs

        other = Pairs.from_arrays(self.pairs.a[::-1], self.pairs.b[::-1])
        with self.assertRaisesRegex(ValueError, "order or coordinates"):
            queueio.read_measured(self.kit, self.q / "measurements", other, practice=True)

    def test_changed_measurement_or_page(self):
        page = self.q / "review.html"
        original = page.read_bytes()
        page.write_bytes(original + b" ")
        with self.assertRaisesRegex(ValueError, "page changed"):
            self.accepted()
        page.write_bytes(original)
        (self.q / "measurements/predictions.npz").write_bytes(b"foreign")
        with self.assertRaisesRegex(ValueError, "Changed TieCount predictions"):
            self.accepted()

    def test_doubled_mask_rejection(self):
        mask = np.full((22, 22), 255, np.uint8)
        mask[10, 11] = 254
        tifffile.imwrite(self.first / "mask.tif", mask, metadata=None)
        with self.assertRaisesRegex(ValueError, "masked"):
            self.accepted()

    def test_bad_frame_title_and_scale(self):
        path = self.first / "meta.json"
        before = c.read_obj(path)
        for change in [
            dict(scale=[1, -1]),
            dict(name="ambiguous__pair"),
            dict(name="Demo-outer"),
            dict(coordinates=dict(volume_uuid="other", scale_factor=1)),
        ]:
            path.write_text(json.dumps({**before, **change}))
            with self.assertRaises(ValueError):
                self.accepted()

    def test_duplicate_names_reversed_and_self_link(self):
        selections = c.read_csv(self.q / "vertices.csv", c.VERTEX_COLUMNS)
        first = selections[0]
        rev = {k: first[k[:-1] + ("a" if k.endswith("b") else "b")] for k in c.VERTEX_COLUMNS}
        for i, extra in enumerate(
            [
                first,
                rev,
                {**first, "patch_b": first["patch_a"]},
                {**first, "patch_a": "../escape"},
                {**first, "i_a": "2.5"},
            ]
        ):
            file = self.root / f"altered-{i}.csv"
            c.write_csv(file, c.VERTEX_COLUMNS, [first, extra])
            with self.assertRaises(ValueError):
                surfaces.selection(file)

    def test_z_window_and_absent_grid(self):
        for window in [[8400, 8600], [8601, 9020], [-1, 40000]]:
            with self.assertRaises(ValueError):
                surfaces.bind(self.q / "vertices.csv", self.root / "patches", window)
        (self.first / "z.tif").unlink()
        with self.assertRaisesRegex(ValueError, "Missing"):
            self.accepted()

    def test_zip_same_geometry(self):
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, "w") as arc:
            for path in (self.root / "patches").glob("*/*"):
                arc.write(path, "verified_patches/" + path.parent.name + "/" + path.name)
        path = self.root / "patches-example.zip"
        path.write_bytes(stream.getvalue())
        incoming, pairs = surfaces.bind(self.q / "vertices.csv", path, fixture.WINDOW)
        self.assertEqual(incoming, self.request)
        self.assertEqual(pairs.digest, self.pairs.digest)
        (self.root / "patches-duplicate.zip").write_bytes(stream.getvalue())
        with self.assertRaisesRegex(ValueError, "multiple archives"):
            surfaces.bind(self.q / "vertices.csv", self.root, fixture.WINDOW)

    def test_rejected_export_leaves_no_artifact(self):
        path = self.root / "out"
        with self.assertRaises(c.Stop):
            with c.stage(path) as temp:
                (temp / "named.json").write_text("no")
                raise c.Stop("failed check")
        self.assertFalse(path.exists())
        with c.stage(path) as temp:
            (temp / "readback").write_text("original")
        with self.assertRaises(c.Stop):
            with c.stage(path):
                pass
        self.assertEqual((path / "readback").read_text(), "original")


class Geometry(unittest.TestCase):
    def test_seam_step_and_cycle(self):
        self.assertEqual(seams.turns_branch(0.99, 0.01), 1)
        self.assertEqual(seams.turns_branch(0.01, 0.99), -1)
        edges = [(0, "L", "M", 1), (1, "M", "R", 2), (2, "R", "L", -3)]
        offsets, n = seams.solve(edges)
        self.assertEqual(n, 1)
        self.assertEqual(offsets["R"] - offsets["L"], 3)
        with self.assertRaisesRegex(c.Stop, "cycle"):
            seams.solve(edges + [(3, "L", "R", 2)])

    def test_lift_across_angular_seam(self):
        def axis(z):
            return np.tile([0.0, 200.0], (len(z), 1))

        i, j = np.indices((9, 9))
        xyz = np.stack([1000 + j, i + 196, np.full_like(i, 8000)], axis=2)
        good = np.ones((8, 8), bool)
        data, stats = seams.field(xyz, good, [(2, 4), (6, 4)], axis)
        self.assertAlmostEqual(stats["max_quad_edge_turns"], 0.00016175, places=4)
        self.assertEqual(int(data[6, 4][1][0] - data[2, 4][1][0]), 1)
        good[6, 4] = False
        with self.assertRaisesRegex(c.Stop, "retained"):
            seams.field(xyz, good, [(6, 4)], axis)
        good[3:5, :] = False
        with self.assertRaisesRegex(c.Stop, "Disconnected"):
            seams.field(xyz, good, [(2, 4)], axis)

    def test_axis_pin_and_ambiguity(self):
        with tempfile.TemporaryDirectory() as tmp:
            axis = Path(tmp) / "axis.json"
            axis.write_text("{}")
            with self.assertRaisesRegex(c.Stop, "umbilicus"):
                seams.axis_function(axis)
        i, j = np.indices((8, 8))
        with self.assertRaisesRegex(c.Stop, "too close"):
            seams.field(
                np.stack([i, j, np.ones_like(i)], axis=2),
                np.ones((7, 7), bool),
                [(3, 3)],
                fixture.axis,
            )


if __name__ == "__main__":
    unittest.main()
