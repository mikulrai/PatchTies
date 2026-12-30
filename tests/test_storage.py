"""Wire-contract and native monolithic range tests with wholly synthetic inputs."""

from __future__ import annotations

import hashlib
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tiecount import Store
from tiecount.catalog import CELLS, sha
from tiecount.download import Fetcher, ProtocolError, check_reply


DATA = b"abcdefghi"
RESOURCE = {"key": "test", "etag": "etag", "size": len(DATA), "sha256": sha(DATA)}


class Reply(io.BytesIO):
    def __init__(self, data, status=206, **headers):
        super().__init__(data)
        self.status = status
        self.headers = {
            "ETag": '"etag"',
            "Content-Range": "bytes 1-4/9",
            "Content-Length": "4",
            **headers,
        }

    def getheader(self, key, default=None):
        return self.headers.get(key, default)


class Storage(unittest.TestCase):
    def test_whole_object(self):
        self.assertEqual(
            check_reply(Reply(DATA, 200, **{"Content-Length": "9"}), RESOURCE, 0, 9, False), DATA
        )
        with self.assertRaisesRegex(ProtocolError, "SHA-256"):
            check_reply(Reply(DATA[::-1], 200, **{"Content-Length": "9"}), RESOURCE, 0, 9, False)

    def test_partial_headers(self):
        self.assertEqual(check_reply(Reply(b"bcde"), RESOURCE, 1, 5, True), b"bcde")
        for reply in [
            Reply(b"bcde", 200),
            Reply(b"bcde", 404),
            Reply(b"bc"),
            Reply(b"bcdef"),
            Reply(b"bcde", ETag='"wrong"'),
            Reply(b"bcde", **{"Content-Range": "bytes 2-5/10"}),
            Reply(b"bcde", **{"Content-Length": "5"}),
            Reply(b"bcde", **{"Content-Encoding": "gzip"}),
        ]:
            with self.assertRaises(ProtocolError):
                check_reply(reply, RESOURCE, 1, 5, True)

    def test_budget_and_bounds(self):
        f = Fetcher("unused/", 3)
        with patch(
            "tiecount.download.http.client.HTTPSConnection",
            side_effect=AssertionError("Unexpected network connection"),
        ):
            for a, b in [(0, 4), (-1, 1), (8, 10), (2, 2)]:
                with self.assertRaises(ValueError):
                    f.get(RESOURCE, a, b)
            self.assertEqual(f.requests, 0)

    def test_release_blocks_and_full_hash(self):
        with tempfile.TemporaryDirectory() as tmp, Store(tmp, "release", verify_full=True) as s:
            data = bytes(2 * CELLS) + b"x" * CELLS
            meta = {"key": "simulated/channel_0.u8", "size": len(data), "sha256": sha(data)}
            s.catalog.objects["bricks"] = meta
            s.catalog.brick_digests.clear()
            path = Path(tmp) / meta["key"]
            path.parent.mkdir()
            path.write_bytes(data)
            self.assertEqual(s.field_block(0, 2), b"x" * CELLS)
            self.assertEqual(s.audit()["field_integrity"], {"full_object_hash": 1})
            self.assertEqual(s.audit()["checked_full_payloads"], 1)
            s.close()
            path.write_bytes(bytes(len(data)))
            with self.assertRaisesRegex(ValueError, "Full-object"):
                s.field_block(0, 1)
            path.write_bytes(b"bad")
            with self.assertRaisesRegex(ValueError, "size mismatch"):
                s.field_block(0, 1)

    def test_cache_hash_qualification(self):
        with tempfile.TemporaryDirectory() as tmp, Store(tmp) as s:
            s.catalog.brick_digests.clear()
            a = b"a" * CELLS
            path = s.field_path(1, 33)
            path.parent.mkdir(parents=True)
            path.write_bytes(hashlib.sha256(a).digest() + a)
            self.assertEqual(s.field_block(1, 33), a)
            self.assertEqual(s.audit()["field_integrity"], {"local_cache_hash": 1})
            b = b"b" * CELLS
            path.write_bytes(hashlib.sha256(b).digest() + b)
            with self.assertRaisesRegex(ValueError, "changed during"):
                s.field_block(1, 33)


if __name__ == "__main__":
    unittest.main()
