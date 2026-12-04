"""Experimental patch 19.1 K/DA three-star song. Compare possible eight-second mana-cost rules."""

from __future__ import annotations

import argparse
import dataclasses
import hashlib
import json
from pathlib import Path
from typing import Any

from . import LOADED, four_unit_v2 as V, full_board as FB
from . import lobby_balance
from .combat.data import MissingData
from .combat.flex2 import FlexFight2, TraitImpl
from .combat.sim import NotModeled, UnresolvedRule


TRAIT = "DA_KDA19"
SOURCE = "https://tft.ninja/sets/19/traits/k-da"
RIOT = "https://support.riotgames.com/en-us/tft/events/teamfight-tactics-prismatic-tour-chapter-i"
FIRST_REDUCTION = 0.10
PULSE_TIME = 8.0
AFTER_EIGHT = {"refresh": 1 - FIRST_REDUCTION, "additive": 1 - 2 * FIRST_REDUCTION,
               "multiplicative": (1 - FIRST_REDUCTION) ** 2}
MODES = (*AFTER_EIGHT, "agreement")


class SongFight(FlexFight2):
    def __init__(self, *args, variant: str, **kwargs):
        self.variant = variant
        self.second_song_played = False
        super().__init__(*args, **kwargs)

    def check_traits(self):
        original = {f.uid: f.mana_max for f in self.fighters}
        super().check_traits()
        self.base_costs = {uid: original[uid] for trait in self.trait_log
                           if trait["trait_id"] == TRAIT and trait["enabled"] for uid in trait["members"]}
        self.log("kda_song", None, variant=self.variant, pulse=1,
                 costs={f.uid: f.mana_max for f in self.fighters if f.uid in self.base_costs})

    def _candidates(self):
        candidates = super()._candidates()
        if (self.second_song_played or self.winner() is not None or self.rules.time_limit < PULSE_TIME
                or any(c[0] < PULSE_TIME for c in candidates)):
            return candidates
        # Process the song at its own time before same-time combat actions. Accrue mana under the old cap first.
        self.advance_mana(PULSE_TIME)
        self.t = PULSE_TIME
        self.second_song_played = True
        costs = {}
        for fighter in self.fighters:
            if fighter.alive and fighter.uid in self.base_costs:
                fighter.mana_max = self.base_costs[fighter.uid] * AFTER_EIGHT[self.variant]
                costs[fighter.uid] = fighter.mana_max
        self.log("kda_song", None, variant=self.variant, pulse=2, costs=costs)
        return super()._candidates()


@V.operation
def fight(blue: dict, red: dict, *, seed: int, variant: str, profile_name: str = FB.PROFILE,
          trace: bool = False, prismatic_quests: dict | None = None) -> dict[str, Any]:
    """Resolve the single named tier-3 gap. Every other construction refusal retains the normal engine result."""
    if variant not in MODES or profile_name not in lobby_balance.BOARD_PROFILES:
        raise ValueError(f"K/DA experiments require {FB.PROFILE} and one of {MODES}")
    record = FB.fight(blue, red, seed=seed, profile_name=profile_name, trace=trace, prismatic_quests=prismatic_quests)
    refusal = record.get("unsupported") or {}
    errors = refusal.get("errors") or []
    if (refusal.get("stage") != "construction" or not errors
            or any(e["entity"] != TRAIT or e["field"] != "tier3.effect" for e in errors)):
        return record
    if variant != "agreement":
        return _play(dict(record), blue, red, seed, variant, trace, prismatic_quests)
    arms = {mode: _play(dict(record), blue, red, seed, mode, trace and mode == "refresh", prismatic_quests)
            for mode in AFTER_EIGHT}
    return _agreement(arms)


