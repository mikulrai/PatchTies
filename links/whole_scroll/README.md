# Links for the whole height of PHerc. Paris 4

122,423 automatic winding links between verified patches, z 4,500 to 18,500 (9.6 µm voxels), made with the `make` command of this repository from the October 2026 spiral release (`20260411134726-spiral-dataset-20261019084150`). They touch 14,484 of its 22,563 verified patches. No person checked the links of this file, and some are wrong.

**No fit has used this whole set yet.** Fits of three windows used 22,346 of its links ([result](../../results/README.md#three-windows-of-1000-slices)). The 2,474 links of the fits in the main README leave one fifth of the patches out. This set uses all patches. Of the 2,474 links, 2,325 are also in the window file z 8,500 to 9,000 and 2,155 in the joined file, with the same count. [Which file to import](../README.md).

| File | Content |
|---|---|
| `paris4_all_windows.json.gz` | 122,423 links as VC point collections, version 1, ready for `vc_object_ingest --point-collections` after unpacking |
| `paris4_all_windows.csv.gz` | The same links: window, both points (XYZ), signed turns from A to B (positive is outward), score, patch names, grid indices |
| `left_out.csv.gz` | 11,855 links that the single windows gave and the joined file leaves out, each with its reason |
| `windows/` | One CSV and one JSON per window (packed with gzip), as the command wrote them, before anything was left out |

In the joined file 95,895 links span one turn, 25,619 two and 909 three or more. Import the joined file or a single window, never both: they hold the same links. To import several windows, take the joined file: 25 collection IDs occur in two of the window files with different links.

## Left out of the joined file

The windows gave 134,278 links. Left out were
- 4,171 that close a loop with stronger links and give another count. 2,521 of 38,181 loops did not close,
- 5,322 that contradict a chain of overlapping patches. The hand-marked pairs side with these links in 272 of 272 cases, so most of them are probably right and the overlap chains wrong. They were still left out, because the marks were not to be used to choose links. They are in `windows/`,
- 2,362 on vertices that a fit over the whole height would drop.

## Agreement with the marked windings

The team's `relative_windings.json` was used for this check, and its pairs at z 10,000 to 11,000 trained the score. One rule was changed after the marks of the window z 13,000 to 13,500 had been seen: which overlaps may throw out a link. The new limits were set against villa's own overlap detector, without marks. A marked pair counts if both of its points lie on patches (within 5 voxels) and a link joins those two patches. `python links/check_links.py` prints this table again.

| Marked pairs with the right count | Joined file (95 % interval over marked groups) |
|---|---|
| A link joins the two patches | 2,321 of 2,371 = 97.9 % (96.8 to 99.0, 188 groups) |
| The same, both marks within 100 voxels of the link | 561 of 565 = 99.3 % (98.4 to 100.0, 138 groups) |
| Patches joined through any chain of links | 3,571 of 3,980 = 89.7 % (86.1 to 92.6, 194 groups) |
| For comparison: both marks on one patch, no link | 1,125 of 1,128 = 99.7 % (99.3 to 100.0, 55 groups) |

- Single links are far better than long chains of them. One wrong link shifts everything behind it, so do not read absolute winding numbers off the chain.
- The overlaps of the patches agree less often with chains of links than the marks do with single links: 12,857 of 13,404 overlaps (95.9 %) whose two patches hang together through links give the number of the chain. This was looked at after the other results.
- The score that ranks the links was trained on 38 marked groups at z 10,000 to 11,000. They are left out above. On them a direct link is right in 130 of 134 = 97.0 % (92.0 to 100.0, 28 groups).
- The other marks were looked at while the method was designed, and the patches may have been verified with some of them in view. This is not an independent test.
- 2,371 marked pairs are few for 122,423 links, and 7 of the 28 windows with links have fewer than 30 of them.

## A picture of the links

![One slice of the scroll, and the same slice with its turns counted by the links](../../pictures/whole_section.jpg)

One slice, z 15,500. Every line on the right is a verified patch, and its colour is the turn number that chains of links give it. One wrong link shifts everything behind it, so do not read absolute turn numbers from it: of the 964 marked pairs within 250 slices of this one whose patches hang together through links, the colours give the marked number for 819, 85 % (95 % interval 70 to 92). [The scroll cut lengthwise](../../pictures/whole_length.jpg).

## Windows

34 windows of 500 slices, each with one CPU thread, six at a time: 2.4 hours of run time in all, half an hour on the clock, 11.1 GB read from the public server, at most 1.3 GB of memory per window. Both ends of a link lie in one window, so no link appears twice, and links across a window border (about 1.4 %) are missing.

| z | Patches | Linked | Links | 1 turn | 2 | 3 or more | Marked pairs right (all links of the window) |
|---|---:|---:|---:|---:|---:|---:|---|
| 1,000 to 1,500 | 2 | 0 | 0 | 0 | 0 | 0 | none |
| 2,500 to 3,000 | 2 | 0 | 0 | 0 | 0 | 0 | none |
| 3,000 to 3,500 | 2 | 0 | 0 | 0 | 0 | 0 | none |
| 3,500 to 4,000 | 3 | 0 | 0 | 0 | 0 | 0 | none |
| 4,000 to 4,500 | 4 | 0 | 0 | 0 | 0 | 0 | none |
| 4,500 to 5,000 | 590 | 219 | 468 | 395 | 73 | 0 | none |
| 5,000 to 5,500 | 835 | 309 | 597 | 535 | 62 | 0 | none |
| 5,500 to 6,000 | 1,047 | 404 | 915 | 807 | 108 | 0 | none |
| 6,000 to 6,500 | 1,432 | 625 | 1,469 | 1,281 | 188 | 0 | 8 of 8 |
| 6,500 to 7,000 | 1,708 | 800 | 1,972 | 1,760 | 212 | 0 | 18 of 18 |
| 7,000 to 7,500 | 1,876 | 943 | 2,806 | 2,410 | 393 | 3 | 81 of 83 |
| 7,500 to 8,000 | 1,907 | 1,097 | 4,452 | 3,319 | 1,064 | 69 | 128 of 128, trained groups 1 of 1 |
| 8,000 to 8,500 | 2,045 | 1,152 | 4,226 | 3,217 | 934 | 75 | 440 of 441, trained groups 1 of 1 |
| 8,500 to 9,000 | 1,959 | 1,096 | 3,939 | 2,901 | 963 | 75 | 582 of 586, trained groups 1 of 2 |
| 9,000 to 9,500 | 1,782 | 985 | 3,305 | 2,449 | 790 | 66 | 515 of 516, trained groups 4 of 7 |
| 9,500 to 10,000 | 1,637 | 742 | 1,637 | 1,312 | 306 | 19 | 174 of 178, trained groups 22 of 22 |
| 10,000 to 10,500 | 1,503 | 750 | 2,020 | 1,555 | 436 | 29 | 49 of 51, trained groups 101 of 101 |
| 10,500 to 11,000 | 1,618 | 943 | 2,743 | 2,199 | 506 | 38 | 122 of 129, trained groups 107 of 110 |
| 11,000 to 11,500 | 1,900 | 1,234 | 4,671 | 3,718 | 915 | 38 | 200 of 205, trained groups 59 of 59 |
| 11,500 to 12,000 | 2,165 | 1,447 | 5,371 | 4,316 | 1,021 | 34 | 194 of 201, trained groups 29 of 32 |
| 12,000 to 12,500 | 2,325 | 1,558 | 6,654 | 5,195 | 1,404 | 55 | 231 of 239, trained groups 14 of 15 |
| 12,500 to 13,000 | 2,319 | 1,593 | 6,920 | 5,364 | 1,528 | 28 | 252 of 259, trained groups 6 of 6 |
| 13,000 to 13,500 | 2,389 | 1,646 | 6,854 | 5,517 | 1,281 | 56 | 284 of 287 |
| 13,500 to 14,000 | 2,331 | 1,610 | 6,678 | 5,348 | 1,271 | 59 | 267 of 280 |
| 14,000 to 14,500 | 2,330 | 1,611 | 7,205 | 5,591 | 1,563 | 51 | 377 of 380 |
| 14,500 to 15,000 | 2,246 | 1,648 | 8,630 | 6,710 | 1,867 | 53 | 438 of 446, trained groups 1 of 2 |
| 15,000 to 15,500 | 2,200 | 1,704 | 11,191 | 8,758 | 2,360 | 73 | 711 of 745, trained groups 1 of 2 |
| 15,500 to 16,000 | 2,188 | 1,700 | 12,174 | 9,632 | 2,478 | 64 | 1,071 of 1,103, trained groups 1 of 2 |
| 16,000 to 16,500 | 2,129 | 1,687 | 11,886 | 8,969 | 2,858 | 59 | 765 of 774, trained groups 1 of 2 |
| 16,500 to 17,000 | 1,920 | 1,494 | 9,817 | 7,534 | 2,234 | 49 | 450 of 456 |
| 17,000 to 17,500 | 1,462 | 1,134 | 5,668 | 4,295 | 1,321 | 52 | 192 of 200, trained groups 1 of 2 |
| 17,500 to 18,000 | 90 | 7 | 8 | 6 | 2 | 0 | 14 of 17 |
| 18,000 to 18,500 | 30 | 2 | 2 | 2 | 0 | 0 | 3 of 4 |
| 18,500 to 18,946 | 4 | 0 | 0 | 0 | 0 | 0 | none |

The commands for one window, here the one with the most patches (1.0 GB of patches and at most 2 GB of fields):

```
python -m patchties patches --window 13000 13500 --out verified_patches
python -m patchties make --patches verified_patches/ --window 13000 13500 --cache cache --fetch --max-mib 2000 --out my_links
```

`--max-links` limits the pairs that are measured. This set was made with 300,000, which is now the default and was never reached. With a limit of 40,000 the window z 13,000 to 13,500 gives 4,052 links instead of 6,854.

**Not checked:** a fit with this set, and the import of these files into a villa store. The 2,468 links of `paris4_z8500-9000.json` were imported, and these files have the same form.

**Licence and credit.** Points and patch names are taken from the verified patches of the Vesuvius Challenge spiral release for PHerc. Paris 4, [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/). Credit the Vesuvius Challenge and the creators named in the [PHerc. Paris 4 volume record](https://scrollprize.org/data_browser/PHercParis4). Changes: vertices were selected and turn counts added.
