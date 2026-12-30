# Examples

## The demo

```
python examples/demo.py
```

It fetches 14 neighbouring verified patches and the fields between them (26 MB, all from the open data server of the Vesuvius Challenge), makes their links, compares them with `links/paris4_z8500-9000.csv` and draws them on the CT. It should end with "9 of 9 links are the released ones". Everything goes to the folder `demo`. The picture is `demo/links/cross_section.png`:

![The 14 patches on one CT slice, and each of the nine links at its own height](demo.jpg)

Left: the patches (yellow) on one slice, with a ring at each link. Right: each link (white) between its two patches (orange and blue), on the slice halfway between its two points. In the close-ups you can count the sheets yourself.

The 14 patches were picked by the position of their links only: neighbours whose links lie close together. Nine links are too few to judge how often links are right. For that see [links/README.md](../links/README.md).

`--no-picture` skips the CT and needs no Pillow. `--out FOLDER` writes somewhere else.

## The other files

| File | What it is |
|---|---|
| `pairs.csv` | Eight point pairs for `python -m tiecount run`, the counting step alone |
| `preview.html` | The review page of that run, for practice. `preview.py` makes it |
| `vertices.csv`, `synthetic-named.json`, `Practice-review.html` | A made-up example for [checking hand-picked links](../docs/HANDOFF.md). `handoff_preview.py` makes it. Never import it |
| `demo.json` | The files and byte ranges that the demo fetches, with their hashes |
