"""Settle Xayah's unknown armor floor only where the selected rules support the same lobby damage."""

from __future__ import annotations

import argparse
import dataclasses
import hashlib
import json
from itertools import product
from pathlib import Path

from . import LOADED
from . import four_unit_v2 as V
from . import full_board as FB
from . import kda_three as KDA
from . import lobby_balance


FLOORS = ("cap_zero", "below_zero_league")
MODES = (*FLOORS, "agreement")
SOURCE_RECORD = "research/combat-19.1/xayah_armor_floor_evidence.json"


def add_options(parser):
    parser.add_argument("--balance", choices=lobby_balance.VERSIONS)
    parser.add_argument("--player-damage", choices=(lobby_balance.FLAT_SURVIVORS,),
                        help="apply Riot's historical one player damage per surviving enemy to this lobby")
    parser.add_argument("--experimental-kda-three", choices=KDA.MODES)
    parser.add_argument("--experimental-xayah-floor", choices=MODES)


def with_modes(patch, args):
    chosen = {name: getattr(args, name) for name in ("experimental_kda_three", "experimental_xayah_floor", "balance", "player_damage")
              if getattr(args, name) is not None}
    return {**(patch or {}), **chosen} if chosen else patch


def _hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _floor_read(record):
    refusal = record.get("unsupported") or {}
    if refusal.get("stage") != "combat":
        return False
    errors = refusal.get("errors") or []
    return bool(errors) and all(e.get("entity") == "DA_Xayah19" and e.get("field") == "ability.armor_floor"
                                for e in errors)


def _summary(record):
    stars = {side: sorted(u["star"] for u in record["units"] or [] if u["alive"] and u["unit"].startswith(side + ":"))
             for side in ("blue", "red")}
    return {"outcome": record["outcome"], "surviving_stars": stars, "duration": record["duration"],
            "unsupported": record["unsupported"], "profile_sha256": record["profile_sha256"]}


def _signature(summary):
    reason = summary["unsupported"] or {}
    stars = summary["surviving_stars"]
    return (summary["outcome"], tuple(stars["blue"]), tuple(stars["red"]), reason.get("stage"),
            tuple(sorted((e["entity"], e["field"]) for e in reason.get("errors", []))))


def _summarize(arms, floor, song):
    first = next(iter(arms))
    record = dict(arms[first])
    summaries = {coords: _summary(arm) for coords, arm in arms.items()}
    outcomes = {coords: _signature(s) for coords, s in summaries.items()}
    labels = {coords: f"{coords[0] or 'inactive'}/{coords[1]}" for coords in arms}
    same = len(set(outcomes.values())) == 1
    settled = same and record["outcome"] in ("blue", "red", "draw")
    floor_mode, song_mode = floor == "agreement", song == "agreement" and first[0] is not None
    meta = {"floor_mode": floor, "song_mode": song if first[0] is not None else None,
            "representative": labels[first], "settlement_agrees": settled,
            "arms": {labels[k]: v for k, v in summaries.items()}, "evidence": SOURCE_RECORD,
            "source_sha256": LOADED["tft_set19/lobby_armor.py"]}
    record["armor_experiment"] = meta
    record["guarantee"] = ("experimental_lobby_settlement_agreement" if floor_mode or song_mode
                           else "experimental_lobby_settlement_fixed")
    record["profile_sha256"] = _hash({k: v for k, v in meta.items() if k not in ("arms", "settlement_agrees")}
                                     | {"arm_profiles": {labels[k]: v["profile_sha256"] for k, v in summaries.items()}})
    if not same:
        causes = []
        for axis, name in enumerate(("kda_three.eight_second_mana_cost", "xayah.armor_floor")):
            if any(a[1 - axis] == b[1 - axis] and outcomes[a] != outcomes[b] for a in outcomes for b in outcomes):
                causes.append(name)
        record.update(outcome="assumption_dependent", winner=None, end_reason="lobby_settlement_uncertain",
                      units=None, survivors=None, unsupported=None, profile_outcome=summaries[first]["outcome"],
                      assumption_check={"deciding_assumptions": causes})
    return record


@V.operation
def fight(blue, red, *, seed, floor="agreement", song=None, profile_name=FB.PROFILE, trace=False,
          prismatic_quests=None):
    if profile_name not in lobby_balance.BOARD_PROFILES or floor not in MODES or (song is not None and song not in KDA.MODES):
        raise ValueError("unsupported lobby armor experiment settings")
    kw = {"seed": seed, "profile_name": profile_name, "prismatic_quests": prismatic_quests}
    record = (KDA.fight(blue, red, variant=song, trace=trace, **kw) if song
              else FB.fight(blue, red, trace=trace, **kw))
    song_arms = (record.get("experiment") or {}).get("arms", {})
    if not (_floor_read(record) or any(_floor_read(v) for v in song_arms.values())):
        return record
    has_song = "experiment" in record
    songs = tuple(KDA.AFTER_EIGHT) if has_song and song == "agreement" else (song if has_song else None,)
    floors = FLOORS if floor == "agreement" else (floor,)
    strict = FB.fight(blue, red, **kw) if has_song else record
    bb, rb = V.check_legal(blue, profile_name), V.check_legal(red, profile_name)
    _, units, rules, flex = V.fight_inputs(profile_name)
    quests = V.check_quests(prismatic_quests, flex.catalog)
    arms = {}
    for s, f in product(songs, floors):
        keep_trace = trace and not arms
        if s is not None:
            arm = KDA._play(dict(strict), blue, red, seed, s, keep_trace, quests, armor_floor=f)
        else:
            base = {k: v for k, v in strict.items() if k != "trace"}
            changes = V._play(bb, rb, units, rules, dataclasses.replace(flex, xayah_armor_floor=f),
                              seed=seed, trial=0, trace=keep_trace, quests=quests)
            arm = {**base, **changes}
            arm["profile_sha256"] = _hash({"base": strict["profile_sha256"], "xayah.armor_floor": f,
                                           "source": LOADED["tft_set19/lobby_armor.py"]})
        arms[s, f] = arm
    return _summarize(arms, floor, song)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("blue", type=Path)
    ap.add_argument("red", type=Path)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--floor", choices=MODES, default="agreement")
    ap.add_argument("--song", choices=KDA.MODES)
    ap.add_argument("--trace", action="store_true")
    ap.add_argument("--balance", choices=lobby_balance.VERSIONS)
    args = ap.parse_args(argv)
    record = fight(V.read_board(args.blue), V.read_board(args.red), seed=args.seed, floor=args.floor,
                   song=args.song, trace=args.trace, profile_name=lobby_balance.select(FB.PROFILE, args.balance))
    print(json.dumps(record, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
