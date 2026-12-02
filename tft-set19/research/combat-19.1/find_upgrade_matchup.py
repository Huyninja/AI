"""Search for a legal one-opponent matchup where Taric + Ahri 1-star usually loses and Ahri 2-star wins more often.

Run from tft-set19/:  python research/combat-19.1/find_upgrade_matchup.py [trials]

Blue: Taric 1-star + Ahri (1 or 2 stars) on any pair of hexes with Taric touching the opponent (Taric is melee).
Red: one supported unit (Karthus 1-3, Neeko 1-2, Syndra 1-3, Taric 1-3, Ahri 1-2) on any of red's two front rows.
A board is skipped when the engine refuses it in any trial (movement needed, unresolved target tie, active trait,
Syndra bounce with two enemies). Live timing profile, seed 19, trials 0..N-1.
"""

import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tft_set19.combat.board import board_from_dict, hex_distance, to_global  # noqa: E402
from tft_set19.combat.data import load_rules, load_units  # noqa: E402
from tft_set19.combat.sim import NotModeled, UnresolvedRule, run_fight  # noqa: E402

N = int(sys.argv[1]) if len(sys.argv) > 1 else 20
U = load_units()
R = load_rules().with_timing_profile("live")
REDS = ([("DA_Karthus19", s) for s in (1, 2, 3)] + [("DA_Neeko19", s) for s in (1, 2)]
        + [("DA_Syndra19", s) for s in (1, 2, 3)] + [("DA_Taric19", s) for s in (1, 2, 3)]
        + [("DA_19_Ahri", s) for s in (1, 2)])
HEXES = [(r, c) for r in range(1, 5) for c in range(1, 8)]


def blue(t, a, star):
    return board_from_dict({"name": "b", "units": [
        {"champion": "DA_Taric19", "star": 1, "row": t[0], "col": t[1], "slot": "frontline"},
        {"champion": "DA_19_Ahri", "star": star, "row": a[0], "col": a[1], "slot": "carry"}]})


legal, hits = Counter(), []
for cid, star in REDS:
    for rp in HEXES[:14]:
        rg = to_global("red", *rp)
        red = board_from_dict({"name": "r", "units": [{"champion": cid, "star": star, "row": rp[0], "col": rp[1],
                                                        "slot": "opponent"}]})
        for tp in HEXES:
            if hex_distance(to_global("blue", *tp), rg) != 1:
                continue
            for ap in HEXES:
                if ap == tp or hex_distance(to_global("blue", *ap), rg) > 4:
                    continue
                try:
                    w = [sum(run_fight(blue(tp, ap, s), red, U, R, seed=19, trial=k).winner == "blue"
                             for k in range(N)) for s in (1, 2)]
                except (NotModeled, UnresolvedRule):
                    continue
                legal[(cid, star, tuple(w))] += 1
                if w[0] < N / 2 and w[1] > w[0]:
                    hits.append((cid, star, rp, tp, ap, w))

print(f"Legal geometries by opponent and (1-star wins, 2-star wins) out of {N}:")
for k, v in sorted(legal.items()):
    print(f"  {k[0]} {k[1]}*: {k[2]}  x{v}")
print("Matchups where the upgrade turns a usual loss into more wins (first 4 geometries per opponent):")
shown = Counter()
for h in hits:
    shown[(h[0], h[1])] += 1
    if shown[(h[0], h[1])] <= 4:
        print(f"  {h[0]} {h[1]}* red r{h[2][0]}c{h[2][1]} | Taric r{h[3][0]}c{h[3][1]} | Ahri r{h[4][0]}c{h[4][1]} | {h[5]}")
for k, v in shown.items():
    print(f"  {k[0]} {k[1]}*: {v} geometries in all")
