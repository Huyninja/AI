"""Baseline vs varied opponent positioning on the full-board calendar slice (development seeds).

Both arms play ``lobbies/full_board_dev_4-5_to_5-1.json`` from 4-5 planning to the coach's 5-1 decision with the same
lobby seed and the same coach input (hold at every decision). The *baseline* arm uses the fixture as it is: scripted
seats with their economic policies only. The *varied* arm adds the development mixture of positioning behaviours
(``lobbies/opponent_positioning_dev.json``, equal weights, ``behavior_seed`` = the lobby seed), so each scripted seat is
``stay``, ``carry_corner`` or ``front_spread`` for the episode. The behaviours and weights are training assumptions.

The comparison counts what actually differs: which opponents moved, whose fielded formation differed at settlement or
at the 5-1 decision, which non-move planning actions, shop draws, pairings and fights changed, and the coach's HP and
survival at the 5-1 decision. A seat that moves spends a planning turn before it holds; that changes the interleaving of
turns in the shared rotation, so the shop draw sequences are compared too.

    python -m tft_set19.opponent_variation episode --seed 970000   # one varied episode: behaviours, moves, audit
    python -m tft_set19.opponent_variation compare                 # the matched comparison (64 development seeds)
    python -m tft_set19.opponent_variation publish                 # examples/opponent_variation
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from . import lobby as L
from . import lobby_full_board as F
from . import opponent_positioning as OP

ROOT = L.ROOT
MIXTURE = ROOT / "lobbies" / "opponent_positioning_dev.json"
OUT = ROOT / "examples" / "opponent_variation"
SEEDS = F.DEV_SEEDS  # 970000-970063, development lobby seeds
COACH: list[dict[str, Any]] = []  # the coach holds at every decision, in both arms


def mixture() -> dict[str, Any]:
    return json.loads(MIXTURE.read_text(encoding="utf-8"))


def baseline_spec() -> F.FullBoardSpec:
    return F.load_full_board_lobby(F.CALENDAR_FIXTURE)


def varied_spec(behavior_seed: int) -> F.FullBoardSpec:
    return F.load_full_board_lobby(F.CALENDAR_FIXTURE,
                                   {"opponent_positioning": {**mixture(), "behavior_seed": behavior_seed}})


STAGES = ("4-5", "4-6", "4-7", "5-1")
ECON_WHEN = ("planning", "round_start")


def _shops(lb: F.FullBoardLobby, seat: int) -> list[list[str | None]]:
    return [e["shop"] for e in lb.ledger if e["seat"] == seat and e["kind"] in ("free_shop", "refresh")]


def _econ(lb: F.FullBoardLobby, seat: int) -> list[list[Any]]:
    """The seat's economic ledger (planning actions and round-start income and shops), without moves."""
    return [[e["stage"], e["when"], e["kind"], e["gold_delta"], e.get("shop") or e.get("champion")]
            for e in lb.ledger if e["seat"] == seat and e["when"] in ECON_WHEN and e["kind"] != "move"]


def _first_diff(a: list[list[Any]], b: list[list[Any]]) -> tuple[int, int] | None:
    """(stage index, 0 planning / 1 round start) of the first entry that differs, or None."""
    for x, y in zip(a, b):
        if x != y:
            e = min(x, y, key=lambda z: (STAGES.index(z[0]), ECON_WHEN.index(z[1])))
            return STAGES.index(e[0]), ECON_WHEN.index(e[1])
    if len(a) != len(b):
        e = (a if len(a) > len(b) else b)[min(len(a), len(b))]
        return STAGES.index(e[0]), ECON_WHEN.index(e[1])
    return None


