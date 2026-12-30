# Data sources

All inputs come from the Vesuvius Challenge open data for PHerc. Paris 4. Nothing of it is stored here except the links, the pictures and the tables derived from it, and lists of files, sizes, hashes and block positions (`tiecount/data/`, `patchties/patches.csv.gz`, `examples/demo.json`).

| What | Source | Terms |
|---|---|---|
| CT volume `20260411134726` (scan `20260311024914`, 2.4 µm, used at 9.6 µm) | [volume record](https://scrollprize.org/data_browser/PHercParis4) | CC BY-NC 4.0 |
| Gradient and normal fields, winding rays, scroll axis | [October 2026 spiral release](https://vesuvius-challenge-open-data.s3.us-east-1.amazonaws.com/PHercParis4/representations/spiral/20260411134726-spiral-dataset-20261019084150/umbilicus.json), folder `20260411134726-spiral-dataset-20261019084150` | Vesuvius Challenge open data, see the record |
| Verified patches, outer shell, marked windings, hand-made fibre traces | same release. villa finds the overlaps between the patches itself | same |
| Automatic fibre traces, only for the [fits with that input](../results/README.md#with-the-teams-fibre-traces) | [fibers.afv](https://dl.ash2txt.org/datasets/spiral_datasets/PHercParis4/fibers.afv) on the data server of the Vesuvius Challenge | same |
| Winding surface model v3 (optional) | [scrollprize/winding_surface_model_v3](https://huggingface.co/scrollprize/winding_surface_model_v3), revision `c465422` | no licence tag when read, not included here |
| villa at `521da2e0150349d3cbff46c549b5cec9ed479a37` | [ScrollPrize/villa](https://github.com/ScrollPrize/villa/tree/521da2e0150349d3cbff46c549b5cec9ed479a37) | MIT |

## What a run downloads

All downloads are plain HTTPS reads from the open data bucket of the Vesuvius Challenge. No account is needed.

| Command | Download | Time measured |
|---|---|---|
| `python examples/demo.py` | 26 MB: 14 patches, 58 CT tiles, the fields between the patches | 40 to 44 s in three runs |
| `python -m patchties patches --window 8500 9000 --out verified_patches` | 604 MB: the 1,959 verified patches that reach into the window | 1 min 13 s |
| `python -m patchties make ... --window 8500 9000 --hold-out 0 5 --fetch --max-mib 1024` | 484 MB of fields | 6 min 33 s and 6 min 16 s in two runs, 0.60 GB of memory |

The times are from one workstation with one CPU thread. Nearly all of it is waiting for the server: `make` needs less than a minute of computing, the demo about one second. They were not timed on a laptop.

`patches` checks every patch against a stored hash and does not fetch complete patches again. All 22,563 verified patches together are 1.8 GB. With the AWS command line tool they can be copied at once:

```
aws s3 sync --no-sign-request s3://vesuvius-challenge-open-data/PHercParis4/representations/spiral/20260411134726-spiral-dataset-20261019084150/verified_patches verified_patches
```

`make` and `tiecount run` read only the needed blocks of the fields, by byte range, and only with `--fetch`, up to `--max-mib`. `python -m tiecount plan PAIRS.csv --cache cache` prints the size for a list of point pairs without a network call. Every crossing block and the small tables are checked against stored SHA-256 values. Field blocks are checked where a reference hash is known.

A complete local copy of the release works with `--release FOLDER` instead of `--cache` and is never written to.

## Coordinates

XYZ in 9.6 µm voxels of the spiral release (level 2 of the 2.4 µm scan). `--frame l0` accepts 2.4 µm coordinates and divides by four. Endpoints must lie between (8, 8, 8) and (8160, 8160, 18936), at most 320 voxels (3.07 mm) apart.
