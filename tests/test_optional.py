"""No weights required. Exercise local staging and phase transport without importing PyTorch."""

# ruff: noqa: E402
from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import numpy as np

from tiecount import read_pairs
from tiecount.catalog import file_hash
from tiecount.pins import CHECKPOINT, WSM_ADAPTER


ROOT = Path(__file__).resolve().parents[1]
WSM = ROOT / "optional-wsm"
sys.path.insert(0, str(WSM))
import pair_io
import prepare
import sources
import tiles
import wsm

sys.path.pop(0)


class Optional(unittest.TestCase):
    def test_manifest_and_adapter(self):
        self.assertEqual(file_hash(WSM / "vendor-src.json"), prepare.MANIFEST)
        self.assertEqual(file_hash(WSM / "notice-src.json"), prepare.NOTICES)
        self.assertEqual(len(json.loads((WSM / "vendor-src.json").read_text())), 12)
        self.assertEqual(file_hash(WSM / "wsm.py"), prepare.ADAPTER)
        self.assertEqual(file_hash(WSM / "wsm_norm.py"), prepare.NORM)
        self.assertEqual(prepare.ADAPTER[:10] + prepare.PATCHED[:10], WSM_ADAPTER)
        self.assertEqual(sources.WSM_SHA, CHECKPOINT)
        self.assertEqual(
            pair_io.AXIS_SHA,
            json.loads((ROOT / "tiecount/data/release.json").read_text())["resources"][
                "axis"
            ]["sha256"],
        )
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                prepare.verify(b"bad", prepare.MANIFEST, "test")
            with self.assertRaises(FileExistsError):
                prepare.prepare(Path(tmp), Path(tmp))

    def test_preview_tile_plan(self):
        pairs = read_pairs(ROOT / "examples/pairs.csv")
        self.assertEqual(pair_io.array_hash(pairs.a, pairs.b), pairs.digest)
        idx, origins, u, v = tiles.plan(pairs.a, pairs.b)
        self.assertEqual(len(np.unique(origins, axis=0)), 1)
        self.assertEqual(len(list(tiles.chunk_ids(origins[0]))), 8)
        self.assertEqual(len(idx), len(pairs))
        self.assertGreaterEqual(np.min(np.minimum(u, v) - origins[:, ::-1]), 16)
        self.assertGreaterEqual(np.min(191 - np.maximum(u, v) + origins[:, ::-1]), 16)

    def test_multi_crop_sign_transport(self):
        # The second crop’s phase and gradient are both inverted.
        a = np.array([[20.0, 30.0, 40.0]])
        b = np.array([[260.0, 30.0, 40.0]])
        axis = np.array([[0.0, 30.0, 0.0], [0.0, 30.0, 100.0]])
        for left, right, answer in [(a, b, 12.0), (b, a, -12.0)]:
            idx, origin, u, v = tiles.plan(left, right)
            self.assertEqual(idx.tolist(), [0, 0])
            obs = np.zeros((2, 13))
            gauge = np.array([1.0, -1.0])
            obs[:, 0] = (v[:, 0] - u[:, 0]) * gauge / 20
            for c in [1, 4, 7]:
                obs[:, c] = gauge / 20
            obs[:, 10:] = 0.9
            result = wsm.combine(idx, u, v, axis, obs)
            np.testing.assert_allclose(result["signed"], [answer])
            np.testing.assert_allclose(result["min_alignment"], [1.0])
            np.testing.assert_allclose(result["orientation_strength"], [1.0])

    def test_trilinear_mapping(self):
        phase = np.broadcast_to(np.arange(96, dtype=float), (96, 96, 96))
        xyz = np.array([[0.5, 6, 7], [12.5, 5, 6], [25.5, 5, 6], [190.5, 0, 0]])
        np.testing.assert_allclose(wsm.sample(phase, xyz), [0.0, 6.0, 12.5, 95.0])

    def test_local_reader_strict_and_sparse(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch(
                "sources.urllib.request.urlopen", side_effect=AssertionError("Unexpected network")
            ),
        ):
            base = Path(tmp)
            zarr = base / "ct/2"
            root = base / "cache"
            (zarr / "0/0").mkdir(parents=True)
            (zarr / ".zarray").write_text(
                json.dumps(
                    dict(
                        zarr_format=2,
                        shape=tiles.SHAPE.tolist(),
                        chunks=[128] * 3,
                        dtype="|u1",
                        order="C",
                        compressor=None,
                        filters=None,
                        fill_value=0,
                        dimension_separator="/",
                    )
                )
            )
            (zarr / "0/0/0").write_bytes(bytes([71]) * (128**3))
            origin = np.zeros(3, int)
            keys = list(tiles.chunk_ids(origin))
            with self.assertRaisesRegex(FileNotFoundError, "missing Zarr"):
                tiles.from_zarr(zarr, root, keys)
            self.assertFalse(root.exists())
            with patch("builtins.print"):
                tiles.from_zarr(zarr, root, keys, True)
            data = tiles.load_tile(root, origin)
            self.assertEqual(data.shape, (192, 192, 192))
            self.assertEqual(data[:128, :128, :128].min(), 71)
            self.assertEqual(int(data.sum()), 71 * (128**3))
            with self.assertRaises(FileExistsError):
                tiles.from_zarr(zarr, root, keys, True)
            (root / "0_0_0.zero").touch()
            with self.assertRaisesRegex(ValueError, "Both an observed"):
                tiles.load_tile(root, origin)
            (root / "0_0_0.zero").unlink()
            (root / "0_0_0.u8").unlink()
            with self.assertRaisesRegex(FileNotFoundError, "missing"):
                tiles.load_tile(root, origin)


if __name__ == "__main__":
    unittest.main()