def run(spec: F.FullBoardSpec, seed: int) -> dict[str, Any]:
    """One episode's comparable facts. A refused round is recorded with its named reasons."""
    lb = F.FullBoardLobby(spec, seed)
    try:
        _, _, decisions, end = F.play_calendar(spec, seed, COACH, lobby=lb)
    except F.CombatRefused as exc:
        return {"seed": seed, "unsupported": {"stage": exc.record["stage"],
                                               "reasons": [f"{f['label']}: {f['reason']}" for f in exc.record["fights"]
                                                           if f.get("reason")]},
                "behaviors": {str(i): b for i, b in lb.behaviors.items()}}
    coach = spec.coach_seat
    settled = [e for e in lb.rounds_log if "settlement" in e]
    boards, pairings, fights = {}, {}, {}
    for e in settled:
        st = e["settlement"]
        if e["type"] != "pvp":
            continue
        pairings[e["stage"]] = {"pairs": st["pairings"], "ghost": st["ghost"]}
        for f in st["fights"]:
            for side in ("blue", "red"):
                who = f[side]
                if isinstance(who, int):
                    boards[f"{e['stage']}|{who}"] = f[f"{side}_board"]["units"]
            fights[f"{e['stage']}|{f['label']}"] = {"outcome": f["outcome"],
                                                    "hp": {str(o["seat"]): o["hp_change"] for o in f["outcomes"]}}
    return {
        "seed": seed, "unsupported": None, "end": end, "behaviors": {str(i): b for i, b in lb.behaviors.items()},
        "moves": [{"stage": a["stage"], "seat": a["seat"], "champion": a["champion"], "hex": a["hex"]}
                  for a in lb.actions if a["type"] == "move" and a["seat"] != coach],
        "other_actions": {str(i): [[a["stage"], a["type"], a.get("slot", a.get("index")), a.get("champion")]
                                   for a in lb.actions if a["seat"] == i and a["type"] != "move"] for i in range(8)},
        "shops": {str(i): _shops(lb, i) for i in range(8)},
        "econ": {str(i): _econ(lb, i) for i in range(8)},
        "boards": boards, "pairings": pairings, "fights": fights,
        "final_formations": {str(i): sorted([e["champion"], e["star"], e["row"], e["col"]] for e in lb.formations[i])
                             for i in range(8) if lb.alive[i]},
        "coach": {"alive": lb.alive[coach], "hp": lb.hp[coach], "gold": lb.sessions[coach].gold,
                  "placement": lb.placement.get(coach)},
        "hp": {str(i): lb.hp[i] for i in range(8)}, "alive": {str(i): lb.alive[i] for i in range(8)},
        "decisions": len(decisions), "conservation_errors": lb.conservation_errors(),
    }


def _diff_keys(a: dict[str, Any], b: dict[str, Any]) -> list[str]:
    return sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))


def compare_seed(seed: int) -> dict[str, Any]:
    base, var = run(baseline_spec(), seed), run(varied_spec(seed), seed)
    row: dict[str, Any] = {"seed": seed, "behaviors": var["behaviors"],
                           "unsupported": {"baseline": base["unsupported"], "varied": var["unsupported"]}}
    if base["unsupported"] or var["unsupported"]:
        row["comparable"] = False
        return row
    moved = sorted({m["seat"] for m in var["moves"]})
    row.update({
        "comparable": True,
        "moves": var["moves"], "seats_moved": moved,
        "baseline_moves": len(base["moves"]),
        "boards_changed": _diff_keys(base["boards"], var["boards"]),
        "final_formations_changed": _diff_keys(base["final_formations"], var["final_formations"]),
        "other_actions_changed": _diff_keys(base["other_actions"], var["other_actions"]),
        "shops_changed": _diff_keys(base["shops"], var["shops"]),
        "pairings_changed": _diff_keys(base["pairings"], var["pairings"]),
        "fights_changed": _diff_keys(base["fights"], var["fights"]),
        "economy": _attribute(base, var),
        "fights_compared": len(set(base["fights"]) & set(var["fights"])),
        "hp_changed": _diff_keys(base["hp"], var["hp"]),
        "alive_changed": _diff_keys(base["alive"], var["alive"]),
        "coach": {"baseline": base["coach"], "varied": var["coach"]},
        "end": {"baseline": base["end"]["kind"], "varied": var["end"]["kind"]},
        "conservation_errors": base["conservation_errors"] + var["conservation_errors"],
    })
    return row


