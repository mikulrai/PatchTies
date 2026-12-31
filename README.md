# PatchTies: automatic winding links between verified patches, for the spiral fit

The spiral fit unrolls a Herculaneum scroll in software, and it still loses count of the turns. When it slips by one, two different parts of the text end up side by side. People correct that by hand: they mark pairs of points and note how many turns lie between them.

PatchTies makes such pairs automatically. It takes two verified patches that face each other, counts the turns between them from fields the team already publishes, and ties them together with that number. I call this a link. There are 122,423 of them here, all but nine between z 4,500 and 17,500 of PHerc. Paris 4. That is about three quarters of its height; below it there are almost no verified patches.

**In full fits with villa's default weights the links cut the wrong counts by almost a third:** from 307 to 210 of 1,244 hand-marked pairs, and from 299 to 206 with a second random seed. The team's automatic fibre traces, given to the same fits, also help, but less: +4.5 points against +7.6.

**They also help in the test that two other projects use:** three windows of 1,000 slices, with links straight from the whole-scroll file. At the default weights the score rises in each of them, by 7.2 points on average (95 % interval +5.5 to +8.9). One window is not a fair test, because marks in it trained the score that ranks my links. Without it the gain is 7.5 (+5.3 to +9.7). [Table below](#three-windows-of-1000-slices)

**One setting gets more pairs right than my links.** With villa's `loss_weight_dense_spacing` at 150 instead of 12, and no links, only 93 and 91 pairs are wrong. The idea comes from [turncount](https://github.com/YKZidan/turncount), which proposes 600 and saw in short fits that 200 helps too. In my full fits 600 counts about as well as 150. Both make the fitted turn number jump in wrong places more often than the default does, 600 much more than 150. At 50 the links still help, but mostly with one of the two seeds. At 150 and 600 they show no gain.

I set the direction. AI agents wrote the code and ran the tests.

![All 1,244 hand-marked pairs, without and with links](pictures/pairs_small_seed101.jpg)

*One dot per pair, default weights. With links 140 became right, 43 became wrong and 167 stayed wrong. [Larger](results/README.md#the-picture-of-all-pairs), [second seed](pictures/pairs_seed211.jpg).*

## Result

These are 16 full villa fits of 30,000 steps, z 8,500 to 9,000, with the team's winding inference always on. One verified patch in five was held out. villa also reads hand-marked windings and fibre traces by default, but no fit in this table was given any. Each cell gives seeds 101 and 211.

| `loss_weight_dense_spacing` | My links | Marked pairs counted right | Jumps along the patches in the fit, per metre | Jumps along hand-traced fibres (5,255 places) |
|---|---|---:|---:|---:|
| 12 (villa's default) | no | 75.3, 76.0 % | 18.3, 16.3 | 406, 396 |
| 12 | yes | 83.1, 83.4 % | 13.9, 14.8 | 408, 398 |
| 50 | no | 80.7, 85.8 % | 18.1, 17.4 | 417, 465 |
| 50 | yes | 92.0, 87.1 % | 15.3, 16.4 | 444, 453 |
| 150 | no | 92.5, 92.7 % | 20.4, 19.1 | 505, 510 |
| 150 | yes | 92.5, 93.4 % | 20.8, 21.3 | 497, 512 |
| 600 | no | 93.4, 92.5 % | 33.2, 32.8 | 629, 626 |
| 600 | yes | 93.2, 93.2 % | 33.2, 33.2 | 606, 621 |

A jump is a place where the fitted turn number moves to another turn along a patch or a fibre, although that patch or fibre stays on one sheet. Fewer is better.

**What the links add** to the marked pairs, in points. The 95 % intervals cover the choice of marked groups, not the random seed.

- At 12: +7.6 (+4.2 to +12.2).
- At 50: +6.4 (+4.5 to +8.9). But the two seeds gain 11.3 and 1.4, and the second alone could be chance, so I can't say how large this gain is. 150 without links still gets more pairs right.
- At 150: +0.4 (−0.2 to +1.3), and at 600: +0.2 (−0.4 to +0.8). No gain is shown there.

**What the weight does alone.** turncount raises it from 12 to 600 and found that this helps in short fits. Its page says that nobody had tried it in a full fit, so I did, and then two values in between. (turncount also sets `shell_min_confidence` to 0. I kept villa's 0.25.) Without links, 150 brings +17.0 points (+12.9 to +21.6) and 600 brings +17.3 (+13.3 to +22.5). Against my links at the default weight, 150 alone is 9.3 points better (+6.4 to +12.3).

The price is more jumps. At 150 there are 27 % more along the hand-traced fibres and 14 % more along the patches in the fit than at 12. At 600 it is 56 % and 91 %.

I chose 50 and 150 before I had seen any fit with them, and I tried no other values. I had also written down that I would not call any value the best, because this is one section of one scroll. 150 is only the one I would test next, somewhere else, before anyone makes it a default. [All numbers](results/README.md#weights-50-and-150)

**With the team's automatic fibre traces.** villa can read these too, so I gave the same fits all 61,523 that touch this section, at the default weights:

| | Neither | Team's traces | My links | Both |
|---|---:|---:|---:|---:|
| Marked pairs counted right | 75.3, 76.0 % | 80.5, 79.7 % | 83.1, 83.4 % | 83.0, 82.6 % |

The traces alone bring +4.5 points (+0.9 to +9.1), and the links 3.2 points more than that (+1.1 to +5.7). In a fit that already has the traces, the links add 2.7 points, which could still be chance (−0.1 to +5.0). [Table](results/README.md#with-the-teams-fibre-traces)

**Without the team's winding inference** the links do much more. Nothing else in these fits then sets the spacing of the turns, so the start is low. The links raise the right counts from 47.2 and 48.2 % to 71.1 and 71.0 % (+23.4 points, +16.2 to +31.9). The winding inference by itself brings them to 75.3 and 76.0 %. The two are not independent: my count reads winding rays that the team's model made. [Table](results/README.md#without-the-winding-inference)

In a [second section](results/README.md#the-second-section), z 15,300 to 15,800, the links gain +1.5 points at the default weights. That could be chance (−2.2 to +4.7).

### Three windows of 1,000 slices

[OneSheet](https://github.com/praysimanjuntak/onesheet) and [sheetvote](https://github.com/samvsnvsn/sheetvote) test their turn counts in the same three windows of this scroll. I ran full fits there too, at the default weights and with every verified patch given. The score is theirs: the mean share of marked points that villa's own rule calls satisfied, on same-turn marks, hand-traced fibres and winding marks.

| z | Score without links | Score with links | Gain (95 % interval) |
|---|---:|---:|---|
| 13,400 to 14,400 | 71.0, 75.1 | 79.3, 78.3 | +5.7 (+2.7 to +9.1) |
| 8,000 to 9,000 | 67.3, 71.8 | 82.0, 75.6 | +9.2 (+6.2 to +11.9) |
| 9,900 to 10,900 | 68.2, 68.0 | 74.4, 74.9 | +6.5 (+4.0 to +9.5) |
| Mean of the three | | | **+7.2 (+5.5 to +8.9)** |
| Mean without the third | | | +7.5 (+5.3 to +9.7) |

The first window is the cleanest test. The second contains my first section, and the score that ranks my links was trained on marks in the third. On marked pairs, the measure of the tables above, no gain is shown in the first window (+3.9, −0.5 to +10.6). The two seeds differ a lot: +9.7 and +4.6 on average. I wrote down [the rule](results/three_windows/RULE.txt) before the first of these fits. [More](results/README.md#three-windows-of-1000-slices)

The fits never saw the marked pairs, but I had looked at the marks while designing the method, so this is not a blind test. [All tests](results/README.md)

## Try it

Import the links of z 8,500 to 9,000 into a copy of your object store:

```
vc_object_ingest --db copy.vcobj --author NAME --volume-uuid VOLUME --scale-factor 1 --tag patchties --point-collections links/paris4_z8500-9000.json
```

`VOLUME` and the scale factor must be the ones your patches were imported with. The factor is 1 if you followed villa's README.

**The patches in the store must have their names**, because villa finds the two patches of a link by name. villa's README imports them with a loop over `dataset/verified_patches/*/`, and the slash at the end leaves every name empty. Then only 1,117 of the 2,468 links join the two patches they name. A full fit from such a store got 1,014 pairs right, not 1,035 ([more](results/README.md#from-an-imported-file)). Import the whole folder at once (`--surface dataset/verified_patches`), and all 2,468 do. [How to check your store](links/README.md#patch-names). I have sent villa [a fix for this](https://github.com/ScrollPrize/villa/pull/3233).

Then run `fit_spiral.py` on the copy, with `z_begin` 8500 and `z_end` 9000 in `FIT_SPIRAL_CONFIG_OVERRIDES`. To try the higher weight, add `"loss_weight_dense_spacing": 150` there. That needs no links.

This file holds 2,468 links and leaves out one fifth of the patches, as in my fits. My fits [read the links directly](fit/README.md). I also ran the steps above in full, with villa's own unchanged `fit_spiral.py` and one seed: 946 of the 1,244 marked pairs came out right without links and 1,035 with the imported file. My fits with that seed had 937 and 1,034 ([more](results/README.md#from-an-imported-file)). For all patches or other heights see [which file to import](links/README.md).

How right are they? I left out the marks that trained the score. Then a link in this file joins the patches of 268 hand-marked pairs, and its count is right for all of them. (Of the two pairs left out, one is right.) In the file for the whole scroll it is right for 97.9 % of 2,371 pairs.

I also looked at 60 links of this file myself, drawn by lot, and counted the sheets in the scan without seeing the program's number. I could tell in 51 of them and got the same count in 45 (88 %, 95 % interval 77 to 94). I have no training in reading these scans: on 16 of the team's own marks, mixed in without a label, I agreed with 13. [All answers](links/README.md#checked-by-eye). If you find a wrong link, please open an issue.

## Make links yourself

You need Python 3.11 or newer and no GPU. The links of 500 slices take about eight minutes.

```
python -m pip install -r requirements.txt
python examples/demo.py                       # 26 MB, under a minute: nine links on 14 patches, with a picture
python -m patchties patches --window 8500 9000 --out verified_patches        # 604 MB
python -m patchties make --patches verified_patches/ --window 8500 9000 --cache cache --fetch --max-mib 1024 --out my_links   # 517 MB, 3,939 links
```

More: [how the counting works](docs/METHOD.md), [data and times](docs/DATA.md), [checking links by hand](docs/HANDOFF.md). `python results/table.py` recomputes the marked pairs and the fibre jumps of the first table above, and `python surfaces/table.py` the jumps along the patches, both at the default weight. For the other weights add the folder, for example `results/spacing_150` or `surfaces/spacing_150`. `python results/table.py results/fibre_traces_input` does the fits with fibre traces ([all commands](results/README.md)). [fit/](fit/README.md) has the program that ran and scored the fits.

## On the papyrus

![20 mm of one turn laid flat: without links, with links, the team's surface](pictures/one_turn_flat.jpg)

*Part of one turn at the default weights. Under the orange line the surface without links cuts through a stack of sheets and shows rings, as in wood. With links you mostly see the crossed fibres of one sheet. For the whole turn the numbers are mixed: it steps across sheets less often with links, but less of it lies on a predicted sheet (69 instead of 74 %). [All numbers](surfaces/README.md), [480 fitted windings to download](../../releases/latest).*

More pictures: [four places drawn by lot](results/README.md#four-places-drawn-by-lot), [the largest marked group](results/README.md#the-largest-marked-group), [one slice with its turns counted](links/whole_scroll/README.md#a-picture-of-the-links).

## What is weak or unfinished

- My rule for choosing places, two that agree, has shown [no gain over a simpler one](results/README.md#a-simpler-choice-of-places), also not in full fits.
- In the fits, counts from the team's model v3 and from [TurnLinks](https://github.com/marttibot/turnlinks) at the same places do about as well as mine. On single hand-marked pairs both are better: 6,962 and 6,847 of 7,450 right, against 6,739.
- On 29 December villa got [a new way to unroll this scroll](https://github.com/ScrollPrize/villa/blob/main/vesuvius/docs/wgraph-unwrap-pipeline.md), from fibre traces and a graph of windings. In a light version of it my links show [no gain](results/README.md#in-villas-winding-graph). I have not run it the way the team documents it.
- At weights 50 and 150 I counted pairs and jumps, but did not compare the surface with the scan.
- One scroll, two seeds. The three windows used parts of the whole-scroll file, but no fit has used all of it. I tried the higher weights only at z 8,500 to 9,000. [More limits](docs/LIMITS.md)

[Other tools for this job](docs/OTHER_TOOLS.md), some with larger tests than mine.

## Licence

Code and parameters are MIT ([LICENSE](LICENSE), [villa's notice](fit/LICENSE-villa)). Links, pictures, surfaces and tables are derived from Vesuvius Challenge data of PHerc. Paris 4: CC BY-NC 4.0.

Until 25 June 2027 a [publication notice](https://scrollprize.org/data_browser/PHercParis4) reserves scholarly publication on this scroll for the teams that the Vesuvius Challenge and the Institut de France name. Nothing here is a reading of the text.
