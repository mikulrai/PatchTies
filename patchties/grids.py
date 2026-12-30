"""Read tifxyz patches and keep the vertices, normals and unwrapped angle needed to propose links.

Each connected part of a patch gets its own angle, lifted along the patch's own grid so that it
does not jump at the branch cut. No winding annotation is read here.
"""

from __future__ import annotations

from collections import defaultdict, deque
import hashlib
import io
import json
from pathlib import Path
import zipfile

import numpy as np
from scipy import ndimage as nd
import tifffile

SHAPE_XYZ = (8174, 8174, 18946)  # the 9.6 um grid of the October 2026 PHercParis4 release


def axis_xy(z, control):
    """XY of the scroll axis (umbilicus) at height z."""
    control = sorted(control, key=lambda p: p["z"])
    heights = [p["z"] for p in control]
    return [np.interp(z, heights, [p[k] for p in control]) for k in ("x", "y")]


def lift(xyz, ok, control, guard=60, max_step=44.0):
    """Angle around the axis in turns, continuous within each connected part of the grid.

    Returns (turns, part label, number of bad neighbours). Raises RuntimeError if the
    grid contradicts itself, that is if a closed path on the patch gains a turn.
    """
    cx, cy = axis_xy(xyz[..., 2], control)
    x = xyz[..., 0] - cx
    y = xyz[..., 1] - cy
    valid = ok & (x * x + y * y > guard**2)
    theta = np.arctan2(y, x) / (2 * np.pi)
    bad = np.zeros_like(valid)
    for q in (0, 1):
        lo = (slice(None, -1), slice(None)) if q == 0 else (slice(None), slice(None, -1))
        hi = (slice(1, None), slice(None)) if q == 0 else (slice(None), slice(1, None))
        jump = np.abs(np.diff(theta, axis=q))
        jump = np.abs(jump - np.rint(jump))
        far = np.linalg.norm(np.diff(xyz, axis=q), axis=-1) > max_step
        faulty = ((jump > 0.12) | far) & valid[lo] & valid[hi]
        bad[lo] |= faulty
        bad[hi] |= faulty
    valid &= ~bad
    # Parts inside one half plane cannot wrap. Join the halves across the two walls.
    label, n = nd.label(valid & (y < 0))
    bottom, m = nd.label(valid & (y >= 0))
    label[bottom > 0] = bottom[bottom > 0] + n
    edges = defaultdict(set)
    for q in (0, 1):
        a, b = (np.swapaxes(arr, 0, q) for arr in (label, theta))
        v = (a[:-1] > 0) & (a[1:] > 0) & (a[:-1] != a[1:])
        delta = np.rint(b[:-1][v] - b[1:][v]).astype(int)
        for i, j, d in np.unique(np.column_stack([a[:-1][v], a[1:][v], delta]), axis=0):
            edges[i].add((j, d))
            edges[j].add((i, -d))
    turns = np.full(1 + n + m, np.nan)
    part = np.zeros(len(turns), np.int32)
    wrong = 0
    for i in range(1, len(turns)):
        if np.isfinite(turns[i]):
            continue
        turns[i] = 0
        part[i] = i
        todo = deque([i])
        while todo:
            u = todo.popleft()
            for j, d in edges[u]:
                if np.isfinite(turns[j]):
                    wrong += int(turns[j] != turns[u] + d)
                    continue
                turns[j] = turns[u] + d
                part[j] = i
                todo.append(j)
    if wrong:
        raise RuntimeError(f"{wrong} contradictory seams")
    return theta + turns[label], part[label], int(bad.sum())


def kept_by_fit(grid, valid, window, erode=1):
    """Vertices that the spiral fit keeps for its patch losses.

    Follows `prepare_patch_for_fit` and `patch_sampling_quad_mask` in villa: erode the rim,
    keep the quads whose mean height lies in the window, then only the largest connected part.
    A link to any other vertex would be dropped by the fit.
    """
    z0, z1 = window
    v = nd.binary_erosion(valid, iterations=erode, border_value=0) if erode > 0 else valid
    z = grid[..., 2]
    out = np.zeros(v.shape, dtype=bool)
    inside = (z >= z0) & (z < z1)
    if not (v & inside).any():
        return out
    quads = v[:-1, :-1] & v[1:, :-1] & v[:-1, 1:] & v[1:, 1:]
    mean_z = (z[:-1, :-1] + z[1:, :-1] + z[:-1, 1:] + z[1:, 1:]) / 4
    good = quads & (mean_z >= z0) & (mean_z < z1)
    if not good.any():
        good = quads
    parts, n = nd.label(good, structure=np.ones((3, 3), dtype=bool))
    if n > 1:
        areas = np.bincount(parts.reshape(-1))
        areas[0] = 0
        good = parts == int(areas.argmax())
    if not good.size:
        return out
    out[:-1, :-1] = good
    out[-1, :-1] = good[-1, :]
    out[:-1, -1] = good[:, -1]
    out[-1, -1] = good[-1, -1]
    return out & v & inside


