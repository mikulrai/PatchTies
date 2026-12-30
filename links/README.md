# Links for PHerc. Paris 4

A link names one vertex on each of two verified patches and says how many turns of papyrus lie between them. All links here were made by `python -m patchties make` from public data. No person set them. I [checked 60 by eye](#checked-by-eye). Some are wrong. They fit only the patch files of the release `20260411134726-spiral-dataset-20261019084150`, in its 9.6 µm frame.

## Which file to import

| You want | File | Links |
|---|---|---:|
| z 8,500 to 9,000 as in my spiral fits, with one fifth of the patches held out | `paris4_z8500-9000.json` | 2,468 |
| z 8,500 to 9,000 with all patches | `whole_scroll/windows/z08500-09000_links.json.gz` | 3,939 |
| Another window of 500 slices, all patches | `whole_scroll/windows/zSTART-STOP_links.json.gz` | 468 to 12,174 between z 4,500 and 17,500 |
| All heights that have links, z 4,500 to 18,500 (only 10 of them above 17,500) | `whole_scroll/paris4_all_windows.json.gz` | 122,423 |

Import **one** file into a copy of your object store. The files overlap: the same link can be in two of them, and some collection IDs are used twice for different links. Unpack `.gz` files first.

```
gunzip -k links/whole_scroll/paris4_all_windows.json.gz
vc_object_ingest --db copy.vcobj --author NAME --volume-uuid VOLUME --scale-factor 1 --tag patchties --point-collections links/whole_scroll/paris4_all_windows.json
```

Give the volume name and the scale factor that the patches in your store have. The factor is 1 if you imported them as villa's spiral-fitting README says. The tag lets you find the links again. A fit uses all point collections by default; if yours selects them by tag (`object_store_pcl_tags`), add `patchties` to that list. Each collection is named `between_surfaces__A__B`. villa ties it to the patches with these two names, and a person can check the links one by one.

### Patch names

This works only if the patches in your store have their names. villa's README (at commit `521da2e`) imports them with

```
for p in dataset/verified_patches/*/; do patches+=(--surface "$p"); done
```

and `vc_object_ingest` takes the name from the last part of the path, which is empty after a slash. villa then finds no patch by name and takes the largest patch within 2.5 voxels of each point. With the 1,505 patches of my fits and the 2,468 links of the first file that gives:

| Patches imported | Links on the two patches they name | On another patch, or not a pair |
|---|---:|---:|
| With the loop above | 1,117 | 1,351 |
| `--surface dataset/verified_patches`, or the loop without the last slash | 2,468 | 0 |

To see whether your store has the names:

```
sqlite3 copy.vcobj "select count(*) from objects where kind='surface' and name=''"
```

It should print 0. If not, import the patches again into a new store.

Each `.json` file holds VC point collections, version 1. The `.csv` file of the same name holds the same links: both points (XYZ in 9.6 µm voxels), signed turns from A to B (positive is outward), score, patch names and grid indices. More on the whole-height files, window by window, is in [whole_scroll/README.md](whole_scroll/README.md).

The fits of z 8,500 to 9,000 in the main README used the 2,468 links of the first file and the six in `left_out.csv`, 2,474 in all. Only the first file was imported into a villa store as a test. The fits of the second section used the links described next.

**The held-out fifth.** The first file leaves out every patch of fold 0 of 5 (`--hold-out 0 5`), so that the fits could be tested on those patches. If you do not need them for a test, use a file with all patches.

### The links of the second section

`second_section_z15000-16000.csv` holds the 5,033 links behind the fits of z 15,300 to 15,800. They were made for z 15,000 to 16,000 in one piece, with the same rules and the same fifth of the patches held out. 2,309 of them have both ends in the section. The fits used 2,053; the other 256 end on cells that villa trims at the edge of the window. The file is only there to repeat those fits. To import links for these heights use the files in `whole_scroll/`, which were made window by window and hold partly other links. Of the hand-marked pairs that one of these links joins directly, 930 of 946 have the marked count (98.3 %, 96.7 to 100.0, 62 groups).

## How right they are

The team marked points by hand and wrote down how many turns lie between them (`relative_windings.json` of the release). A marked pair counts if its two points lie on two patches that a link joins, at most 6 turns apart. Outside z 10,000 to 11,000 the marks did not choose any link. One rule of the whole-height file was changed after the marks of one window (z 13,000 to 13,500) had been seen: which overlaps between patches may throw out a link. Its new limits were set against villa's own overlap detector, without marks. Patches are often taller than a window, so a mark can lie above or below the window of the link.

| File | Marked pairs with the same count as the link | Both marks within 100 voxels of the link |
|---|---|---|
| `paris4_z8500-9000` | 268 of 268, in 41 groups of marks | 35 of 35, in 15 groups |
| `whole_scroll/paris4_all_windows` | 2,321 of 2,371 = 97.9 % (96.8 to 99.0, 188 groups) | 561 of 565 = 99.3 % (98.4 to 100.0, 138 groups) |

In brackets: 95 % interval from resampling whole groups of marks. For the first file no pair is wrong, so resampling gives no interval. With 41 groups and no mistake, up to about 7 % of such groups could still hold one.

- **Do not add up long chains of links.** For patches that hang together through any chain of links, direct links included, the share falls to 734 of 766 = 95.8 % (91.9 to 98.2) in the first file and to 3,571 of 3,980 = 89.7 % (86.1 to 92.6) in the whole-height file. One wrong link shifts everything behind it.
- This is not an independent test. The marks were looked at while the method was designed, and the patches may have been verified with some of them in view.
- 38 groups with marks at z 10,000 to 11,000 trained the score of the links. They are left out above. On them a direct link is right in 1 of 2 marked pairs in the first file and in 130 of 134 in the whole-height file.
- 2,371 marked pairs are few for 122,423 links.

Recompute all of these numbers, offline and in a few seconds:

```
python links/check_links.py
python links/check_links.py my_links/links.csv     # the same for your own links
```

The script needs only NumPy. It reads the CSV files and `marks_on_patches.csv`, a table of the 2,173 marked points with the patches they lie on. To make that table again from the public files (all 22,563 verified patches, 1.8 GB, about a minute of computing once they are on disk):

```
python links/place_marks.py --patches verified_patches/ --release FOLDER --out marks.csv
```

`FOLDER` holds `relative_windings.json` and `umbilicus.json` of the release. [Data sources](../docs/DATA.md) says where to get both and the patches.

## Checked by eye

I looked at 85 cuts through the scan in shuffled order and wrote down how many turns lie between the two marked points, or "cannot tell". The page did not show what the program or the team had counted, or which kind of pair it was. 60 were links drawn by lot from `paris4_z8500-9000`, 25 were pairs the team had marked. The [rule](hand_check_RULE.txt) was written before the first picture was made. Picture 1 served as a worked example and is left out.

| | Could tell | Same count |
|---|---:|---|
| Links | 51 of 60 | 45 of 51 = 88 % (95 % interval 77 to 94) |
| Pairs marked by the team | 16 of 24 | 13 of 16 = 81 % (57 to 93) |

I have no training in reading these scans, and the whole check took 13 minutes. I agreed with the team's marks about as often as with the links, so a difference can be my mistake as well as the program's. Five of the six links that differ are off by one turn, one by two. No link was changed after the check. Every answer is in [hand_check.csv](hand_check.csv).

## What was left out

- `left_out.csv`: six of the 2,474 links of the fits contradict overlaps between patches. They are not in `paris4_z8500-9000`. The fits had all 2,474. The shares above are the same with and without them.
- `whole_scroll/left_out.csv.gz`: 11,855 of 134,278 links, each with its reason. They close loops that do not add up (4,171), contradict chains of overlapping patches (5,322), or sit on vertices that a fit over the whole height would drop (2,362). The files in `whole_scroll/windows/` still hold them.
- Links across the border between two windows (about 1.4 %) are missing.

## Licence and credit

Points and patch names are taken from the verified patches of the Vesuvius Challenge spiral release for PHerc. Paris 4, and the table of marks from its marked windings, [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/). Credit the Vesuvius Challenge and the creators named in the [PHerc. Paris 4 volume record](https://scrollprize.org/data_browser/PHercParis4). Changes: vertices were selected and turn counts added.
