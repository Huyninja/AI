"""Milestone 2, checkpoint 1: full-board combat. Two legal formations of more than four units, fought headless
through the flex-v2 engine under ``flex-v2-board`` (units capped by the declared player level).

* ``python -m tft_set19.full_board fight BLUE.json RED.json --seed N [--trace] [--profile P] [--quest SIDE:ID]``
  plays one fight. It validates both boards first: a malformed board, one over its level, one without a level or
  one with an uncombined three of a kind is rejected with a named reason (the same check guards every entry point
  of ``four_unit_v2`` under a full-board profile). A legal board that needs an unmodelled effect, or a declared
  completed Prismatic Quest, gets an ``unsupported`` record. It prints the full JSON record and its digest.
* ``python -m tft_set19.full_board publish`` writes ``examples/full_board/results.json`` and ``report.md``. These
  are development replays on fresh seeds 950000-950063 (not the v3 blind starts and not v1 certification
  outcomes).

A fight is replayed exactly when its digest (sha256 over the canonical full record, trace included) matches.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
from pathlib import Path
from typing import Any

from . import four_unit_v2 as V
from .four_unit import BoardError

PROFILE = "flex-v2-board"
CHECKED = "flex-v2-board-checked"
OUT = V.ROOT / "examples" / "full_board"
BOARDS = OUT / "boards"
FORMATIONS = ("six_front_wall", "seven_corner_stack")
UNSUPPORTED_BOARD = "kda_three"
SEEDS = tuple(range(950000, 950064))
# Checkpoint 2: the largest executable matchup under bundled evidence, compared at a matched budget.
EIGHT = ("eight_front_anchor", "eight_back_carry")
DISTINCT = "eight_distinct"
BUDGET = {"level": 8, "unit_gold_ceiling": 20, "stars": {"1": 6, "2": 2, "3": 0}, "belts": 2,
          "note": "matched budget for comp ranking: the same player level, unit-gold ceiling, star counts and item "
                  "allowance (Giant's Belt is the only modelled item). The six_front_wall (23 gold, level 6) vs "
                  "seven_corner_stack (13 gold, level 7) matchup is not budget-matched and stays a replay benchmark."}


def load(name: str) -> dict[str, Any]:
    return json.loads((BOARDS / f"{name}.json").read_text(encoding="utf-8"))


def digest(record: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(record, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()


def fight(blue: dict[str, Any], red: dict[str, Any], *, seed: int, profile_name: str = PROFILE,
          trace: bool = False, prismatic_quests: dict[str, list[str]] | None = None) -> dict[str, Any]:
    """One validated fight; the full ``four_unit_v2`` record. ``prismatic_quests``: ``{"blue": [trait ids], ...}``
    whose Prismatic Quest that player has completed; an unknown trait id or side is a ``BoardError``, and the engine
    refuses a completed quest by name (``prismatic.quest_activation``) since no record defines its activation."""
    return V.fight(blue, red, seed=seed, profile_name=profile_name, trace=trace, validate=True,
                   prismatic_quests=prismatic_quests)


def parse_quests(items: list[str] | None) -> dict[str, list[str]] | None:
    """``["blue:DA_IonicSpark19", ...]`` from the command line."""
    if not items:
        return None
    out: dict[str, list[str]] = {}
    for it in items:
        side, sep, tid = it.partition(":")
        if not sep or not tid:
            raise BoardError(f"--quest takes SIDE:TRAIT_ID (e.g. blue:DA_IonicSpark19), got {it!r}")
        out.setdefault(side, []).append(tid)
    return out


def budget_of(doc: dict[str, Any], profile_name: str = PROFILE) -> dict[str, Any]:
    c = V.comp(doc, profile_name)
    stars = {str(k): sum(u.get("star") == k for u in doc["units"]) for k in (1, 2, 3)}
    return {"level": c["level"], "unit_gold": c["unit_gold"], "stars": stars, "belts": len(c["belt_holders"])}


def matched_budget(docs: list[dict[str, Any]], budget: dict[str, Any] = BUDGET) -> dict[str, dict[str, Any]]:
    """Each board's accounting; a ``BoardError`` names every board that breaks the shared budget."""
    acc = {d["name"]: budget_of(d) for d in docs}
    problems = []
    for n, a in acc.items():
        if a["level"] != budget["level"]:
            problems.append(f"{n}: level {a['level']}, budget level {budget['level']}")
        if a["unit_gold"] > budget["unit_gold_ceiling"]:
            problems.append(f"{n}: {a['unit_gold']} unit gold over the {budget['unit_gold_ceiling']} ceiling")
        if a["stars"] != budget["stars"]:
            problems.append(f"{n}: stars {a['stars']}, budget {budget['stars']}")
        if a["belts"] > budget["belts"]:
            problems.append(f"{n}: {a['belts']} Belts, at most {budget['belts']}")
    if problems:
        raise BoardError("boards are not budget-matched:\n  - " + "\n  - ".join(problems))
    return acc


