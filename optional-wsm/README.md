# Optional WSM v3 adapter

**What it gives.** On 16,128 point pairs from seven published surfaces of PHerc. Paris 4 the blend is right 14,659 times and v3 alone 14,302 times (90.9 % and 88.7 %, 95 % interval of the gain +0.8 to +3.7 points). On 7,450 hand-marked pairs it is 7,021 against 6,962, which is within chance (-0.1 to +1.8 points). My CPU count alone is right on 6,739 of them, fewer than v3. No spiral fit was run with the blend. The fits in the main README used the CPU count alone.

Use this path if an additional **local phase estimate** is worth the CT and GPU cost. TieCount works without it. The combination uses the signed phase difference between the exact same ordered endpoints as the CPU run.

This directory contains an inference adapter, a normalization implementation, a tile reader and manifests. The upstream model implementation, checkpoint and CT are **external**. Read the source and model terms in [the data page](../docs/DATA.md).

## Already have a compatible measurement?

From the repository root, pass a trusted NPZ from this exact adapter. Keep the same input frame, coordinates and order as the original. The example below uses the cache that the CPU example under "Generate a new measurement" fills.

```bash
python -m tiecount run examples/pairs.csv --cache cache --models parameters --wsm v3.npz --out joint
```

The default method is `bridge_v3`. For review of **unchanged** WSM answers ordered by joint evidence, add `--method v3_check`. A WSM file must contain `a`, `b`, `order_sha256`, `signed`, `valid`, `segments`, `min_alignment`, `min_endpoint_band`, `orientation_strength`, `checkpoint`, `source_digest` and `precision`. The loader checks coordinate equality, order hash, model and adapter identifiers, vector shapes, Boolean validity, finite supported values and precision. Metadata checks are safeguards against mixing runs. Use measurements you trust.

## Generate a new measurement

Work from the repository root. First run the CPU example (12 MB, under a minute): `python -m tiecount run examples/pairs.csv --cache cache --fetch --models parameters --out sample`. Its `sample/pairs.npz` holds **normalized L2 XYZ** positions. Use a separate CUDA environment for the next steps. The original inference workflow used CUDA BF16 and PyTorch, with compatible torchvision, timm, einops and NumPy. Python 3.11 or 3.12 with a CUDA-compatible PyTorch 2.10 environment is a starting point. The portable package was checked against saved BF16 outputs. The GPU path was not rerun for this release.

1. Provide a local checkout or extracted source tree from [VILLA at 521da2e](https://github.com/ScrollPrize/villa/tree/521da2e0150349d3cbff46c549b5cec9ed479a37) and an authorized copy of [the v3 checkpoint at c465422](https://huggingface.co/scrollprize/winding_surface_model_v3/tree/c465422ef757649cbe3e4c9e0c98316129453e71). The weight file is 1,180,923,329 bytes. Neither is fetched by the setup command.
2. Create a new runtime folder outside the repository. Setup verifies 12 source files and five notice files against their full hashes. It changes one normalization import and checks the resulting model file. The unmodified upstream files stay in your checkout. The local runtime contains the notices under `notices/`.
3. Inspect the CT plan. Use the pinned axis from your local spiral release, or from the CPU cache as shown.

```bash
python optional-wsm/prepare.py --villa /path/to/pinned-villa --out ../wsm-runtime
AXIS=cache/20261019084150/fixed/umbilicus.json
PAIRS=sample/pairs.npz
python ../wsm-runtime/tiles.py --pairs "$PAIRS" --axis "$AXIS" --cache ../wsm-cache
```

The eight example pairs require one 192³ crop and eight uncompressed 128³ chunks, or 16 MiB. For other inputs inspect the plan before choosing a budget. The optional CT reader caps the uncompressed chunk footprint including cache hits. The default is 128 MiB. Model weights, metadata, work arrays, retries and output files are separate.

### Local CT

The registered [2.4 µm volume at pyramid level 2](https://vesuvius-challenge-open-data.s3.us-east-1.amazonaws.com/PHercParis4/volumes/20260411134726-2.400um-0.2m-78keV-masked.zarr/2/.zarray) is a Zarr v2 array. The reader expects uncompressed uint8, C order, ZYX shape `(18946,8174,8174)`, `128³` chunks and slash-separated keys. Point to the directory containing `.zarray` for **level 2**.

```bash
python ../wsm-runtime/tiles.py --pairs "$PAIRS" --axis "$AXIS" --cache ../wsm-cache --zarr-l2 /data/20260411134726-2.400um-0.2m-78keV-masked.zarr/2 --max-mib 16
```

Local import copies only required chunks to a fresh cache. Missing chunks fail by default. Use `--allow-sparse-fill` only with a known complete sparse volume in which missing objects mean zero. A partial mirror can look identical to a complete sparse dataset.

### Explicit online CT alternative

The following command opts in to HTTPS access for selected chunks of the pinned public volume. It reveals the selected CT region to that server. The reader verifies the metadata hash and chunk lengths. Only confirmed HTTP 404 responses create zero-fill markers. There is no independent checksum for every CT chunk.

```bash
python ../wsm-runtime/tiles.py --pairs "$PAIRS" --axis "$AXIS" --cache ../wsm-cache --fetch --max-mib 16
```

### Run and combine

```bash
python ../wsm-runtime/wsm.py --pairs "$PAIRS" --axis "$AXIS" --cache ../wsm-cache --ckpt /path/to/winding_surface_model_v3.pt --out v3.npz
python -m tiecount run examples/pairs.csv --cache cache --models parameters --wsm v3.npz --out joint
```

The model loader requires the exact pinned weight hash and uses tensor-only deserialization with strict EMA matching. The GPU stage defaults to `cuda:0` with BF16. Add `--fp32` on a device without BF16. FP32 may change the result or require more memory. For large jobs, use `--limit 1` on the planner and runner for a smoke test, then use a fresh output path for the complete set. A partial measurement cannot be combined with more rows.

Use a separate cache per source, model runtime and precision. `--rerun` forces fresh measurements. `--save-fields` additionally stores about 4.2 MiB of derived arrays per crop. A changed CT cache can invalidate earlier summaries. The adapter does not estimate global gauge consistency.

## Measurement convention

The planner splits long pairs at a maximum axial displacement of 156 voxels per piece. It places both endpoints inside a 192³ cube, targeting at least 16 voxels of context except at volume edges. A standard nonzero population z-score is implemented in PyTorch. Equality to the native compiled normalizer has not been established.

The full forward pass gives `base_96 + phasor_delta_96`. Trilinear interpolation follows `align_corners=False`. Neighboring piece signs are reconciled using gradient agreement at their common endpoint. Radial gradient contributions at the start, middle and end orient the sum outward. The combination uses `signed`. The auxiliary `pred` field uses a radial-order convention and is not consumed by TieCount. Flat gradients, folds and crop boundaries can make the sign unreliable.