def _attribute(base: dict[str, Any], var: dict[str, Any]) -> dict[str, Any] | None:
    """Where the economies first part, and why. ``turn``: a planning-phase difference at a stage with no earlier changed
    fight, i.e. the interleaving of turns in the shared rotation (a move spends a planning turn). ``combat``: the first
    difference follows a fight whose outcome or HP changed (win gold, streaks, interest, an elimination's released
    copies), at an earlier stage, or is a round-start difference after a changed fight of that stage."""
    firsts = {s: d for s in base["econ"] if (d := _first_diff(base["econ"][s], var["econ"][s])) is not None}
    if not firsts:
        return None
    stage_i, when = min(firsts.values())
    fought = [STAGES.index(k.split("|")[0]) for k in _diff_keys(base["fights"], var["fights"])]
    first_fight = min(fought) if fought else None
    combat = first_fight is not None and (first_fight < stage_i or (first_fight == stage_i and when == 1))
    return {"first": [STAGES[stage_i], ECON_WHEN[when]], "seats": sorted(int(s) for s in firsts),
            "first_changed_fight_stage": None if first_fight is None else STAGES[first_fight],
            "cause": "combat" if combat else "turn"}


def compare(seeds=SEEDS) -> dict[str, Any]:
    rows = [compare_seed(s) for s in seeds]
    ok = [r for r in rows if r["comparable"]]
    n = len(ok)
    by_behavior: dict[str, int] = {}
    for r in rows:
        for b in r["behaviors"].values():
            by_behavior[b] = by_behavior.get(b, 0) + 1
    seat_eps = sum(len(r["behaviors"]) for r in rows)
    moving = [(r["seed"], s) for r in ok for s in r["seats_moved"]]
    movers_by_behavior: dict[str, int] = {}
    for r in ok:
        for s in r["seats_moved"]:
            b = r["behaviors"][str(s)]
            movers_by_behavior[b] = movers_by_behavior.get(b, 0) + 1
    coach_b = [r["coach"]["baseline"] for r in ok]
    coach_v = [r["coach"]["varied"] for r in ok]
    count = lambda key: sum(1 for r in ok if r[key])  # noqa: E731
    return {
        "fixture": L._portable(F.CALENDAR_FIXTURE), "mixture": L._portable(MIXTURE), "mixture_doc": mixture(),
        "behaviors": OP.BEHAVIORS, "max_moves_per_planning": OP.MAX_MOVES_PER_PLANNING,
        "seeds": [seeds[0], seeds[-1]], "n_seeds": len(rows), "n_comparable": n,
        "unsupported": [{"seed": r["seed"], **{k: v for k, v in r["unsupported"].items() if v}} for r in rows
                        if not r["comparable"]],
        "scripted_seat_episodes": seat_eps, "assigned": dict(sorted(by_behavior.items())),
        "moves_total": sum(len(r["moves"]) for r in ok), "baseline_moves_total": sum(r["baseline_moves"] for r in ok),
        "seat_episodes_moved": len(moving), "movers_by_behavior": dict(sorted(movers_by_behavior.items())),
        "moves_by_stage": {st: sum(1 for r in ok for m in r["moves"] if m["stage"] == st) for st in ("4-5", "4-6", "4-7")},
        "episodes_with_a_move": count("seats_moved"),
        "episodes_boards_changed": count("boards_changed"),
        "seat_boards_changed": sum(len(r["boards_changed"]) for r in ok),
        "episodes_final_formation_changed": count("final_formations_changed"),
        "episodes_other_actions_changed": count("other_actions_changed"),
        "episodes_shops_changed": count("shops_changed"),
        "episodes_pairings_changed": count("pairings_changed"),
        "episodes_fights_changed": count("fights_changed"),
        "fights_changed": sum(len(r["fights_changed"]) for r in ok),
        "fights_compared": sum(r["fights_compared"] for r in ok),
        "episodes_hp_changed": count("hp_changed"), "episodes_alive_changed": count("alive_changed"),
        "economy_changed": {cause: [r["seed"] for r in ok if r["economy"] and r["economy"]["cause"] == cause]
                            for cause in ("turn", "combat")},
        "coach": {
            "alive_at_5_1": {"baseline": sum(c["alive"] for c in coach_b), "varied": sum(c["alive"] for c in coach_v)},
            "hp_total": {"baseline": sum(c["hp"] for c in coach_b), "varied": sum(c["hp"] for c in coach_v)},
            "hp_differs": sum(1 for a, b in zip(coach_b, coach_v) if a["hp"] != b["hp"]),
            "hp_up": sum(1 for a, b in zip(coach_b, coach_v) if b["hp"] > a["hp"]),
            "hp_down": sum(1 for a, b in zip(coach_b, coach_v) if b["hp"] < a["hp"]),
            "survival_changed": sum(1 for a, b in zip(coach_b, coach_v) if a["alive"] != b["alive"]),
            "end_kinds": {arm: {k: sum(1 for r in ok if r["end"][arm] == k)
                                for k in sorted({r["end"][arm] for r in ok})} for arm in ("baseline", "varied")},
        },
        "conservation_errors": sum(len(r["conservation_errors"]) for r in ok),
        "rows": rows,
    }


