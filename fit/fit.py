"""Fit villa's spiral to one window of PHerc. Paris 4, with or without PatchTies links.

    python fit/fit.py --window 8500 9000 --seed 101 --out runs/none_101
    python fit/fit.py --window 8500 9000 --seed 101 --out runs/links_101 \\
        --links links/paris4_z8500-9000.csv links/left_out.csv

Run it with the Python of villa's own environment. The model, the losses, the sampling and the
optimiser are villa's `FitContext.step`, unchanged. This file only prepares the inputs, sets the
random draws of each step and measures the result. The marked pairs and the fibre traces are
opened after the last step.

The settings follow the command line of villa's `fit_spiral.py` (MIT, see LICENSE-villa).
"""

from __future__ import annotations

import argparse
from collections import Counter
import csv
import gzip
import hashlib
import itertools
import json
import os
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
VILLA = "521da2e0150349d3cbff46c549b5cec9ed479a37"
VOLUME = "20260411134726-spiral-dataset-20261019084150"
SHAPE = (18946, 8174, 8174)  # ZYX of the release's 9.6 um grid
SCHEDULE = 30000  # length of the learning rate schedule, also for shorter runs
# Counts per step that villa's command line scales with the height of the window.
SCALED = (
    "sample_count_patches_per_step", "sample_count_patches_per_step_for_dt",
    "sample_count_relative_winding_pcls", "sample_count_absolute_winding_pcls",
    "sample_count_unattached_pcls_per_step", "sample_count_tracks_per_step",
    "sample_count_dense_normal_points", "sample_count_fiber_direction_points",
    "sample_count_winding_model_relative_pairs", "sample_count_winding_model_density_pairs",
    "sample_count_regularisation_points", "sample_count_shell_samples",
)  # fmt: skip
# Inputs of a villa fit that these fits leave out: everything traced or marked by hand.
LEFT_OUT = (
    "input_use_fibers", "input_use_tracks", "input_use_fiber_directions",
    "input_use_pcl_absolute", "input_use_pcl_same_winding",
    "input_use_pcl_drawn_control_points", "input_use_gradient_magnitude",
)  # fmt: skip


def arguments():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--villa", type=Path, default=Path(os.environ.get("VILLA", "villa/spiral-fitting")),
                   help="spiral-fitting folder of villa at commit 521da2e")  # fmt: skip
    p.add_argument("--inputs", type=Path, default=Path("inputs"), help="folder made by prepare.py")
    p.add_argument("--window", type=int, nargs=2, default=(8500, 9000), metavar=("Z0", "Z1"))
    p.add_argument("--links", type=Path, nargs="*", default=[], help="link tables; none for the control")
    p.add_argument("--overlaps", type=Path, help="default: fit/overlaps_zZ0-Z1.csv.gz")
    p.add_argument("--seed", type=int, default=101)
    p.add_argument("--steps", type=int, default=SCHEDULE)
    p.add_argument("--spacing-weight", type=float, help="villa's loss_weight_dense_spacing, if not its default")
    p.add_argument("--device", choices=("cuda", "cpu"), default="cuda")
    p.add_argument("--out", type=Path, required=True, help="new folder for the results")
    a = p.parse_args()
    a.overlaps = a.overlaps or HERE / "overlaps_z{}-{}.csv.gz".format(*a.window)
    if not 0 < a.steps <= SCHEDULE:
        p.error(f"--steps must lie between 1 and {SCHEDULE}")
    a.normals = a.inputs / "normals_z{}-{}".format(*a.window)
    for path, maker in ((a.villa / "fit_spiral.py", "villa"), (a.normals, "prepare.py"),
                        (a.overlaps, "overlaps.py"), *((f, "patchties") for f in a.links)):  # fmt: skip
        if not path.exists():
            p.error(f"{path} is missing, it comes from {maker}")
    return a


ARGS = arguments() if __name__ == "__main__" else None
if ARGS:  # villa reads these when it is imported
    sys.path.insert(0, str(ARGS.villa.resolve()))
    os.environ.update(FIT_SPIRAL_DEVICE=ARGS.device, FIT_SPIRAL_PREFETCH="0", WANDB_MODE="disabled",
                      FIT_SPIRAL_VERIFY_WINDING_INFERENCE="1")  # fmt: skip
    os.environ.setdefault("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True")

