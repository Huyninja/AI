"""Checked-in examples for generated starts: tiny manifests, two decision replays and two matched pairs.

* ``starts/examples/{development,heldout}.json``: tiny manifests (copies of corpus entries, same ids and hashes)
  with their fixtures and support files, for checking the manifest interface without a build.
* ``starts/examples/replays/*.json``: compact replay records (fixture, gameplay seed, full action log, result
  digest, checkpoint). ``python -m tft_set19 starts-replay <record>`` replays the log, re-deriving every
  scripted action, checks the result digest, then restores twice from the checkpoint and checks the
  continuation reaches the same result.
* ``starts/examples/pairs/``: matched interventions on one development start. One changes only an opponent's
  policy. The other changes only an opponent's reserved opening offers. The coach's opening observation is
  identical in both pairs.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import tempfile
from pathlib import Path
from typing import Any

from . import starts as S
from .lobby import Lobby, LobbyError, ROOT, coach_timeline, load_lobby, norm_result, replay, shop_effect

REPLAY_SCHEMA = "tft-coach-start-replay/v1"
EXAMPLE_IDS = {"development": ["dev-020", "dev-041", "dev-026"], "heldout": ["heldout-017"]}
DEMOS = (
    {"name": "carry_switch_dev-020_seed0", "start": "dev-020", "seed": 0, "plan": "pivot", "compare_plan": "keep",
     "title": "A real switch of the fielded carry"},
    {"name": "contested_upgrade_dev-041_seed0", "start": "dev-041", "seed": 0, "plan": "roll-4-5", "compare_plan": None,
     "title": "An attempted upgrade under contest"},
)
PAIR_BASE = "dev-026"


def _digest(lb: Lobby) -> str:
    return hashlib.sha256(S._canon(norm_result(lb))).hexdigest()


def _rel(p: Path) -> str:
    try:
        return p.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return str(p)


# ---------------------------------------------------------------------------
# Tiny example manifests
# ---------------------------------------------------------------------------

def write_examples(out: Path = S.EXAMPLES, corpus: Path | None = None) -> list[Path]:
    """Copy the example starts (fixtures unchanged, byte for byte) from a corpus build into ``out``."""
    tmp = None
    if corpus is None:
        tmp = Path(tempfile.mkdtemp(prefix="coach-starts-"))
        S.build_corpus(tmp)
        corpus = tmp
    try:
        out.mkdir(parents=True, exist_ok=True)
        S.write_support(out)
        written = []
        for split, ids in EXAMPLE_IDS.items():
            m = json.loads((corpus / f"{split}.json").read_text(encoding="utf-8"))
            rows = [r for r in m["starts"] if r["id"] in ids]
            for r in rows:
                dst = out / r["fixture"]
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(corpus / r["fixture"], dst)
            p = out / f"{split}.json"
            p.write_text(json.dumps({**m, "starts": rows}, indent=1) + "\n", encoding="utf-8")
            written.append(p)
        return written
    finally:
        if tmp is not None:
            shutil.rmtree(tmp, ignore_errors=True)


# ---------------------------------------------------------------------------
# Matched pairs
# ---------------------------------------------------------------------------

def matched_pairs(doc: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Two interventions on one generated start, each leaving the coach's opening state untouched.

    * policy: one opponent's policy changes (its holdings, shop and every other input stay fixed).
    * reserved offers: one opponent that holds no copy of the coach's carry gets copies of that carry in two of
      its fixed opening offers (in place of two other offers). Only hidden pool counts and that seat's own
      shop change.
    """
    roles = doc["generator"]["opponent_roles"]
    X = S.fixture_axes(doc)["carry"]
    seats = doc["seats"]
    contest = next((int(k) for k, r in sorted(roles.items(), key=lambda kv: int(kv[0])) if r["role"] in ("collector", "contester")), None)
    k_pol = contest if contest is not None else next(int(k) for k, r in roles.items() if r["role"] == "filler")
    old = seats[k_pol]["policy"]
    new = "seat5_all_in_4_5" if old != "seat5_all_in_4_5" else "seat1_econ_cap"
    pol_a, pol_b = json.loads(json.dumps(doc)), json.loads(json.dumps(doc))
    pol_b["seats"][k_pol]["policy"] = new
    for d, tag in ((pol_a, "a"), (pol_b, "b")):
        d["name"] = f"{doc['name']}-policy-{tag}"
        d["matched_pair"] = {"intervention": "opponent policy", "seat": k_pol, "policy": d["seats"][k_pol]["policy"],
                             "from_start": doc["name"]}
    # reserved offers: a filler seat that neither holds nor wants the carry
    k_res = next(int(k) for k, r in sorted(roles.items(), key=lambda kv: int(kv[0])) if r["role"] == "filler"
                 and not any(h["champion"] == X for h in seats[int(k)]["holdings"]))
    rs = S.ruleset()
    used = sum(S._copies(s["holdings"], X) for s in seats) + sum(1 for s in seats for c in (s["shop"] or []) if c == X)
    n = min(2, rs.bag_size(X) - used)
    if n < 1:
        raise S.StartError(f"{doc['name']}: no copy of {X} left to reserve")
    res_a, res_b = json.loads(json.dumps(doc)), json.loads(json.dumps(doc))
    shop = list(res_b["seats"][k_res]["shop"])
    replaced = [k for k, c in enumerate(shop) if c != X][:n]
    for k in replaced:
        shop[k] = X
    res_b["seats"][k_res]["shop"] = shop
    for d, tag in ((res_a, "a"), (res_b, "b")):
        d["name"] = f"{doc['name']}-reserved-{tag}"
        d["matched_pair"] = {"intervention": "opponent reserved offers", "seat": k_res,
                             "opening_shop": d["seats"][k_res]["shop"], "from_start": doc["name"]}
    return {"policy_a": pol_a, "policy_b": pol_b, "reserved_a": res_a, "reserved_b": res_b}


