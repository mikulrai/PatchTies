# Check hand-picked links in a scratch villa store

`handoff/` is for links that a person picks and reviews. It measures the pairs, shows them on a review page, and lets villa itself confirm that each kept point lands on the intended patch and vertex. It never opens a working database.

1. List the vertices, zero-based row `i` and column `j` of each patch grid:

   ```csv
   patch_a,i_a,j_a,patch_b,i_b,j_b
   first.tifxyz,35,81,second.tifxyz,14,17
   ```

2. Measure them. `python -m patchties patches --window 8500 9000 --out verified_patches` fetches the patches of the window first (604 MB):

   ```
   python handoff/handoff.py prepare vertices.csv --patches verified_patches/ --window 8500 9000 --cache cache --fetch --out queue
   ```

3. Open `queue/review.html`, compare each pair with the CT, and press K to keep, D to drop or U to reset. Save the decisions as CSV. Nothing is kept by default. [Try the page with made-up surfaces](../examples/Practice-review.html).

4. Check the kept links with villa at commit `521da2e` and a matching build of `vc_object_store`:

   ```
   python handoff/handoff.py verify queue decisions.csv --patches verified_patches/ --axis cache/20261019084150/fixed/umbilicus.json --villa VILLA --build BUILD --out checked
   ```

`checked/named.json` is then ready for `vc_object_ingest --point-collections`. If one kept link fails, nothing is written.

**What was checked.** The 2,468 released links went through this native check: 4,936 points on 824 patches, all attached to the named patch, with a largest position error of zero. Six deliberately broken inputs (a wrong turn on a loop, a generic name, swapped windings, a moved point, both points on one patch, a point on the eroded rim) were all refused: `handoff/native-synthetic.json`. `tests/check_native.py` repeats that test if you have a villa build. This confirms that the links arrive as intended. It does not confirm that the counts are right.