def _agreement(arms: dict[str, dict]) -> dict:
    """Lobby HP depends on the surviving enemy stars as well as the winner."""
    summary = {}
    for mode, r in arms.items():
        stars = {team: sorted(u["star"] for u in r["units"] or [] if u["alive"] and u["unit"].startswith(team + ":"))
                 for team in ("blue", "red")}
        summary[mode] = {"outcome": r["outcome"], "surviving_stars": stars, "duration": r["duration"],
                         "unsupported": r["unsupported"], "profile_sha256": r["profile_sha256"]}
    rec = dict(arms["refresh"])
    # The trace and clock are the refresh arm's representative replay. Only settlement is compared.
    agreement = all(s["outcome"] in ("blue", "red", "draw") and s["outcome"] == summary["refresh"]["outcome"]
                    and s["surviving_stars"] == summary["refresh"]["surviving_stars"] for s in summary.values())
    rec["experiment"] = {**rec["experiment"], "variant": "agreement", "representative": "refresh",
                         "settlement_agrees": agreement, "arms": summary}
    rec["guarantee"] = "experimental_kda_three_agreement"
    rec["profile_sha256"] = hashlib.sha256(json.dumps({k: s["profile_sha256"] for k, s in summary.items()},
                                                      sort_keys=True).encode()).hexdigest()
    def refusal_key(s):
        u = s["unsupported"] or {}
        return s["outcome"], u.get("stage"), tuple(sorted((e["entity"], e["field"]) for e in u.get("errors", [])))
    shared_refusal = (rec["outcome"] in ("unsupported", "unresolved")
                      and len({refusal_key(s) for s in summary.values()}) == 1)
    if not agreement and not shared_refusal:
        rec.update(winner=None, outcome="assumption_dependent", end_reason="kda_three_settlement_uncertain",
                   units=None, survivors=None, unsupported=None, profile_outcome=summary["refresh"]["outcome"],
                   assumption_check={"deciding_assumptions": ["kda_three.eight_second_mana_cost"]})
    return rec


def _play(record: dict, blue: dict, red: dict, seed: int, variant: str, trace: bool,
          prismatic_quests: dict | None, *, armor_floor: str | None = None) -> dict:
    profile_name = record["profile"]
    if not trace:
        record.pop("trace", None)
    _, units, rules, flex = V.fight_inputs(profile_name)
    effect = TraitImpl(TRAIT, "stat_tiers", tiers=({"count": 3, "team": {},
                        "members": {"mana_max": -100 * FIRST_REDUCTION}},), formula="multiplicative")
    flex = dataclasses.replace(flex, trait_impls=(*flex.trait_impls, effect))
    if armor_floor is not None:
        flex = dataclasses.replace(flex, xayah_armor_floor=armor_floor)
    bb, rb = V.check_legal(blue, profile_name), V.check_legal(red, profile_name)
    quests = V.check_quests(prismatic_quests, flex.catalog)
    fx = object.__new__(SongFight)
    stage = "construction"
    meta = {"variant": variant, "after_eight_cost_multiplier": AFTER_EIGHT[variant],
            "first_cost_multiplier": 1 - FIRST_REDUCTION, "at_seconds": PULSE_TIME,
            "build_transcription": SOURCE, "recipients_and_timing": RIOT,
            "assumptions": ["mana costs keep fractional precision", "existing mana is retained",
                            "the eight-second song precedes other events at that timestamp"],
            "source_sha256": LOADED["tft_set19/kda_three.py"], "base_profile_sha256": record["profile_sha256"]}
    if armor_floor is not None:
        meta["xayah_armor_floor"] = armor_floor
    record["experiment"] = meta
    record["guarantee"] = "experimental_kda_three"
    record["profile_sha256"] = hashlib.sha256(json.dumps(meta, sort_keys=True).encode()).hexdigest()
    try:
        SongFight.__init__(fx, bb, rb, units, rules, flex=flex, seed=seed, trial=0,
                           trace=trace, prismatic_quests=quests, variant=variant)
        stage = "combat"
        result = fx.run()
    except (NotModeled, UnresolvedRule, MissingData) as exc:
        record.update(unsupported=V._unsupported(exc, stage), duration=round(getattr(fx, "t", 0.0), 4),
                      initiative_draws=getattr(fx, "initiative_draws", None),
                      traits=getattr(fx, "trait_log", None), cone_audit=getattr(fx, "cone_audit", None))
        if trace:
            record["trace"] = list(getattr(fx, "trace", []))
        return record
    outcome = result.winner or ("draw" if result.end_reason == "mutual_elimination" else "unresolved")
    record.update(winner=result.winner, outcome=outcome, end_reason=result.end_reason, duration=result.duration,
                  unsupported=None, survivors=result.survivors, initiative_draws=fx.initiative_draws,
                  traits=fx.trait_log, cone_audit=fx.cone_audit, units=result.units)
    if trace:
        record["trace"] = result.trace
    return record


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("blue", type=Path)
    ap.add_argument("red", type=Path)
    ap.add_argument("--seed", type=int, default=19)
    ap.add_argument("--variant", choices=MODES, required=True)
    ap.add_argument("--trace", action="store_true")
    ap.add_argument("--balance", choices=lobby_balance.VERSIONS)
    args = ap.parse_args(argv)
    rec = fight(V.read_board(args.blue), V.read_board(args.red), seed=args.seed, variant=args.variant, trace=args.trace,
                profile_name=lobby_balance.select(FB.PROFILE, args.balance))
    print(json.dumps(rec, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
