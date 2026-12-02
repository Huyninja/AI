"""CLI for the headless episode: ``episode`` (one run, save/restore/replay) and ``episode-compare`` (paired)."""

from __future__ import annotations

import json
import statistics
import time
from pathlib import Path
from typing import Any

from .advisor import _mean_ci
from .episode import POLICIES, Episode, EpisodeError, load_episode, play, replay


def _policy_kw(args) -> dict[str, Any]:
    return {"reserve": args.reserve, "roll_stages": tuple(args.roll_stage or ["4-5"])}


def _fmt_units(units: list[dict[str, Any]]) -> str:
    return ", ".join(f"{u['champion']} {u['star']}*" + (f" ({u['items']} items)" if u["items"] else "") for u in units) or "none"


def render_episode(ep: Episode) -> str:
    sp = ep.spec
    L = [f"Episode | {sp.name} | variant {sp.variant} | seed {ep.seed}, episode {ep.episode} | "
         f"timing profile {sp.timing_profile}",
         f"Fixture : {sp.path.as_posix().split('/tft-set19/')[-1]} (sha256 {sp.sha256[:12]})",
         f"Status  : {ep.phase} at {ep.stage}"]
    by_stage: dict[str, list[dict[str, Any]]] = {}
    for e in ep.ledger:
        by_stage.setdefault(e["stage"], []).append(e)
    for stage, op in ep.openings.items():
        L.append("")
        L.append(f"--- {stage} planning: {op['gold']} gold, level {op['level']} ({op['xp']}/{op['xp_to_next']} XP), "
                 f"{op['hp']} HP, streak {op['streak']['type']} {op['streak']['length']}")
        L.append(f"    board {_fmt_units(op['board'])} | bench {_fmt_units(op['bench'])} ({op['bench_free']} free) | "
                 f"shop {op['shop']}{' (locked)' if op['shop_locked'] else ''}")
        L.append("    copies: " + "; ".join(f"{c.split('_')[-1].replace('19', '')} mine {v['mine']}, opponents "
                                            f"{v['held_by_opponents']}, my shop {v['reserved_in_my_shop']}, pool {v['in_pool']}"
                                            for c, v in op["copies"].items()))
        for e in by_stage.get(stage, []):
            extra = {k: v for k, v in e.items() if k not in ("seq", "stage", "when", "kind", "gold_delta", "gold_after")}
            if e["kind"] in ("refresh", "free_shop"):
                extra = {"shop": e.get("shop"), "sightings": e.get("sightings")}
            L.append(f"    [{e['seq']:>3}] {e['when']:<10} {e['kind']:<16} {e['gold_delta']:+4d} -> {e['gold_after']:>3} gold  "
                     + " ".join(f"{k}={v}" for k, v in extra.items() if v not in (None, [], {})))
        rec = ep.settlements.get(stage)
        if rec:
            c = rec["combat"]
            if c["source"] == "simulated":
                L.append(f"    combat: {c['board']} vs {c['opponent']} -> {rec['result']} ({c['end_reason']}, "
                         f"{c['duration']:.2f} s; replay: fight --seed {c['combat_seed']} --trial {c['combat_trial']} "
                         f"--timing-profile {c['timing_profile']})")
            else:
                L.append(f"    combat: {c['source']}: {rec['result']} {c['outcome']}")
            b = rec["boundary_before"]
            L.append(f"    checkpoint after combat (boundary 'before'): {b['gold']} gold, {b['hp']} HP, streak "
                     f"{b['streak']['type']} {b['streak']['length']}, level {b['level']} ({b['xp']} XP)")
            L.append(f"    settlement: HP {rec['hp_before']} -> {rec['hp_after']} ({rec['hp_change']:+d}); streak "
                     f"{rec['streak_before']['type']} {rec['streak_before']['length']} -> {rec['streak_after']['type']} "
                     f"{rec['streak_after']['length']}; gold {rec['gold_before']} -> {rec['gold_after']}; level/XP "
                     f"{rec['level_xp_before']} -> {rec['level_xp_after']}; shop: {rec['shop_transition']['behavior']}")
            L.append("    rules used: " + ", ".join(f"{k} ({v})" for k, v in rec["rules_used"].items()))
            if rec["fixture_overrides"]:
                L.append(f"    FIXTURE OVERRIDES: {rec['fixture_overrides']}")
    L.append("")
    L.append("Round ledgers (opening gold + entries = closing gold):")
    for r in ep.round_ledgers():
        L.append(f"  {r['stage']}: {r['opening_gold']} " + " ".join(f"{d:+d} {k}" for k, d in r["entries"])
                 + f" = {r['closing_gold']} ({'balanced' if r['balanced'] else 'NOT BALANCED'})")
    f = ep.snapshot()
    L.append(f"Final state at {f['stage']} ({f['phase']}): {f['gold']} gold, level {f['level']} ({f['xp']}/{f['xp_to_next']} XP), "
             f"{f['hp']} HP, streak {f['streak']['type']} {f['streak']['length']}; board {_fmt_units(f['board'])}; "
             f"bench {_fmt_units(f['bench'])} ({f['bench_free']} free); shop {f['shop']}"
             + (" (locked)" if f["shop_locked"] else ""))
    L.append("Settlement values are assumptions (rulesets/episode_rules_19_1.json); fixture overrides: "
             + (json.dumps(sp.overrides) if sp.overrides else "none") + ".")
    return "\n".join(L)