import object_store_inputs as store  # noqa: E402  villa; it must come before numpy
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402
import torch  # noqa: E402
from config import Config, FitConfig  # noqa: E402
from fit_session import ScrollSpec, SpiralInputPaths  # noqa: E402
import fit_spiral  # noqa: E402
import pcl_views  # noqa: E402
import sample_spiral  # noqa: E402
import satisfaction_metrics as metrics  # noqa: E402
import spiral_helpers as helpers  # noqa: E402
from tifxyz import Patch  # noqa: E402


# ---------------------------------------------------------------- inputs


def settings(window, seed, spacing_weight=None):
    cfg = Config().as_dict()
    cfg.update(z_begin=window[0], z_end=window[1], optimizer_random_seed=seed,
               optimizer_num_training_steps=SCHEDULE, loss_weight_track_radius=0.0,
               loss_weight_track_dt=0.0, **dict.fromkeys(LEFT_OUT, False))  # fmt: skip
    helpers.scale_and_split_counts(cfg, *window, SCALED, world_size=1)
    if spacing_weight is not None:
        cfg["loss_weight_dense_spacing"] = spacing_weight
    return cfg


def read_surface(folder, name=None):
    """A tifxyz folder as villa's Patch, invalid vertices set to -1."""

    def image(path):
        a = np.asarray(Image.open(path))
        return a[..., 0] if a.ndim == 3 else a

    meta = json.loads((folder / "meta.json").read_text())
    xyz = np.stack([image(folder / f"{c}.tif") for c in "xyz"], axis=-1).astype(np.float32)
    valid = np.isfinite(xyz).all(-1) & (xyz != -1).all(-1) & (xyz[..., 2] > 0)
    if (folder / "mask.tif").exists():
        mask, (h, w) = image(folder / "mask.tif"), valid.shape
        valid &= (mask >= 255).reshape(h, mask.shape[0] // h, w, -1).all(axis=(1, 3))
    xyz[~valid] = -1
    if not (valid[:-1, :-1] & valid[1:, :-1] & valid[:-1, 1:] & valid[1:, 1:]).any():
        return None
    return Patch(torch.from_numpy(np.ascontiguousarray(xyz[..., ::-1])),
                 torch.tensor(meta["scale"], dtype=torch.float32), None, None,
                 name or meta["uuid"], meta.get("spiral_patch_erode_cells"))  # fmt: skip


def held_out(name):
    """One patch in five, chosen by its name alone. No link and no overlap may touch it."""
    digest = hashlib.sha256(f"PHercParis4-20261019-v1|{name}".encode()).digest()
    return int.from_bytes(digest[:8], "big") % 5 == 0


def read_patches(folder, cfg):
    """The patches villa would fit in this window, cut and eroded by villa's own functions."""
    window, train, held = (cfg["z_begin"], cfg["z_end"]), {}, {}
    for path in sorted(p for p in folder.iterdir() if (p / "meta.json").exists()):
        patch = read_surface(path, path.name)
        if patch is None or not helpers.patch_intersects_z_roi(patch, *window):
            continue
        if helpers.prepare_patch_for_fit(patch, *window, cfg["patch_erode_patches"]):
            continue
        patch.name = path.name
        patch._sampling_valid_quad_mask_np = helpers.patch_sampling_quad_mask(
            patch, *window, cfg["patch_loss_z_margin"])  # fmt: skip
        (held if held_out(path.name) else train)[path.name] = patch
    return train, held


def point(cid, pid, xyz, turns, patch, ij, edge):
    zyx = np.asarray(xyz, np.float64)[::-1].astype(np.float32)
    return dict(id=pid, collectionId=cid, p=zyx[::-1].tolist(), zyx=zyx, creation_time=0,
                winding_annotation=float(turns),
                on_patch=dict(id=patch, ij=[float(v) for v in ij], edge_uuid=edge))  # fmt: skip


def collection(cid, points, group, role, unit=None, **more):
    meta = dict(winding_is_absolute=False, input_role=role, resident_collection_id=cid, edge_uuid=unit)
    return dict(id=cid, name=f"{role} {cid}", points=points, color=[0.0, 0.0, 0.0], source_file=None,
                sampling_group=group, metadata=meta, **more)  # fmt: skip


def read_links(files, patches, window):
    """Each link becomes one two-point collection, tied to the two named patch vertices.

    villa's own import finds the patch of a point again by its position. Here the row and column
    of the table are used directly, so that no link can end on a neighbouring patch.
    """
    rows = [r for f in files for r in csv.DictReader(f.open(newline=""))]
    rows = [r for r in rows if r["supported"] == "1" and 1 <= abs(int(r["steps"])) <= 6
            and float(r["quality"]) >= 0.99]  # fmt: skip
    rows.sort(key=lambda r: -float(r["quality"]))
    out, seen = {}, Counter(read=len(rows))
    for r in rows:
        ends = [(r["patch_" + c], (int(r["i_" + c]), int(r["j_" + c])),
                 np.array([float(r[c + k]) for k in "xyz"])) for c in "ab"]  # fmt: skip
        if any(held_out(name) for name, _, _ in ends):
            seen["touch a held-out patch"] += 1
        elif not all(window[0] <= xyz[2] < window[1] for _, _, xyz in ends):
            seen["outside the window"] += 1
        elif not all(n in patches and store.on_retained_quad(patches[n], ij) for n, ij, _ in ends):
            seen["on a vertex the fit does not keep"] += 1
        else:
            for name, ij, xyz in ends:
                if not np.allclose(patches[name].zyxs[ij].numpy()[::-1], xyz, rtol=0, atol=0.02):
                    raise SystemExit(f"{name} {ij} is not where the link table says")
            cid = len(out)
            points = {2 * cid + k + 1: point(cid, 2 * cid + k + 1, xyz, k * int(r["steps"]), name, ij,
                                             str(2 * cid + k + 1))
                      for k, (name, ij, xyz) in enumerate(ends)}  # fmt: skip
            out[cid] = collection(cid, points, store.RELATIVE_PCL_GROUP, "object_store")
            seen["used"] += 1
    return out, dict(seen)


def read_overlaps(path, patches, first):
    """Where two patches show the same piece of sheet: point pairs with zero turns between them.

    The table holds what villa's detector finds, see overlaps.py. As in villa, every pair of
    patches weighs the same, however many point pairs it has.
    """
    with gzip.open(path, "rt", newline="") as f:
        rows = list(csv.DictReader(f))
    out = {}
    for (a, b), group in itertools.groupby(rows, key=lambda r: (r["patch_a"], r["patch_b"])):
        if a not in patches or b not in patches:
            raise SystemExit(f"{path.name} names a patch that this fit does not have: {a} or {b}")
        ends = [[(n, (float(r["i_" + c]), float(r["j_" + c])), [float(r[c + k]) for k in "xyz"])
                 for c, n in (("a", a), ("b", b))] for r in group]  # fmt: skip
        ends = [e for e in ends if all(store.on_retained_quad(patches[n], ij) for n, ij, _ in e)]
        unit = "overlap-" + hashlib.sha256(f"{a}\n{b}".encode()).hexdigest()[:32]
        for pair in ends:
            cid = first + len(out)
            points = {k: point(cid, k, xyz, 0, n, ij, unit) for k, (n, ij, xyz) in enumerate(pair)}
            out[cid] = collection(cid, points, store.PATCH_OVERLAP_GROUP, "patch_overlap", unit,
                                  sampling_unit=unit, sampling_member_weight=1 / len(ends))  # fmt: skip
    return out


def build(args, cfg):
    train, held = read_patches(args.inputs / "patches", cfg)
    links, seen = read_links(args.links, train, args.window)
    overlaps = read_overlaps(args.overlaps, train, len(links))
    print(f"patches {len(train)}, held out {len(held)}, overlap pairs {len(overlaps)}, links {seen}",
          flush=True)  # fmt: skip
    if args.links and not links:
        raise SystemExit("no usable link in this window")
    inputs = store.FitInputs(None, train, links, {}, [], Counter(), patch_overlaps=overlaps,
                             outer_shell=read_surface(args.inputs / "outer_shell"),
                             manifest=dict(volume_uuid=VOLUME))  # fmt: skip
    inputs.report = lambda max_named=5: ["inputs read by fit.py, without an object store"]
    context = fit_spiral.FitContext(
        FitConfig(cfg),
        scroll=ScrollSpec("PHercParis4", 9.6, "CW", base_shape_zyx=SHAPE, lasagna_scale=4),
        paths=SpiralInputPaths(volume_uuid=VOLUME, umbilicus=str(args.inputs / "umbilicus.json"),
                               winding_inference=str(args.inputs / "winding_inference"),
                               lasagna=str(next(args.normals.glob("lasagna-*.json"))),
                               cache_directory=str(args.normals)),
        object_store_inputs=inputs, build_lasagna_packs=False)  # fmt: skip
    context.check_cuda_ready()
    context.load_host_inputs()
    context.out_path = str(args.out)
    context.build_device_state()
    return context, held, dict(train=len(train), held_out=len(held), overlaps=len(overlaps), links=seen)


# ---------------------------------------------------------------- the fit


def fit(context, seed, steps):
    """villa's step, with the random draws set anew before each one.

    Links add draws to a step. With one running stream the fits with and without links would see
    different patches, points and rays from the second step on. This way they see the same ones.
    """
    log, start = [], time.monotonic()
    for i, s in enumerate(np.random.default_rng(seed).integers(0, 2**32 - 1, size=steps)):
        np.random.seed(int(s))
        torch.manual_seed(int(s))
        loss, parts, _, _ = context.step(i)
        if i in (0, steps - 1) or (i + 1) % 100 == 0:
            log.append(dict(step=i + 1, loss=float(loss), **{k: float(v) for k, v in parts.items()}))
            print(json.dumps(log[-1]), f"{time.monotonic() - start:.0f} s", flush=True)
            if not np.isfinite(log[-1]["loss"]):
                raise SystemExit("the loss is not finite")
    return log


# ---------------------------------------------------------------- what came out


def write(path, head, rows):
    with path.open("w", newline="") as f:
        csv.writer(f).writerows([head, *rows])


def marked_pairs(path, window):
    """Pairs of points in one marked group, 1 to 6 turns apart, both in the window.

    Groups that touch z 10,000 to 11,000 are left out: the link score was trained there.
    """
    groups = json.loads(path.read_text())["collections"]
    for key in sorted(groups):
        by_turn = {}
        for p in groups[key]["points"].values():
            if abs(p["wind_a"] - round(p["wind_a"])) < 1e-6:
                by_turn.setdefault(round(p["wind_a"]), []).append(p["p"])
        pairs = [(a, b, v - u) for u, v in itertools.combinations(sorted(by_turn), 2) if v - u <= 6
                 for a, b in itertools.product(by_turn[u], by_turn[v])]  # fmt: skip

        def inside(z, lo, hi):
            return lo <= z < hi

        if any(all(inside(p[2], 10000, 11000) for p in q[:2]) for q in pairs):
            continue
        for a, b, turns in pairs:
            if all(inside(p[2], *window) and not inside(p[2], 10000, 11000) for p in (a, b)):
                yield key, a, b, turns


def fibre_strips(folder, cfg):
    """The team's hand-traced fibres as villa's strips, each trace on its own."""
    catalog = {}
    for cid, path in enumerate(sorted(folder.glob("*.json")), 1):
        doc = json.loads(path.read_text())
        control, line = (np.asarray([p["position"] if isinstance(p, dict) else p
                                     for p in doc.get(k) or []], np.float32).reshape(-1, 3) * 0.25
                         for k in ("control_points", "line_points"))  # fmt: skip  2.4 um to 9.6 um
        curve, start, _ = helpers.fiber_control_span(control, line)
        if not ((curve[:, 2] >= cfg["z_begin"]) & (curve[:, 2] < cfg["z_end"])).any():
            continue
        _, kept = helpers._decimate_ordered_points_min_spacing(
            curve, cfg["pcl_fiber_min_point_spacing"], return_indices=True, force_keep=set())
        points = {int(start + i): dict(id=int(start + i), collectionId=cid, p=curve[i].tolist(),
                                       zyx=curve[i][::-1], winding_annotation=np.nan, creation_time=0,
                                       orig_index=int(start + i)) for i in kept}  # fmt: skip
        catalog[path.name] = dict(
            id=cid, name=path.name, points=points, source_file=None, color=[0.0, 0.0, 0.0],
            metadata=dict(hv_classification=doc.get("hv_classification") or {},
                          fiber_num_control_points=len(control)))  # fmt: skip
    _, strips, _, _ = pcl_views.fiber_training_views(
        pcl_views.prepare_fiber_catalog(catalog), [], {}, z_begin=cfg["z_begin"], z_end=cfg["z_end"],
        z_margin=0, min_point_spacing=cfg["pcl_unattached_pcl_min_point_spacing"],
        vertical_min_z_fraction=cfg["pcl_vertical_fiber_min_z_fraction"],
        vertical_min_auto_certainty=cfg["pcl_vertical_fiber_min_auto_certainty"],
        vertical_radial_offset=pcl_views.vertical_fiber_radial_offset(cfg))  # fmt: skip
    return strips


@torch.no_grad()
def measure(context, held, inputs, out):
    context._bind_transform_to_current_parameters()
    cfg, warp, dr = context.config, context.slice_to_spiral_transform, context.dr_per_winding
    window = cfg["z_begin"], cfg["z_end"]

    pairs = list(marked_pairs(inputs / "relative_windings.json", window))
    if pairs:
        zyx = np.array([(a, b) for _, a, b, _ in pairs])[:, :, ::-1].astype(np.float32)
        flat = warp(torch.from_numpy(np.ascontiguousarray(zyx)).to(dr.device).reshape(-1, 3))
        theta, _, radius = sample_spiral.get_theta_and_radii(flat.reshape(-1, 2, 3)[..., 1:], dr)
        turns = torch.diff(radius, dim=-1) + sample_spiral.get_theta_crossing_step_adjustments(theta, dr)
        turns = (turns[:, 0] / dr).cpu().numpy()
        write(out / "pairs.csv", ["group", "marked_turns", "fitted_turns"],
              [(g, t, float(v)) for (g, _, _, t), v in zip(pairs, turns, strict=True)])  # fmt: skip

    result = metrics.evaluate_patch_satisfaction_packed(
        warp, dr, list(held.values()), fit_spiral.PatchAtlas(held, device=context.device), *window,
        include_splicing=False).profiles["strict"]  # fmt: skip
    write(out / "held_out_patches.csv", ["patch", "area", "satisfied"],
          zip(held, result.total_areas.tolist(), result.satisfied_areas.tolist(), strict=True))  # fmt: skip

    strips = fibre_strips(inputs / "eval_fibers", cfg)
    if strips:
        flat = fit_spiral.get_or_build_unattached_pcl_flat
        good, size, _ = metrics.get_unattached_pcl_satisfied_counts(warp, dr, strips, flat)
        where, _, _ = metrics._build_strip_spiral_context(warp, dr, flat(strips, dr.device), len(strips))
        turns = (where["normalised_radii"] / dr).cpu().numpy().astype(float)
        size = size.cpu().numpy()
        jumps = [int((np.abs(np.diff(t)) >= 0.5).sum()) for t in np.split(turns, np.cumsum(size)[:-1])]
        write(out / "fibre_traces.csv", ["trace", "points", "steps", "satisfied", "jumps"],
              [(s["name"], n, n - 1, g, j) for s, n, g, j in zip(
                  strips, size, good.cpu().numpy(), jumps, strict=True)])  # fmt: skip


def main(args):
    args.out.mkdir(parents=True)
    torch.set_num_threads(1)
    cfg = settings(args.window, args.seed, args.spacing_weight)
    context, held, counts = build(args, cfg)
    start = time.monotonic()
    log = fit(context, args.seed, args.steps)
    record = dict(villa=VILLA, window=args.window, seed=args.seed, steps=args.steps, inputs=counts,
                  links=[dict(file=f.name, sha256=hashlib.sha256(f.read_bytes()).hexdigest())
                         for f in args.links],
                  skipped_steps=int(context.nonfinite_grad_steps), torch=torch.__version__,
                  device=torch.cuda.get_device_name() if args.device == "cuda" else "cpu",
                  training_seconds=round(time.monotonic() - start), settings=cfg, log=log)  # fmt: skip
    if args.device == "cuda":
        record["peak_gpu_mib"] = round(torch.cuda.max_memory_reserved() / 2**20)
    torch.save(context.spiral_and_transform.state_dict(), args.out / "weights.pt")
    measure(context, held, args.inputs, args.out)  # the marks are first read here
    context.close()
    (args.out / "run.json").write_text(json.dumps(record, indent=1) + "\n")
    print("done", args.out, flush=True)


if __name__ == "__main__":
    main(ARGS)
