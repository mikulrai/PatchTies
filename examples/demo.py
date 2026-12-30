"""Make the links between 14 verified patches of PHerc. Paris 4 from public data, compare them
with the released links and draw them on the CT.

    python examples/demo.py

Everything is written to the folder `demo` (or --out). Downloads 26 MB from the open data server
of the Vesuvius Challenge. Needs no GPU.
"""

# ruff: noqa: E402
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
import sys
import time

import numpy as np
import tifffile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from patchties import __main__ as patchties
from tiecount.download import Fetcher, atomic_bytes

WINDOW = (8500, 9000)
OVERVIEW = (4710, 1740, 1230, 8790)  # x, y, side and height of the large picture, 9.6 um voxels
HALF = 44  # half the side of a close-up, in voxels
CHUNK = 128


def fetch_listed(entries, folder, server):
    """Download the files or byte ranges named in demo.json. Each has a stored SHA-256."""
    for e in entries:
        path = folder / e["path"]
        if path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == e["sha256"]:
            continue
        if "start" in e:
            data = server.get(e, e["start"], e["start"] + CHUNK**2)
            if hashlib.sha256(data).hexdigest() != e["sha256"]:
                raise ValueError("Unexpected content of " + e["key"])
        else:
            data = server.get(e)
        atomic_bytes(path, data)


def plane_name(level, z, cy, cx):
    return f"ct/level{level}_z{z}_{cy}_{cx}.u8"