def write_pairs(out: Path = S.EXAMPLES) -> list[Path]:
    base = json.loads((out / "fixtures" / f"{PAIR_BASE}.json").read_text(encoding="utf-8"))
    paths = []
    for tag, d in matched_pairs(base).items():
        d = {k: v for k, v in d.items() if k != "decision_opportunities"}
        p = out / "pairs" / f"{PAIR_BASE}_{tag}.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(d, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        paths.append(p)
    return paths


def _fight_lineups(lb: Lobby) -> list[Any]:
    out = []
    for rd in lb.rounds_log:
        for f in (rd.get("settlement") or {}).get("fights", []):
            out.append((rd["stage"], f["blue"], f["red"], f["blue_lineup"], f["red_lineup"]))
    return out


def _coach_draws(lb: Lobby) -> list[Any]:
    c = lb.spec.coach_seat
    return [(d["stage"], d["label"], d["k"], d["offers"]) for d in lb.draw_log if d["seat"] == c]


def pair_effects(a_path: Path, b_path: Path, seeds: range = range(16), plan: str = "roll-4-5") -> dict[str, Any]:
    """Play both sides of a pair with the same coach plan and gameplay seeds; count what differs."""
    sa, sb = load_lobby(a_path), load_lobby(b_path)
    doc = json.loads(a_path.read_text(encoding="utf-8"))
    la0, lb0 = Lobby(sa, 0), Lobby(sb, 0)
    same_open = la0.observation(la0.advance()) == lb0.observation(lb0.advance())
    rows = []
    for seed in seeds:
        x = Lobby(sa, seed, capture_draws=True).run(S.plan_for(doc, plan))
        y = Lobby(sb, seed, capture_draws=True).run(S.plan_for(doc, plan))
        cx, cy = coach_timeline(x), coach_timeline(y)
        rows.append({"seed": seed, "coach_shops_differ": _coach_draws(x) != _coach_draws(y),
                     "coach_actions_differ": [a for a in x.actions if a["seat"] == 0] != [a for a in y.actions if a["seat"] == 0],
                     "any_fight_lineup_differs": _fight_lineups(x) != _fight_lineups(y),
                     "coach_rounds_differ": cx != cy,
                     "coach_outcome": [(x.alive[0], x.hp[0]), (y.alive[0], y.hp[0])]})
    count = lambda k: sum(1 for r in rows if r[k])  # noqa: E731
    return {"coach_opening_observation_identical": same_open, "seeds": [seeds.start, seeds.stop - 1], "coach_plan": plan,
            **{k: count(k) for k in ("coach_shops_differ", "coach_actions_differ", "any_fight_lineup_differs",
                                      "coach_rounds_differ")},
            "coach_survival_differs": sum(1 for r in rows if r["coach_outcome"][0][0] != r["coach_outcome"][1][0]),
            "per_seed": rows}