def render(res: dict[str, Any]) -> str:
    n, c = res["n_comparable"], res["coach"]
    lines = [
        f"Opponent positioning variation: {res['fixture']}, lobby seeds {res['seeds'][0]}-{res['seeds'][1]} "
        f"({res['n_seeds']} matched pairs; {n} comparable, both arms reaching their stop)",
        f"Baseline: the fixture's scripted policies. Varied: + {res['mixture']} (weights "
        f"{res['mixture_doc']['weights']}, behavior_seed = lobby seed); coach holds at every decision in both arms.",
        "Behaviours and weights are training assumptions, with no claim about real player frequencies.", "",
        f"Unsupported (named, excluded from the comparison): {res['unsupported'] or 'none'}",
        f"Assigned over {res['scripted_seat_episodes']} scripted seat-episodes: {res['assigned']}",
        f"Moves: {res['moves_total']} in the varied arm ({res['moves_by_stage']}), {res['baseline_moves_total']} in "
        f"the baseline; {res['seat_episodes_moved']} seat-episodes moved (by behaviour {res['movers_by_behavior']}), "
        f"in {res['episodes_with_a_move']} of {n} episodes",
        f"Fielded formations at settlement differ in {res['episodes_boards_changed']} of {n} episodes "
        f"({res['seat_boards_changed']} seat-rounds); formations at the 5-1 stop differ in "
        f"{res['episodes_final_formation_changed']} of {n}",
        f"Non-move planning actions differ in {res['episodes_other_actions_changed']} of {n} episodes; shop draw "
        f"sequences differ in {res['episodes_shops_changed']} of {n}. Economies part first in a planning phase with no "
        f"earlier changed fight (a move's spent turn) in {len(res['economy_changed']['turn'])} of {n} "
        f"{res['economy_changed']['turn'] or ''}; after a changed fight or elimination in "
        f"{len(res['economy_changed']['combat'])} of {n}",
        f"Pairings differ in {res['episodes_pairings_changed']} of {n} episodes; fights with a different outcome or HP "
        f"change: {res['fights_changed']} of {res['fights_compared']} matched fights, in {res['episodes_fights_changed']} "
        f"of {n} episodes",
        f"Any seat's HP differs at the stop in {res['episodes_hp_changed']} of {n} episodes; any seat's survival in "
        f"{res['episodes_alive_changed']} of {n}",
        f"Coach at the 5-1 stop: alive {c['alive_at_5_1']['baseline']} vs {c['alive_at_5_1']['varied']} of {n}; HP total "
        f"{c['hp_total']['baseline']} vs {c['hp_total']['varied']}; HP differs in {c['hp_differs']} of {n} "
        f"({c['hp_up']} higher, {c['hp_down']} lower with varied opponents); survival changed in {c['survival_changed']}; "
        f"stop kinds {c['end_kinds']}",
        f"Copy-accounting errors: {res['conservation_errors']}", "",
        "seed     behaviours (seats 1-7)                         moved   boards  actions shops  pairings fights  coach HP"]
    abbrev = {"stay": "S", "carry_corner": "C", "front_spread": "F"}
    for r in res["rows"]:
        beh = "".join(abbrev[r["behaviors"][str(i)]] for i in range(1, 8))
        if not r["comparable"]:
            lines.append(f"{r['seed']}  {beh}  unsupported: {r['unsupported']}")
            continue
        ch = r["coach"]
        lines.append(f"{r['seed']}  {beh:<7}  {str(r['seats_moved']):<34} {len(r['moves']):>3}   "
                     f"{len(r['boards_changed']):>5}  {len(r['other_actions_changed']):>6}  {len(r['shops_changed']):>5}  "
                     f"{len(r['pairings_changed']):>7}  {len(r['fights_changed']):>5}   "
                     f"{ch['baseline']['hp']} -> {ch['varied']['hp']}")
    lines.append("(behaviours: S stay, C carry_corner, F front_spread; columns count changed seats, stages or fights)")
    return "\n".join(lines) + "\n"