def mechanics_sources(names: tuple[str, ...], profile_name: str = PROFILE) -> list[dict[str, Any]]:
    """File, field and evidence status of every value a fight between these boards reads: each fielded champion's
    stats, role and ability, the active trait tiers, the item, and the profile's movement and order rules."""
    rec, units, rules, flex = V.fight_inputs(profile_name)
    snap = V._snapshot()
    by_file = {f: snap["units"][f] for f in rec["unit_files"]}
    raw = {f: json.loads((V.ROOT / f).read_text(encoding="utf-8"))["units"] for f in rec["unit_files"]}
    champs = sorted({u["champion"] for n in names for u in load(n)["units"]})
    rows = []
    for c in champs:
        f = [f for f in rec["unit_files"] if c in by_file[f]][-1]  # the overlay wins, as in the engine
        r = raw[f][c]
        for k, v in r["stats"].items():
            rows.append({"mechanic": f"{c} {k}", "file": f, "field": f"units.{c}.stats.{k}", "status": v["status"]})
        rows.append({"mechanic": f"{c} role", "file": f, "field": f"units.{c}.role", "status": r["role"]["status"]})
        ab = r["ability"]
        rows.append({"mechanic": f"{c} ability {ab['name']} ({ab['kind']})", "file": f, "field": f"units.{c}.ability",
                     "status": ab.get("status", "see fields")})
    for t in sorted({(x["trait_id"], x["breakpoint"]) for n in names for x in V.comp(load(n), profile_name)["active_traits"]}):
        impl = rec["traits"]["implementations"][t[0]]
        rows.append({"mechanic": f"{t[0]} tier {t[1]}", "file": "combatdata/set19_flex_v2.json",
                     "field": f"traits.implementations.{t[0]}.tiers", "status": impl["status"]})
    rows.append({"mechanic": "Giant's Belt +HP", "file": "rulesets/item_profiles_v3.json",
                 "field": "profiles.belt-v3.bonus.hp", "status": snap["belt"].get("status", "item profile")})
    for k in ("step_seconds", "first_move_delay", "order_mode", "unit_identity", "durability"):
        rows.append({"mechanic": f"rules.{k}", "file": "combatdata/set19_flex_v2.json", "field": f"rules.{k}.value",
                     "status": rec["rules"][k]["status"]})
    for k, st in sorted(rules.statuses.items()):
        rows.append({"mechanic": k, "file": "combatdata/set19_rules.json", "field": f"rules.{k}", "status": st})
    rows.append({"mechanic": "level cap and three-of-a-kind combine", "file": "combatdata/set19_flex_v2.json",
                 "field": f"profiles.{profile_name}.set.board_legality", "status": rec["board_legality"]["status"]})
    return [{k: (v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)) for k, v in r.items()} for r in rows]