# ---------------------------------------------------------------------------
# Demonstration replays
# ---------------------------------------------------------------------------

def _coach_ledger(lb: Lobby, stage: str) -> list[dict[str, Any]]:
    c = lb.spec.coach_seat
    keep = ("seq", "kind", "gold_delta", "gold_after", "champion", "stars_after", "star", "hex", "replaced", "level", "xp", "shop")
    return [{k: e[k] for k in keep if k in e} for e in lb.ledger
            if e["seat"] == c and e["stage"] == stage and e["when"] == "planning"]


def _outcome(lb: Lobby) -> dict[str, Any]:
    c = lb.spec.coach_seat
    row = next(r for r in lb.standing() if r["seat"] == c)
    return {"stopped_at": lb.stage, "alive": lb.alive[c], "hp": lb.hp[c], "gold": lb.sessions[c].gold,
            "standing": row, "lineup": [f"{u['champion']} {u['star']}*" for u in lb.lineup(c)] if lb.alive[c] else []}


def _brief(tl: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{k: r[k] for k in ("stage", "type", "result", "hp", "gold", "lineup", "alive")} for r in tl]


def build_demo(demo: dict[str, Any], fixtures: Path, out: Path) -> dict[str, Any]:
    fx = fixtures / f"{demo['start']}.json"
    doc = json.loads(fx.read_text(encoding="utf-8"))
    spec = load_lobby(fx)
    seed = demo["seed"]
    lb = Lobby(spec, seed).run(S.plan_for(doc, demo["plan"]))
    c = spec.coach_seat
    axes = S.fixture_axes(doc)
    X, B = axes["carry"], axes["alternative"]
    rec: dict[str, Any] = {
        "schema": REPLAY_SCHEMA, "name": demo["name"], "title": demo["title"], "start_id": demo["start"],
        "fixture": Path("..", "fixtures", fx.name).as_posix(), "fixture_sha256": spec.sha256,
        "state_hash": S.state_hash(fx), "seed": seed, "coach_plan": demo["plan"], "coach_seat": c,
        "actions": lb.actions, "result_sha256": _digest(lb),
    }
    first_stage = spec.calendar[0].stage
    summary: dict[str, Any] = {"coach_actions_at_4_5": _coach_ledger(lb, first_stage), "outcome_at_cutoff": _outcome(lb),
                               "coach_rounds": _brief(coach_timeline(lb))}
    if demo["plan"] == "pivot":
        k = next(i for i, a in enumerate(lb.actions) if a["seat"] == c and a["type"] == "buy")
        rec["checkpoint"] = {"after_actions": k + 1, "why": "the coach has bought the alternative carry and not yet fielded it"}
        field = next(e for e in lb.ledger if e["seat"] == c and e["kind"] == "field")
        summary["first_board_change"] = {"ledger_seq": field["seq"], "stage": field["stage"],
                                         "fielded": {"champion": field["champion"], "star": field["star"], "hex": field["hex"]},
                                         "replaced": field["replaced"]}
        other = Lobby(spec, seed).run(S.plan_for(doc, demo["compare_plan"]))
        ta, tb = _brief(coach_timeline(lb)), _brief(coach_timeline(other))
        diff = next((i for i, (x, y) in enumerate(zip(ta, tb)) if x != y), None)
        summary["same_seed_without_the_switch"] = {"coach_plan": demo["compare_plan"], "outcome_at_cutoff": _outcome(other),
                                                   "first_different_round": None if diff is None else {"with_switch": ta[diff], "without": tb[diff]}}
    else:
        roles = doc["generator"]["opponent_roles"]
        contester = next(int(k) for k, r in roles.items() if r["role"] == "contester")
        buys = [{"action_index": i, "stage": a["stage"], "seat": a["seat"]} for i, a in enumerate(lb.actions)
                if a["type"] == "buy" and a.get("champion") == X and a["seat"] != c]
        k = next(i for i, a in enumerate(lb.actions) if a["seat"] == c and a["type"] == "refresh")
        rec["checkpoint"] = {"after_actions": k + 1, "why": "mid-roll: the coach has made its first paid refresh at 4-5"}
        coach_hits = [i for i, e in enumerate(lb.ledger) if e["seat"] == c and e["kind"] == "refresh" and X in (e.get("shop") or [])]
        eff = shop_effect(spec, seed, S.plan_for(doc, demo["plan"]), contester, X)
        traced = Lobby(spec, seed, capture_draws=True).run(S.plan_for(doc, demo["plan"]))
        xi = traced.index[X]
        pool_trace = [{"actions_so_far": d["action_index"], "carry_in_pool": d["pool_before"][xi]}
                      for d in traced.draw_log if d["seat"] == c and d["stage"] == first_stage and d["label"] == "refresh"]
        summary["contest"] = {
            "carry": X, "contesting_seats": {k2: r for k2, r in roles.items() if r["role"] in ("contester", "collector")},
            "opponent_purchases_of_the_carry": buys,
            "coach_refreshes_at_4_5": sum(1 for e in summary["coach_actions_at_4_5"] if e["kind"] == "refresh"),
            "coach_refresh_shops_showing_the_carry": len(coach_hits),
            "carry_copies_in_pool_before_each_coach_refresh_at_4_5": pool_trace,
            "upgrade_completed_at_4_5": any(e["kind"] == "buy" and e.get("champion") == X for e in summary["coach_actions_at_4_5"]),
        }
        fd = eff["first_difference"]
        summary["first_shop_change"] = None if fd is None else {
            "counterfactual": f"seat {contester} does not make its first {X} purchase (action {eff['removed_purchase']['action_index']}, "
                              f"{eff['removed_purchase']['stage']}); every other action is replayed as logged",
            "coach_draw": fd["draw"], "coach_offers": fd["coach_offers"], "slots_changed": fd["slots_changed"],
            "pool_before_draw_differs": fd["pool_before_draw_differs"]}
    rec["summary"] = summary
    rec["replay_command"] = f"python -m tft_set19 starts-replay {_rel(out / (demo['name'] + '.json'))}"
    rec["lobby_command"] = (f"python -m tft_set19 lobby {_rel(fx)} --seed {seed} --coach-actions "
                            f"{_rel(out / (demo['name'] + '.json'))}")
    return rec