def episode(seed: int) -> str:
    spec = varied_spec(seed)
    d = F.calendar_demo(seed, spec=spec)
    lb, *_ = F.play_calendar(spec, seed, COACH)
    head = [f"Varied opponents, lobby seed {seed}, behavior_seed {seed} ({L._portable(MIXTURE)}; training assumption)",
            "behaviours: " + ", ".join(f"seat {i} {b}" for i, b in sorted(lb.behaviors.items())),
            "moves: " + (", ".join(f"{a['stage']} seat {a['seat']} {F._sn(a['champion'])} -> {a['hex']}"
                                   for a in lb.actions if a["type"] == "move") or "none"), ""]
    return "\n".join(head) + F.render_calendar(d)


def publish(out: Path = OUT) -> dict[str, Any]:
    res = compare()
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps({"schema": "tft-set19-opponent-variation/v1", "experimental": True,
                                                  **res}, indent=1) + "\n", encoding="utf-8")
    (out / "report.md").write_text(
        "# Opponent positioning variation (development seeds)\n\n```\npython -m tft_set19.opponent_variation compare\n"
        "python -m tft_set19.opponent_variation episode --seed 970000\n```\n\n```\n" + render(res).rstrip()
        + "\n```\n", encoding="utf-8")
    return res


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m tft_set19.opponent_variation", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("episode", help="one varied episode to the coach's 5-1 decision")
    e.add_argument("--seed", type=int, default=SEEDS[0])
    c = sub.add_parser("compare", help="the matched baseline vs varied comparison")
    c.add_argument("--seeds", type=int, default=len(SEEDS), help="first N development seeds")
    c.add_argument("--json", type=Path)
    sub.add_parser("publish", help=f"write {OUT.relative_to(ROOT)}")
    a = ap.parse_args(argv)
    if a.cmd == "episode":
        print(episode(a.seed), end="")
        return 0
    if a.cmd == "publish":
        publish()
        print(f"wrote {OUT.relative_to(ROOT)}")
        return 0
    if not 1 <= a.seeds <= len(SEEDS):
        ap.error(f"--seeds must be 1-{len(SEEDS)}")
    res = compare(SEEDS[:a.seeds])
    print(render(res), end="")
    if a.json:
        a.json.write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
