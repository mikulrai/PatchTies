# Results of the fits

`python results/table.py` recomputes the main test and `python results/table.py results/FOLDER` any other one except `three_windows/`, which has its own script. The numbers about the fitted surface come from `python surfaces/table.py`, those for the other weights from `python surfaces/table.py surfaces/spacing_600` (or `spacing_150`, `spacing_50`). `python links/check_links.py` compares the links with the hand marks, and `python -m unittest discover -s tests` runs the tests. All of this works offline, takes seconds and needs only NumPy.

| Folder | Test | Columns |
|---|---|---|
| this one | Main test, z 8,500 to 9,000, villa's default settings | `none`, `links`, `plain` |
| `spacing_50/`, `spacing_150/`, `spacing_600/` | The same with `loss_weight_dense_spacing` at 50, 150 or 600 instead of 12 | `none`, `links` |
| `confidence_0/` | The same with `shell_min_confidence` at 0 instead of 0.25 | `none`, `links` |
| `without_inference/` | The main test with the team's winding inference switched off | `none`, `links` |
| `fibre_traces_input/` | The main test with the team's automatic fibre traces as one more input | `none`, `links` |
| `imported_file/` | The main test done as the front page says: the link file imported into a villa store, then villa's own `fit_spiral.py` | `none`, `links`, `unnamed` (seed 101) |
| `second_section/` | z 15,300 to 15,800, 2,053 links from `links/second_section_z15000-16000.csv` | `none`, `links` |
| `three_windows/` | Three windows of 1,000 slices, links from the whole-scroll file, own script `python results/three_windows/table.py` | `none`, `links` |
| `winding_graph/` | The marked pairs in a light version of villa's winding graph, not a spiral fit | `none`, `patches`, `links_w1` to `links_w1000` |
| `simpler_choice/` | The main test with 2,474 links at places chosen in a simpler way ([the links](simpler_choice/links.csv)) | `none`, `links`, `simpler` |
| `other_counts/` | The 2,474 links of the main test with other turn counts | `none`, `links`, `plain`, `again`, `v3`, `turnlinks` |

`none` is the fit without links and `links` the one with my links. `plain` has the same links with counts from a plain unsigned density integral, `v3` with counts from the team's winding surface model v3 (checkpoint `f4a8747c`), and `turnlinks` with counts from the public TurnLinks tool. On the 49 links where TurnLinks gives no answer it has my count. `again` is the fit `links_101` run once more on another machine: 1,028 instead of 1,034 pairs right, so differences of about half a point mean nothing. The number behind the name is the random seed.

| File | One row per | Values |
|---|---|---|
| `pairs.csv` | hand-marked pair of points | group of marks, marked turns, turns in each fit (right if it rounds to the marked number) |
| `held_out_patches.csv` | patch that the fits did not see | area and the area that villa's own rule calls satisfied |
| `fibre_traces.csv` | hand-made fibre trace | points, satisfied points, steps, steps that jump by half a turn or more |
| `satisfied_points.csv` | hand-made mark: same-winding arc, fibre trace or relative winding mark | points, and the points that villa's own rule calls satisfied; in `three_windows/` also whether the fits were given a patch of that trace (1 or 0) |

`fit_settings.json` lists every setting of the main fits.

## All full fits

30,000 steps, villa commit `521da2e`, 9.6 µm voxels. All fits of z 8,500 to 9,000 had the same 1,505 verified patches, their overlaps, the normals and the outer shell. All except those in `without_inference/` also had the team's winding inference store. The links come on top. Another 358 patches were held out, and no link touches them. villa also reads hand-marked windings and fibre traces by default, and it can read tracks. No fit here had any of these, except the four in `fibre_traces_input/`, which had the team's automatic fibre traces.

Every finished comparison is listed.

