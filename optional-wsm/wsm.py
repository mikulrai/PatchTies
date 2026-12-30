"""Local WSM v3 phase differences at arbitrary XYZ pairs in PHercParis4's 9.6 um frame.
No labels or model fitting. This adapter does not perform global phase graph synchronization.
"""

import argparse
import os
import sys
import time
from pathlib import Path

import numpy as np

from pair_io import array_hash, center, common, read, save
from sources import WSM_SHA, hash_file
from tiles import cache_root, load_tile, plan


def build_model(ckpt, device):
    if hash_file(ckpt) != WSM_SHA:
        raise ValueError(
            "Expected pinned winding_surface_model_v3.pt SHA256 " + WSM_SHA
        )
    sys.path.insert(0, str(Path(__file__).resolve().parent / "vendor"))
    import torch
    from vesuvius.neural_tracing.winding_models.atlas_surface.model import AtlasV9Model

    # Checkpoint header comprises the standard tensor-only serialization types.
    obj = torch.load(str(ckpt), map_location="cpu", weights_only=True)
    cfg = dict(obj["cfg"])
    assert (
        cfg["ct_norm"] == "zscore_nonzero"
        and int(cfg["side"]) == 192
        and int(obj["step"]) == 29000
    )
    model = AtlasV9Model(
        init_backbone="none",
        pooled_phasor_grid=int(cfg.get("pooled_phasor_grid", 0)),
        pooled_phasor_max_turns=float(cfg.get("pooled_phasor_max_turns", 0.55)),
        vit_attention_mode=str(cfg.get("vit_attention_mode", "full")),
        decoder_96_only=bool(cfg.get("decoder_96_only", False)),
        ct_norm=cfg["ct_norm"],
    )
    sd = {
        k.replace("_orig_mod.", "").replace("module.", ""): v
        for k, v in obj["ema_model"].items()
    }
    model.load_state_dict(sd, strict=True)
    model.to(device)
    if device.type == "cuda" and cfg.get("channels_last_3d", True):
        model.enable_channels_last_3d()
    model.eval()
    print(
        "Loaded WSM v3, step 29000 EMA, parameters",
        sum(p.numel() for p in model.parameters()),
        "device",
        device,
        flush=True,
    )
    return model


def infer(model, tile, device, fp32):
    import torch

    with (
        torch.inference_mode(),
        torch.amp.autocast(
            device_type=device.type,
            dtype=torch.bfloat16,
            enabled=(not fp32 and device.type == "cuda"),
        ),
    ):
        data = torch.from_numpy(np.ascontiguousarray(tile)).to(device)[None, None]
        out = model(data)
    # Official predict_tile_batch. Phase-only forward omits the refined phasor.
    phi = (out["base_96"].float() + out["phasor_delta_96"].float())[0, 0].cpu().numpy()
    bp = torch.nn.functional.avg_pool3d(out["band"].float().sigmoid(), 2, 2)
    bp = (bp[0, 0] * 255.0).round().to(torch.uint8).cpu().numpy()
    if phi.shape != (96, 96, 96) or not np.all(np.isfinite(phi)):
        raise FloatingPointError("Bad phase output")
    return phi, bp


def sample(vol, xyz):
    """Exact align_corners=False interpolation from a 96-cube to physical 192-cube coordinates."""
    pos = np.clip((np.asarray(xyz, float)[..., ::-1] + 0.5) * 0.5 - 0.5, 0, 95)
    lo = np.floor(pos).astype(int)
    frac = pos - lo
    val = np.zeros(pos.shape[:-1], float)
    for bit in np.ndindex((2,) * 3):
        idx = np.minimum(lo + bit, 95)
        val += vol[tuple(np.moveaxis(idx, -1, 0))] * np.prod(
            np.where(bit, frac, 1.0 - frac), axis=-1
        )
    return val


def local(phi, band, u, v, origin):
    # Emit two endpoint and one midpoint gradient for sign transport and diagnostics.
    points = np.stack((u, (u + v) * 0.5, v), axis=1) - origin[::-1]
    eps = np.r_[np.zeros((1, 3)), np.eye(3) * 2, -np.eye(3) * 2]
    vals = sample(phi, points[:, :, None, :] + eps)
    delta = vals[:, 2, 0] - vals[:, 0, 0]
    grad = (vals[:, :, 1:4] - vals[:, :, 4:7]) * 0.25
    prob = sample(band, points) / 255.0
    return np.column_stack([delta, grad.reshape(-1, 9), prob])


