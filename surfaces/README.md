# Complete windings of the fits, with and without links

120 complete windings of PHerc. Paris 4, z 8,500 to 9,000 (9.6 µm voxels, 4.8 mm high), from each of the four full fits at villa's default weights: seeds 101 and 211, with the 2,474 links and without. About 526 cm² of surface per fit (area of the mesh; `windings.csv` and `table.py` give about 497 cm², cut length times height). They were written from the saved models with villa's own `save_mesh` (commit `521da2e`): windings 10 to 129, which are all output windings inside the outer shell (winding 130). The variant in which villa puts the verified patches into the surface is not used, because it would hide mistakes of the fit.

**The links help here too, by a small amount. No surface is free of steps across sheets.**

![First quarter of one turn laid flat: without links, with links, the team's surface](turn_first_quarter.jpg)

One turn laid flat from the exported files, first quarter of its length. The picture shows papyrus texture only. It is a technical test, no reading is intended, and no ink model was run. The turn was picked by a rule: the winding on which most hand-marked points lie in the fit without links, seed 101. [The whole turn, 79 mm, in four rows](turn_flat.jpg), [in one piece](turn_flat_full.jpg). At 12° to 22° the surface without links cuts through a stack of sheets, which shows as rings like those in wood. With links most of this place shows the crossing fibres of one sheet. At 22° to 26° both surfaces cut through several sheets. This is what one sees by eye.

![Cross-sections at six places drawn by lot](sections_by_lot.jpg)

The same turn in XY cross-sections at places drawn by lot (`random.Random(20261231)`): three from the whole turn, three from the part where the two surfaces lie on different sheets. That part is 19 % of the turn seen from the surface without links and 15 % seen from the one with links. No place was replaced. In place 4 the surface with links is the one that leaves the team's surface. [The turn in the whole slice](turn_in_section.jpg).

## Measured on all windings

| All 120 windings, 25 slices | No links, 101 | Links, 101 | No links, 211 | Links, 211 | Gain, both seeds (95 % interval) |
|---|---:|---:|---:|---:|---|
| On papyrus: predicted sheet within 4 voxels (38 µm) | 71.0 % | 73.0 % | 71.3 % | 72.7 % | +1.7 (+1.1 to +2.3) |
| Predicted sheet within 2 voxels (19 µm) | 53.1 % | 56.1 % | 53.6 % | 55.7 % | +2.6 (+1.9 to +3.3) |
| Scan above the paper threshold (82 of 255) | 58.8 % | 60.2 % | 59.0 % | 59.8 % | +1.1 (+0.8 to +1.5) |
| Steps across sheets per metre | 52.0 | 48.0 | 49.8 | 47.9 | -3.0 (-5.7 to -0.3) |
| On one and the same winding of the team's surface | 52.8 % | 61.4 % | 53.4 % | 61.8 % | +8.5 (+5.7 to +11.5) |
| Steps per metre along held-out verified patches | 72.2 | 59.4 | 69.1 | 64.5 | -8.6 (-14.9 to +2.6), not established |
| Steps per metre along the patches in the fit | 18.3 | 13.9 | 16.3 | 14.8 | -2.9 (-4.8 to -1.2) |

`python table.py` recomputes the table. The rules were written before the first number ([RULE.txt](RULE.txt)).

- **On papyrus** uses the team's public m7 surface prediction. Surfaces that run half way between two windings get 60 % within 4 voxels and 38 to 39 % within 2, so much of the first row is chance.
- **Steps across sheets** come from a finder that follows the predicted sheets beside the surface. On verified patches, which should have no steps, it reports 3 to 4 per metre. It finds 66 % of planted steps. Its limits were changed on these two controls, before any fit was measured. Only differences between surfaces mean something.
- **The team's surface** is its published whole-scroll spiral of 26 September 2026 (`spiral-output-generation-19`). It is a comparison, not the truth. It was made with all verified patches, the hand-marked pairs and fibre links, which the fits on this page did not have as input. On the same slices it has 39.9 steps per metre, and 68.2 % of it is within 4 voxels of a predicted sheet. It has 127 turns there, some of them outside the papyrus, so these two numbers are not a ranking.
- The intervals draw blocks of 10 windings by 30 degrees, for the patches whole patches. They do not cover the choice of the window or of two seeds.
- **Not every winding gains.** The share within 4 voxels rises on 77 of 120 windings with seed 101 and on 75 with seed 211. The steps per metre fall on 68 and 58 of 120.
- **The pictured turn is not a clear win.** With links it has fewer steps (42 to 15 per metre with seed 101, 37 to 26 with seed 211), but less of it lies within 4 voxels of a predicted sheet (74 % to 69 %, 72 % to 68 %) and on one winding of the team's surface (69 % to 63 %, 68 % to 63 %).

## With `loss_weight_dense_spacing` at 600

The same measures on the four fits with that setting ([what it is](../results/README.md#weight-600)). Each cell gives seeds 101 and 211.

| All 120 windings, 25 slices | Weight 600 | Weight 600 + links | Links change it by (95 % interval) | Weight 600 minus default, both without links |
|---|---:|---:|---|---|
| Predicted sheet within 4 voxels (38 µm) | 72.1, 72.1 % | 72.7, 72.8 % | +0.7 (+0.1 to +1.3) | +0.9 (−0.2 to +2.2) |
| Predicted sheet within 2 voxels (19 µm) | 53.1, 53.1 % | 54.0, 54.4 % | +1.1 (+0.4 to +1.8) | −0.2 (−1.4 to +1.0) |
| Scan above the paper threshold | 60.5, 60.6 % | 60.8, 60.9 % | +0.3 (−0.0 to +0.7) | +1.6 (+0.6 to +2.8) |
| Steps across sheets per metre | 41.3, 41.2 | 42.6, 42.2 | +1.2 (−0.2 to +2.6) | −9.6 (−16.4 to −3.8) |
| On one and the same winding of the team's surface | 63.8, 63.3 % | 63.3, 62.4 % | −0.7 (−4.4 to +3.1) | +10.5 (+6.7 to +14.1) |
| Steps per metre along held-out verified patches | 108.2, 106.3 | 111.5, 111.2 | +4.1 (+0.1 to +11.9) | +36.6 (+25.9 to +53.1) |
| Steps per metre along the patches in the fit | 33.2, 32.8 | 33.2, 33.2 | +0.2 (−1.2 to +1.5) | +15.8 (+10.2 to +22.0) |

So the setting is a mixed gain. The windings step across sheets less often and stay more on one winding of the team's surface. Whether they lie closer to a predicted sheet is not clear. Along single verified patches the fitted turn number changes far more often.

Weight 600 without links against the default with links: steps across sheets −6.7 per metre (−12.3 to −1.4), within 2 voxels of a sheet −2.8 points (−4.1 to −1.4), steps along the patches in the fit +19 per metre (+13 to +25) and along the held-out patches +45 (+28 to +57). No clear difference within 4 voxels (−0.8, −1.9 to +0.5), on the scan (+0.5, −0.4 to +1.6) and on one winding of the team's surface (+1.9, −2.1 to +5.7).
 `python table.py spacing_600`, run in this folder, recomputes the table. The rule for it was written before these surfaces were made (last part of [RULE.txt](RULE.txt)).

## Files

| File | Content |
|---|---|
| `sample/` | Windings 56 to 66 of both fits with seed 101, as tifxyz (`x.tif`, `y.tif`, `z.tif`, `meta.json`), 3.3 MB. All 480 windings are in the download [`paris4_z8500-9000_windings.zip`](../../../releases/latest) (39 MB) |
| `windings.csv` | One line per winding and surface: area, all measures above |
| `blocks.csv`, `patch_steps.csv` | The sums behind the table. The same two files for weight 600 are in `spacing_600/`. For weights 50 and 150 I measured only the steps along the patches (`spacing_50/`, `spacing_150/`) |
| `table.py`, `measure.py` | Recompute the table (needs numpy); measure any tifxyz folder against the public scan and prediction (needs numpy, numba, numcodecs and tifffile; about 6 seconds for the sample in one slice). On the sample with links `measure.py --slices all` gives the numbers of `windings.csv` |

Coordinates are XYZ in voxels of the 9.6 µm level of volume `20260411134726`. The grid step is 20 voxels (`scale` 0.05), rows run with z, columns run from the outside in, and -1 marks cells outside z 8,500 to 9,000. `area_cm2` in `meta.json` is villa's number: it counts 400 square voxels per cell and comes out about 30 % below the area of the mesh, because the grid is stretched in the scan. Winding numbers are those of each fit. Winding 61 of one fit need not be winding 61 of another everywhere. The rows of `team_generation_19` count the turns of the published grid from the inside, starting at 0.

Data derived from PHerc. Paris 4 data of the Vesuvius Challenge: CC BY-NC 4.0. Scripts: MIT.