def _row(o: dict[str, Any], traced: dict[str, Any]) -> dict[str, Any]:
    return {"seed": o["seed"], "outcome": o["outcome"], "end_reason": o["end_reason"], "duration": o["duration"],
            "survivors": None if o["survivors"] is None else len(o["survivors"]),
            "profile_outcome": o["profile_outcome"],
            "sensitivity": (o["assumption_check"] or {}).get("sensitivity"),
            "unsupported": None if o["unsupported"] is None else o["unsupported"]["field"],
            "digest": digest(traced)}


def _counts(rows: list[dict[str, Any]]) -> dict[str, int]:
    """Completed fights (any resolved outcome, assumption-dependent included) and refusals, kept apart."""
    refused = sum(r["outcome"] == "unsupported" for r in rows)
    return {"fights": len(rows), "completed": len(rows) - refused, "refused": refused}


def matchup(blue: str, red: str, profile_name: str, seeds=SEEDS) -> list[dict[str, Any]]:
    b, r = load(blue), load(red)
    rows = []
    for sd in seeds:
        traced = fight(b, r, seed=sd, profile_name=profile_name, trace=True)
        o = {k: v for k, v in traced.items() if k != "trace"}
        rows.append(_row(o, traced))
    return rows


def _tally(rows: list[dict[str, Any]]) -> dict[str, int]:
    return {k: sum(r["outcome"] == k for r in rows) for k in V.OUTCOMES if any(r["outcome"] == k for r in rows)}


def _mechanics(record: dict[str, Any]) -> dict[str, Any]:
    """What one traced fight exercised: abilities, effects and event kinds."""
    t = record["trace"]
    return {"event_kinds": sorted({e["kind"] for e in t}),
            "damage_sources": sorted({e["source"] for e in t if e["kind"] == "damage"}),
            "active_traits": sorted({(x["team"], x["trait"], x["breakpoint"]) for x in record["traits"]}),
            "deaths": sum(e["kind"] == "death" for e in t), "events": len(t)}


def assumptions() -> list[dict[str, Any]]:
    """Every profile rule a full-board fight relies on that is not documented by Riot, with its status."""
    rec = V.profile(PROFILE)
    base = V._engine(PROFILE)[2]
    out = [{"rule": f"combatdata/set19_rules.json {k}", "status": st, "value": None}
           for k, st in base.statuses.items() if st != "documented"]
    out += [{"rule": f"rules.{k}", "status": v.get("status"), "value": v.get("value")}
           for k, v in rec["rules"].items() if v.get("status") != "documented"]
    out.append({"rule": "annie", "status": rec["annie"]["status"], "value": {k: rec["annie"][k] for k in (
        "debuffs", "cone_geometry", "cone_sample")}})
    for tid, e in rec["traits"]["implementations"].items():
        out.append({"rule": f"traits.{tid}", "status": e["status"], "value": e["kind"]})
    out.append({"rule": "board_legality", "status": rec["board_legality"]["status"], "value": {
        k: rec["board_legality"][k] for k in ("levels", "max_units")}})
    return out


@V.operation
def collect() -> dict[str, Any]:
    A, B = FORMATIONS
    boards = {n: V.comp(load(n), PROFILE) for n in (A, B, UNSUPPORTED_BOARD)}
    pairs = {"A_blue": (A, B), "B_blue": (B, A), "A_mirror": (A, A), "B_mirror": (B, B)}
    results = {p: {k: matchup(x, y, p) for k, (x, y) in pairs.items()} for p in (PROFILE, CHECKED)}
    first = fight(load(A), load(B), seed=SEEDS[0], trace=True)
    again = fight(load(A), load(B), seed=SEEDS[0], trace=True)
    over = copy.deepcopy(load(A))
    over["level"] = 5
    try:
        fight(over, load(B), seed=SEEDS[0])
        rejected = None
    except BoardError as exc:
        rejected = str(exc).split("\n")[-1].strip(" -")
    kda = fight(load(UNSUPPORTED_BOARD), load(A), seed=SEEDS[0])
    return {**_collect_first(boards, results, first, again, rejected, kda), "eight": collect_eight()}


