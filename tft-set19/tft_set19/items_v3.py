"""Giant's Belt pilot (item profiles ``belt-v3`` / ``belt-v3-inert``): exposure transforms and a matched replay.

**Exposure groups** are applied to an already generated start, with no random draw (the original start's
RNG streams are untouched, so the original fixture and its hash stay reproducible):

* ``none``: the item profile is set; the coach receives no pilot Belt (an ordinary item-free game). Generic
  loot labels such as ``"Giant's Belt"`` in the round inputs stay inert under every profile.
* ``start``: the coach's item bench starts with one pilot Belt. The profile's rule equips it to the fielded
  frontline at the coach's first eligible 4-5 turn.
* ``loot-4-7``: the coach's 4-7 PvE reward gains one pilot Belt (whatever the round's result). The coach
  must survive to 4-7 to receive it; the rule then equips it at the coach's first 5-1 turn, before the
  coach's first discretionary 5-1 action, so it is part of the checkpoint prefix.

Only the coach seat receives a pilot Belt. Every seat follows the same equip rule.

**Matched replay**: the same start and seed under ``belt-v3`` and ``belt-v3-inert``. The Belt is given and
equipped identically; only its combat bonus differs, so shops and actions agree until the first fight whose
outcome the bonus changes.
"""

from __future__ import annotations

import copy
import json
import os
from pathlib import Path
from typing import Any

from . import coach_lab as lab
from .combat.board import Board, Placement
from .combat.data import load_rules, load_units
from .combat.sim import Fight, run_fight
from .lobby import ROOT, Lobby, load_lobby, norm_result, replay

PILOT = "DA_Component_GiantsBelt"
PROFILE, INERT = "belt-v3", "belt-v3-inert"
EXPOSURES = ("none", "start", "loot-4-7")
REPLAY_DIR = ROOT / "examples" / "items_v3"


def apply_exposure(doc: dict[str, Any], exposure: str, profile: str = PROFILE) -> dict[str, Any]:
    """A copy of a generated fixture document with the item profile and the coach's exposure group."""
    if exposure not in EXPOSURES:
        raise ValueError(f"exposure must be one of {EXPOSURES}")
    out = copy.deepcopy(doc)
    out["item_profile"] = profile
    c = int(out["coach_seat"])
    seat = out["seats"][c]
    seat.pop("item_bench", None)
    if exposure == "start":
        seat["item_bench"] = [PILOT]
    elif exposure == "loot-4-7":
        spec = out["scenario_outcomes"]["4-7"]
        row = dict(spec.get("default") or {})
        row.update((spec.get("seats") or {}).get(str(c), {}))
        rewards = dict(row.get("rewards") or {})
        rewards["items"] = list(rewards.get("items", [])) + [PILOT]
        row["rewards"] = rewards
        spec.setdefault("seats", {})[str(c)] = row
    out["item_exposure"] = exposure
    out.setdefault("assumptions", {})["item_profile"] = (
        f"{profile}: one pilot Giant's Belt for the coach ({exposure}); auto-equipped to the fielded frontline; "
        "+150 HP from a set-matched community source (see research/items-19.1/giants_belt_source.json)")
    return out


def _coach_fight(rd: dict[str, Any], seat: int) -> dict[str, Any] | None:
    return next((f for f in (rd.get("settlement") or {}).get("fights", []) if seat in (f["blue"], f["red"])), None)


def _boards(f: dict[str, Any]) -> tuple[Board, Board]:
    def board(name, lineup):
        return Board(name, [Placement(u["champion"], u["star"], u["row"], u["col"], u["champion"],
                                      bonus_hp=u.get("bonus_hp", 0)) for u in lineup])
    return board("blue", f["blue_lineup"]), board("red", f["red_lineup"])


def _outcomes(rd: dict[str, Any]) -> list:
    """A round's fight results (who fought, winner, duration, survivors, HP changes), without the lineups."""
    keep = ("blue", "red", "winner", "end_reason", "duration", "blue_left", "red_left", "outcomes")
    return [{x: f.get(x) for x in keep} for f in (rd.get("settlement") or {}).get("fights", [])]


def _upto(action: dict[str, Any], k: int, lb: Lobby) -> bool:
    """True for an action taken in round k or earlier (rounds are logged in stage order)."""
    stages = [rd["stage"] for rd in lb.rounds_log[:k + 1]]
    return action["stage"] in stages


def _shape(e: dict[str, Any]) -> tuple:
    """A trace event without its numbers: who did what to whom."""
    return tuple((k, v) for k, v in sorted(e.items()) if not isinstance(v, float) or k == "t")