def cmd_episode(args) -> int:
    if args.restore:
        ep = Episode.restore(json.loads(Path(args.restore).read_text(encoding="utf-8")))
        print(f"Restored {args.restore}: {ep.phase} at {ep.stage}, {len(ep.actions)} actions so far")
    else:
        ep = Episode(load_episode(args.fixture, args.variant), args.seed, args.episode)
    if args.actions:
        acts = json.loads(Path(args.actions).read_text(encoding="utf-8"))
        acts = acts["actions"] if isinstance(acts, dict) else acts
        done = len(ep.actions)
        for a in acts[done:]:
            if args.stop_after is not None and len(ep.actions) >= args.stop_after:
                break
            ep.step(a)
    else:
        pol = POLICIES[args.policy]
        kw = _policy_kw(args)
        while not ep.done and (args.stop_after is None or len(ep.actions) < args.stop_after):
            if ep.phase == "combat_settled":
                ep.step({"type": "continue"})
            else:
                ep.step(pol(ep.observation(), ep.spec.target, ep.spec.goal, **kw))
    print(render_episode(ep))
    if args.save:
        Path(args.save).write_text(json.dumps(ep.save(), indent=1) + "\n", encoding="utf-8")
        print(f"\nSaved to {args.save}")
    if args.json:
        Path(args.json).write_text(json.dumps(ep.result(), indent=1) + "\n", encoding="utf-8")
        print(f"JSON written to {args.json}")
    return 0


# ---------------------------------------------------------------------------
# Paired hold vs roll
# ---------------------------------------------------------------------------

def compare_policies(path: str, variant: str, *, episodes: int, seed: int, reserve: int = 10,
                     roll_stages: tuple[str, ...] = ("4-5",)) -> dict[str, Any]:
    spec = load_episode(path, variant)
    t0 = time.perf_counter()
    rows = {"hold": [], "roll": []}
    example = None
    for k in range(episodes):
        pair = {}
        for name in ("hold", "roll"):
            ep = play(Episode(spec, seed, k), POLICIES[name], reserve=reserve, roll_stages=roll_stages)
            f = ep.snapshot()
            s = ep.settlements
            rows[name].append({
                "win_4_5": int(s.get("4-5", {}).get("result") == "win"),
                "win_4_6": int(s.get("4-6", {}).get("result") == "win"),
                "upgraded_by_4_5_fight": int(any(p["champion"] == spec.target and p["star"] >= 2
                                                 for p in s["4-5"]["combat"]["board_units"])),
                "hp": f["hp"], "gold": f["gold"], "eliminated": int(ep.phase == "eliminated"),
                "refreshes": f["paid_refreshes"],
            })
            pair[name] = ep
        if example is None and rows["roll"][-1]["upgraded_by_4_5_fight"] and rows["roll"][-1]["win_4_5"] \
                and not rows["hold"][-1]["win_4_5"]:
            example = k
    def agg(key: str) -> dict[str, Any]:
        h = [r[key] for r in rows["hold"]]
        r_ = [r[key] for r in rows["roll"]]
        d = [b - a for a, b in zip(h, r_)]
        m, lo, hi = _mean_ci(d)
        if all(x == d[0] for x in d):
            lo = hi = m
        return {"hold": statistics.fmean(h), "roll": statistics.fmean(r_), "roll_minus_hold": [m, lo, hi]}
    keys = ("upgraded_by_4_5_fight", "win_4_5", "win_4_6", "hp", "gold", "eliminated", "refreshes")
    return {"fixture": spec.name, "variant": variant, "seed": seed, "episodes": episodes, "reserve": reserve,
            "roll_stages": list(roll_stages), "metrics": {k: agg(k) for k in keys}, "example_episode": example,
            "runtime_seconds": round(time.perf_counter() - t0, 3)}


