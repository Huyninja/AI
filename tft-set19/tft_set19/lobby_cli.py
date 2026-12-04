"""CLI for the eight-seat lobby: run, save/restore, and replay."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .lobby import (COACH_PLANS, COMBAT_ROSTER, Lobby, LobbyError, choice_effect, coach_from_actions, load_lobby,
                    policy_by_name, replay, replay_log, shop_effect)
from .opponent_policies import SEATS, make_policy

COACH_POLICIES = ["hold", *sorted(COACH_PLANS), *sorted(SEATS)]


def _coach(name: str):
    return policy_by_name(name)


def _u(units: list[dict[str, Any]]) -> str:
    return ", ".join(f"{u['champion'].replace('DA_', '').replace('19', '').strip('_')} {u['star']}*" for u in units) or "-"


def render(lb: Lobby) -> str:
    r = lb.result()
    L = [f"Lobby | {r['lobby']} | seed {r['seed']} | coach seat {r['coach_seat']} | status {r['phase']} at {r['stopped_at']}"
         + (f" | calendar {r['calendar']['source']} ({r['calendar']['status']}), {r['field_mode']} mode" if "calendar" in r else ""),
         "Combat roster: " + ", ".join(f"{k} ({v['role']}, row {v['hex'][0]} col {v['hex'][1]})"
                                       for k, v in r["combat_roster"].items())
         + "; everything else is held but does not fight."]
    for rd in r["rounds"]:
        L.append("")
        L.append(f"=== {rd['stage']} planning, turn order {rd['order']}")
        acts = [a for a in r["actions"] if a["stage"] == rd["stage"]]
        by_seat: dict[int, list[str]] = {}
        for a in acts:
            by_seat.setdefault(a["seat"], []).append(a["type"] + (f"#{a['slot']}" if "slot" in a else "")
                                                     + (f"({a['location']}{a['index']})" if a["type"] == "sell" else ""))
        for seat in sorted(by_seat):
            L.append(f"  seat {seat}: {len(by_seat[seat])} actions: {' '.join(by_seat[seat])}")
        st = rd.get("settlement")
        if not st:
            L.append("  (planning in progress)")
            continue
        if st.get("type") in ("pve", "selection"):
            L.append(f"--- {rd['stage']} {st['type']} (provenance: {st['provenance']})")
            for o in st.get("outcomes", []):
                L.append(f"  seat {o['seat']}: {o['result']} HP {o['hp_before']}->{o['hp_after']} rewards {o['rewards']}"
                         + (f" champions {o['champions_granted']}" if o["champions_granted"] else ""))
            if "picks" in st:
                L.append(f"  pick order {st['pick_order']} ({st['pick_order_rule']})")
                for pk in st["picks"]:
                    L.append(f"  seat {pk['seat']}: {pk['champion']} + item {pk['item']}: {pk['status']}")
            for e in st["eliminated"]:
                L.append(f"  ELIMINATED seat {e['seat']} at {e['hp']} HP, placement {e['placement']}; copies returned "
                         f"{e['copies_returned']}")
            if st.get("ended_early"):
                L.append(f"  GAME OVER: {st['ended_early']}; winner seat {st['winner']}")
            L.append(f"  copy accounting errors after settlement: {st['conservation_errors'] or 'none'}")
            continue
        L.append(f"--- {rd['stage']} combat: pairings {st['pairings']}" + (f", ghost {st['ghost']}" if st["ghost"] else ""))
        for f in st["fights"]:
            outs = "; ".join(f"seat {o['seat']} {o['result']} HP {o['hp_before']}->{o['hp_after']}" for o in f["outcomes"])
            trial = f" (fight --seed {f['combat_seed']} --trial {f['combat_trial']})" if "combat_trial" in f else ""
            L.append(f"  {f['blue']} [{_u(f['blue_lineup'])}] vs {f['red']} [{_u(f['red_lineup'])}]: winner "
                     f"{f['winner'] or 'none'}, {f['end_reason']}, {f['duration']:.2f} s{trial} -> {outs}")
        for e in st["eliminated"]:
            L.append(f"  ELIMINATED seat {e['seat']} at {e['hp']} HP, placement {e['placement']}; copies returned "
                     f"{e['copies_returned']}")
        if st.get("ended_early"):
            L.append(f"  GAME OVER: {st['ended_early']}; winner seat {st['winner']}")
        L.append(f"  copy accounting errors after settlement: {st['conservation_errors'] or 'none'}")
    L.append("")
    if "standing" in r:
        L.append("Standing (eliminated seats have final places; survivors are ranked by HP, provisional): "
                 + ", ".join(f"{x['place']}. seat {x['seat']} ({x['hp']} HP, {x['status']})" for x in r["standing"]))
    L.append("Seats:")
    for k, s in r["seats"].items():
        L.append(f"  {k}: {s['label']:<28} {s['policy']:<20} {'alive' if s['alive'] else 'out (place ' + str(s['placement']) + ')':<14} "
                 f"HP {s['hp']:>3}  gold {s['gold']:>3}  lvl {s['level']} ({s['xp']} XP)  streak {s['streak']['type']} "
                 f"{s['streak']['length']}  lineup [{_u(s['combat_lineup'])}]  holdings [{_u(s['board'] + s['bench'])}]")
    L.append(f"Actions: {len(r['actions'])}; copy accounting errors: {r['conservation_errors'] or 'none'}")
    return "\n".join(L)


def _overrides(items: list[str] | None) -> dict[int, str]:
    out = {}
    for it in items or []:
        seat, _, name = it.partition("=")
        out[int(seat)] = name
    return out


def render_choice(r: dict[str, Any]) -> str:
    a, b = r["plans"]
    L = [f"Coach choice | seed {r['seed']} | coach seat {r['coach_seat']} | same lobby, same seed, two coach plans"]
    for p in (a, b):
        acts = r["first_stage_actions"][p]
        L.append(f"  {p}: {r['plan_descriptions'][p]}")
        L.append(f"    4-5 actions: " + (" ".join(x["type"] + (f"#{x['slot']}({x['champion']})" if "slot" in x else "")
                                           for x in acts) or "-"))
    L.append("")
    L.append(f"{'stage':<6}{'type':<10}| {a:<58}| {b}")
    for ra, rb in zip(r["timelines"][a], r["timelines"][b]):
        def cell(x):
            if not x["alive"] and x["eliminated"] is None:
                return "(out)"
            short = ", ".join(u.replace("DA_", "").replace("19", "").strip("_") for u in x["lineup"])
            res = (x["result"] or "-").replace("DA_19_Ahri", "Ahri").replace(" (PvE, scenario outcome)", " (PvE)")
            s = f"{res}; HP {x['hp']}, {x['gold']}g [{short}]"
            return s + (f" ELIMINATED, place {x['eliminated']}" if x["eliminated"] else "")
        L.append(f"{ra['stage']:<6}{ra['type']:<10}| {cell(ra):<58}| {cell(rb)}")
    L.append("")
    for p in (a, b):
        s = r["standing"][p]
        L.append(f"  {p}: place {s['place']} ({s['status']}), final HP {s['hp']}")
    stage5 = [d for d in r["differences"] if d["stage"].startswith("5-")]
    L.append(f"Stage-5 rounds where the coach's result, HP, gold, level, lineup or survival differ: "
             f"{', '.join(d['stage'] for d in stage5) or 'none'}")
    return "\n".join(L)


def cmd_choice(args) -> int:
    _refuse_full_board(args.fixture)
    r = choice_effect(load_lobby(args.fixture), args.seed, args.plan_a, args.plan_b)
    print(render_choice(r))
    if args.json:
        Path(args.json).write_text(json.dumps(r, indent=1) + "\n", encoding="utf-8")
    if args.markdown:
        Path(args.markdown).write_text("```\n" + render_choice(r) + "\n```\n", encoding="utf-8")
    if args.runs:
        out = Path(args.runs)
        out.mkdir(parents=True, exist_ok=True)
        for p, res in r["results"].items():
            (out / f"{p}.json").write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
    return 0


def render_shop_effect(r: dict[str, Any]) -> str:
    rp = r["removed_purchase"]
    L = [f"Shop effect | seed {r['seed']} | coach seat {r['coach_seat']} | counterfactual: seat {rp['seat']} does not buy "
         f"{rp['champion']} (log action {rp['action_index']}, {rp['stage']}); every other action is identical.",
         f"Coach shop draws compared (same random stream in both runs): {r['coach_draws_compared']}"]
    back = r["unbought_copy_returned_to_pool"]
    if back is None:
        L.append("The unbought copy stays in that seat's shop to the end.")
    elif back["when"] == "round_start":
        L.append(f"The unbought copy returns to the pool when that seat's shop is redrawn at the round start after "
                 f"{back['stage']} (ledger #{back['ledger_seq']}).")
    else:
        L.append(f"The unbought copy returns to the pool at that seat's next refresh during {back['stage']} "
                 f"(ledger #{back['ledger_seq']}).")
    f = r["first_difference"]
    if f is None:
        L.append("No coach shop changed.")
    else:
        d = f["draw"]
        L.append(f"First coach shop that changes: {d['stage']} {d['kind']} draw #{d['number']} (after log action {d['action_index']})")
        L.append(f"  with the purchase   : {f['coach_offers']['with_purchase']}")
        L.append(f"  without the purchase: {f['coach_offers']['without']}")
        L.append(f"  slots changed (0-based): {f['slots_changed']}")
        L.append(f"  pool just before that draw differs only in: {f['pool_before_draw_differs']}")
    L.append(f"Pool difference at the end: {r['pool_difference_at_end']} (the coach's changed slot now reserves a "
             "different copy)")
    return "\n".join(L)


def cmd_shop_effect(args) -> int:
    from .lobby_cli import _coach as coach_of
    _refuse_full_board(args.fixture)
    r = shop_effect(load_lobby(args.fixture), args.seed, coach_of(args.coach_policy), args.seat, args.champion)
    print(render_shop_effect(r))
    if args.json:
        Path(args.json).write_text(json.dumps(r, indent=1) + "\n", encoding="utf-8")
    if args.markdown:
        Path(args.markdown).write_text("```\n" + render_shop_effect(r) + "\n```\n", encoding="utf-8")
    if args.logs:
        out = Path(args.logs)
        out.mkdir(parents=True, exist_ok=True)
        for name, log in r["logs"].items():
            (out / f"{name}.json").write_text(json.dumps({"seed": r["seed"], "actions": log}, indent=1) + "\n",
                                              encoding="utf-8")
    return 0


def _refuse_full_board(fixture: str | None, saved: dict | None = None) -> None:
    """The full-board combat mode (lobby_full_board.py) is opt-in by fixture key; the legacy commands would
    silently fight such a fixture with the legacy lineup, so they refuse it instead."""
    doc = saved if saved is not None else json.loads(Path(fixture).read_text(encoding="utf-8")) if fixture else {}
    if doc.get("combat_mode") == "full_board" or "full_board" in doc:
        raise LobbyError("this fixture or save uses the full-board combat mode: run python -m tft_set19.lobby_full_board")


def cmd_lobby(args) -> int:
    _refuse_full_board(args.fixture)
    if args.replay_log:
        rec = json.loads(Path(args.replay_log).read_text(encoding="utf-8"))
        lb = replay_log(load_lobby(args.fixture), rec["seed"], rec["actions"])
        print(render(lb))
        if args.json:
            Path(args.json).write_text(json.dumps(lb.result(), indent=1) + "\n", encoding="utf-8")
        return 0
    if args.replay:
        rec = json.loads(Path(args.replay).read_text(encoding="utf-8"))
        spec = load_lobby(args.fixture, expected_sha256=rec["fixture_sha256"])
        lb = replay(spec, rec["seed"], rec["actions"], rec.get("policy_overrides"))
        same = json.loads(json.dumps(lb.result())) == rec
        print(render(lb))
        print(f"\nReplay of {args.replay}: {len(rec['actions'])} actions; result identical: {same}")
        return 0 if same else 1
    if args.restore:
        saved = json.loads(Path(args.restore).read_text(encoding="utf-8"))
        _refuse_full_board(None, saved)
        lb = Lobby.restore(saved)
        print(f"Restored {args.restore}: {lb.phase} at {lb.stage}, {len(lb.actions)} actions so far")
    else:
        lb = Lobby(load_lobby(args.fixture), args.seed, overrides=_overrides(args.override_seat))
    if args.coach_actions:
        acts = json.loads(Path(args.coach_actions).read_text(encoding="utf-8"))
        acts = [a for a in (acts["actions"] if isinstance(acts, dict) else acts) if a.get("seat", lb.spec.coach_seat) == lb.spec.coach_seat]
        done = sum(1 for a in lb.actions if a["seat"] == lb.spec.coach_seat)
        coach = coach_from_actions(acts[done:])
    else:
        coach = _coach(args.coach_policy)
    while not lb.done and (args.stop_after is None or len(lb.actions) < args.stop_after):
        seat = lb.acting_seat()
        if seat == lb.spec.coach_seat:
            lb.step(coach(lb.observation(seat)), seat)
        else:
            lb.step(lb.policies[seat](lb.observation(seat)), seat)
    print(render(lb))
    if args.save:
        Path(args.save).write_text(json.dumps(lb.save(), indent=1) + "\n", encoding="utf-8")
        print(f"Saved to {args.save}")
    if args.json:
        Path(args.json).write_text(json.dumps(lb.result(), indent=1) + "\n", encoding="utf-8")
        print(f"JSON written to {args.json}")
    if args.coach_log:
        mine = [a for a in lb.actions if a["seat"] == lb.spec.coach_seat]
        Path(args.coach_log).write_text(json.dumps(mine, indent=1) + "\n", encoding="utf-8")
    return 0


def add_parser(sub) -> None:
    p = sub.add_parser("lobby", help="eight-seat lobby from 4-5: one coach seat, seven scripted seats, shared pool")
    p.add_argument("fixture", nargs="?", default=None, help="lobby fixture JSON (not needed with --restore)")
    p.add_argument("--seed", type=int, default=19)
    p.add_argument("--coach-policy", choices=COACH_POLICIES, default="hold",
                   help="scripted stand-in for the coach seat (default hold)")
    p.add_argument("--coach-actions", help="JSON list of coach actions (or a saved result) to play back, then hold")
    p.add_argument("--stop-after", type=int, help="stop after this many lobby actions in total (for --save)")
    p.add_argument("--save", help="write a save file")
    p.add_argument("--restore", help="continue from a save file")
    p.add_argument("--replay", help="replay a saved --json result action by action and check it is identical")
    p.add_argument("--json", help="write the full result")
    p.add_argument("--coach-log", help="write only the coach seat's actions")
    p.add_argument("--replay-log", help="apply a logged action list as given (accepts counterfactual 'skip' turns)")
    p.add_argument("--override-seat", action="append", metavar="SEAT=POLICY",
                   help="replace a scripted seat's policy ('hold' or a seat configuration name)")

    def run(args) -> int:
        if not args.fixture and not args.restore:
            raise LobbyError("give a lobby fixture or --restore")
        return cmd_lobby(args)
    p.set_defaults(func=run)

    ch = sub.add_parser("lobby-choice", help="the same lobby and seed with two coach plans, round by round")
    ch.add_argument("fixture")
    ch.add_argument("--seed", type=int, default=19)
    ch.add_argument("--plan-a", choices=COACH_POLICIES, default="ahri_roll_4_5")
    ch.add_argument("--plan-b", choices=COACH_POLICIES, default="ahri_hold_4_5")
    ch.add_argument("--json")
    ch.add_argument("--markdown")
    ch.add_argument("--runs", help="directory for both full results (each replays with lobby --replay)")
    ch.set_defaults(func=cmd_choice)

    e = sub.add_parser("lobby-shop-effect", help="replay a lobby without one opponent purchase and compare the coach's shops")
    e.add_argument("fixture")
    e.add_argument("--seed", type=int, default=19)
    e.add_argument("--coach-policy", choices=COACH_POLICIES, default="seat6_ahri_contest")
    e.add_argument("--seat", type=int, required=True, help="the opponent seat whose purchase is removed")
    e.add_argument("--champion", help="remove that seat's first purchase of this champion (default: its first purchase)")
    e.add_argument("--json")
    e.add_argument("--markdown")
    e.add_argument("--logs", help="directory for the two action logs (replay with lobby --replay-log)")
    e.set_defaults(func=cmd_shop_effect)


__all__ = ["add_parser", "render", "COMBAT_ROSTER"]
