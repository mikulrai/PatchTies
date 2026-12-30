# How the turns are counted and the links chosen

## From patches to links (`patchties/`)

1. **Vertices.** Read each patch, unwrap its angle around the scroll axis along its own grid, and keep the interior vertices that the fit would keep: rim eroded by one cell, mean quad height inside the window, largest connected part. Very large patches are thinned.
2. **Proposals.** For each vertex, look at the 36 nearest vertices within 88 voxels. Keep pairs on different patches whose connecting line runs along both patch normals (absolute cosine at least 0.48) and whose normals agree (at least 0.74). Each pair of patches gets at most eight places, spread over 90-voxel cells, and a window at most 300,000 pairs (`--max-links`). The limit was never reached.
3. **Count.** `tiecount/` measures the signed turns and a score for each pair, as described below. The public tool [github.com/YKZidan/turncount](https://github.com/YKZidan/turncount) is something else and was not used to make the links.
4. **Vote.** Subtracting the two unwrapped angles turns every measured pair into one whole number per pair of patches. Rows with a score of 0.90 or more vote. The winning number needs 80 % of the weight, two places at least 45 voxels apart and one score of 0.99 or more.
5. **Consistency.** Add the winners strongest first. A link that contradicts the ones already in is left out. Links between points on the same winding help here but are not written. At most two places per pair of patches are written.

For z 8,500 to 9,000 with one fifth of the patches held out: 36,478 proposed pairs, 1,480 pairs of patches passed the vote, 22 of them contradicted stronger ones, 2,474 links written.

How often the counts agree with hand-marked windings is in [links/README.md](../links/README.md).

The rest of this page describes step 3. L2 means level 2 of the CT pyramid, with voxels of 9.6 µm. L0 is the full scan, 2.4 µm. WSM is the team’s winding surface model v3, which is optional. The links did not use it. Of the fits only the test `v3` in [other turn counts](../results/README.md#other-turn-counts) did.

Each input is an ordered pair of XYZ coordinates on the same registered scroll. The output is a signed count of turns. The default continuous estimate is rounded with NumPy’s nearest-even rule. The method can abstain. A zero on a supported row means the same turn, while a blank in the CSV means there is no supported estimate.

## Two observations of the same displacement

**Projected gradient.** The density and two normal channels use a packed grid at one quarter of the L2 sampling frequency along each axis. The field reader follows integer tables into 32³ byte blocks. A zero table entry selects a zero block. The normal representation stores two components of an unoriented axis. For valid bytes, X and Y are decoded as `(byte − 128) / 127`. Positive Z completes the unit axis, with clipping and normalization near the boundary. Two zero bytes mean missing direction.

The first observation integrates along seven parallel displacements A → B. They are offset in the XY perpendicular direction by −6, −4, −2, 0, 2, 4 and 6 L2 voxels. A purely axial displacement uses an X offset. Samples are at most two L2 voxels apart. At each field corner, orient the local axis by its dot product with the outward radial direction from the interpolated umbilicus at the pair midpoint. Project the density onto the directed displacement **before** trilinear interpolation. This avoids canceling opposite encodings of the same axis. The signed line integral uses the trapezoidal rule, the inherited factor 2.773 / 4000 and an empirical multiplier of 1.20. Its median across the seven rays is `G`.

**Transferred crossing profile.** The second observation uses public model-derived sparse ray crossings. At each endpoint, interpolate the symmetric tensors `n nᵀ` of neighboring valid axes. The principal eigenvector defines a tangent-plane normal independent of axis sign. The gap between the two leading eigenvalues measures directional strength.

Split A → B into equal pieces of length at most 24 L2 voxels. For each piece, intersect both endpoint planes with a candidate sparse ray. Its axis must have absolute dot product at least 0.55 with each normal. Each intersection must be within 68 L2 voxels of its endpoint and inside the measured ray interval with up to four voxels of linear extrapolation. The midpoint projection must also fall within that interval and within a 68-voxel cylinder.

Retain up to 15 rays ordered by their worse endpoint distance. Interpolate the crossing levels at both intersections, subtract in pair order and orient the result by the ray’s radial sign. Each vote receives Gaussian distance weighting with scale 27 times the weaker alignment. Use the weighted median and median absolute deviation to reduce the influence of residuals larger than 0.12 plus that deviation. A reweighted mean gives the per-piece result. Summing the pieces gives `T` when every piece has support.

### Mixture and support

Let `C` be median normal coverage and `A` the median of the path-averaged absolute axis alignment with the displacement. The CPU estimate is

```text
weight = (0.20 + 0.40 × (1 − A)) × clip(2 × (C − 0.50), 0, 1)
CPU    = weight × G + (1 − weight) × T      when every piece has a profile
CPU    = G                                  otherwise
```

The row is supported if **either** median normal coverage is at least 0.95 **or** every piece has a profile and the weaker of the two original endpoint strengths exceeds 0.35. These are signal-availability tests. A wrong sheet, a displaced registration or a radial axis nearly tangent to the surface can still defeat both observations. Check the actual surface context before acting on a suggestion.

## Optional ranks and WSM

The CPU answer needs no fit at inference. With the parameter files in `parameters/`, frozen tree ensembles order the review queue. Scores are useful for sorting, with no calibration guarantee for a new region. Phase residuals and disagreement are diagnostic features of several rankers. A ranker can inherit a shared mistake.

| Review method | Signed answer | Eligibility and rank |
| --- | --- | --- |
| `bridge` | CPU mixture | CPU support. Optional CPU rank. |
| `bridge_full` | CPU, with a geometry estimate at abstentions | Returns a value throughout the input box. Fallback rows are conspicuously marked and unranked. |
| `v3_ranked` | WSM v3 | WSM validity. Rank from WSM and geometry features. |
| `v3_check` | WSM v3 unchanged | WSM validity. Rank from joint CPU and WSM evidence. |
| `bridge_v3` | Interpolated WSM and CPU estimate | WSM validity. A separate joint ranker evaluates the blended answer. |
| `v3_agree` | WSM v3 | Both supported and rounded answers equal. Rank is the lower individual score. |

With WSM present, `bridge_v3` is the default. Let `S` denote the CPU rank. The CPU contribution is `clip((S − 0.80) / 0.17, 0, 1)` on supported CPU rows and zero elsewhere. Apply this weight to the continuous difference between the two measurements and add it to WSM before rounding. WSM validity continues to govern the result. The numerical archive also contains `v3`, whose ranking field is the negative distance to its nearest integer for research compatibility.

`bridge_full` uses the earlier robust projected-geometry regression only where CPU support is absent. The regression estimates a magnitude from ray and geometry summaries. Its integer count uses a nonnegative rounded magnitude with the sign of radial change. Its continuous field is the signed, unclipped regression output. Treat a fallback as extrapolation even when it produces zero.

## Reading the diagnostics

| CSV column | Interpretation |
| --- | --- |
| `distance` | Endpoint separation in L2 voxels. Multiply by 0.0096 for millimeters. |
| `continuous`, `steps` | Primary method’s signed value and its integer estimate |
| `cpu_signed`, `v3_signed` | Individual signed estimates when supported and available |
| `gradient`, `profile` | Physical estimate G and complete transfer T, in turns. An individual diagnostic can exist on an unsupported row. |
| `normal_coverage` | Median valid-direction fraction along the seven jittered paths |
| `axis_strength` | Weaker endpoint eigenvalue gap. Close to zero suggests absent or inconsistent directions. |
| `ray_distance` | Across pieces, the maximum distance to the nearest retained ray, using its worse endpoint |
| `ray_support` | Smallest number of retained votes on any piece. Zero means at least one missing piece. |
| `profile_mad` | Sum of the per-piece weighted median absolute deviations, in turns |
| `alignment` | Median path-averaged absolute alignment. Missing normals contribute 1 to this inherited feature, so interpret alongside coverage. |
| `radial_delta` | Change of XY radius around the interpolated midpoint axis, in voxels |

In NPZ outputs, an invalid rank is negative infinity, an absent rank is NaN and the fallback rank is −1. The exported HTML and CSV hide these sentinels. The review-first rule requires support, a finite score above or at the threshold and absolute predicted magnitude 1–6. The default cutoff of 0.99 came from development. A different review budget can justify a different cutoff.

## Limits

Earlier hand-marked pairs influenced the transfer steps, mixture and review policy. The public crossing model, spiral fit and WSM weights might have seen locations from the comparison. Registration errors, sheet contact, reversals of radial orientation and inconsistent endpoint support are plausible failure modes. Nearby rows can share evidence and errors. `tiecount/` estimates local relative constraints. It performs no global cycle repair, graph synchronization, mesh fit or ink detection. The only check across patches is step 5 above.

## Where the score comes from

`parameters/ranker.json` holds three small boosted-tree models that rank answers by how likely they are to be exactly right. They were trained on 6,736 rows: 2,274 from hand-marked pairs at 10,000 ≤ z < 11,000 and 4,462 from two published surfaces (`20231016151002`, `20231022170901`). The score orders pairs. It is not a calibrated probability.