def collect_eight() -> dict[str, Any]:
    X, Y = EIGHT
    acc = matched_budget([load(X), load(Y)])
    boards = {n: V.comp(load(n), PROFILE) for n in (X, Y, DISTINCT)}
    pairs = {"X_blue": (X, Y), "Y_blue": (Y, X), "X_mirror": (X, X), "Y_mirror": (Y, Y)}
    results = {p: {k: matchup(x, y, p) for k, (x, y) in pairs.items()} for p in (PROFILE, CHECKED)}
    first = fight(load(X), load(Y), seed=SEEDS[0], trace=True)
    refusal = fight(load(DISTINCT), load(X), seed=SEEDS[0])
    nxt = [{"entity": e["entity"], "field": e["field"], "why": e["reason"]} for e in refusal["unsupported"]["errors"]]
    return {"budget": BUDGET, "accounting": acc, "boards": boards, "board_sha256": {n: b["sha256"] for n, b in boards.items()},
            "results": results,
            "tallies": {p: {k: _tally(rows) for k, rows in r.items()} for p, r in results.items()},
            "counts": {p: {k: _counts(rows) for k, rows in r.items()} for p, r in results.items()},
            "replay": {"seed": SEEDS[0], "digest": digest(first), "outcome": first["outcome"],
                       "duration": first["duration"], "mechanics": _mechanics(first)},
            "distinct_refusal": {k: refusal[k] for k in ("outcome", "end_reason", "unsupported", "blue", "red", "seed",
                                                         "profile_sha256")},
            "distinct_counts": _counts([refusal]),
            "next_missing_evidence": nxt,
            "mechanics_sources": mechanics_sources(EIGHT)}


def _collect_first(boards, results, first, again, rejected, kda) -> dict[str, Any]:
    A, B = FORMATIONS
    return {"schema": "tft-full-board-m2/v2", "profile": PROFILE, "profile_sha256": V.profile(PROFILE)["sha256"],
            "checked_profile": CHECKED, "checked_profile_sha256": V.profile(CHECKED)["sha256"],
            "seeds": [SEEDS[0], SEEDS[-1]], "boards": boards,
            "board_sha256": {n: b["sha256"] for n, b in boards.items()},
            "results": results,
            "tallies": {p: {k: _tally(rows) for k, rows in r.items()} for p, r in results.items()},
            "replay": {"seed": SEEDS[0], "digest": digest(first), "repeat_digest": digest(again),
                       "identical": first == again, "outcome": first["outcome"], "duration": first["duration"],
                       "mechanics": _mechanics(first)},
            "over_level_rejection": rejected,
            "unsupported_example": {k: kda[k] for k in ("outcome", "end_reason", "unsupported", "blue", "red", "seed",
                                                        "trial", "profile_sha256")},
            "assumptions": assumptions()}


def _j(x: Any) -> str:
    return "`" + json.dumps(x, ensure_ascii=False) + "`"


