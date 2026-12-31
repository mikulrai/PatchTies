# Run the fits yourself

`fit.py` runs villa's spiral fit on one window of PHerc. Paris 4, with or without links. It is the program form of the harness that made the fits in `results/`. It repeats the main test, the tests with other weights and the second section. The fits in `confidence_0/`, `without_inference/` and `fibre_traces_input/` and those with other turn counts cannot be repeated from here: there is no option for `shell_min_confidence`, for switching the winding inference off or for reading fibre traces, and the link tables with other counts are not included. It cannot repeat the fits in `three_windows/` either: it always holds out one patch in five, and there none was held out. With the same seed it gives the fit the same patches, points and rays at every step, so two fits differ only by the links.

```
git clone https://github.com/ScrollPrize/villa && git -C villa checkout 521da2e0150349d3cbff46c549b5cec9ed479a37
cd villa/spiral-fitting && uv sync && cd ../..        # villa's own environment, see its README for the system packages

python fit/prepare.py --window 8500 9000 --out inputs                 # 1.5 GB, needs only NumPy
P=villa/spiral-fitting/.venv/bin/python
$P fit/fit.py --window 8500 9000 --seed 101 --out runs/none_101
$P fit/fit.py --window 8500 9000 --seed 101 --out runs/links_101 --links links/paris4_z8500-9000.csv links/left_out.csv
python fit/score.py runs/links_101 runs/none_101                      # needs only NumPy
```