def full_cells(mask, shape):
    """Reduce a finer mask to the grid: a vertex counts only if its whole cell is set."""
    h, w = shape
    if mask.ndim == 3:
        mask = mask[..., 0]
    if mask.shape[0] % h or mask.shape[1] % w:
        raise ValueError("The mask is not a whole multiple of the grid")
    return (mask >= 255).reshape(h, mask.shape[0] // h, w, mask.shape[1] // w).all(axis=(1, 3))


def outside(meta, window):
    """True if the patch's bounding box says that it misses the height window."""
    box = meta.get("bbox")
    return bool(box) and (box[0][2] >= window[1] or box[1][2] < window[0])


def read_patch(fetch, files, number, control, window, max_step=44.0):
    """One patch as flat arrays of interior vertices inside the window, or None."""
    meta = json.loads(fetch("meta.json"))
    if outside(meta, window):
        return None
    planes = [tifffile.imread(io.BytesIO(fetch(c + ".tif"))) for c in "xyz"]
    if any(p.ndim != 2 for p in planes):
        raise ValueError("Expected two-dimensional x, y and z planes")
    grid = np.stack(planes, axis=-1).astype(np.float32)
    valid = np.isfinite(grid).all(-1) & (grid > 0).all(-1) & np.all(grid < SHAPE_XYZ, axis=2)
    fit_valid = np.isfinite(grid).all(-1) & np.all(grid != -1, axis=-1) & (grid[..., 2] > 0)
    if "mask.tif" in files:
        mask = tifffile.imread(io.BytesIO(fetch("mask.tif")))
        fit_valid &= full_cells(mask, valid.shape)
        if mask.shape == valid.shape:
            valid &= mask != 0
    erode = meta.get("spiral_patch_erode_cells")
    fitted = kept_by_fit(grid, fit_valid, window, 1 if erode is None else int(erode))
    grid[~valid] = 0
    if not valid.any():
        return None
    try:
        phase, part, _ = lift(grid, valid, control, max_step=max_step)
    except RuntimeError:
        return None
    interior = nd.binary_erosion(part > 0, iterations=1)
    if not interior.any():
        return None
    # Thin out very large patches only.
    stride = max(1, int(np.ceil(np.sqrt(interior.sum() / 12500.0))))
    i, j = np.where(interior)
    if stride > 1:
        choose = (i % stride == 0) & (j % stride == 0)
        if choose.any():
            i, j = i[choose], j[choose]
    dx = grid[i, j + 1] - grid[i, j - 1]
    dy = grid[i + 1, j] - grid[i - 1, j]
    normal = np.cross(dx, dy)
    size = np.linalg.norm(normal, axis=1)
    good = (
        (size > 1e-8)
        & (np.linalg.norm(dx, axis=1) < 2 * max_step)
        & (np.linalg.norm(dy, axis=1) < 2 * max_step)
    )
    normal /= np.maximum(size, 1e-9)[:, None]
    x = grid[i, j]
    good &= (x[:, 2] >= window[0]) & (x[:, 2] < window[1]) & fitted[i, j]
    if not good.any():
        return None
    return dict(
        x=x[good],
        n=normal[good],
        ij=np.column_stack([i, j])[good].astype("i4"),
        phase=phase[i, j][good].astype("f4"),
        comp=part[i, j][good],
        patch=np.full(good.sum(), number, dtype=np.int32),
    )


def sources(root):
    """Yield (number, name, file names, reader) for a folder of patches or of patches-*.zip files."""
    root = Path(root)
    archives = [root] if root.is_file() else sorted(root.glob("patches-*.zip"))
    if archives:
        for n, archive in enumerate(archives):
            stem = archive.stem.split("-")[-1]
            base = 100 * int(stem) if stem.isdigit() else 100000 * n
            with zipfile.ZipFile(archive) as z:
                grouped = defaultdict(list)
                for key in z.namelist():
                    folder, name = key.rsplit("/", 1)
                    if name:
                        grouped[folder].append(name)
                for j, folder in enumerate(sorted(grouped)):
                    yield (
                        base + j,
                        folder.rsplit("/", 1)[-1],
                        grouped[folder],
                        lambda key, z=z, folder=folder: z.read(folder + "/" + key),
                    )
        return
    if (root / "verified_patches").is_dir():
        root = root / "verified_patches"
    folders = sorted(p for p in root.iterdir() if (p / "x.tif").is_file())
    for j, folder in enumerate(folders):
        yield j, folder.name, [f.name for f in folder.iterdir()], (
            lambda key, folder=folder: (folder / key).read_bytes()
        )


def in_fold(name, fold, folds, salt="PHercParis4-20261019-v1|"):
    """Fixed split of the patches by name. The fits held out fold 0 of 5."""
    code = hashlib.sha256((salt + name).encode()).digest()
    return int.from_bytes(code[:8], "big") % folds == fold


def load(root, window, control, hold_out=None, progress=None):
    """All patch vertices in the window, plus the number to name table."""
    arrays, names = [], {}
    for count, (number, name, files, fetch) in enumerate(sources(root), 1):
        if progress and count % 2000 == 0:
            progress(count)
        if not {"meta.json", "x.tif", "y.tif", "z.tif"} <= set(files):
            continue
        if hold_out and in_fold(name, *hold_out):
            continue
        data = read_patch(fetch, files, number, control, window)
        if data is not None:
            arrays.append(data)
            names[number] = name
    if not arrays:
        raise ValueError("No usable patch inside this height window")
    return {k: np.concatenate([d[k] for d in arrays]) for k in arrays[0]}, names