def write_demos(out: Path = S.EXAMPLES / "replays", fixtures: Path = S.EXAMPLES / "fixtures") -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    paths = []
    for demo in DEMOS:
        rec = build_demo(demo, fixtures, out)
        p = out / f"{demo['name']}.json"
        p.write_text(json.dumps(rec, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        md = out / f"{demo['name']}.md"
        md.write_text(render_demo(rec), encoding="utf-8")
        paths += [p, md]
    return paths


def _continue(lb: Lobby, actions: list[dict[str, Any]], start: int) -> Lobby:
    coach = lb.spec.coach_seat
    for k, a in enumerate(actions[start:], start):
        seat = lb.acting_seat()
        if seat is None or a["seat"] != seat or a["stage"] != lb.stage:
            raise LobbyError(f"replay diverged at action {k}")
        if seat != coach:
            mine = lb.policies[seat](lb.observation(seat))
            if lb._match(seat, mine) != lb._match(seat, a):
                raise LobbyError(f"replay diverged at action {k}: seat {seat} policy chose {mine}, log has {a}")
        lb.step(a, seat)
    return lb


def replay_record(path: Path, *, check_restore: bool = True, json_out: str | None = None) -> tuple[bool, str]:
    rec = json.loads(path.read_text(encoding="utf-8"))
    if rec.get("schema") != REPLAY_SCHEMA:
        raise LobbyError(f"{path}: not a {REPLAY_SCHEMA} record")
    fx = (path.parent / rec["fixture"]).resolve()
    spec = load_lobby(fx, expected_sha256=rec["fixture_sha256"])
    lines = [f"{rec['title']}: start {rec['start_id']}, gameplay seed {rec['seed']}, coach plan '{rec['coach_plan']}'"]
    h = S.state_hash(fx)
    ok = h == rec["state_hash"]
    lines.append(f"state_hash {h[:16]}... {'matches' if ok else 'DIFFERS from'} the record")
    lb = replay(spec, rec["seed"], rec["actions"])
    same = _digest(lb) == rec["result_sha256"]
    ok &= same
    lines.append(f"replayed {len(rec['actions'])} actions (scripted seats re-derived): result digest identical: {same}")
    if check_restore and rec.get("checkpoint"):
        k = rec["checkpoint"]["after_actions"]
        part = replay(spec, rec["seed"], rec["actions"][:k])
        saved = json.loads(json.dumps(part.save()))
        obs = part.observation(part.acting_seat()) if part.acting_seat() is not None else None
        for n in (1, 2):
            r = Lobby.restore(json.loads(json.dumps(saved)))
            same_obs = obs is None or r.observation(r.acting_seat()) == obs
            r = _continue(r, rec["actions"], k)
            same_r = _digest(r) == rec["result_sha256"] and norm_result(r) == norm_result(lb)
            ok &= same_r and same_obs
            lines.append(f"restore {n} from the checkpoint after action {k} ({rec['checkpoint']['why']}): "
                         f"same observation: {same_obs}; same final result: {same_r}")
    o = rec["summary"]["outcome_at_cutoff"]
    lines.append(f"outcome: stopped at {o['stopped_at']}, coach {'alive' if o['alive'] else 'eliminated'} with {o['hp']} HP, "
                 f"{o['gold']} gold, place {o['standing']['place']} ({o['standing']['status']})")
    if json_out:
        Path(json_out).write_text(json.dumps(lb.result(), indent=1) + "\n", encoding="utf-8")
    return ok, "\n".join(lines)


def render_demo(rec: dict[str, Any]) -> str:
    s = rec["summary"]
    o = s["outcome_at_cutoff"]
    L = [f"# {rec['title']}", "",
         f"Start `{rec['start_id']}` (state hash `{rec['state_hash'][:16]}…`), gameplay seed {rec['seed']}, "
         f"coach plan `{rec['coach_plan']}`. Every other seat runs its fixture policy.", "",
         "## Coach actions at 4-5 (with gold)", "", "| Ledger | Action | Gold | Gold after | Detail |", "|---:|---|---:|---:|---|"]
    for e in s["coach_actions_at_4_5"]:
        detail = ", ".join(f"{k} {v}" for k, v in e.items() if k in ("champion", "stars_after", "star", "replaced", "level", "xp"))
        L.append(f"| {e['seq']} | {e['kind']} | {e['gold_delta']:+d} | {e['gold_after']} | {detail} |")
    L.append("")
    if "first_board_change" in s:
        f = s["first_board_change"]
        L += ["## First board change", "",
              f"Ledger {f['ledger_seq']} at {f['stage']}: {f['fielded']['champion']} {f['fielded']['star']}★ goes to hex "
              f"{f['fielded']['hex']}, replacing {f['replaced']['champion']} {f['replaced']['star']}★ (now on the bench).", ""]
        w = s["same_seed_without_the_switch"]
        L += [f"Same seed with plan `{w['coach_plan']}` (no switch): stopped at {w['outcome_at_cutoff']['stopped_at']}, "
              f"coach {'alive' if w['outcome_at_cutoff']['alive'] else 'eliminated'} with {w['outcome_at_cutoff']['hp']} HP, "
              f"place {w['outcome_at_cutoff']['standing']['place']} ({w['outcome_at_cutoff']['standing']['status']}).", ""]
        if w["first_different_round"]:
            a, b = w["first_different_round"]["with_switch"], w["first_different_round"]["without"]
            L += [f"First different round: {a['stage']}: with the switch {a['result']} ({a['hp']} HP, {', '.join(a['lineup'])}); "
                  f"without {b['result']} ({b['hp']} HP, {', '.join(b['lineup'])}).", ""]
    if "contest" in s:
        c = s["contest"]
        L += ["## Contest", "",
              f"Contesting seats: " + "; ".join(f"seat {k} ({r['policy']}, {r['role']} with {r['one_stars']} one-star)" for k, r in c["contesting_seats"].items()) + ".",
              f"Opponent purchases of {c['carry']}: " + (", ".join(f"seat {b['seat']} at {b['stage']} (action {b['action_index']})" for b in c["opponent_purchases_of_the_carry"]) or "none") + ".",
              f"The coach refreshed {c['coach_refreshes_at_4_5']} times at 4-5; {c['coach_refresh_shops_showing_the_carry']} of those shops showed {c['carry']}; "
              f"upgrade completed at 4-5: {c['upgrade_completed_at_4_5']}.",
              f"{c['carry']} copies in the shared pool before each coach refresh at 4-5 (lobby actions so far: copies): "
              + ", ".join(f"{t['actions_so_far']}: {t['carry_in_pool']}" for t in c["carry_copies_in_pool_before_each_coach_refresh_at_4_5"]) + ".",
              ""]
        f = s.get("first_shop_change")
        if f:
            L += ["## First shop change caused by the contest", "", f["counterfactual"] + ".",
                  f"The coach's {f['coach_draw']['kind']} draw {f['coach_draw']['number']} at {f['coach_draw']['stage']} "
                  f"(action {f['coach_draw']['action_index']}) differs in slots {f['slots_changed']}: "
                  f"with the purchase {f['coach_offers']['with_purchase']}, without {f['coach_offers']['without']}. "
                  f"Pool before that draw: {f['pool_before_draw_differs']}.", ""]
    L += ["## Coach by round", "", "| Round | Type | Result | HP | Gold | Lineup |", "|---|---|---|---:|---:|---|"]
    for r in s["coach_rounds"]:
        L.append(f"| {r['stage']} | {r['type']} | {r['result']} | {r['hp']} | {r['gold']} | {', '.join(r['lineup'])} |")
    L += ["", "## Outcome at the cutoff", "",
          f"Stopped at {o['stopped_at']}: coach {'alive' if o['alive'] else 'eliminated'} with {o['hp']} HP and {o['gold']} gold, "
          f"place {o['standing']['place']} ({o['standing']['status']}).", "",
          "## Replay", "", "```sh", rec["replay_command"], "```", "",
          f"The replay re-derives every scripted action, checks the result digest, restores twice from the checkpoint "
          f"after action {rec['checkpoint']['after_actions']} ({rec['checkpoint']['why']}) and checks that both continuations "
          f"reach the same result.", ""]
    return "\n".join(L)