def combine(idx, u, v, axis, observed):
    """Use adjacent phase gradients to align signs between tile gauges.
    q is sign-invariant. signed uses radial gradient orientation, independently
    of the radial sign used later for pred. Both are adapted conventions.
    """
    grad = observed[:, 1:10].reshape(-1, 3, 3)
    pt = (u + v) * 0.5
    radial = pt[:, :2] - center(pt[:, 2], axis)
    radial /= np.maximum(1.0e-12, np.linalg.norm(radial, axis=1)[:, None])
    score = np.einsum("nij,nj->n", grad[:, :, :2], radial)
    links = np.flatnonzero(idx[1:] == idx[:-1]) + 1
    align = np.ones(len(idx))
    agreement = np.ones(len(idx))
    for j in links:
        g = grad[j - 1, 2]
        h = grad[j, 0]
        dot = g @ h
        align[j] = align[j - 1] * (-1.0 if dot < 0 else 1.0)
        agreement[j] = abs(dot) / max(1.0e-15, np.linalg.norm(g) * np.linalg.norm(h))
    starts = np.r_[0, np.flatnonzero(np.diff(idx)) + 1]
    summed = np.add.reduceat(align * observed[:, 0], starts)
    orient = np.add.reduceat(align * score, starts)
    signed = summed * np.where(orient < 0, -1.0, 1.0)
    end = np.r_[starts[1:] - 1, len(idx) - 1]
    return dict(
        q=np.abs(summed),
        signed=signed,
        valid=np.isfinite(summed),
        segments=np.bincount(idx),
        source_axis_delta=summed,
        min_alignment=np.minimum.reduceat(agreement, starts),
        min_endpoint_band=np.minimum(observed[starts, 10], observed[end, 12]),
        orientation_strength=np.abs(orient)
        / np.maximum(
            np.add.reduceat(np.linalg.norm(grad, axis=2).sum(1), starts), 1.0e-12
        ),
    )


def atomic_save(path, **items):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + f".{os.getpid()}.tmp")
    with tmp.open("wb") as f:
        np.savez(f, **items)
    tmp.replace(path)


def evaluate(args, a, b, axis):
    import torch

    dev = torch.device(args.device)
    if dev.type == "cuda" and not args.fp32 and not torch.cuda.is_bf16_supported():
        raise RuntimeError("Need a BF16 GPU or --fp32")
    start = time.monotonic()
    ckpt = args.ckpt or args.cache / "winding_surface_model_v3.pt"
    model = build_model(ckpt, dev)
    idx, origins, u, v = plan(a, b)
    unique, first, inv = np.unique(
        origins, axis=0, return_index=True, return_inverse=True
    )
    inv = inv.ravel()
    obs = np.full((len(idx), 13), np.nan)
    mode = "fp32" if args.fp32 else "bf16"
    code = Path(__file__).resolve().parent
    digest = (
        hash_file(code / "wsm.py")[:10]
        + hash_file(
            code
            / "vendor/vesuvius/neural_tracing/winding_models/atlas_surface/model.py"
        )[:10]
    )
    base = args.cache / f"v3-{WSM_SHA[:12]}-{mode}-{digest}"
    root = cache_root(args.cache)
    num_runs = 0
    for nth, t in enumerate(np.argsort(first), 1):
        origin = unique[t]
        key = "_".join(map(str, origin))
        rows = np.flatnonzero(inv == t)
        summary = (
            base / "summary" / (key + "-" + array_hash(u[rows], v[rows])[:20] + ".npz")
        )
        fields = base / "fields" / (key + ".npz")
        if (
            summary.exists()
            and not args.rerun
            and (not args.save_fields or fields.exists())
        ):
            with np.load(summary, allow_pickle=False) as f:
                obs[rows] = f["x"]
        else:
            if fields.exists() and not args.rerun:
                with np.load(fields, allow_pickle=False) as f:
                    phi, band = f["phi"], f["band"]
            else:
                tile = load_tile(root, origin)
                phi, band = infer(model, tile, dev, args.fp32)
                num_runs += 1
                if args.save_fields:
                    atomic_save(fields, phi=phi, band=band)
            obs[rows] = local(phi, band, u[rows], v[rows], origin)
            atomic_save(summary, x=obs[rows])
        if nth in [1, 3, 10, len(unique)] or nth % 50 == 0:
            peak = (
                torch.cuda.max_memory_allocated(dev) / 2**30
                if dev.type == "cuda"
                else 0.0
            )
            print(
                f"{nth}/{len(unique)} crops, {num_runs} model passes, {time.monotonic() - start:.1f}s elapsed, peak allocation {peak:.2f} GiB",
                flush=True,
            )
    if not np.all(np.isfinite(obs)):
        raise FloatingPointError("Non-finite measurements")
    return dict(
        **combine(idx, u, v, axis, obs),
        tile_count=len(unique),
        model_passes=num_runs,
        elapsed_s=time.monotonic() - start,
        checkpoint=WSM_SHA,
        source_digest=digest,
        precision=mode,
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    common(p)
    p.add_argument("--ckpt", type=Path)
    p.add_argument("--device", default="cuda:0")
    p.add_argument("--fp32", action="store_true")
    p.add_argument(
        "--save-fields",
        action="store_true",
        help="Also cache full 96³ phase and probability arrays, ~4.2 MiB/tile",
    )
    p.add_argument(
        "--rerun", action="store_true", help="Ignore saved fields and summary cache"
    )
    args = p.parse_args()
    a, b, axis, dr = read(args)
    save(args, a, b, dr, **evaluate(args, a, b, axis))


if __name__ == "__main__":
    main()