| Test | Pairs right, no links | Pairs right, links | Gain in points (95 % interval) |
|---|---:|---:|---|
| Main test, default settings | 75.3 %, 76.0 % | 83.1 %, 83.4 % | +7.6 (+4.2 to +12.2) |
| Main test from an imported file, villa's own program (seed 101) | 76.0 % | 83.2 % | +7.2 (+3.7 to +12.6) |
| The same from a store without patch names (seed 101) | 76.0 % | 81.5 % | +5.5 (+0.0 to +12.2) |
| `loss_weight_dense_spacing` 50 | 80.7 %, 85.8 % | 92.0 %, 87.1 % | +6.4 (+4.5 to +8.9) |
| `loss_weight_dense_spacing` 150 | 92.5 %, 92.7 % | 92.5 %, 93.4 % | +0.4 (−0.2 to +1.3), no gain shown |
| `loss_weight_dense_spacing` 600 | 93.4 %, 92.5 % | 93.2 %, 93.2 % | +0.2 (−0.4 to +0.8), no gain shown |
| Without the team's winding inference | 47.2 %, 48.2 % | 71.1 %, 71.0 % | +23.4 (+16.2 to +31.9) |
| With the team's automatic fibre traces | 80.5 %, 79.7 % | 83.0 %, 82.6 % | +2.7 (−0.1 to +5.0), no gain shown |
| `shell_min_confidence` 0 | 74.6 %, 75.0 % | 83.2 %, 84.3 % | +9.0 (+5.4 to +13.4) |
| Second section, 1,188 pairs in 35 groups | 81.1 %, 79.0 % | 81.7 %, 81.3 % | +1.5 (−2.2 to +4.7), no gain shown |
| My counts at places chosen in a simpler way | 75.3 %, 76.0 % | 83.0 %, 82.0 % | +6.9 (+2.7 to +12.2) |
| z 13,400 to 14,400, 607 pairs in 19 groups | 85.8 %, 87.3 % | 90.3 %, 90.6 % | +3.9 (−0.5 to +10.6), no gain shown |
| z 8,000 to 9,000, 1,862 pairs in 32 groups | 67.7 %, 78.6 % | 89.2 %, 84.1 % | +13.5 (+10.8 to +16.2) |
| z 9,900 to 10,900, 645 pairs in 34 groups, not clean | 72.6 %, 73.5 % | 81.4 %, 82.5 % | +8.9 (+2.7 to +16.2) |
| Same links, counts from the team's model v3 | 75.3 %, 76.0 % | 82.5 %, 83.4 % | +7.3 (+4.1 to +11.7) |
| Same links, counts from TurnLinks (seed 101) | 75.3 % | 82.5 % | +7.2 (+3.7 to +11.2) |
| Same links, plain density counts (seed 101) | 75.3 % | 77.8 % | +2.5 (−3.2 to +9.4), no gain shown |

Two percentages are seeds 101 and 211. The intervals resample whole groups of marks.

For most tests I wrote down what decides before I saw the first number. The exceptions are the main test and the plain count. The rule for the fits without the winding inference and with fibre traces is [here](RULE_team_inputs.txt).

### The main test

| | No links, 101 | No links, 211 | Links, 101 | Links, 211 | Gain, both seeds (95 % interval) |
|---|---:|---:|---:|---:|---|
| Marked pairs with the right count (of 1,244) | 937 (75.3 %) | 945 (76.0 %) | **1,034 (83.1 %)** | **1,038 (83.4 %)** | **+7.6 (+4.2 to +12.2)** |
| Surface within 38 µm of a predicted sheet | 71.0 % | 71.3 % | 73.0 % | 72.7 % | +1.7 (+1.1 to +2.3) |
| Steps across sheets per metre of surface | 52.0 | 49.8 | 48.0 | 47.9 | −3.0 (−5.7 to −0.3) |
| Held-out patch area satisfied | 53.4 % | 54.4 % | 57.7 % | 59.0 % | +4.4 (−2.8 to +9.3), no gain shown |
| Hand-made fibre trace points satisfied (of 5,420) | 69.0 % | 69.0 % | 72.2 % | 70.6 % | +2.4 (−4.4 to +9.7), no gain shown |
| Jumps along the hand-made fibre traces (in 5,255 steps) | 406 | 396 | 408 | 398 | none |

The marked pairs lie 1 to 6 turns apart and come from 24 groups. Over the two seeds 15 groups improved, 3 got worse and 6 stayed the same. Between neighbouring turns the share of wrong counts fell from 9.3 % to 5.0 %. A surface half way between two windings reaches 60 % in the second row by chance ([surfaces](../surfaces/README.md)).

## From an imported file

