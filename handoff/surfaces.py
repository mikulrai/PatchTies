"""Read nominated integer grid vertices. Only geometry files enter the temporary native store."""

from __future__ import annotations

from collections import defaultdict
from contextlib import ExitStack
import io
import math
from pathlib import Path
import re
import zipfile

from contract import FRAME, VERTEX_COLUMNS, need, parse, sha, read_csv


REQUIRED = ("meta.json", "x.tif", "y.tif", "z.tif")
FILES = (*REQUIRED, "mask.tif")


def token(value, title=False):
    need(
        isinstance(value, str)
        and bool(value)
        and value == value.strip()
        and value not in {".", ".."},
        "Invalid patch identifier",
    )
    need(
        len(value) <= 245 and not any(c in "/\\:\0" or ord(c) < 32 for c in value),
        "Invalid patch identifier",
    )
    need(not value.startswith(("=", "+", "-", "@")), "Use a non-formula patch identifier")
    if title:
        need(
            "__" not in value and not value.startswith("_") and not value.endswith("_"),
            "Ambiguous VILLA surface name delimiter",
        )
    return value


def integer(text):
    need(
        re.fullmatch(r"[0-9]{1,10}", text) is not None,
        "Expected nonnegative integer row and column indices",
    )
    x = int(text)
    need(x < 2**31, "Grid index too large")
    return x


def selection(path):
    rows = read_csv(path, VERTEX_COLUMNS)
    seen = set()
    for i, row in enumerate(rows):
        pair = []
        for side in ("a", "b"):
            name = token(row["patch_" + side])
            r, c = (integer(row[k + "_" + side]) for k in ("i", "j"))
            row["i_" + side] = r
            row["j_" + side] = c
            pair.append((name, r, c))
        need(pair[0][0] != pair[1][0], f"Self link at row {i}")
        key = tuple(sorted(pair))
        need(key not in seen, f"Repeated or reversed vertex pair at row {i}")
        seen.add(key)
    return rows


class Geometry:
    """Source roots are either trusted uncompressed TIFXYZ directories or released-style ZIPs."""

    def __init__(self, root, wanted):
        self.root = Path(root)
        self.wanted = {token(k) for k in wanted}
        self.links = {}
        self.openers = ExitStack()

    def __enter__(self):
        try:
            self.index()
        except Exception:
            self.openers.close()
            raise
        return self

    def __exit__(self, *args):
        self.openers.close()

    def index(self):
        root = self.root
        archives = [root] if root.is_file() else sorted(root.glob("patches-*.zip"))
        if archives:
            sources = {}
            for path in archives:
                z = self.openers.enter_context(zipfile.ZipFile(path))
                for item in z.infolist():
                    parts = item.filename.split("/")
                    if len(parts) != 3 or parts[0] != "verified_patches":
                        continue
                    _, name, leaf = parts
                    if name not in self.wanted or leaf not in FILES:
                        continue
                    need(
                        sources.setdefault(name, path) == path, "Same surface in multiple archives"
                    )
                    need((name, leaf) not in self.links, "Repeated data in patch archive")
                    self.links[name, leaf] = lambda z=z, i=item: z.read(i)
        else:
            if (root / "verified_patches").is_dir():
                root = root / "verified_patches"
            need(root.is_dir(), "Missing --patches directory")
            for name in sorted(self.wanted):
                d = root / name
                need(d.is_dir() and not d.is_symlink(), f"Missing or symbolic surface {name}")
                for leaf in FILES:
                    path = d / leaf
                    need(not path.is_symlink(), "Symbolic patch files are not accepted")
                    if path.is_file():
                        self.links[name, leaf] = path.read_bytes
        for name in self.wanted:
            need(all((name, k) in self.links for k in REQUIRED), "Missing TIFXYZ files for " + name)

    def files(self, name):
        return {leaf: self.links[name, leaf]() for leaf in FILES if (name, leaf) in self.links}


def band(data):
    import tifffile

    with tifffile.TiffFile(io.BytesIO(data)) as f:
        need(len(f.pages) == 1, "Expected a single-page TIFF")
        page = f.pages[0]
        values = page.asarray(maxworkers=1)
        if values.ndim == 3:
            values = values[0] if page.planarconfig == 2 else values[:, :, 0]
        need(values.ndim == 2, "Expected a 2D TIFXYZ band")
        return values