def render(d: dict[str, Any]) -> str:
    A, B = FORMATIONS
    L = ["# Full-board combat, milestone 2 checkpoint 1", "",
         "Development replays on fresh seeds " f"{d['seeds'][0]}-{d['seeds'][1]}, not training or certification "
         "results. Regenerate with `python -m tft_set19.full_board publish`.", "",
         f"Profile `{d['profile']}` (`{d['profile_sha256']}`): the flex-v2-experimental values, with fielded units "
         "capped by the declared player level instead of the four-unit comparison fixture.",
         f"Assumption-checked companion `{d['checked_profile']}` (`{d['checked_profile_sha256']}`).", "",
         "## Boards", "", "| Board | Level | Units | Unit gold | Active traits | sha256 |", "|---|---:|---:|---:|---|---|"]
    for n, b in d["boards"].items():
        traits = ", ".join(f"{t['trait']} {t['breakpoint']}" for t in b["active_traits"]) or "none"
        L.append(f"| {n} | {b['level']} | {len(b['coordinates'])} | {b['unit_gold']} | {traits}"
                 f"{' (unsupported: ' + b['unsupported']['errors'][0]['entity'] + ' ' + b['unsupported']['errors'][0]['field'] + ')' if b['unsupported'] else ''} | `{b['sha256'][:16]}…` |")
    L += ["", "## Results", "", "| Profile | Matchup | Outcomes (64 seeds) | Mean duration | Sensitivity |", "|---|---|---|---:|---|"]
    names = {"A_blue": f"{A} (blue) vs {B}", "B_blue": f"{B} (blue) vs {A}", "A_mirror": f"{A} mirror",
             "B_mirror": f"{B} mirror"}
    for p, res in d["results"].items():
        for k, rows in res.items():
            sens: dict[str, int] = {}
            for r in rows:
                if r["sensitivity"]:
                    sens[r["sensitivity"]] = sens.get(r["sensitivity"], 0) + 1
            mean = round(sum(r["duration"] for r in rows) / len(rows), 2)
            L.append(f"| `{p}` | {names[k]} | {_j(d['tallies'][p][k])} | {mean} | {_j(sens) if sens else '-'} |")
    rp = d["replay"]
    L += ["", "## Deterministic replay", "",
          f"Seed {rp['seed']}, {A} (blue) vs {B}: {rp['outcome']} at {rp['duration']} s; digest `{rp['digest']}`; "
          f"repeat in the same process identical: {rp['identical']}. Every row in `results.json` carries the digest of "
          "its traced record; the test suite replays it in a fresh process.", "",
          f"Exercised: {rp['mechanics']['events']} events, {rp['mechanics']['deaths']} deaths; damage sources "
          f"{_j(rp['mechanics']['damage_sources'])}; event kinds {_j(rp['mechanics']['event_kinds'])}.", "",
          "## Refusals", "",
          f"- Over the level cap ({A} declared at level 5): rejected before anything runs: {d['over_level_rejection']}",
          f"- Legal board with an unmodelled trait ({UNSUPPORTED_BOARD}): {_j(d['unsupported_example'])}", "",
          "## Assumptions these fights rely on", "", "| Rule | Status |", "|---|---|"]
    for a in d["assumptions"]:
        st = a["status"] if isinstance(a["status"], str) else json.dumps(a["status"], ensure_ascii=False)
        L.append(f"| `{a['rule']}` | {st.replace('|', '/')} |")
    L.append("")
    return "\n".join(L + render_eight(d["eight"]))