My fits read the links directly and set the random draws anew before every step. A user does it another way: import the link file into a villa store and run `fit_spiral.py`. So I ran that too, with villa's program unchanged, 30,000 steps and seed 101.

| Pairs right, of 1,244 | No links | Links |
|---|---:|---:|
| Imported file, villa's own `fit_spiral.py` | 946 | 1,035 |
| The same, but patches without names in the store | 946 | 1,014 |
| My fits, same seed | 937 | 1,034 |

Before these fits started I had written down that a difference of up to 20 pairs counts as the same result ([rule](imported_file/RULE.txt)). Both are inside. The gain from the imported file is +7.2 points (+3.7 to +12.6): better in 14 groups, worse in 2.

This is for a store in which the patches [have their names](../links/README.md#patch-names). The loop in villa's README leaves the names empty, and then only 1,117 of the 2,468 links join the right patches. I ran that too: 1,014 pairs are right, a gain of +5.5 points (+0.0 to +12.2). That is 21 pairs fewer than with names, which could be chance (1.7 points, −1.0 to +5.2). Import the patches with their names anyway, since otherwise more than half of the links are tied to other patches or to none.

## Weight 600

[turncount](https://github.com/YKZidan/turncount) found in short fits that villa counts better when `loss_weight_dense_spacing` goes from 12 to 600. These four fits are the main test with that one number changed. turncount also sets `shell_min_confidence` to 0; here it stays at villa's 0.25.

![Every marked pair at weight 600, without and with links](../pictures/pairs_spacing600_seed101.jpg)

*Every marked pair at weight 600, seed 101: 82 wrong without links, 84 with them. [Seed 211](../pictures/pairs_spacing600_seed211.jpg): 93 and 85.*

| Seeds 101 and 211 | Default | Default + links | Weight 600 | Weight 600 + links |
|---|---:|---:|---:|---:|
| Marked pairs with the right count (of 1,244) | 937, 945 | 1,034, 1,038 | 1,162, 1,151 | 1,160, 1,159 |
| Jumps along the hand-made fibre traces | 406, 396 | 408, 398 | 629, 626 | 606, 621 |
| Steps per metre along the patches in the fit | 18.3, 16.3 | 13.9, 14.8 | 33.2, 32.8 | 33.2, 33.2 |
| Steps per metre along the held-out patches | 72.2, 69.1 | 59.4, 64.5 | 108.2, 106.3 | 111.5, 111.2 |
| Steps across sheets per metre of surface | 52.0, 49.8 | 48.0, 47.9 | 41.3, 41.2 | 42.6, 42.2 |
| Surface within 38 µm of a predicted sheet | 71.0, 71.3 % | 73.0, 72.7 % | 72.1, 72.1 % | 72.7, 72.8 % |
| On one winding of the team's surface | 52.8, 53.4 % | 61.4, 61.8 % | 63.8, 63.3 % | 63.3, 62.4 % |
| Held-out patch area satisfied | 53.4, 54.4 % | 57.7, 59.0 % | 50.4, 50.1 % | 50.3, 50.0 % |
| Hand-made fibre trace points satisfied | 69.0, 69.0 % | 72.2, 70.6 % | 66.1, 66.1 % | 66.5, 67.0 % |

**What the weight does by itself** (600 minus default, both without links):

- Better: marked pairs +17.3 points (+13.3 to +22.5), steps across sheets −9.6 per metre (−16.4 to −3.8), share on one winding of the team's surface +10.5 points (+6.7 to +14.1).
- Worse: jumps along the hand-made fibre traces +226.5 (+147 to +318.5), steps along the patches in the fit +15.8 per metre (+10.2 to +22.0) and along the held-out patches +36.6 (+25.9 to +53.1).
- Not clear: held-out patch area −3.6 points (−10.8 to +7.0), hand-made fibre trace points −2.9 (−8.7 to +3.2), surface within 38 µm of a sheet +0.9 (−0.2 to +2.2).

It also beats the links at the default setting, by 9.7 points on the marked pairs (+7.1 to +13.2).

**What the links add at weight 600:** no gain on the marked pairs that can be shown. Three finer measures get a little better: surface within 38 µm of a sheet +0.7 points (+0.1 to +1.3), within 19 µm +1.1 (+0.4 to +1.8), and the mean of three shares explained [below](#in-the-unit-of-other-projects) +1.7 (+0.2 to +3.1). One gets a little worse: steps along the held-out patches +4.1 per metre (+0.1 to +11.9).

So with this weight the fit follows the overall count better and the single patches worse.

## Weights 50 and 150

At 600 most pairs are right, but the turn number jumps far more often. So I ran the main test at two values in between. turncount had already seen in short fits that 200 helps too. I chose 50 and 150, and wrote down what would be compared, before any fit with them had run ([rule](RULE_spacing.txt); what it calls `fits_sp600` is `spacing_600/` here, with [its own rule](spacing_600/RULE.txt)).

| Weight | Links | Marked pairs right (of 1,244) | In percent | Jumps along the hand-made fibre traces | Jumps per metre along the patches in the fit | Jumps per metre along the held-out patches | Held-out patch area satisfied | Trace points satisfied |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 12 | no | 937, 945 | 75.3, 76.0 % | 406, 396 | 18.3, 16.3 | 72.2, 69.1 | 53.4, 54.4 % | 69.0, 69.0 % |
| 12 | yes | 1,034, 1,038 | 83.1, 83.4 % | 408, 398 | 13.9, 14.8 | 59.4, 64.5 | 57.7, 59.0 % | 72.2, 70.6 % |
| 50 | no | 1,004, 1,067 | 80.7, 85.8 % | 417, 465 | 18.1, 17.4 | 70.4, 88.7 | 56.4, 47.0 % | 67.0, 67.6 % |
| 50 | yes | 1,145, 1,084 | 92.0, 87.1 % | 444, 453 | 15.3, 16.4 | 67.9, 70.7 | 59.7, 61.0 % | 72.5, 70.3 % |
| 150 | no | 1,151, 1,153 | 92.5, 92.7 % | 505, 510 | 20.4, 19.1 | 82.7, 78.9 | 57.1, 58.2 % | 69.5, 69.6 % |
| 150 | yes | 1,151, 1,162 | 92.5, 93.4 % | 497, 512 | 20.8, 21.3 | 84.3, 84.4 | 54.4, 55.5 % | 70.1, 71.0 % |
| 600 | no | 1,162, 1,151 | 93.4, 92.5 % | 629, 626 | 33.2, 32.8 | 108.2, 106.3 | 50.4, 50.1 % | 66.1, 66.1 % |
| 600 | yes | 1,160, 1,159 | 93.2, 93.2 % | 606, 621 | 33.2, 33.2 | 111.5, 111.2 | 50.3, 50.0 % | 66.5, 67.0 % |

Two values are seeds 101 and 211. The section above and [surfaces/](../surfaces/README.md) call the jumps along the patches steps.

**What the weight does without links**, compared with weight 12, mean of both seeds:

| | 50 | 150 | 600 |
|---|---:|---:|---:|
| Marked pairs, points | +7.6 (+3.0 to +13.4) | +17.0 (+12.9 to +21.6) | +17.3 (+13.3 to +22.5) |
| Jumps along the hand-made fibre traces | +40 (+13 to +68) | +106.5 (+65.5 to +153.5) | +226.5 (+147 to +318.5) |
| Jumps per metre along the patches in the fit | +0.5 (−1.2 to +2.2) | +2.5 (+0.0 to +4.9) | +15.8 (+10.2 to +22.0) |
| Jumps per metre along the held-out patches | +8.9 (−1.2 to +14.0) | +10.2 (+3.9 to +19.6) | +36.6 (+25.9 to +53.1) |
| Held-out patch area satisfied, points | −2.2 (−6.6 to +4.2) | +3.7 (−2.5 to +9.3) | −3.6 (−10.8 to +7.0) |

**What the links change at each weight**, mean of both seeds:

| | 12 | 50 | 150 | 600 |
|---|---:|---:|---:|---:|
| Marked pairs, points | +7.6 (+4.2 to +12.2) | +6.4 (+4.5 to +8.9) | +0.4 (−0.2 to +1.3) | +0.2 (−0.4 to +0.8) |
| Jumps per metre along the patches in the fit | −2.9 (−4.8 to −1.2) | −1.9 (−3.4 to −0.5) | +1.3 (+0.1 to +2.6) | +0.2 (−1.2 to +1.5) |
| Jumps per metre along the held-out patches | −8.6 (−14.9 to +2.6) | −10.3 (−17.8 to +3.5) | +3.6 (−0.0 to +10.6) | +4.1 (+0.1 to +11.9) |

- At 150 without links almost as many pairs are right as at 600. It adds less than half as many jumps along the fibre traces as 600 does, and about a sixth as many along the patches in the fit.
- 150 without links against the default with links: +9.3 points on the marked pairs (+6.4 to +12.3), but also 104.5 more jumps along the hand-made fibre traces (+58 to +156.5) and 5.4 more per metre along the patches in the fit (+2.8 to +8.4).
- At 50 the links help, and the jumps along the patches in the fit become fewer too. But seed 101 gains 11.3 points and seed 211 only 1.4 (−4.0 to +6.8). Two seeds are not enough to say how large this gain is.
- At 150 the links show no gain, and they add a few jumps along the patches in the fit.
- This is one section, and I had looked at the marks before. So I do not call any of these values the best. I tried no others.

## Without the winding inference

The team's winding inference is a store of rays through the scroll on which its model has marked the sheets. villa uses it to space the turns. These four fits are the main test with that input switched off (`input_use_winding_inference`), to compare the links with it. Nothing else then sets the spacing of the turns: villa's older way, from the gradient field, was not switched on in its place. So "neither" is a weak start.

| Seeds 101 and 211 | Neither | Links | Winding inference | Both |
|---|---:|---:|---:|---:|
| Marked pairs with the right count (of 1,244) | 587, 600 | 885, 883 | 937, 945 | 1,034, 1,038 |
| The same in percent | 47.2, 48.2 | 71.1, 71.0 | 75.3, 76.0 | 83.1, 83.4 |
| Held-out patch area satisfied | 38.7, 35.2 % | 53.3, 49.7 % | 53.4, 54.4 % | 57.7, 59.0 % |
| Hand-made fibre trace points satisfied | 66.2, 69.6 % | 68.0, 67.5 % | 69.0, 69.0 % | 72.2, 70.6 % |
| Jumps along the hand-made fibre traces | 376, 400 | 407, 410 | 406, 396 | 408, 398 |

- Links alone: +23.4 points on the marked pairs (+16.2 to +31.9). The winding inference alone: +27.9 (+19.8 to +35.3). Links minus winding inference: −4.6 (−7.9 to +1.7), so no difference shown.
- **The two are not independent.** My count reads the rays of the winding inference at the places of the links ([how](../docs/METHOD.md)). So this does not show that links work where the team has no such model run. It shows how much of its effect 2,474 links carry into a fit.
- On held-out patches (+14.6, −2.3 to +30.3) and hand-made fibre traces (−0.1, −5.5 to +4.4) no gain is shown for the links.

## With the team's fibre traces

The team publishes automatic traces of the papyrus fibres, and villa can read them as an input. These four fits are the main test with that input switched on (`input_use_fibers`). I cut the 61,523 traces that touch this section out of the published file [`fibers.afv`](../docs/DATA.md). villa's own code read them and looked for contacts with the patches, at its default settings and as at the start of any fit. It could use 56,632 of them, and 2,394 touch a patch that went into the fit.

| Seeds 101 and 211 | Neither | Team's traces | Links | Both |
|---|---:|---:|---:|---:|
| Marked pairs with the right count (of 1,244) | 937, 945 | 1,002, 991 | 1,034, 1,038 | 1,033, 1,028 |
| The same in percent | 75.3, 76.0 | 80.5, 79.7 | 83.1, 83.4 | 83.0, 82.6 |
| Held-out patch area satisfied | 53.4, 54.4 % | 56.0, 55.8 % | 57.7, 59.0 % | 54.1, 57.9 % |
| Points of the hand-made traces satisfied | 69.0, 69.0 % | 66.4, 65.6 % | 72.2, 70.6 % | 65.7, 67.3 % |
| Jumps along the hand-made traces | 406, 396 | 419, 470 | 408, 398 | 428, 460 |

- Fibre traces alone: +4.5 points on the marked pairs (+0.9 to +9.1). Links alone: +7.6 (+4.2 to +12.2). The links bring 3.2 points more (+1.1 to +5.7): better in 16 groups, worse in 3.
- Links in a fit that already has the traces: +2.7 points (−0.1 to +5.0). Both seeds go up, but the interval includes 0, so by my rule no gain is shown.
- For the other rows no difference is shown. The closest is the number of jumps: 43.5 more with the team's traces than without (−1.5 to +92.0).
- The two rows on hand-made traces are not a fair test. They should favour the fits with automatic traces, because 78 % of the points of the hand-made traces lie within 2 voxels of an automatic one.

I made these fits with the same program as the main test. The published version, `fit/fit.py`, cannot read fibre traces yet.

## The second section

z 15,300 to 15,800. The fits there were already better without links, and the change with links could be chance. There is no gain on held-out patches (+0.7, −9.5 to +11.6) or hand-made fibre traces (−1.2, −4.9 to +3.0) either. Its 2,053 links were cut from a set made for z 15,000 to 16,000 in one piece, with the rules of the first section ([the file](../links/README.md#the-links-of-the-second-section)).

## Three windows of 1,000 slices

OneSheet and sheetvote test turn counts in three windows of this scroll, with a score made of three kinds of hand marks. I ran the same windows with and without my links: 30,000 steps, two seeds, default weights, the team's winding inference, and all verified patches given (none held out, as in those projects). The links are the ones of the [whole-scroll file](../links/whole_scroll/README.md) with both ends in the window, unchanged (12,031, 7,638 and 3,613). The fit cannot use those on cells that villa trims at the edge of the window. The rule, written before the first of these fits, is [here](three_windows/RULE.txt).

| | z 13,400 to 14,400 | z 8,000 to 9,000 | z 9,900 to 10,900 |
|---|---:|---:|---:|
| Links used | 11,377 | 7,534 | 3,435 |
| Score without links | 71.0, 75.1 | 67.3, 71.8 | 68.2, 68.0 |
| Score with links | 79.3, 78.3 | 82.0, 75.6 | 74.4, 74.9 |
| **Gain in score** | **+5.7 (+2.7 to +9.1)** | **+9.2 (+6.2 to +11.9)** | **+6.5 (+4.0 to +9.5)** |
| of it: same-turn marks (arcs) | +11.9 (+6.2 to +17.9) | −0.3 (−4.0 to +3.1) | +3.9 (+0.1 to +8.5) |
| of it: hand-made fibre traces | +1.8 (−2.1 to +5.7) | +4.5 (−0.1 to +9.1) | +3.3 (+0.6 to +6.1) |
| of it: winding marks | +3.5 (−2.4 to +10.9) | +23.4 (+16.7 to +29.1) | +12.3 (+6.7 to +19.3) |
| Gain with seed 101 and with seed 211 | +8.2, +3.2 | +14.6, +3.8 | +6.2, +6.9 |
| Area of the given patches satisfied, without links | 70.4, 71.6 % | 76.4, 75.3 % | 69.5, 76.1 % |
| The same with links | 77.1, 76.0 % | 82.7, 83.4 % | 83.7, 83.0 % |
| Marked pairs with the right count, points | +3.9 (−0.5 to +10.6) | +13.5 (+10.8 to +16.2) | +8.9 (+2.7 to +16.2) |

All three together: +7.2 points (+5.5 to +8.9). Without the third window: +7.5 (+5.3 to +9.7).

- **How clean the windows are.** z 13,400 to 14,400 comes first, as the rule says. z 8,000 to 9,000 contains the section of my main test, whose result I knew. In z 9,900 to 10,900 all marked groups belong to those that trained the score that ranks my links, so its winding marks are no fair test. I had looked at marked pairs from all three while designing the method.
- **In the first window** most of the gain comes from same-turn marks, and there are only 8 of them. On the marked pairs alone no gain is shown there.
- **Seeds.** With seed 211 alone the gain in the first two windows could be chance (−0.1 to +6.7 and −0.4 to +7.9).
- **Fibres.** About three quarters of the hand-made traces (207 of 264, 137 of 179 and 210 of 271) have a verified patch that the fits were given. On the others no gain is shown: −0.0 (−4.2 to +4.1), +0.4 (−4.3 to +4.8) and −0.6 (−3.8 to +2.6).
- **The other projects.** OneSheet reports +6.7 (+4.6 to +9.1) for its counts on verified patches, and sheetvote +6.9 (+4.8 to +9.0) for those of sheetwalk. Their patches, marks, settings and villa version differ from mine, so this does not show which count is better.

## In villa's winding graph

On 29 December villa got [a new way to unroll this scroll](https://github.com/ScrollPrize/villa/blob/main/vesuvius/docs/wgraph-unwrap-pipeline.md). It counts turns with a graph of fibre traces instead of fitting a spiral. I tried the links in it at z 8,500 to 9,000, on the same 1,244 pairs, with one solve per row. The rule was written before the first solve: [rule](winding_graph/RULE.txt), [details](winding_graph/RULE_details.txt).

This is a light version, not the run that the team documents. It has the public fibre traces of 13 October and the Lasagna distances. It leaves out the team's own trace of the section, the fold weights and the distance classifier, which I could not run in time.

| Solve | Pairs right of 1,244 |
|---|---:|
| Without patches or links | 1,033 (83.0 %) |
| With the 1,505 verified patches | 1,032 (83.0 %) |
| **With the patches and the links, weight 10** | **1,029 (82.7 %)** |
| The same, weight 1, 100, 1,000 | 1,032, 1,031, 1,034 |

No gain is shown: the links alone change the result by −0.2 points (−1.1 to +0.6). The rule chose weight 10 on 429 other pairs. No other weight shows a difference either. A likely reason is that the graph with the patches already agrees with 2,364 of the 2,468 links (95.8 %) without being given them.

The light graph without links gets more pairs right than the default fits without links (937 and 945) and fewer than the fits at weight 150 (1,151 and 1,153). I made this comparison after I had seen the scores, and it says nothing about the documented run.

[winding_graph/pairs.csv](winding_graph/pairs.csv) has the turns of every pair in each solve. villa's solver takes no links between patches, so I changed it to accept them. That change is not in this repository.

## Other turn counts

These fits use the 2,474 places that PatchTies chose, with counts from other tools. Three good counts do about equally well: mine give +0.3 points over those of v3 (−0.2 to +0.9), and a repeat of my own fit differs by 0.5. The fit with the plain count is 5.3 points worse than mine (+1.4 to +9.4, one seed).

My count needs no GPU and no new model run, but it reads the winding rays that the team's model made. Pair by pair it is the weakest of the three: 6,739 of 7,450 hand-marked pairs right, against 6,962 for v3 and 6,847 for TurnLinks.

## A simpler choice of places

PatchTies keeps a pair of patches only if two places agree on the count, and drops links that contradict stronger ones. Is that worth it? I took the 2,474 single places with the best scores instead, without either check, and ran the main test with them ([rule](simpler_choice/RULE.txt), written before).

| Marked pairs right, of 1,244 | No links | My links | Simpler choice |
|---|---:|---:|---:|
| Seed 101 | 937 | 1,034 | 1,033 |
| Seed 211 | 945 | 1,038 | 1,020 |

My links minus the simpler choice: +0.8 points (−1.2 to +3.0). So the simpler choice did as well within the error, and the two checks have not shown a gain in a fit. For held-out patches (+1.5, −2.7 to +4.3) and points of the hand-made traces (+0.2, −3.0 to +3.0) there is no difference either.

Outside the fits the checks do show something. Single links are right for every marked pair in both sets (268 pairs with my links, 177 with the simpler ones, marks that trained the score left out). But where two patches hang together through several links, the count is right for 734 of 766 pairs with my links (95.8 %) and for 550 of 687 with the simpler ones (80.1 %). `python links/check_links.py results/simpler_choice/links.csv` gives the second set of numbers.

## In the unit of other projects

OneSheet and sheetvote score the mean share of satisfied points on arcs, fibres and winding marks. `satisfied_points.csv` holds what that needs.

| | No links | Links | Gain (95 % interval) |
|---|---:|---:|---|
| Main test | 63.0 | 71.3 | +8.3 (+4.2 to +12.7) |
| Weight 50 | 68.1 | 76.1 | +8.0 (+4.9 to +11.1) |
| Weight 150 | 78.9 | 80.2 | +1.3 (−0.2 to +2.9), no gain shown |
| Weight 600 | 77.5 | 79.1 | +1.7 (+0.2 to +3.1) |
| With the team's fibre traces | 64.2 | 68.6 | +4.4 (+2.0 to +6.6) |
| Second section (no arcs there, so two shares) | 71.5 | 71.1 | −0.4 (−3.2 to +2.6), no gain shown |

Means of both seeds. At weight 50 the two seeds gain 15.1 and 0.9, so that row is uncertain. This is a second reading of the same fits, not a new test: I had seen the shares of the main fits before I wrote this rule down. In the row with the team's traces, the share on hand-made traces is not a fair test, for the reason given [above](#with-the-teams-fibre-traces). OneSheet reports +6.7 (+4.6 to +9.1) for its counts on verified patches, as the mean of three windows of 1,000 slices, one of which contains my first section. The patch sets and villa versions differ, so this is only a rough comparison. My own fits in those three windows are [above](#three-windows-of-1000-slices).

## The picture of all pairs

In [the picture](../pictures/pairs_seed101.jpg) white lines join the hand-marked points of each of the 24 groups. Each dot lies in a strip beside its line, at the middle of its pair, and the further from the line, the more marked points lie between the two. All dots have the same size, so a strip can be longer than its line. The background is slice z 8,750, and the marked points lie between z 8,620 and 9,000. [Seed 211](../pictures/pairs_seed211.jpg).

## The largest marked group

![The largest marked group, without and with links](../pictures/largest_group.gif)

Blue lines are the fitted windings, white dots are hand-marked points, and an orange arc joins every pair that the fit counts wrongly. Without links 167 of 243 pairs are right, with links 197. It is shown because it has the most marked pairs. It is also the group that gained the most. [Seed 211: 165 and 196](../pictures/largest_group_seed211.jpg).

## Four places drawn by lot

![Four places drawn by lot, in three fits](../pictures/side_by_side_drawn_places.jpg)

Without links, with plain density counts and with my counts, seed 101. One of the four places gets much better with my links (23 to 37 of 39 pairs), two stay the same and one loses a pair (8 to 7 of 10). The lot was drawn once, from the 16 marked groups with at least 10 pairs, before any picture was made. In the second place the points spread over 43 slices and are drawn on one of them, so dots can sit beside their sheet. [Seed 211](../pictures/sections_seed211.jpg).

## Short fits

Made on a CPU before the full fits: 1,200 steps, the same patches, winding rays and outer shell, but no normals, no patch overlaps, and a coarser model with fewer samples per step. No rule was written before them.

| Section, seed | Pairs right, no links | Links, plain counts | Links, my counts | My links minus none (95 % interval) |
|---|---:|---:|---:|---|
| z 8,500 to 9,000, seed 101 (1,244 pairs) | 538 | 592 | 595 | +4.6 (+1.7 to +6.8) |
| The same, seed 211 | 551 | 612 | 608 | +4.6 (+0.4 to +7.8) |
| The same, seed 307 | 536 | 596 | 593 | +4.6 (+0.5 to +7.4) |
| z 15,000 to 16,000, seed 101 (1,590 pairs in 41 groups) | 725 | 771 | 775 | +3.1 (+1.2 to +5.6) |

After 1,200 steps a fit is far from finished: about half of the pairs are right at best. The second section of the full fits, z 15,300 to 15,800, lies inside the last window.

The first section was also fitted with three other choices of 2,474 links, again 1,200 steps:

| Links, z 8,500 to 9,000 | Seed 101 | Seed 211 | Seed 307 |
|---|---:|---:|---:|
| My links (as above) | 595 | 608 | 593 |
| My counts, the single places with the best scores: no vote of two places, no check for contradictions | 605 | 627 | 600 |
| Plain counts, the first places of the list | 564 | 563 | 563 |
| Plain counts, places chosen with the vote | 559 | 576 | 566 |

My links minus the best single places: −0.8 points (−2.1 to +0.6), −1.5 (−4.0 to +0.4) and −0.6 (−2.9 to +1.6). So the short fits show no gain from the vote. The [full fits](#a-simpler-choice-of-places) show none either. Four other kinds of counts on my own links differ from mine by at most 0.24 points.

Derived from PHerc. Paris 4 data of the Vesuvius Challenge: CC BY-NC 4.0.