PATH_KEYS = ("base_scenario", "settlement_rules", "calendar")


def rebase(doc: dict[str, Any], src_dir: Path, dst_dir: Path) -> dict[str, Any]:
    """The fixture's support paths rewritten so the document loads from ``dst_dir``."""
    out = dict(doc)
    for k in PATH_KEYS:
        if isinstance(out.get(k), str):
            out[k] = os.path.relpath((src_dir / out[k]).resolve(), dst_dir.resolve()).replace(os.sep, "/")
    return out


def matched_replay(fixture: str | Path, seed: int, plan: str, target: str, out: Path) -> dict[str, Any]:
    """Play the start under both profiles (variant fixtures written to ``out``) and describe the first fight
    the Belt changes."""
    fixture, out = Path(fixture), Path(out)
    out.mkdir(parents=True, exist_ok=True)
    doc = json.loads(fixture.read_text(encoding="utf-8"))
    games, paths = {}, {}
    for prof in (PROFILE, INERT):
        d = rebase(apply_exposure(doc, "start", prof), fixture.parent, out)
        d["name"] = f"{doc.get('name', fixture.stem)} ({prof}, Belt at start)"
        p = out / f"{fixture.stem}.{prof}.json"
        p.write_text(json.dumps(d, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        paths[prof] = p
        games[prof] = Lobby(load_lobby(p), seed).run(lab.controller(plan, target))
    on, off = games[PROFILE], games[INERT]
    c = on.spec.coach_seat
    k = next(i for i, (a, b) in enumerate(zip(on.rounds_log, off.rounds_log))
             if _outcomes(a) != _outcomes(b))
    first_with_belt = next((on.rounds_log[i]["stage"] for i in range(len(on.rounds_log))
                            if any(u.get("bonus_hp") for f in (on.rounds_log[i].get("settlement") or {}).get("fights", [])
                                   for u in f["blue_lineup"] + f["red_lineup"])), None)
    stage = on.rounds_log[k]["stage"]
    fa, fb = _coach_fight(on.rounds_log[k], c), _coach_fight(off.rounds_log[k], c)
    first_action_diff = next((i for i, (a, b) in enumerate(zip(on.actions, off.actions)) if a != b), None)
    units, rules = load_units(), load_rules()
    traces = {}
    for prof, f in ((PROFILE, fa), (INERT, fb)):
        blue, red = _boards(f)
        r = run_fight(blue, red, units, rules, seed=f["combat_seed"], trial=f["combat_trial"], trace=True)
        assert (r.winner, round(r.duration, 4)) == (f["winner"], round(f["duration"], 4)), "trace rerun differs"
        side = "blue" if f["blue"] == c else "red"
        held = next(u["champion"] for u in f[f"{side}_lineup"] if "item" in u)
        holder = next(x for x in Fight(blue, red, units, rules, seed=f["combat_seed"], trial=f["combat_trial"]).fighters
                      if x.uid == f"{side}:{held}")
        traces[prof] = {"result": r, "holder": f"{held} {holder.star}*", "holder_hp": holder.max_hp, "side": side}
    ta, tb = traces[PROFILE]["result"].trace, traces[INERT]["result"].trace
    first_num = next((i for i, (a, b) in enumerate(zip(ta, tb)) if a != b), None)
    first_shape = next((i for i, (a, b) in enumerate(zip(ta, tb)) if _shape(a) != _shape(b)), None)
    side = traces[PROFILE]["side"]

    def summary(prof, f, lb):
        r = traces[prof]["result"]
        left = f["blue_left"] if side == "blue" else f["red_left"]
        won = f["winner"] == side
        rd_after = lb.rounds_log[k]["settlement"]["after"]
        after = rd_after.get(c) or rd_after.get(str(c))
        return {"profile": prof, "holder_starting_hp": traces[prof]["holder_hp"],
                "fight": {"winner": "coach" if won else ("draw" if f["winner"] is None else "opponent"),
                          "duration": f["duration"], "coach_units_left_stars": left, "end_reason": r.end_reason,
                          "units": [{x: u[x] for x in ("unit", "alive", "hp", "max_hp", "died_at")} for u in r.units]},
                "coach_hp_after_round": after["hp"], "coach_gold_after_round": after["gold"],
                "final": {"alive": lb.alive[c], "hp": lb.hp[c], "placement": lb.placement.get(c)}}

    n_before = len([x for x in on.actions if _upto(x, k, on)])
    ok_replay = all(norm_result(replay(g.spec, seed, g.actions)) == norm_result(g) for g in games.values())
    return {
        "schema": "tft-item-matched-replay/v1", "fixture": fixture.name, "seed": seed, "coach_plan": [plan, target],
        "profiles": [PROFILE, INERT], "exposure": "start",
        "equip": [a for a in on.actions if a["type"] == "equip" and a["seat"] == c],
        "first_affected_fight": {"stage": stage, "round_index": k, "opponent": f"ghost of seat {fa['ghost_of']}" if "ghost_of" in fa
                                 else f"seat {fa['red'] if fa['blue'] == c else fa['blue']}",
                                 "combat_seed": fa["combat_seed"], "combat_trial": fa["combat_trial"]},
        "first_fight_with_the_belt": first_with_belt,
        "holder": traces[PROFILE]["holder"],
        "actions_identical_through_that_round": n_before == len([x for x in off.actions if _upto(x, k, off)])
        and on.actions[:n_before] == off.actions[:n_before],
        "first_differing_action_index": first_action_diff,
        "first_differing_action_stage": None if first_action_diff is None else on.actions[first_action_diff]["stage"],
        "first_trace_difference": None if first_num is None else {"event": first_num, PROFILE: ta[first_num], INERT: tb[first_num]},
        "first_behaviour_difference": None if first_shape is None else {"event": first_shape, PROFILE: ta[first_shape],
                                                                         INERT: tb[first_shape]},
        "runs": [summary(PROFILE, fa, on), summary(INERT, fb, off)],
        "replays_identical": ok_replay,
        "fixtures": {p: str(v.name) for p, v in paths.items()},
    }


def render(rec: dict[str, Any]) -> str:
    on, off = rec["runs"]
    fd = rec["first_affected_fight"]
    lines = [f"# Matched Belt replay: {rec['fixture']}, seed {rec['seed']}", "",
             f"Coach plan `{rec['coach_plan'][0]}` with {rec['coach_plan'][1]}. Both games give the coach one pilot "
             f"Giant's Belt at the start and equip it identically (auto-equip to {rec['holder']} at "
             f"{rec['equip'][0]['stage']}). Only the combat bonus differs: `{on['profile']}` +150 HP, "
             f"`{off['profile']}` none. The Belt first fights at {rec['first_fight_with_the_belt']}.", "",
             f"- Holder's starting HP in the first affected fight: {on['holder_starting_hp']:.0f} vs {off['holder_starting_hp']:.0f}.",
             f"- First affected fight: {fd['stage']} against {fd['opponent']} (combat seed {fd['combat_seed']}, trial "
             f"{fd['combat_trial']}). Every action through that round is identical "
             f"({rec['actions_identical_through_that_round']}); the first differing action is #"
             f"{rec['first_differing_action_index']} at {rec['first_differing_action_stage']}."]
    if rec["first_trace_difference"]:
        e = rec["first_trace_difference"]
        lines.append(f"- First observable difference: trace event {e['event']} at t={e[on['profile']]['t']}: "
                     f"`{json.dumps(e[on['profile']])}` vs `{json.dumps(e[off['profile']])}`.")
    if rec["first_behaviour_difference"]:
        e = rec["first_behaviour_difference"]
        lines.append(f"- First difference in what happens (ignoring HP numbers): event {e['event']}: "
                     f"`{json.dumps(e[on['profile']])}` vs `{json.dumps(e[off['profile']])}`.")
    for r in (on, off):
        f = r["fight"]
        lines.append(f"- `{r['profile']}`: {f['winner']} wins after {f['duration']:.2f} s ({f['end_reason']}); coach "
                     f"HP after the round {r['coach_hp_after_round']}; at the end: "
                     + ("alive with %d HP" % r["final"]["hp"] if r["final"]["alive"] else f"eliminated, place {r['final']['placement']}") + ".")
    lines.append(f"- Both games replay identically from their action logs: {rec['replays_identical']}.")
    lines += ["", "```sh", "python -m tft_set19.items_v3 replay", "```", ""]
    return "\n".join(lines)


def write_replay(out: Path = REPLAY_DIR) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    src = ROOT / "starts" / "examples" / "fixtures" / "dev-020.json"
    rec = matched_replay(src, 0, "keep_later", "DA_Karthus19", out)
    j = out / "matched_belt_dev-020_seed0.json"
    j.write_text(json.dumps(rec, indent=1) + "\n", encoding="utf-8")
    m = out / "matched_belt_dev-020_seed0.md"
    m.write_text(render(rec), encoding="utf-8")
    return [j, m]


if __name__ == "__main__":
    import sys
    if sys.argv[1:] == ["replay"]:
        for p in write_replay():
            print(p)