def ct_crop(folder, level, z, x0, y0, size):
    """A square of one CT slice. Chunks that the server does not have are empty."""
    out = np.zeros((size, size), np.uint8)
    for cy in range(y0 // CHUNK, (y0 + size - 1) // CHUNK + 1):
        for cx in range(x0 // CHUNK, (x0 + size - 1) // CHUNK + 1):
            path = folder / plane_name(level, z, cy, cx)
            if not path.is_file():
                continue
            tile = np.frombuffer(path.read_bytes(), np.uint8).reshape(CHUNK, CHUNK)
            y, x = cy * CHUNK - y0, cx * CHUNK - x0
            a, b, c, d = max(y, 0), min(y + CHUNK, size), max(x, 0), min(x + CHUNK, size)
            out[a:b, c:d] = tile[a - y : b - y, c - x : d - x]
    return out


def views(links):
    """(level, z, x0, y0, size) in the voxels of that level: the overview, then one per link."""
    x, y, side, z = OVERVIEW
    out = [(3, z // 2, x // 2, y // 2, side // 2)]
    for r in links:
        cx, cy, cz = (round((float(r["a" + k]) + float(r["b" + k])) / 2) for k in "xyz")
        out.append((2, cz, cx - HALF, cy - HALF, 2 * HALF))
    return out


def cut(grid, z0):
    """Line segments (x, y) where a patch grid crosses the height z0."""
    ok = np.isfinite(grid).all(-1) & (grid > 0).all(-1)
    a, b, c, d = (grid[i : i + len(grid) - 1, j : j + grid.shape[1] - 1]
                  for i, j in ((0, 0), (0, 1), (1, 0), (1, 1)))  # fmt: skip
    good = ok[:-1, :-1] & ok[:-1, 1:] & ok[1:, :-1] & ok[1:, 1:]
    out = []
    for corners in ((a, b, c), (d, c, b)):
        t = np.stack([p[good] for p in corners], axis=1).astype(float)  # triangle, corner, xyz
        above = t[..., 2] >= z0
        t, above = t[above.any(1) & ~above.all(1)], above[above.any(1) & ~above.all(1)]
        ends = []
        for i, j in ((0, 1), (1, 2), (2, 0)):
            dz = t[:, j, 2] - t[:, i, 2]
            w = (z0 - t[:, i, 2]) / np.where(dz == 0, 1, dz)
            p = t[:, i, :2] + w[:, None] * (t[:, j, :2] - t[:, i, :2])
            ends.append(np.where((above[:, i] != above[:, j])[:, None], p, np.nan))
        ends = np.stack(ends, axis=1)
        out.append(ends[np.isfinite(ends[..., 0])].reshape(-1, 2, 2))
    return np.concatenate(out)


def draw(folder, links, out):
    """Left: the patches on one slice. Right: each link at its own height."""
    from PIL import Image, ImageDraw, ImageFont

    big, small, gap, top = 1080, 352, 24, 96
    yellow, orange, blue, white = (255, 214, 64), (255, 140, 40), (90, 190, 255), (255, 255, 255)
    font, bold = ImageFont.load_default(22), ImageFont.load_default(27)
    page = Image.new("RGB", (3 * gap + big + 3 * small + 2 * 12, top + big + gap), (16, 17, 20))
    pen = ImageDraw.Draw(page)
    grids = {}
    for p in sorted((folder / "patches").iterdir()):
        grids[p.name] = np.stack([tifffile.imread(p / (k + ".tif")) for k in "xyz"], axis=-1)

    def panel(view, side, traces):
        level, z, x0, y0, size = view
        scale = side / size
        f = 2 ** (level - 2)
        ct = Image.fromarray(ct_crop(folder, level, z, x0, y0, size))
        ct = ct.resize((side, side), Image.Resampling.BICUBIC).convert("RGB")
        d = ImageDraw.Draw(ct)

        def place(p):
            return tuple(((float(v) / f + 0.5 - o) * scale) for v, o in zip(p, (x0, y0)))

        for name, colour, width in traces:
            for s, e in cut(grids[name], z * f):
                d.line([place(s), place(e)], fill=colour, width=width)
        return ct, d, place

    seen = views(links)
    ct, d, place = panel(seen[0], big, [(n, yellow, 3) for n in grids])
    for n, r in enumerate(links, 1):
        x, y = place([(float(r["a" + k]) + float(r["b" + k])) / 2 for k in "xy"])
        d.ellipse([x - 7, y - 7, x + 7, y + 7], outline=white, width=3)
        d.text((x + 12, y - 30), str(n), font=bold, fill=white, stroke_width=3, stroke_fill="black")
    bar = 2000 / 9.6 / 2 * big / seen[0][4]
    d.line([(30, big - 30), (30 + bar, big - 30)], fill=white, width=5)
    d.text((30, big - 68), "2 mm", font=font, fill=white, stroke_width=2, stroke_fill="black")
    page.paste(ct, (gap, top))
    pen.text((gap, 14), f"The 14 patches (yellow) on the CT at z {OVERVIEW[3]:,}", font=bold, fill=white)
    pen.text((gap, 52), "Rings: the links, from all heights of the window. "
             "Not every patch reaches this height.", font=font, fill=(190, 190, 190))  # fmt: skip
    left = 2 * gap + big
    pen.text((left, 14), "Each link at its own height, 0.84 mm wide", font=bold, fill=white)
    pen.text((left, 52), "Orange and blue: the two linked patches. Yellow: the other patches. "
             "White: the link.", font=font, fill=(190, 190, 190))  # fmt: skip
    for n, (r, view) in enumerate(zip(links, seen[1:]), 1):
        pair = [(r["patch_a"], orange, 5), (r["patch_b"], blue, 5)]
        rest = [(k, yellow, 2) for k in grids if k not in (r["patch_a"], r["patch_b"])]
        ct, d, place = panel(view, small, rest + pair)
        a, b = (place([float(r[q + k]) for k in "xy"]) for q in "ab")
        d.line([a, b], fill=white, width=4)
        for p in (a, b):
            d.ellipse([p[0] - 6, p[1] - 6, p[0] + 6, p[1] + 6], fill=white)
        turns = abs(int(r["steps"]))
        d.text((10, 6), f"{n}: {turns} turn{'s' * (turns > 1)}", font=bold, fill=white,
               stroke_width=3, stroke_fill="black")  # fmt: skip
        d.text((10, small - 32), f"z {view[1]:,}", font=font, fill=white, stroke_width=3,
               stroke_fill="black")  # fmt: skip
        k, m = divmod(n - 1, 3)
        page.paste(ct, (left + m * (small + 12), top + k * (small + 12)))
    page.save(out)


def released(names):
    """The released links that join two of these patches."""
    with (ROOT / "links/paris4_z8500-9000.csv").open(newline="") as f:
        return [r for r in csv.DictReader(f) if r["patch_a"] in names and r["patch_b"] in names]


def compare(made, old):
    """Match by the two patches and grid vertices, then compare count, points and score."""
    where = ("patch_a", "i_a", "j_a", "patch_b", "i_b", "j_b")
    values = ("ax", "ay", "az", "bx", "by", "bz", "signed", "quality")
    left = {tuple(r[k] for k in where): r for r in old}
    same = []
    for r in made:
        o = left.pop(tuple(r[k] for k in where), None)
        same.append(o is not None and int(o["steps"]) == int(r["steps"])
                    and all(abs(float(o[k]) - float(r[k])) < 1e-9 for k in values))  # fmt: skip
    return same, len(left)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--out", type=Path, default=Path("demo"), help="folder for everything (default demo)")
    p.add_argument("--no-picture", action="store_true", help="skip the picture, needs no Pillow")
    args = p.parse_args(argv)
    begin = time.monotonic()
    listed = json.loads(Path(__file__).with_name("demo.json").read_text())
    if (args.out / "links").exists():
        p.exit(2, f"{args.out / 'links'} exists already. Delete it or choose another --out.\n")
    server = Fetcher(listed["prefix"], 8 * 2**20)
    print("1. Fetching 14 patches" + ("" if args.no_picture else " and the CT slices of the picture"))
    fetch_listed(listed["patches"] + ([] if args.no_picture else listed["ct"]), args.out, server)
    server.close()
    print(f"   {server.bytes / 1e6:.1f} MB\n2. Making the links (fetches 24 MB of fields first)", flush=True)
    patchties.main(["make", "--patches", str(args.out / "patches"), "--window", *map(str, WINDOW),
                    "--cache", str(args.out / "cache"), "--fetch", "--max-mib", "32",
                    "--out", str(args.out / "links")])  # fmt: skip
    with (args.out / "links/links.csv").open(newline="") as f:
        links = list(csv.DictReader(f))
    names = {q.name for q in (args.out / "patches").iterdir()}
    same, missing = compare(links, released(names))
    print("3. Comparing with links/paris4_z8500-9000.csv\n   no.  turns  score   patches")
    for n, (r, ok) in enumerate(zip(links, same), 1):
        a, b = (r["patch_" + q].removesuffix(".tifxyz") for q in "ab")
        print(f"   {n:3d}  {int(r['steps']):+5d}  {float(r['quality']):.4f}  {a} to {b}  "
              f"{'same as released' if ok else 'NOT in the released file'}")  # fmt: skip
    print(f"   {sum(same)} of {len(links)} links are the released ones, {missing} released links missing")
    if not args.no_picture:
        try:
            draw(args.out, links, args.out / "links/cross_section.png")
            print("4. Picture:", args.out / "links/cross_section.png")
        except ImportError:
            print("4. No picture: install Pillow 10.1 or newer")
    print(f"Done in {time.monotonic() - begin:.0f} s")
    return 0 if all(same) and not missing else 1


if __name__ == "__main__":
    raise SystemExit(main())