LABELS = {"upgraded_by_4_5_fight": "Ahri 2* fielded at 4-5", "win_4_5": "win 4-5", "win_4_6": "win 4-6",
          "hp": "HP at 4-7 entry", "gold": "gold at 4-7 entry", "eliminated": "eliminated", "refreshes": "paid refreshes"}


def compare_table(results: list[dict[str, Any]]) -> str:
    L = ["| Fixture / variant | Metric | Hold | Roll to reserve | Roll - hold [paired 95% CI] |", "|---|---|---|---|---|"]
    for r in results:
        for k, v in r["metrics"].items():
            m, lo, hi = v["roll_minus_hold"]
            pct = k not in ("hp", "gold", "refreshes")
            f = (lambda x: f"{100 * x:.2f}%") if pct else (lambda x: f"{x:.2f}")
            g = (lambda x: f"{100 * x:+.2f} pts") if pct else (lambda x: f"{x:+.2f}")
            L.append(f"| {r['fixture']} / {r['variant']} | {LABELS[k]} | {f(v['hold'])} | {f(v['roll'])} | "
                     f"{g(m)} [{g(lo)}, {g(hi)}] |")
    return "\n".join(L)


def cmd_episode_compare(args) -> int:
    results = []
    for spec in args.runs:
        path, _, variant = spec.partition(":")
        res = compare_policies(path, variant or "base", episodes=args.episodes, seed=args.seed, reserve=args.reserve,
                               roll_stages=tuple(args.roll_stage or ["4-5"]))
        results.append(res)
    print(f"Paired hold vs roll-to-{args.reserve} (roll at {', '.join(args.roll_stage or ['4-5'])}; both buy the third "
          f"Ahri whenever a shop offers it); seed {args.seed}, {args.episodes:,} episodes per policy; episode k uses the "
          "same shop and combat streams for both policies.")
    print(compare_table(results))
    for r in results:
        ex = r["example_episode"]
        print(f"  {r['fixture']} / {r['variant']}: runtime {r['runtime_seconds']:.1f} s; first episode where rolling "
              f"fields Ahri 2* and wins the 4-5 fight that holding loses: {ex if ex is not None else 'none'}")
    if args.json:
        Path(args.json).write_text(json.dumps(results, indent=1) + "\n", encoding="utf-8")
    if args.markdown:
        Path(args.markdown).write_text(compare_table(results) + "\n", encoding="utf-8")
    return 0


def add_parsers(sub) -> None:
    e = sub.add_parser("episode", help="play the headless 4-5 -> 4-6 episode with a scripted policy or action list")
    e.add_argument("fixture", nargs="?", help="episode fixture JSON (not needed with --restore)")
    e.add_argument("--variant", default="base")
    e.add_argument("--seed", type=int, default=19)
    e.add_argument("--episode", type=int, default=0, help="episode index (selects the shop and combat streams)")
    e.add_argument("--policy", choices=sorted(POLICIES), default="hold")
    e.add_argument("--reserve", type=int, default=10, help="roll policy: refresh while gold - 2 >= reserve")
    e.add_argument("--roll-stage", action="append", help="roll policy: stages to roll in (default 4-5)")
    e.add_argument("--actions", help="JSON action list (or a saved --json result) to replay instead of a policy")
    e.add_argument("--stop-after", type=int, help="stop after this many actions in total (for --save)")
    e.add_argument("--save", help="write a save file (restore with --restore)")
    e.add_argument("--restore", help="continue from a save file")
    e.add_argument("--json", help="write the full result: actions, settlements, ledger, final state")
    e.set_defaults(func=_guard(cmd_episode))

    c = sub.add_parser("episode-compare", help="paired hold vs roll over many episodes")
    c.add_argument("runs", nargs="+", metavar="FIXTURE[:VARIANT]")
    c.add_argument("--episodes", type=int, default=2000)
    c.add_argument("--seed", type=int, default=19)
    c.add_argument("--reserve", type=int, default=10)
    c.add_argument("--roll-stage", action="append")
    c.add_argument("--json")
    c.add_argument("--markdown")
    c.set_defaults(func=_guard(cmd_episode_compare))


def _guard(fn):
    def run(args) -> int:
        if fn is cmd_episode and not args.fixture and not args.restore:
            raise EpisodeError("give a fixture or --restore")
        return fn(args)
    return run
