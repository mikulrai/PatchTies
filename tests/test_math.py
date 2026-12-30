"""Small analytic fields with known winding and polarity. Independent of study inputs."""

from __future__ import annotations

import unittest
import numpy as np

from tiecount import physics, profiles, ranking
from tiecount.engine import methods
from tiecount.catalog import CELLS

CONTROL = [{"z": 0, "x": 0, "y": 50}, {"z": 150, "x": 0, "y": 50}]


def bank(density=60, nx=255, ny=128):
    return [
        (np.zeros((2, 2, 2), int), np.full((1, CELLS), value, np.uint8))
        for value in (density, nx, ny)
    ]


def crossing():
    # One outward horizontal ray crosses every 10 voxels.
    return (
        np.array([[0, 50, 50]], np.float32),
        np.array([[1, 0, 0]], np.float32),
        np.arange(0, 121, 10, dtype=np.float32),
        np.arange(13, dtype=np.int16),
        np.array([0, 13]),
    )


class Math(unittest.TestCase):
    def setUp(self):
        self.a = np.array([[30.0, 50, 50], [80.0, 50, 50]])
        self.b = self.a[::-1]

    def test_uniform_unsigned_axis(self):
        taken = physics.measure(self.a, self.b, CONTROL, bank())
        expected = 50 * 60 * 2.773 / 4000
        np.testing.assert_allclose(taken[:, :, 0], expected)
        np.testing.assert_allclose(taken[:, :, 1], expected)
        np.testing.assert_allclose(taken[:, :, 2], 1)
        np.testing.assert_allclose(taken[:, :, 3], 1)
        np.testing.assert_allclose(taken[0, :, 4], expected)
        np.testing.assert_allclose(taken[1, :, 4], -expected)
        flipped = physics.measure(self.a, self.b, CONTROL, bank(nx=1))
        np.testing.assert_allclose(taken, flipped)
        axis, strength = profiles.normals(self.a, bank(nx=1))
        np.testing.assert_allclose(abs(axis), [[1, 0, 0], [1, 0, 0]])
        np.testing.assert_allclose(strength, 1)

    def test_transfer_segments_polarity_and_mixture(self):
        p = profiles.Profiles(crossing(), CONTROL, 300)
        measured = p.predict(self.a, self.b, bank(), segment=24)
        self.assertEqual(measured["local"][:, -1].tolist(), [1, 1])
        np.testing.assert_allclose(measured["local"][:, 0], [5, -5])
        np.testing.assert_allclose(measured["direct"][:, 0], [5, -5])
        f = physics.measure(self.a, self.b, CONTROL, bank())
        signed, valid = physics.estimate(f, measured)
        expected = 0.20 * 1.20 * 50 * 60 * 2.773 / 4000 + 0.80 * 5
        np.testing.assert_allclose(signed, [expected, -expected])
        self.assertTrue(valid.all())
        called = methods(f, measured, self.a, self.b, np.array([50.0, -50]), {}, None)
        # The analytic mixture is 4.49914, just below the rounding boundary.
        self.assertEqual(called["steps_bridge"].tolist(), [4, -4])
        self.assertTrue(np.isnan(called["rank_bridge"]).all())

    def test_missing_transfer_and_unsupported(self):
        origin, direction, t, y, off = crossing()
        p = profiles.Profiles((origin[:0], direction[:0], t[:0], y[:0], off[:1]), CONTROL, 300)
        measured = p.predict(self.a, self.b, bank())
        self.assertTrue(np.isinf(measured["local"][:, 3]).all())
        f = physics.measure(self.a, self.b, CONTROL, bank())
        raw, valid = physics.estimate(f, measured)
        np.testing.assert_allclose(raw, np.median(f[:, :, 4], axis=1) * 1.2)
        self.assertTrue(valid.all())
        missing = bank(0, 0, 0)
        f0 = physics.measure(self.a, self.b, CONTROL, missing)
        t0 = p.predict(self.a, self.b, missing)
        called = methods(f0, t0, self.a, self.b, np.zeros(2), {}, None)
        self.assertFalse(called["valid_bridge"].any())
        self.assertTrue(np.isneginf(called["rank_bridge"]).all())

    def test_transfer_rejects_incompatible_direction_or_distance(self):
        p = profiles.Profiles(crossing(), CONTROL, 300)
        nx = np.array([[1.0, 0, 0], [1, 0, 0]])
        ny = np.array([[0.0, 1, 0], [0, 1, 0]])
        self.assertTrue(np.isinf(p.transfer(self.a, self.b, nx, ny)[:, 3]).all())
        self.assertTrue(
            np.isinf(p.transfer(self.a + np.array([0, 100, 0]), self.b, nx, nx)[:, 3]).all()
        )
        c = p.transfer(self.a, self.b, nx, -nx)
        np.testing.assert_allclose(c[:, 0], [5, -5])

    def test_interpolation_and_robust_reduction(self):
        _, _, t, y, off = crossing()
        out = profiles.interpolation(
            np.zeros(5, int), np.array([-2.0, 0, 24, 71.5, 124]), t, y, off
        )
        np.testing.assert_allclose(out, [-0.2, 0, 2.4, 7.15, 12.4])
        v = np.array([[1.0, 1, 100]])
        avg, median, mad, d, n = profiles.reduce_votes(v, np.ones_like(v), np.ones_like(v))
        self.assertLess(avg[0], 1.1)
        self.assertEqual(median[0], 1.0)
        self.assertEqual(mad[0], 0.0)
        self.assertEqual(n[0], 3)

    def test_blend_thresholds_and_missing_direction(self):
        w = np.zeros(4)
        q = np.full(4, 10.0)
        s = np.array([0.8, 0.885, 0.97, 0.999])
        ok = np.array([True, True, True, False])
        np.testing.assert_allclose(ranking.blend(w, q, s, ok), [0, 5, 10, 0])

    def test_sparse_tree_missing_branch(self):
        m = {"base": 0.5, "trees": [[[0, 2.0, 1, 2, True], [-1, -5], [-1, 1.2]]]}
        scores = ranking.predict_flat(m, np.array([[np.nan], [2.0], [3.0]]))
        np.testing.assert_allclose(scores, [-4.5, -4.5, 1.7])


if __name__ == "__main__":
    unittest.main()
