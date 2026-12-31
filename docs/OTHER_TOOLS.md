# Other tools for this job

Many projects make automatic winding constraints for the spiral fit, and several cover more windows or scrolls than this one. These numbers come from their own pages, on hand marks of PHerc. Paris 4:

- [turncount](https://github.com/YKZidan/turncount): raising villa's `loss_weight_dense_spacing` from 12 to 600 lifts short fits with the team's store and verified patches from 72 to 89 % right pairs (mean over the groups of marks, with `shell_min_confidence` at 0). [My full fits with 600](../results/README.md#weight-600), with `shell_min_confidence` at villa's 0.25, go from 76 to 93 % of all pairs, and [those with 150](../results/README.md#weights-50-and-150) do about the same, with fewer jumps than at 600 but more than at 12. turncount also reports short fits at 200, which helped too.
- [OneSheet](https://github.com/praysimanjuntak/onesheet): +6.7 points with its counts on verified patches, three windows of 1,000 slices. In the same windows my links bring [+7.2](../results/README.md#three-windows-of-1000-slices), with other patches, marks, settings and villa version, so this is no ranking. One of the windows is not a fair test for my links. Without it the gain is +7.5.
- [sheetvote](https://github.com/samvsnvsn/sheetvote): its own patches, numbered by [sheetwalk](https://github.com/musicowololo-source/sheetwalk), beat verified patches by 8.2 points in the same three windows.
- [Gyre](https://github.com/conjfrnk/gyre): from 71 to 96 % of 286 marks at z 15,168 to 15,744, which overlaps my second section, where I show no gain.
- [PCU](https://github.com/Jashann/vesuvius-scrolling), [winding-phase](https://github.com/millerandmuller/winding-phase) and [AxWraps](https://github.com/axquiles/AxWraps) in bands that contain my first section, and [windcon](https://github.com/praysimanjuntak/windcon).

[TurnLinks](https://github.com/marttibot/turnlinks) and sheetwalk number whole scrolls without a fit. This list is not complete.

Of all these, I put the counts of TurnLinks and the weight of turncount into full fits. I also compared single counts on 7,450 hand-marked pairs:

| Count | Answers | Right |
|---|---:|---:|
| The team's model v3 | 7,450 | 6,962 |
| TurnLinks | 7,273 | 6,847 |
| Mine | 7,450 | 6,739 |
| sheetwalk | 6,768 | 6,432 |
| turncount | 5,911 | 5,598 |

The tools that leave out some pairs are right more often where they answer.