def render_eight(e: dict[str, Any]) -> list[str]:
    X, Y = EIGHT
    b = e["budget"]
    L = ["## Checkpoint 2: eight units at a matched budget", "",
         f"Budget: level {b['level']}, at most {b['unit_gold_ceiling']} unit gold, stars {_j(b['stars'])}, at most "
         f"{b['belts']} Giant's Belts. {b['note']}", "",
         "| Board | Level | Units | Distinct | Unit gold | Stars | Belts | Active traits | Refusal | sha256 |",
         "|---|---:|---:|---:|---:|---|---:|---|---|---|"]
    for n, c in e["boards"].items():
        a = e["accounting"].get(n) or budget_of(load(n))
        distinct = len({u["champion"] for u in load(n)["units"]})
        traits = ", ".join(f"{t['trait']} {t['breakpoint']}" for t in c["active_traits"]) or "none"
        ref = f"`{c['unsupported']['entity']} {c['unsupported']['field']}`" if c["unsupported"] else "-"
        L.append(f"| {n} | {a['level']} | {len(c['coordinates'])} | {distinct} | {a['unit_gold']} | {_j(a['stars'])} | "
                 f"{a['belts']} | {traits} | {ref} | `{c['sha256'][:16]}…` |")
    names = {"X_blue": f"{X} (blue) vs {Y}", "Y_blue": f"{Y} (blue) vs {X}", "X_mirror": f"{X} mirror",
             "Y_mirror": f"{Y} mirror"}
    L += ["", "| Profile | Matchup | Completed | Refused | Outcomes (64 seeds) | Mean duration | Sensitivity |",
          "|---|---|---:|---:|---|---:|---|"]
    for p, res in e["results"].items():
        for k, rows in res.items():
            sens: dict[str, int] = {}
            for r in rows:
                if r["sensitivity"]:
                    sens[r["sensitivity"]] = sens.get(r["sensitivity"], 0) + 1
            c = e["counts"][p][k]
            mean = round(sum(r["duration"] for r in rows) / len(rows), 2)
            L.append(f"| `{p}` | {names[k]} | {c['completed']} | {c['refused']} | {_j(e['tallies'][p][k])} | {mean} | "
                     f"{_j(sens) if sens else '-'} |")
    rp = e["replay"]
    L += ["", f"Replay: seed {rp['seed']}, {X} (blue) vs {Y}: {rp['outcome']} at {rp['duration']} s, digest "
          f"`{rp['digest']}`; {rp['mechanics']['events']} events, {rp['mechanics']['deaths']} deaths, damage sources "
          f"{_j(rp['mechanics']['damage_sources'])}.", "",
          f"### Eight distinct champions: refused ({e['distinct_counts']['refused']} refusal, "
          f"{e['distinct_counts']['completed']} completed)", "",
          f"`{DISTINCT}` (level 8) against {X}: `{e['distinct_refusal']['outcome']}` at stage "
          f"`{e['distinct_refusal']['unsupported']['stage']}`; first blocker "
          f"`{e['distinct_refusal']['unsupported']['entity']} {e['distinct_refusal']['unsupported']['field']}`.", "",
          "| Next missing evidence | Field | Why |", "|---|---|---|"]
    for m in e["next_missing_evidence"]:
        L.append(f"| `{m['entity']}` | `{m['field']}` | {m['why'].replace('|', '/')} |")
    L += ["", "### Where each mechanic of the eight-unit fight comes from", "", "| Mechanic | File | Field | Status |",
          "|---|---|---|---|"]
    for m in e["mechanics_sources"]:
        L.append(f"| {m['mechanic']} | `{m['file']}` | `{m['field']}` | {m['status'].replace('|', '/')} |")
    L.append("")
    return L


@V.operation
def write(out: Path = OUT) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    d = collect()
    p = out / "results.json"
    p.write_text(json.dumps(d, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    md = out / "report.md"
    md.write_text(render(d), encoding="utf-8")
    return [p, md]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m tft_set19.full_board", description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fight", help="one validated fight between two board files")
    f.add_argument("blue", type=Path)
    f.add_argument("red", type=Path)
    f.add_argument("--seed", type=int, default=SEEDS[0])
    f.add_argument("--profile", default=PROFILE)
    f.add_argument("--trace", action="store_true")
    f.add_argument("--quest", action="append", metavar="SIDE:TRAIT_ID",
                   help="a completed Prismatic Quest for that side (repeatable), e.g. blue:DA_IonicSpark19")
    sub.add_parser("publish", help="write examples/full_board/")
    args = ap.parse_args(argv)
    if args.cmd == "fight":
        load_ = lambda p: json.loads(p.read_text(encoding="utf-8"))  # noqa: E731
        rec = fight(load_(args.blue), load_(args.red), seed=args.seed, profile_name=args.profile, trace=True,
                    prismatic_quests=parse_quests(args.quest))
        out = rec if args.trace else {k: v for k, v in rec.items() if k != "trace"}
        print(json.dumps({**out, "digest": digest(rec)}, indent=1, ensure_ascii=False))
    else:
        for p in write():
            print(p)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