The published fits had 2,474 links: the 2,468 in `links/paris4_z8500-9000.csv` and the six in `links/left_out.csv`. Give only the first file to fit the released set. That set alone was fitted once, through a villa store ([result](../results/README.md#from-an-imported-file)).

For the tests with villa's `loss_weight_dense_spacing` at another value add `--spacing-weight 600` (or 150, or 50). Without that option villa's default of 12 is used.

`score.py` prints for each run the hand-marked pairs with the right number of turns, the held-out patch area, the satisfied points and the jumps along the fibre traces, and the first run minus the second with a 95 % interval over whole groups. Give four runs (links, none, links, none) to get the mean of two seeds.

## What it needs

One NVIDIA card with 3 GB of free memory (this window took 2.3 GB) and about 6 GB of main memory. My fits of 30,000 steps took 61 to 109 minutes on an RTX A4000 or A5000, mostly with other jobs on the same card. The first run on a card also compiles its kernels, which took almost five minutes here. `--device cpu --steps 2` tries the whole path without a card in a few minutes.

`prepare.py` reads these files of the release `20260411134726-spiral-dataset-20261019084150` (`PHercParis4/representations/spiral/` in the challenge's open data bucket) and puts them in `inputs/`:

| Input | Size | Used for |
|---|---:|---|
| `verified_patches/`, the 1,959 whose box meets the window | 604 MB | fit; one in five is held out and only scored |
| `lasagna_inputs/…respool_g4_pair`, the 5,739 blocks of the window | 380 MB | fit (normals) |
| `winding_inference/`, without `filter_audit` | 175 MB | fit (winding rays) |
| `outer_shell/` | 11 MB | fit |
| `umbilicus.json` | 12 kB | fit (scroll axis) |
| `eval_fibers/` | 299 MB | score only |
| `relative_windings.json` | 0.8 MB | score only (hand-marked pairs) |

To find the patches of a window it first reads the 22,563 small description files, which takes some minutes. The overlaps between the patches are in `overlaps_z8500-9000.csv.gz`. villa's own detector made them from the training patches (`overlaps.py`). `fit.py` opens the two score inputs only after the last step, when the weights are saved.

For another window run `prepare.py` with that window into the same folder, then `$P fit/overlaps.py --window START STOP --out fit/overlaps_zSTART-STOP.csv.gz` (`fit.py` looks for that name), then `fit.py` with a link table for that window. For the second section of the main README that is:

```
python fit/prepare.py --window 15300 15800 --out inputs
$P fit/fit.py --window 15300 15800 --seed 101 --out runs/second_links_101 --links links/second_section_z15000-16000.csv
```

The overlaps of this window are in the folder too. Of the 5,033 links in the file the fit takes the 2,053 that lie in the window on cells it keeps. villa scales the number of samples per step with the height of the window. With this program only windows of 500 slices have been run.

## What differs from villa's `fit_spiral.py`

The model, losses, sampling, schedule and optimiser are villa's, called through `FitContext.step`. Every number in the configuration is villa's default for its command line, except the weight that `--spacing-weight` sets and two weights for tracks, which are 0 because no tracks go in. The differences are:

1. **Each link is tied straight to its two patch vertices.** villa imports points into an object store and finds the patch of each point again by position. Here the row and column in the link table are used, so no link can end on a neighbouring patch.
2. **The random draws are set anew before each step.** Links use extra random numbers. In one running stream the fits with and without links would see different samples from the second step on, and the comparison would carry that noise.
3. **No winding marks, no fibre traces (also not the team's automatic ones) and no tracks go in.** villa reads marks and fibres by default; here they are off (`LEFT_OUT` in `fit.py`). The gradient field is not read either: villa's default takes the spacing from the winding rays.
4. **One patch in five is held out**, chosen by its name.
5. No object store is needed, because the patches, links and overlaps are read from files.

## Checked

The checks were made on 30 December 2026 with a fresh copy of this folder and of `links/`, and with inputs made by `prepare.py`. "My harness" is the program that made the fits in `results/`.

- **Same fit, first 200 steps, on a processor** (seed 101, 2,474 links): the losses are equal to those of my harness in every printed digit at the three steps that were written down (2292.5107421875 at step 1, 961.9273681640625 at step 100, 989.5187377929688 at step 200). All 189 settings are equal, and so are the 50.6 million numbers of the saved model, the fitted turns of all 1,244 marked pairs, the 358 held-out areas and the 165 fibre traces. After two steps without links the losses, settings, turns, areas and traces are equal too.
- **villa's own environment** (its `uv sync`, newer Python and PyTorch than mine): two steps on a processor give the same two losses. One term of the loss differs in the eighth digit.
- **On a graphics card**: 200 steps with links on an RTX A5000 gave the losses below. They agree to better than one part in ten thousand. My harness differs from itself by a similar amount between two cards. The runs drift further apart later.

  | Step | This program | This program in villa's environment | My harness, A5000 | My harness, A4000 (published) |
  |---:|---:|---:|---:|---:|
  | 1 | 2302.2571 | 2302.2571 | 2302.2571 | 2302.2571 |
  | 100 | 968.81 | 968.74 | 968.79 | 968.77 |
  | 200 | 992.46 | 992.40 | 992.43 | 992.38 |

- **Overlaps**: `overlaps.py` finds the 552 pairs of patches and 8,832 point pairs of the table again. Positions differ by at most 0.001 voxel.
- **Second section**: from newly made inputs and overlaps, two steps on a processor (seed 101, with and without links) give the losses of my harness in every printed digit (1929.4622802734375 and 2058.6064453125 with links, 2115.524658203125 and 1783.658935546875 without). The program finds the same 1,609 training patches, 422 held-out patches and 2,053 links.
- **Weight 600**: with `--spacing-weight 600`, two steps on a processor (seed 101, with links) give the losses of my harness in every printed digit (3142.5654296875 and 3534.578857421875).
- **Scores**: `score.py` gives the numbers in `results/` again from the tables of the published fits (`tests/test_fit.py`).
- **Full fit of 30,000 steps with this program** (seed 101, with links): 1,039 of 1,244 marked pairs right. The published fit got 1,034, and my harness, run again on another card, 1,028. I had written down before that a difference of up to one point (12 pairs) counts as repeated.

## Licence

MIT, as the rest of the code. The list of scaled counts and the order of the set-up follow villa's `fit_spiral.py`, whose notice is in `LICENSE-villa`. The overlap tables are derived from the verified patches: CC BY-NC 4.0, see `links/README.md`.
