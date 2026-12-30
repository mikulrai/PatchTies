# PatchTies: automatic winding links between verified patches, for the spiral fit

The spiral fit unrolls a Herculaneum scroll in software, and it still loses count of the turns. When it slips by one, two different parts of the text end up side by side. People correct that by hand: they mark pairs of points and note how many turns lie between them.

PatchTies makes such pairs automatically. It takes two verified patches that face each other, counts the turns between them from fields the team already publishes, and ties them together with that number. I call this a link. There are 122,423 of them here, for z 4,500 to 17,500 of PHerc. Paris 4. That is about three quarters of its height; below it there are almost no verified patches.

**In full fits with villa's default weights the links cut the wrong counts by almost a third:** from 307 to 210 of 1,244 hand-marked pairs, and from 299 to 206 with a second random seed. I also ran full fits with one weight raised, as [turncount](https://github.com/YKZidan/turncount) proposes. That setting counts better than my links do, and it makes other things worse. Both are in the table below. The team's automatic fibre traces, given to the same fits, also help, but less than my links: +4.5 points against +7.6.

I set the direction. AI agents wrote the code and ran the tests.

![All 1,244 hand-marked pairs, without and with links](pictures/pairs_small_seed101.jpg)

*One dot per pair, default weights. With links 140 became right, 43 became wrong and 167 stayed wrong. [Larger](results/README.md#the-picture-of-all-pairs), [second seed](pictures/pairs_seed211.jpg).*

## Result

These are full villa fits of 30,000 steps, z 8,500 to 9,000, with the team's winding inference always on. One verified patch in five was held out. villa also reads hand-marked windings and fibre traces by default, but no fit in this table was given any. Each cell gives seeds 101 and 211.

| | Default | Default + links | Weight 600 | Weight 600 + links |
|---|---:|---:|---:|---:|
| Marked pairs counted right | 75.3, 76.0 % | 83.1, 83.4 % | **93.4, 92.5 %** | **93.2, 93.2 %** |
| Jumps along the patches in the fit, per metre | 18.3, 16.3 | **13.9, 14.8** | 33.2, 32.8 | 33.2, 33.2 |
| Jumps along hand-traced fibres, in 5,255 steps | 406, 396 | 408, 398 | 629, 626 | 606, 621 |
| Steps across predicted sheets, per metre | 52.0, 49.8 | 48.0, 47.9 | **41.3, 41.2** | 42.6, 42.2 |

A jump is a place where the fitted turn number changes along a patch or a fibre, although that patch or fibre stays on one sheet.

- Links at the default weights: +7.6 points on the marked pairs (95 % interval +4.2 to +12.2).
- Weight 600 alone: +17.3 points (+13.3 to +22.5).
- Links on top of weight 600: +0.2 points (−0.4 to +0.8), so no gain shown. Three finer measures get a little better and one a little worse ([numbers](results/README.md#weight-600)).

**About the weight.** turncount raises villa's `loss_weight_dense_spacing` from 12 to 600 and found that this helps in short fits. Its page says that nobody had tried it in a full fit, so I did. (turncount also sets `shell_min_confidence` to 0. I kept villa's 0.25.) At full length the weight gives by far the best counts, and the surface crosses between sheets less often. But the turn number jumps almost twice as often along the patches that went into the fit, and about 55 % more often along hand-traced fibres. Fits with values in between, 50 and 150, are waiting for the graphics card, with and without links.

**With the team's automatic fibre traces.** villa can read these too, so I gave the same fits all 61,523 that touch this section, at the default weights:

| | Neither | Team's traces | My links | Both |
|---|---:|---:|---:|---:|
| Marked pairs counted right | 75.3, 76.0 % | 80.5, 79.7 % | 83.1, 83.4 % | 83.0, 82.6 % |

The traces alone bring +4.5 points (+0.9 to +9.1), and the links 3.2 points more than that (+1.1 to +5.7). In a fit that already has the traces, the links add 2.7 points, which could still be chance (−0.1 to +5.0). [Table](results/README.md#with-the-teams-fibre-traces)

**Without the team's winding inference** the links do much more. Nothing else in these fits then sets the spacing of the turns, so the start is low. The links raise the right counts from 47.2 and 48.2 % to 71.1 and 71.0 % (+23.4 points, +16.2 to +31.9). The winding inference by itself brings them to 75.3 and 76.0 %. The two are not independent: my count reads winding rays that the team's model made. [Table](results/README.md#without-the-winding-inference)

In a [second section](results/README.md#the-second-section), z 15,300 to 15,800, the links gain +1.5 points at the default weights. That could be chance (−2.2 to +4.7).

The fits never saw the marked pairs, but I had looked at the marks while designing the method, so this is not a blind test. [All tests](results/README.md)

## Try it

Import the links of z 8,500 to 9,000 into a copy of your object store:

```
vc_object_ingest --db copy.vcobj --author NAME --volume-uuid VOLUME --scale-factor 1 --tag patchties --point-collections links/paris4_z8500-9000.json
```

`VOLUME` and the scale factor must be the ones your patches were imported with. The factor is 1 if you followed villa's README.

**The patches in the store must have their names**, because villa finds the two patches of a link by name. villa's README imports them with a loop over `dataset/verified_patches/*/`, and the slash at the end leaves every name empty. Then only 1,117 of the 2,468 links join the two patches they name. Import the whole folder at once (`--surface dataset/verified_patches`), and all 2,468 do. [How to check your store](links/README.md#patch-names). I have sent villa [a fix for this](https://github.com/ScrollPrize/villa/pull/3233).

Then run `fit_spiral.py` on the copy, with `z_begin` 8500 and `z_end` 9000 in `FIT_SPIRAL_CONFIG_OVERRIDES`.

This file holds 2,468 links and leaves out one fifth of the patches, as in my fits. My fits [read the links directly](fit/README.md). I also ran the steps above in full, with villa's own unchanged `fit_spiral.py` and one seed: 946 of the 1,244 marked pairs came out right without links and 1,035 with the imported file. My fits with that seed had 937 and 1,034 ([more](results/README.md#from-an-imported-file)). For all patches or other heights see [which file to import](links/README.md).

How right are they? In this file a link joins the patches of 268 hand-marked pairs, and its count is right for all of them. In the file for the whole scroll it is right for 97.9 % of 2,371 pairs.

I also looked at 60 links of this file myself, drawn by lot, and counted the sheets in the scan without seeing the program's number. I could tell in 51 of them and got the same count in 45 (88 %, 95 % interval 77 to 94). I have no training in reading these scans: on 16 of the team's own marks, mixed in without a label, I agreed with 13. [All answers](links/README.md#checked-by-eye). If you find a wrong link, please open an issue.

## Make links yourself

You need Python 3.11 or newer and no GPU. The links of 500 slices take about eight minutes.

```
python -m pip install -r requirements.txt
python examples/demo.py                       # 26 MB, under a minute: nine links on 14 patches, with a picture
python -m patchties patches --window 8500 9000 --out verified_patches        # 604 MB
python -m patchties make --patches verified_patches/ --window 8500 9000 --cache cache --fetch --max-mib 1024 --out my_links   # 517 MB, 3,939 links
```

More: [how the counting works](docs/METHOD.md), [data and times](docs/DATA.md), [checking links by hand](docs/HANDOFF.md). `python results/table.py` recomputes the first and third row of the first table above, `python surfaces/table.py` the other two, and `python results/table.py results/fibre_traces_input` the fits with fibre traces ([all commands](results/README.md)). [fit/](fit/README.md) has the program that ran and scored the fits.

## On the papyrus

![20 mm of one turn laid flat: without links, with links, the team's surface](pictures/one_turn_flat.jpg)

*Part of one turn at the default weights. Under the orange line the surface without links cuts through a stack of sheets and shows rings, as in wood. With links you mostly see the crossed fibres of one sheet. For the whole turn the numbers are mixed: it steps across sheets less often with links, but less of it lies on a predicted sheet (69 instead of 74 %). [All numbers](surfaces/README.md), [480 fitted windings to download](../../releases/latest).*

More pictures: [four places drawn by lot](results/README.md#four-places-drawn-by-lot), [the largest marked group](results/README.md#the-largest-marked-group), [one slice with its turns counted](links/whole_scroll/README.md#a-picture-of-the-links).

## What is weak or unfinished

- My rule for choosing places, two that agree, has shown [no gain over a simpler one](results/README.md#short-fits).
- In the fits, counts from the team's model v3 and from [TurnLinks](https://github.com/marttibot/turnlinks) at the same places do about as well as mine. On single hand-marked pairs both are better: 6,962 and 6,847 of 7,450 right, against 6,739.
- Running or waiting on 30 December: fits with the weight at 50 and 150, fits with the simpler choice of places, and fits in three windows of 1,000 slices. The results will be added here.
- One scroll, two sections, two seeds. No fit has used the whole-scroll file. [More limits](docs/LIMITS.md)

[Other tools for this job](docs/OTHER_TOOLS.md), some with larger tests than mine.

## Licence

Code and parameters are MIT ([LICENSE](LICENSE), [villa's notice](fit/LICENSE-villa)). Links, pictures, surfaces and tables are derived from Vesuvius Challenge data of PHerc. Paris 4: CC BY-NC 4.0.

Until 25 June 2027 a [publication notice](https://scrollprize.org/data_browser/PHercParis4) reserves scholarly publication on this scroll for the teams that the Vesuvius Challenge and the Institut de France name. Nothing here is a reading of the text.
