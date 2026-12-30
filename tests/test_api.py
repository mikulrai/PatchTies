"""Input validation, source pins and method selection. No external data needed."""

from __future__ import annotations

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import numpy as np

from tiecount import Pairs, Store, predict, read_pairs
from tiecount.catalog import Catalog, runs
from tiecount.engine import read_parameters
from tiecount.pairs import DENSE_FIELDS, load_dense
from tiecount.pins import CHECKPOINT, WSM_ADAPTER


ROOT = Path(__file__).resolve().parents[1]
MODEL_DIR = ROOT / "parameters"
EXAMPLE = ROOT / "examples/pairs.csv"


class Inputs(unittest.TestCase):
    def setUp(self):
        path = tempfile.TemporaryDirectory()
        self.addCleanup(path.cleanup)
        self.root = Path(path.name)
        self.p = read_pairs(EXAMPLE)

    def test_csv_npz_and_scaling(self):
        self.assertEqual(len(self.p), 8)
        path = self.root / "native.npz"
        with path.open("wb") as out:
            np.savez(out, a=self.p.a * 4, b=self.p.b * 4, ignore=np.array([None], object))
        restored = read_pairs(path, "l0")
        self.assertEqual(self.p.digest, restored.digest)
        # Accessing the unrelated object entry would have raised with allow_pickle=False.
        self.assertFalse(restored.a.flags.writeable)
        self.assertEqual((), restored.ids)
        with self.assertRaises(ValueError):
            read_pairs(path, "l2")

    def test_duplicate_headers_and_invalid_rows(self):
        path = self.root / "data.csv"
        for body in [
            "ax,ay,az,bx,by,bz,ax\n10,11,12,13,14,15,16\n",
            "ax,ay,az,bx,by,bz\n",
            "ax,ay,az,bx,by,bz\n10,11,12,13,,15\n",
            'id,ax,ay,az,bx,by,bz\n"two\nlines",10,11,12,13,14,15\n',
            "ax,ay,az,bx,by,bz\n10,11,nan,13,14,15\n",
        ]:
            path.write_text(body)
            with self.assertRaises(ValueError):
                read_pairs(path)

    def test_envelope(self):
        a = [[8, 8, 8]]
        Pairs.from_arrays(a, [[328, 8, 8]])
        Pairs.from_arrays([[8160, 8160, 18936]], [[8160, 8160, 18935]])
        for bad in [
            [],
            [9, 8, 8],
            [[100, 100]],
            [[328.1, 8, 8]],
            a,
            [[8, 7.9, 8]],
            [[8, 8, np.inf]],
            [["x", 1, 2]],
            [[1 + 2j, 2, 3]],
        ]:
            with self.assertRaises(ValueError):
                Pairs.from_arrays(a, bad)
        with self.assertRaises(ValueError):
            Pairs.from_arrays(a, [[10, 8, 8]], frame="xyz")

    def test_dense_input_binds_sample_order_precision_and_model(self):
        p = self.p
        keys = {k: np.ones(len(p)) for k in DENSE_FIELDS}
        keys.update(
            a=p.a,
            b=p.b,
            valid=np.ones(len(p), bool),
            segments=np.ones(len(p), int),
            order_sha256=p.digest,
            checkpoint=CHECKPOINT,
            source_digest=WSM_ADAPTER,
            precision="bf16",
        )
        path = self.root / "wsm.npz"
        np.savez(path, **keys)
        meas, precision = load_dense(path, p)
        self.assertEqual(precision, "bf16")
        self.assertEqual(set(meas), set(DENSE_FIELDS))
        for alter in [
            dict(order_sha256="0"),
            dict(a=p.a[::-1]),
            dict(b=p.b[::-1]),
            dict(checkpoint="x"),
            dict(source_digest="x"),
            dict(precision="test"),
            dict(valid=[True]),
            dict(valid=np.ones(len(p), int)),
            dict(signed=np.full(len(p), np.nan)),
            dict(segments=np.zeros(len(p))),
        ]:
            np.savez(path, **{**keys, **alter})
            with self.assertRaises(ValueError):
                load_dense(path, p)
        with self.assertRaises(ValueError):
            load_dense(EXAMPLE, p)

    def test_parameters_are_optional_and_pinned(self):
        self.assertEqual(read_parameters(None), {})
        self.assertEqual(len(read_parameters(MODEL_DIR)), 2)
        self.assertEqual(len(read_parameters(MODEL_DIR, True)), 3)
        (self.root / "models.json").write_text("{}")
        with self.assertRaisesRegex(ValueError, "Checksum"):
            read_parameters(self.root)

    def test_empty_cache_is_strictly_offline(self):
        path = self.root / "dry-run"
        with patch(
            "tiecount.download.http.client.HTTPSConnection",
            side_effect=AssertionError("Network request"),
        ):
            with Store(path) as store:
                plan = store.plan(self.p.a, self.p.b)
                self.assertEqual(plan["missing_bytes"], 11849181)
                self.assertEqual(plan["missing_requests"], 161)
                self.assertTrue(plan["field_upper_bound"])
                with self.assertRaisesRegex(FileNotFoundError, "Missing inputs"):
                    predict(self.p, store)
                with self.assertRaisesRegex(ValueError, "Batch"):
                    predict(self.p, store, batch=0)
                with self.assertRaisesRegex(ValueError, "--models"):
                    predict(self.p, store, wsm="unused.npz")
            with Store(path, fetch=True, max_mib=1) as store:
                with self.assertRaisesRegex(ValueError, "--max-mib"):
                    predict(self.p, store)
        self.assertFalse(path.exists())

    def test_read_only_sources(self):
        for kwargs in [
            dict(kind="project", fetch=True),
            dict(kind="release", fetch=True),
            dict(verify_full=True),
            dict(max_mib=-1),
            dict(kind="unknown"),
        ]:
            with self.assertRaises(ValueError):
                Store(self.root, **kwargs)

    def test_pinned_spatial_metadata(self):
        c = Catalog()
        self.assertEqual(len(c.spans), 4486)
        self.assertEqual(len(c.brick_digests), 15526)
        self.assertEqual(len(c.relevant(self.p.a, self.p.b)), 175)
        self.assertEqual(sum(c.spans[:, 2] - c.spans[:, 1]), 1147551)
        self.assertEqual(sum(c.spans[:, 4] - c.spans[:, 3]), 22706484)
        for idx in [0, 1, len(c.spans) - 1]:
            self.assertEqual(len(list(c.intervals(idx))), 5)
            for meta, start, stop in c.intervals(idx):
                self.assertGreaterEqual(start, meta["header"])
                self.assertLessEqual(stop, meta["size"])
                self.assertLess(start, stop)
        with self.assertRaisesRegex(ValueError, "cross shards"):
            list(c.intervals(0, len(c.spans) - 1))
        self.assertEqual(list(runs([7, 1, 2, 2, 3, 6], 2)), [[1, 2], [3], [6, 7]])
        empty = c.assemble([], lambda _: None)
        self.assertEqual(empty[0].shape, (0, 3))
        self.assertEqual(empty[-1].tolist(), [0])


if __name__ == "__main__":
    unittest.main()
