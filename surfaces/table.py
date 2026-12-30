"""Recompute the tables of surfaces/README.md from blocks.csv and patch_steps.csv. Needs numpy only.

    python surfaces/table.py                          # the main fits
    python surfaces/table.py surfaces/spacing_600     # the fits with loss_weight_dense_spacing 600, and how they differ from the main fits
    python surfaces/table.py surfaces/spacing_150     # the same at 150 (and spacing_50), where only the steps along the patches were measured
"""
import csv
from pathlib import Path
import sys

import numpy as np

HERE, KM = Path(__file__).parent, 9.6e-6  # metres per voxel
NAMES = ["without_links_seed101", "with_links_seed101", "without_links_seed211", "with_links_seed211"]
COL = ("length,within_4,within_2,scan_above_82,followed_forward,steps_forward,followed_backward,steps_backward,undecided,halfway_length,"
       "halfway_within_4,halfway_within_2,halfway_scan_above_82,near_team_surface,on_main_team_winding").split(",")  # fmt: skip


def rates(s):
    v = dict(zip(COL, np.moveaxis(s, -1, 0)))
    share = lambda a, b="length": v[a] / v[b] * 100
    return {"on papyrus, within 4 voxels (%)": share("within_4"), "on papyrus, within 2 voxels (%)": share("within_2"),
            "scan above 82 (%)": share("scan_above_82"),
            "steps across sheets per metre": (v["steps_forward"] + v["steps_backward"]) / ((v["followed_forward"] + v["followed_backward"]) * KM),
            "on one winding of the team's surface (%)": share("on_main_team_winding"),
            "half way: within 4 voxels (%)": share("halfway_within_4", "halfway_length"),
            "half way: within 2 voxels (%)": share("halfway_within_2", "halfway_length"),
            "half way: scan above 82 (%)": share("halfway_scan_above_82", "halfway_length")}  # fmt: skip


def read(folder):
    blocks = {}
    for r in csv.DictReader(open(folder / "blocks.csv")) if (folder / "blocks.csv").exists() else []:
        blocks.setdefault(r["surface"], {})[int(r["windings_from"]), int(r["degrees_from"])] = [float(r[c] or 0) for c in COL]
    patches = {r["patch"]: r for r in csv.DictReader(open(folder / "patch_steps.csv"))}
    return blocks, patches


def per_metre(patches, names, held):
    return np.array([[float(patches[p]["line_voxels"]) * KM, *(float(patches[p]["steps_" + n]) for n in NAMES)]
                     for p in names if patches[p]["held_out"] == held])  # fmt: skip


def line(k, v, d=None):
    print(f"{k:42s}" + "".join(f"{x:9.2f}" for x in v) + ("" if d is None else f"   {d[0]:+.2f} ({d[1]:+.2f} to {d[2]:+.2f})"))


links = lambda v: (v[1] - v[0] + v[3] - v[2]) / 2  # with minus without links, mean of both seeds
folder = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE
B, P = read(folder)
main_B, main_P = read(HERE)
if B:
    keys = sorted(set().union(*(main_B[n] for n in NAMES), *(B[n] for n in NAMES)))
    table = lambda b: [np.array([b[n].get(k, [0] * len(COL)) for k in keys]) for n in NAMES]
    M, main_M = table(B), table(main_B)
    draw = np.random.default_rng(20261230).integers(0, len(keys), (10000, len(keys)))
    T = np.array(list(main_B["team_generation_19"].values())).sum(0)
    one, many, team = [rates(m.sum(0)) for m in M], [rates(m[draw].sum(1)) for m in M], rates(T)
print(" " * 42 + "  no 101 with 101   no 211 with 211     team   with minus without links, mean of both seeds (95 %)")
if B:
    for k in one[0]:
        line(k, [*(o[k] for o in one), np.nan if "team's" in k else team[k]],
             (links([o[k] for o in one]), *np.percentile(links([m[k] for m in many]), [2.5, 97.5])))  # fmt: skip
    print("metres of line " + " ".join(f"{m.sum(0)[0] * KM:.1f}" for m in M), f"{T[0] * KM:.1f}",
          "| area from the slices, cm2 " + " ".join(f"{m.sum(0)[0] * 20 * (9.6e-4) ** 2:.0f}" for m in M), f"{T[0] * 20 * (9.6e-4) ** 2:.0f}")  # fmt: skip
rate = lambda s: np.moveaxis(s[..., 1:] / s[..., :1], -1, 0)
for held, label in (("1", "steps per metre along held-out patches"), ("0", "steps per metre along patches in the fit")):
    q = per_metre(P, P, held)
    pick = np.random.default_rng(7).integers(0, len(q), (4000, len(q)))
    a, x = rate(q.sum(0)), rate(np.array([q[i].sum(0) for i in pick]))
    line(label, [*a, np.nan], (links(a), *np.percentile(links(x), [2.5, 97.5])))

if folder.resolve() != HERE.resolve():
    old, old_many = ([rates(m.sum(0)) for m in main_M], [rates(m[draw].sum(1)) for m in main_M]) if B else ([], [])
    for arm, name in ((0, "without links"), (1, "with links")):
        print(f"\nThis folder without links minus the main fits {name}, mean of both seeds (95 %)")
        for k in one[0] if B else []:
            d = lambda new, was: ((new[0][k] - was[arm][k]) + (new[2][k] - was[arm + 2][k])) / 2
            line(k, [], (d(one, old), *np.percentile(d(many, old_many), [2.5, 97.5])))
        for held, label in (("1", "steps per metre along held-out patches"), ("0", "steps per metre along patches in the fit")):
            new, was = per_metre(P, main_P, held), per_metre(main_P, main_P, held)
            pick = np.random.default_rng(7).integers(0, len(new), (4000, len(new)))
            d = lambda n, w: (rate(n)[0] - rate(w)[arm] + rate(n)[2] - rate(w)[arm + 2]) / 2
            x = d(np.array([new[i].sum(0) for i in pick]), np.array([was[i].sum(0) for i in pick]))
            line(label, [], (d(new.sum(0), was.sum(0)), *np.percentile(x, [2.5, 97.5])))
