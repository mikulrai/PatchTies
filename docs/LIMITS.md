# Limits

**The tests**

- One scroll, two seeds. At villa's default setting the gain is shown in the first section of 500 slices and, in the score of satisfied points, in three windows of 1,000. One of them contains that section, and z 9,900 to 10,900 is not a fair test (see below). On marked pairs no gain is shown at z 13,400 to 14,400, and none in the second section. Seven of the 24 groups of the first section hold 85 % of its marked pairs.
- With `loss_weight_dense_spacing` at 150 or 600 the links show no gain on the marked pairs. At 50 they do, but most of that gain comes from one of the two seeds. The weights were tested in the first section only.
- In a light version of villa's new winding graph the links show no gain ([numbers](../results/README.md#in-villas-winding-graph)). I have not run the version that the team documents.
- The higher weights have a price: the fitted turn number jumps more often along fibres and patches. At 50 and 150 I did not measure whether the surface lies on papyrus or how often it steps across sheets. I did that only at 12 and 600.
- This is not a blind test. The fits never saw the marked pairs, and outside z 9,900 to 10,900 the pairs did not choose any link of the fits. But I had looked at them while designing the method, those of the second section and the three windows too, and the team's fields may have been made with knowledge of the same places.
- The score that ranks the links was trained on marked pairs at z 10,000 to 11,000 and on two published surfaces. Marked groups that touch that range are left out of the tests, except in the window z 9,900 to 10,900, where all 34 groups are such groups.
- Held-out patches show no proven gain. Hand-made fibre traces show one only at z 9,900 to 10,900 (+3.3, +0.6 to +6.1), and none on traces without a given patch. In the first section 97 of the 165 traces lie on patches that the fits were given.
- No fit had human winding points or tracks as input, so I do not know what the links add to a fit that has them. Four fits had the team's automatic fibre traces, and there no gain is shown for the links: +2.7 points (−0.1 to +5.0). villa reads marks and fibres by default, so "default" on these pages means villa's default numbers, not its default inputs.
- No fit has used the whole-scroll set at once. The three windows used 22,346 of its links. The way through a villa store, with villa's own program, was run in full with one seed only.

**The links**

- No person set a link, and some are wrong. I checked 60 of the 2,468 links of one file by eye, without training in reading the scans ([result](../links/README.md#checked-by-eye)).
- They work only on PHerc. Paris 4, on the patch files of one release.
- They correct the count between sheets, not every switch within one. At the default setting the jumps along the fibre traces did not become fewer, and all fitted surfaces still step across sheets.
- One wrong link shifts everything behind it, so long chains of links are less reliable than single ones ([numbers](../links/README.md#how-right-they-are)).
- Pair by pair my count alone is weaker than the team's model v3 and than TurnLinks ([numbers](../results/README.md#other-turn-counts)).
- Six of the 2,474 links of the fits contradict overlaps between patches. The released file for this window leaves them out (2,468 links). The fits had all 2,474.

**The program for the fits**

- It calls villa's own fitting step, ties each link straight to its two vertices, and sets the random draws anew before every step, so that fits with the same seed see the same samples. [fit/README.md](../fit/README.md) lists every difference from villa's script.

**What was repeated**

- The two commands on the front page give the 3,939 links in `links/whole_scroll/windows/z08500-09000_links.json.gz`. With `--hold-out 0 5` added to `make` they give the 2,474 links of the fits, with the same patches, vertices, turns and scores. Both were run from an empty folder, downloads included.
- In a store with [named patches](../links/README.md#patch-names), villa at commit `521da2e` attached all 4,936 points of the released window to the right patch and vertex.