def describe(name, files):
    meta = parse(files["meta.json"])
    title = token(meta.get("name", Path(name).stem), True)
    scale = meta.get("scale")
    need(
        type(scale) is list
        and len(scale) == 2
        and all(type(v) in (float, int) and math.isfinite(v) and v > 0 for v in scale),
        "Bad TIFXYZ scale",
    )
    erode = meta.get("spiral_patch_erode_cells")
    need(erode is None or type(erode) is int and erode >= 0, "Bad erosion override")
    frame = meta.get("coordinates")
    if frame is not None:
        need(
            type(frame) is dict
            and frame.get("volume_uuid") == FRAME
            and frame.get("scale_factor") == 1,
            "Incompatible surface coordinate frame",
        )
    return dict(title=title, files={leaf: sha(blob) for leaf, blob in files.items()})


def read_positions(files, requests, rows, window):
    import numpy as np

    i = np.array([rows[index]["i_" + side] for index, side in requests])
    j = np.array([rows[index]["j_" + side] for index, side in requests])
    shape = None
    xyz = []
    for name in ["x.tif", "y.tif", "z.tif"]:
        grid = band(files[name])
        need(
            grid.dtype.kind == "f" and grid.dtype.itemsize == 4, "TIFXYZ positions must be float32"
        )
        if shape is None:
            shape = grid.shape
            need(
                min(shape) >= 2 and np.all(i < shape[0]) and np.all(j < shape[1]),
                "Vertex outside grid",
            )
        need(grid.shape == shape, "Different TIFXYZ band dimensions")
        xyz.append(grid[i, j].copy())
        del grid
    if "mask.tif" in files:
        mask = band(files["mask.tif"])
        h, w = shape
        mh, mw = mask.shape
        need(mh >= h and mw >= w and mh % h == 0 and mw % w == 0, "Unexpected mask dimensions")
        mask = (mask >= 255).reshape(h, mh // h, w, mw // w).all(axis=(1, 3))
        need(mask[i, j].all(), "Nominated vertex is masked")
    coords = np.column_stack(xyz)
    need(np.all(np.isfinite(coords)) and np.all(coords != -1), "Invalid TIFXYZ coordinate")
    need(
        np.all((coords[:, 2] >= window[0]) & (coords[:, 2] < window[1])),
        "Endpoint outside the half-open fit window",
    )
    for (idx, side), position in zip(requests, coords, strict=True):
        rows[idx][side] = position.tolist()


def bind(path, source, window):
    from tiecount import Pairs

    need(len(window) == 2 and 0 <= window[0] < window[1] <= 18946, "Invalid fit window")
    rows = selection(path)
    queries = defaultdict(list)
    for i, r in enumerate(rows):
        for side in "ab":
            queries[r["patch_" + side]].append((i, side))
    surfaces = {}
    with Geometry(source, queries) as tree:
        for name, requests in sorted(queries.items()):
            data = tree.files(name)
            surfaces[name] = describe(name, data)
            read_positions(data, requests, rows, window)
    titles = [m["title"] for m in surfaces.values()]
    need(len(titles) == len(set(titles)), "Ambiguous surface title")
    pairs = Pairs.from_arrays([r["a"] for r in rows], [r["b"] for r in rows])
    positions = {tuple(sorted((tuple(r["a"]), tuple(r["b"])))) for r in rows}
    need(len(positions) == len(rows), "Two nominated pairs have identical coordinates")
    record = dict(
        version=1,
        volume=FRAME,
        window=list(window),
        surfaces=surfaces,
        rows=rows,
        order_sha256=pairs.digest,
    )
    return record, pairs


def audit_source(record, source):
    with Geometry(source, record["surfaces"]) as tree:
        for name, reference in record["surfaces"].items():
            need(
                describe(name, tree.files(name)) == reference,
                "Surface bytes changed after review: " + name,
            )


def copy_selected(source, record, names, target):
    target.mkdir()
    with Geometry(source, names) as tree:
        for name in sorted(names):
            data = tree.files(name)
            need(
                describe(name, data) == record["surfaces"][name], "Changed surface at native ingest"
            )
            folder = target / name
            folder.mkdir()
            for file, blob in data.items():
                (folder / file).write_bytes(blob)
