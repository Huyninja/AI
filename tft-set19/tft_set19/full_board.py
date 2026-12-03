"""Milestone 2, checkpoint 1: full-board combat. Two legal formations of more than four units, fought headless
through the flex-v2 engine under ``flex-v2-board`` (units capped by the declared player level).

* ``python -m tft_set19.full_board fight BLUE.json RED.json --seed N [--trace] [--profile P] [--quest SIDE:ID]``
  plays one fight. It validates both boards first: a malformed board, one over its level, one without a level or
  one with an uncombined three of a kind is rejected with a named reason (the same check guards every entry point
  of ``four_unit_v2`` under a full-board profile). A legal board that needs an unmodelled effect, or a declared
  completed Prismatic Quest, gets an ``unsupported`` record. It prints the full JSON record and its digest.
* ``python -m tft_set19.full_board publish`` writes ``examples/full_board/results.json`` and ``report.md`` (and the
  controlled trials, ``trials.json`` and ``trials.md``; see ``full_board_trials``). These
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
# The eight-distinct question: the original board (Syndra + Elise) stays a probe. Syndra's bounce target cannot be
# established, so the replacement swaps her for Xayah, the distinct champion with the strongest usable 19.1 evidence.
# Elise keeps her slot: she now has a record, but her ability is refused, and no other champion has complete evidence
# (research/combat-19.1/eight_distinct_extract.json lists the ones checked). Xayah's own fights use a seven-distinct
# board, which is not counted as an eight-distinct result.
DISTINCT_PROBES = (DISTINCT, "eight_distinct_xayah")
XAYAH_BOARD = "seven_distinct_xayah"
BOARD_OVERLAY = "combatdata/set19_units_board_v3.json"
BUDGET = {"level": 8, "unit_gold_ceiling": 20, "stars": {"1": 6, "2": 2, "3": 0}, "belts": 2,
          "note": "matched budget for comp ranking: the same player level, unit-gold ceiling, star counts and item "
                  "allowance (Giant's Belt is the only modelled item). The six_front_wall (23 gold, level 6) vs "
                  "seven_corner_stack (13 gold, level 7) matchup is not budget-matched and stays a replay benchmark."}


# What a champion's combat record must carry before it can be fielded, and the source that would supply it. Elise's
# and Xayah's records (combatdata/set19_units_board_v3.json) were built this way from the pinned wiki revision and an
# OP.GG fetch (research/combat-19.1/eight_distinct_extract.json); Elise's ability still has undefined fields.
RECORD_REQUIREMENTS = [
    {"field": "stats.hp, stats.ad (1-star; 2/3-star by the star multipliers)",
     "source": "a patch-19.1 build-labelled unit card (as research/combat-19.1/launch-build.md establishes for build "
               "19.1.0.6056524) or a pinned wiki revision with a Set 19 record"},
    {"field": "stats.attack_speed, stats.armor, stats.mr, stats.range",
     "source": "the same; OP.GG's embedded Set 19 record carries these but no attack damage"},
    {"field": "stats.mana_start, stats.mana_max", "source": "the same build-labelled card or OP.GG initialMana/mana"},
    {"field": "role", "source": "the build-labelled card (role category sets targeting tie-breaks and damage mana)"},
    {"field": "traits (complete list)", "source": "Riot's Set 19 overview, the build card, or the wiki and OP.GG "
                                                  "records agreeing"},
    {"field": "ability: name, effect text, every numeric parameter per star, targeting, timing",
     "source": "the build card's ability text and values, checked against a second source (wiki or OP.GG) as for "
               "the six fieldable champions; an unresolved behaviour is recorded as missing, never invented"},
]


def load(name: str) -> dict[str, Any]:
    """A shipped board as the current operation sees it: read once per operation (``V.read_board``)."""
    return V.read_board(BOARDS / f"{name}.json")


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
    """Each board's accounting, keyed by name. Every board is checked on its own before anything is keyed, and two
    boards with the same name are refused: a ``BoardError`` names every board (by position and name) that breaks
    the shared budget."""
    accs = [(f"board {i + 1} ({d.get('name')!r})", d.get("name"), budget_of(d)) for i, d in enumerate(docs)]
    problems = []
    for n, _name, a in accs:
        if a["level"] != budget["level"]:
            problems.append(f"{n}: level {a['level']}, budget level {budget['level']}")
        if a["unit_gold"] > budget["unit_gold_ceiling"]:
            problems.append(f"{n}: {a['unit_gold']} unit gold over the {budget['unit_gold_ceiling']} ceiling")
        if a["stars"] != budget["stars"]:
            problems.append(f"{n}: stars {a['stars']}, budget {budget['stars']}")
        if a["belts"] > budget["belts"]:
            problems.append(f"{n}: {a['belts']} Belts, at most {budget['belts']}")
    names = [name for _n, name, _a in accs]
    for name in sorted({x for x in names if names.count(x) > 1}, key=str):
        problems.append(f"{names.count(name)} boards are named {name!r}; budget accounting is keyed by name")
    if problems:
        raise BoardError("boards are not budget-matched:\n  - " + "\n  - ".join(problems))
    return {name: a for _n, name, a in accs}


# How a parameter's effect shows in a trace, for counting the fights in which it ran. Keys are ``kind:source``
# (damage and shield events), ``burn``/``wound`` (debuff applications) and ``recast:<champion>`` (a unit that cast
# more than once). A parameter not listed is counted by its champion's resolved casts (``cast:<champion>``).
PARAM_EFFECTS: dict[str, dict[str, tuple[str, ...]]] = {
    "DA_Taric19": {"shield": ("shield:Taric self", "shield:Taric ally"), "duration": ("shield:Taric self", "shield:Taric ally"),
                   "ally_radius_hexes": ("shield:Taric ally",)},
    "DA_Karthus19": {"damage": ("damage:requiem",), "recast_effectiveness": ("damage:requiem recast x0.7",)},
    "DA_Yunara19": {"orb_ad": ("damage:orb",), "orb_ap": ("damage:orb",), "fields.orb_damage": ("damage:orb",),
                    "fields.orb_target": ("damage:orb",), "fields.recast": ("recast:DA_Yunara19",)},
    "DA_Annie19": {"shield": ("shield:Annie self",), "duration": ("shield:Annie self",),
                   "cone_damage": ("damage:cone of fire",), "cone_length_hexes": ("damage:cone of fire",),
                   "cone_radius_hexes": ("damage:cone of fire",), "burn_fraction": ("burn",), "burn_seconds": ("burn",),
                   "wound_fraction": ("wound",), "wound_seconds": ("wound",), "wound_status": ("wound",),
                   "fields.shield": ("shield:Annie self",), "fields.shield_duration": ("shield:Annie self",),
                   "fields.cone_damage": ("damage:cone of fire",), "fields.cone_shape": ("damage:cone of fire",),
                   "fields.burn": ("burn",), "fields.wound": ("wound",)},
    "DA_Neeko19": {"streams": ("damage:confetti stream",), "stream_damage": ("damage:confetti stream",)},
    "DA_19_Ahri": {"foxfire_damage": ("damage:fox-fire",), "heart_damage": ("damage:heart",),
                   "split_radius_hexes": ("damage:fox-fire",)},
}
# Annie and Yunara record a status per ability field; their engine parameters map onto those fields.
PARAM_FIELDS = {"DA_Annie19": {"shield": "shield", "duration": "shield_duration", "cone_damage": "cone_damage",
                               "cone_length_hexes": "cone_shape", "cone_radius_hexes": "cone_shape", "burn_fraction": "burn",
                               "burn_seconds": "burn", "wound_fraction": "wound", "wound_seconds": "wound",
                               "wound_status": "wound"},
                "DA_Yunara19": {"orb_ad": "orb_damage", "orb_ap": "orb_damage"}}
# Parameter-level statuses the records state only in prose: (status, evidence pointer within the same file).
PARAM_NOTES = {("DA_Taric19", "ally_radius_hexes"): ("assumption", "/units/DA_Taric19/ability/interpretation/0")}


def pointer_get(doc: Any, pointer: str) -> Any:
    """RFC 6901 JSON pointer lookup (``KeyError``/``IndexError`` if it does not resolve)."""
    cur = doc
    for raw in pointer.split("/")[1:]:
        key = raw.replace("~1", "/").replace("~0", "~")
        cur = cur[int(key)] if isinstance(cur, (list, tuple)) else cur[key]
    return cur


def _ptr(*keys: Any) -> str:
    return "".join("/" + str(k).replace("~", "~0").replace("/", "~1") for k in keys)


def trace_effects(record: dict[str, Any]) -> dict[str, int]:
    """Counts of the effect signatures of ``PARAM_EFFECTS`` in one traced record."""
    champ = {u["unit"]: u["champion"] for u in (record.get("units") or ())}
    out: dict[str, int] = {}
    casts: dict[str, int] = {}

    def bump(k: str) -> None:
        out[k] = out.get(k, 0) + 1
    for e in record.get("trace") or ():
        k = e["kind"]
        if k in ("damage", "shield"):
            bump(f"{k}:{e.get('source')}")
        elif k in ("burn", "wound"):
            bump(k)
        elif k == "cast_resolve" and e.get("unit") in champ:
            bump(f"cast:{champ[e['unit']]}")
            casts[e["unit"]] = casts.get(e["unit"], 0) + 1
    for u, n in casts.items():
        if n > 1:
            bump(f"recast:{champ[u]}")
    return out


def _ran(champion: str, key: str, ran: dict[str, int] | None) -> int | None:
    if ran is None:
        return None
    sigs = PARAM_EFFECTS.get(champion, {}).get(key) or (f"cast:{champion}",)
    return max(ran.get(s, 0) for s in sigs)


def _profile_pointer(profile_name: str, path: str, doc: dict[str, Any]) -> tuple[str, str]:
    """Where a resolved profile value comes from: the profile's own ``set`` entry (an override) or the defaults."""
    if path in doc["profiles"][profile_name]["set"]:
        return _ptr("profiles", profile_name, "set", path), "profile override"
    return _ptr("defaults", *path.split(".")), "default"


def evidence_id(path: Any, root: Any) -> str:
    """A repository-relative evidence identifier with forward slashes on every platform (``combatdata/x.json``),
    for serialized records. File I/O keeps using the real ``Path``."""
    from pathlib import PurePath
    pp = path if isinstance(path, PurePath) else PurePath(path)
    return pp.relative_to(type(pp)(root)).as_posix()


@V.operation
def mechanics_sources(names: tuple[str, ...], profile_name: str = PROFILE,
                      ran: dict[str, int] | None = None) -> list[dict[str, Any]]:
    """One row per value a fight between these boards reads, with a JSON pointer that resolves in the snapshot's
    copy of the file (the bytes the fight runs on), the value, its evidence status (per ability parameter where
    the record states one; otherwise the record's own status), an evidence pointer for statuses stated in prose,
    and, given ``ran`` (fights per effect signature), the number of fights in which the effect ran."""
    rec, units, rules, flex = V.fight_inputs(profile_name)
    snap = V._snapshot()
    docs = snap["docs"]
    fdoc = snap["doc"]
    flex_file = evidence_id(V.PROFILES_PATH, V.ROOT)
    by_file = {f: snap["units"][f] for f in rec["unit_files"]}
    champs = sorted({u["champion"] for n in names for u in load(n)["units"]})
    rows: list[dict[str, Any]] = []

    def row(mechanic, file, pointer, status, *, evidence=None, ran_n=None, note=None, origin=None):
        doc = fdoc if file == flex_file else docs[file]
        rows.append({"mechanic": mechanic, "file": file, "pointer": pointer, "value": V._thaw(pointer_get(doc, pointer)),
                     "status": status, "evidence": evidence, "origin": origin, "ran": ran_n, "note": note})
    for c in champs:
        f = [f for f in rec["unit_files"] if c in by_file[f]][-1]  # the overlay wins, as in the engine
        r = docs[f]["units"][c]
        for k, v in r["stats"].items():
            row(f"{c} {k}", f, _ptr("units", c, "stats", k, "value"), v["status"])
        row(f"{c} role", f, _ptr("units", c, "role", "value"), r["role"]["status"])
        ab = r["ability"]
        fields = ab.get("fields") or {}
        for k in ab.get("params") or {}:
            fld = PARAM_FIELDS.get(c, {}).get(k)
            if (c, k) in PARAM_NOTES:
                st, ev = PARAM_NOTES[(c, k)]
                evidence = f"{f}#{ev}"
            elif fld is not None:
                st, evidence = fields[fld]["status"], f"{f}#{_ptr('units', c, 'ability', 'fields', fld)}"
            else:
                st, evidence = ab.get("status"), f"{f}#{_ptr('units', c, 'ability', 'status')}"
            row(f"{c} {ab['name']}: {k}", f, _ptr("units", c, "ability", "params", k), st, evidence=evidence,
                ran_n=_ran(c, k, ran))
        for fld, e in fields.items():
            if fld in set(PARAM_FIELDS.get(c, {}).values()) and "choice" not in e:
                continue  # already listed through its parameters
            key = "choice" if "choice" in e else "value"
            note = None
            if e.get("alternatives"):
                note = f"alternatives {json.dumps(V._thaw(e['alternatives']))}"
            row(f"{c} {ab['name']}: {fld}", f, _ptr("units", c, "ability", "fields", fld, key), e["status"],
                evidence=f"{f}#{_ptr('units', c, 'ability', 'fields', fld)}", ran_n=_ran(c, f"fields.{fld}", ran),
                note=note)
    tp = rec["timing_profile"]
    tdoc = docs["combatdata/set19_rules.json"]["timing_profiles"]
    if "DA_Karthus19" in champs and tdoc[tp].get("requiem_impact_after_spend") is not None:
        default = tdoc["default"]
        tp_ptr, origin = _profile_pointer(profile_name, "timing_profile", fdoc)
        row("DA_Karthus19 Requiem impact after mana spend (s)", "combatdata/set19_rules.json",
            _ptr("timing_profiles", tp, "requiem_impact_after_spend"),
            "observed (launch footage, two ordinary casts)",
            evidence=f"combatdata/set19_rules.json#{_ptr('timing_profiles', tp, 'quote')}",
            ran_n=_ran("DA_Karthus19", "damage", ran), origin=f"timing profile {tp!r} selected at {flex_file}#{tp_ptr}",
            note=f"overrides the {default!r} profile's value "
                 f"{json.dumps(tdoc[default].get('requiem_impact_after_spend'))}; the on-kill recast keeps the cast time")
    for t in sorted({(x["trait_id"], x["breakpoint"]) for n in names for x in V.comp(load(n), profile_name)["active_traits"]}):
        impl = rec["traits"]["implementations"][t[0]]
        k = next(i for i, x in enumerate(impl["tiers"]) if x["count"] == t[1])
        ptr, origin = _profile_pointer(profile_name, f"traits.implementations.{t[0]}.tiers", fdoc)
        row(f"{t[0]} tier {t[1]}", flex_file, ptr + f"/{k}", json.dumps(V._thaw(impl["status"]), ensure_ascii=False),
            origin=origin)
    row("Giant's Belt +HP", "rulesets/item_profiles_v3.json", _ptr("profiles", "belt-v3", "bonus", "hp"),
        docs["rulesets/item_profiles_v3.json"]["profiles"]["belt-v3"]["status"])
    for k in ("step_seconds", "first_move_delay", "order_mode", "unit_identity", "durability"):
        path = f"rules.{k}.value"
        ptr, origin = _profile_pointer(profile_name, path, fdoc)
        row(f"rules.{k}", flex_file, ptr, rec["rules"][k]["status"], origin=origin)
    for k, st in sorted(rules.statuses.items()):
        row(k, "combatdata/set19_rules.json", _ptr("rules", k, "value"), st)
    ptr, origin = _profile_pointer(profile_name, "board_legality", fdoc)
    row("level cap and three-of-a-kind combine", flex_file, ptr, rec["board_legality"]["status"], origin=origin)
    return rows


def _row(o: dict[str, Any], traced: dict[str, Any], effects: bool = False) -> dict[str, Any]:
    out = {"seed": o["seed"], "outcome": o["outcome"], "end_reason": o["end_reason"], "duration": o["duration"],
           "survivors": None if o["survivors"] is None else len(o["survivors"]),
           "profile_outcome": o["profile_outcome"],
           "sensitivity": (o["assumption_check"] or {}).get("sensitivity"),
           "unsupported": None if o["unsupported"] is None else o["unsupported"]["field"],
           "digest": digest(traced)}
    if effects:
        out["effects"] = trace_effects(traced)
    return out


def aggregate(rows: list[dict[str, Any]]) -> dict[str, int]:
    """Denominators from primary records. ``fights`` = ``resolved`` (blue, red or draw by elimination) + ``timeout``
    + ``assumption_dependent`` + ``refused``; ``completed`` is every fight that ran to an end (all but refusals)."""
    n = {k: sum(r["outcome"] == k for r in rows) for k in V.OUTCOMES}
    out = {"fights": len(rows), "blue": n["blue"], "red": n["red"], "draw": n["draw"],
           "resolved": n["blue"] + n["red"] + n["draw"], "timeout": n["unresolved"],
           "assumption_dependent": n["assumption_dependent"], "refused": n["unsupported"],
           "completed": len(rows) - n["unsupported"]}
    assert out["resolved"] + out["timeout"] + out["assumption_dependent"] + out["refused"] == out["fights"], out
    return out


def _counts(rows: list[dict[str, Any]]) -> dict[str, int]:
    """Completed fights (any resolved outcome, assumption-dependent included) and refusals, kept apart."""
    a = aggregate(rows)
    return {"fights": a["fights"], "completed": a["completed"], "refused": a["refused"]}


def dataset_totals(results: dict[str, dict[str, list[dict[str, Any]]]]) -> dict[str, Any]:
    """``aggregate`` over every primary record of a dataset (all profiles and pairings), and per profile."""
    rows = [r for res in results.values() for rs in res.values() for r in rs]
    return {"all": aggregate(rows), "by_profile": {p: aggregate([r for rs in res.values() for r in rs])
                                                   for p, res in results.items()},
            "profiles": len(results), "pairings": len(next(iter(results.values()))),
            "seeds": len(next(iter(next(iter(results.values())).values())))}


def effects_ran(results: dict[str, dict[str, list[dict[str, Any]]]], profile_name: str = PROFILE) -> dict[str, int]:
    """For each effect signature, the number of primary fights under ``profile_name`` in which it ran."""
    out: dict[str, int] = {}
    for rs in results[profile_name].values():
        for r in rs:
            for k in r.get("effects") or {}:
                out[k] = out.get(k, 0) + 1
    return dict(sorted(out.items()))


def matchup(blue: str, red: str, profile_name: str, seeds=SEEDS, effects: bool = False) -> list[dict[str, Any]]:
    b, r = load(blue), load(red)
    rows = []
    for sd in seeds:
        traced = fight(b, r, seed=sd, profile_name=profile_name, trace=True)
        o = {k: v for k, v in traced.items() if k != "trace"}
        rows.append(_row(o, traced, effects))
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
    eight = collect_eight()
    totals = {"checkpoint_1": dataset_totals(results), "checkpoint_2": eight["totals"],
              "eight_distinct_probe": aggregate([{"outcome": eight["distinct_refusal"]["outcome"]}])}
    return {**_collect_first(boards, results, first, again, rejected, kda), "totals": totals, "eight": eight}


def collect_eight() -> dict[str, Any]:
    X, Y = EIGHT
    acc = matched_budget([load(X), load(Y)])
    boards = {n: V.comp(load(n), PROFILE) for n in (X, Y, DISTINCT)}
    pairs = {"X_blue": (X, Y), "Y_blue": (Y, X), "X_mirror": (X, X), "Y_mirror": (Y, Y)}
    results = {p: {k: matchup(x, y, p, effects=True) for k, (x, y) in pairs.items()} for p in (PROFILE, CHECKED)}
    first = fight(load(X), load(Y), seed=SEEDS[0], trace=True)
    refusal = fight(load(DISTINCT), load(X), seed=SEEDS[0])
    ran = effects_ran(results)
    nxt = [{"entity": e["entity"], "field": e["field"], "why": e["reason"]} for e in refusal["unsupported"]["errors"]]
    return {"budget": BUDGET, "accounting": acc, "boards": boards, "board_sha256": {n: b["sha256"] for n, b in boards.items()},
            "results": results,
            "tallies": {p: {k: _tally(rows) for k, rows in r.items()} for p, r in results.items()},
            "counts": {p: {k: _counts(rows) for k, rows in r.items()} for p, r in results.items()},
            "aggregates": {p: {k: aggregate(rows) for k, rows in r.items()} for p, r in results.items()},
            "totals": dataset_totals(results), "effects_ran": {"profile": PROFILE, "fights": ran},
            "replay": {"seed": SEEDS[0], "digest": digest(first), "outcome": first["outcome"],
                       "duration": first["duration"], "mechanics": _mechanics(first)},
            "distinct_refusal": {k: refusal[k] for k in ("outcome", "end_reason", "unsupported", "blue", "red", "seed",
                                                         "profile_sha256")},
            "distinct_counts": _counts([refusal]),
            "distinct_traits": V.recorded_traits(load(DISTINCT), PROFILE),
            "next_missing_evidence": nxt,
            "distinct": collect_distinct(),
            "record_requirements": RECORD_REQUIREMENTS,
            "mechanics_sources": mechanics_sources(EIGHT, ran=ran)}


def _gate(o: dict[str, Any]) -> dict[str, Any]:
    """Which gate one fight reached: its outcome, the stage and first blocker of a refusal, and every error."""
    u = o["unsupported"]
    return {"outcome": o["outcome"], "duration": o["duration"], "stage": u["stage"] if u else None,
            "first": {"entity": u["entity"], "field": u["field"]} if u else None,
            "errors": [{"entity": e["entity"], "field": e["field"], "team": e.get("team")} for e in u["errors"]]
            if u else []}


def _xayah_cast(traced: dict[str, Any]) -> dict[str, Any] | None:
    """Xayah's first cast in a traced fight: the logged per-feather figure, the feather damage events and the Armor
    change, so the numbers can be checked by hand."""
    t = traced["trace"]
    k = next((i for i, e in enumerate(t) if e["kind"] == "ability" and e.get("unit", "").endswith("DA_Xayah19")), None)
    if k is None:
        return None
    a = t[k]
    hits, j = [], k + 1
    while j < len(t) and t[j]["kind"] in ("damage", "death") and t[j]["t"] == a["t"]:
        if t[j]["kind"] == "damage" and t[j]["source"] == "feather":
            hits.append({x: t[j][x] for x in ("raw", "post", "hp_after", "durability") if x in t[j]})
        j += 1
    end = next(e for e in t[k:] if e["kind"] == "ability_state" and e.get("unit") == a["unit"])
    return {"t": a["t"], "caster": a["unit"], "target": a["target"], "per_hit": a["per_hit"],
            "armor_before": a["armor_before"], "armor_after": end["armor_after"],
            "feathers_landed": end["feathers_landed"], "first_hits": hits[:3]}


def collect_distinct() -> dict[str, Any]:
    """The eight-distinct probes from both seats (and with the unit list reversed) against both eight-unit boards,
    then Xayah's own fights on the seven-distinct board under both board profiles."""
    probes = {}
    for n in DISTINCT_PROBES:
        b = load(n)
        rev = dict(b, units=list(reversed(b["units"])))
        seats = {opp: {"blue": _gate(fight(b, load(opp), seed=SEEDS[0])),
                       "red": _gate(fight(load(opp), b, seed=SEEDS[0])),
                       "blue_units_reversed": _gate(fight(rev, load(opp), seed=SEEDS[0]))} for opp in EIGHT}
        probes[n] = {"level": b["level"], "distinct": len({u["champion"] for u in b["units"]}),
                     "units": len(b["units"]), "seats": seats, "traits": V.recorded_traits(b, PROFILE)}
    xb = XAYAH_BOARD
    pairs = {**{f"xayah_blue_vs_{o}": (xb, o) for o in EIGHT}, **{f"{o}_blue_vs_xayah": (o, xb) for o in EIGHT}}
    results = {p: {k: matchup(a, c, p) for k, (a, c) in pairs.items()} for p in (PROFILE, CHECKED)}
    first = fight(load(xb), load(EIGHT[0]), seed=SEEDS[0], trace=True)
    overlay = V._snapshot()["docs"][BOARD_OVERLAY]["units"]
    return {"probes": probes, "xayah_board": V.comp(load(xb), PROFILE),
            "xayah_pairs": {k: list(v) for k, v in pairs.items()},
            "xayah_results": results,
            "xayah_aggregates": {p: {k: aggregate(rows) for k, rows in r.items()} for p, r in results.items()},
            "xayah_refusals": {p: {k: sorted({r["unsupported"] for r in rows if r["unsupported"]})
                                   for k, rows in r.items()} for p, r in results.items()},
            "xayah_replay": {"seed": SEEDS[0], "blue": xb, "red": EIGHT[0], "outcome": first["outcome"],
                             "duration": first["duration"], "digest": digest(first), "cast": _xayah_cast(first)},
            "records": {u: {"stats": {k: {"value": v["value"], "status": v["status"]} for k, v in r["stats"].items()},
                            "traits": r["traits"]["value"], "role": r["role"]["value"],
                            "ability": r["ability"]["name"], "ability_status": r["ability"]["status"],
                            "ability_fields": {k: v["status"] for k, v in r["ability"]["fields"].items()}}
                        for u, r in overlay.items()}}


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
    t = d["totals"]["checkpoint_1"]["all"]
    L += ["", "## Results", "", f"Primary records: {t['fights']} fights; {t['resolved']} resolved by elimination (blue "
          f"{t['blue']}, red {t['red']}, draw {t['draw']}), {t['timeout']} timeouts, {t['assumption_dependent']} "
          f"assumption-dependent, {t['refused']} refused.", "",
          "| Profile | Matchup | Outcomes (64 seeds) | Mean duration | Sensitivity |", "|---|---|---|---:|---|"]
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
        if n == DISTINCT:
            dt = e["distinct_traits"]
            traits = (", ".join(f"{t['name']} {t['tier']}" for t in dt["active"]) + " (recorded members); refused: "
                      + ", ".join(f"`{x['entity']} {x['field']}`" for x in dt["refused"]) + "; membership incomplete: "
                      + (", ".join(m["champion"] for m in dt["membership_incomplete"]) or "none"))
        ref = f"`{c['unsupported']['entity']} {c['unsupported']['field']}`" if c["unsupported"] else "-"
        L.append(f"| {n} | {a['level']} | {len(c['coordinates'])} | {distinct} | {a['unit_gold']} | {_j(a['stars'])} | "
                 f"{a['belts']} | {traits} | {ref} | `{c['sha256'][:16]}…` |")
    names = {"X_blue": f"{X} (blue) vs {Y}", "Y_blue": f"{Y} (blue) vs {X}", "X_mirror": f"{X} mirror",
             "Y_mirror": f"{Y} mirror"}
    t = e["totals"]
    a = t["all"]
    L += ["", f"Primary records: {a['fights']} fights ({t['profiles']} profiles x {t['pairings']} pairings x "
          f"{t['seeds']} seeds): {a['resolved']} resolved by elimination (blue {a['blue']}, red {a['red']}, draw "
          f"{a['draw']}), {a['timeout']} timeouts, {a['assumption_dependent']} assumption-dependent, {a['refused']} "
          "refused. The eight-distinct probe below adds one refusal, counted separately.", "",
          "| Profile | Matchup | Fights | Blue | Red | Draw | Timeout | Assumption-dependent | Refused | Mean duration | Sensitivity |",
          "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|"]
    for p, res in e["results"].items():
        for k, rows in res.items():
            sens: dict[str, int] = {}
            for r in rows:
                if r["sensitivity"]:
                    sens[r["sensitivity"]] = sens.get(r["sensitivity"], 0) + 1
            g = e["aggregates"][p][k]
            mean = round(sum(r["duration"] for r in rows) / len(rows), 2)
            L.append(f"| `{p}` | {names[k]} | {g['fights']} | {g['blue']} | {g['red']} | {g['draw']} | {g['timeout']} | "
                     f"{g['assumption_dependent']} | {g['refused']} | {mean} | {_j(sens) if sens else '-'} |")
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
    dt = e["distinct_traits"]
    L += ["", f"Traits of `{DISTINCT}` as far as membership is recorded: counts {_j(dt['counts'])}; would run "
          + (", ".join(f"{t['name']} {t['tier']}" for t in dt["active"]) or "none") + "; refused "
          + ", ".join(f"`{x['entity']} {x['field']}`" for x in dt["refused"]) + ". Incomplete membership: "
          + ("; ".join(f"{m['champion']} (known: {', '.join(m['known_traits']) or 'none'})"
                       for m in dt["membership_incomplete"]) or "none (every fielded champion has a unit record)")
          + ".", "", "What a missing combat record must carry before the champion can be fielded:", "",
          "| Field | Required source |", "|---|---|"]
    for r in e["record_requirements"]:
        L.append(f"| {r['field']} | {r['source']} |")
    L += render_distinct(e["distinct"])
    ran = e["effects_ran"]
    L += ["", "### Where each mechanic of the eight-unit fight comes from", "",
          f"Pointers resolve in the snapshot's copy of each file. *Ran* counts the `{ran['profile']}` primary fights "
          f"(of {sum(len(rs) for rs in e['results'][ran['profile']].values())}) in which the effect occurred.", "",
          "| Mechanic | Pointer | Value | Status | Evidence | Ran |", "|---|---|---|---|---|---:|"]
    for m in e["mechanics_sources"]:
        val = json.dumps(m["value"], ensure_ascii=False)
        val = val if len(val) <= 60 else val[:57] + "..."
        extra = "; ".join(x for x in (m.get("origin"), m.get("note")) if x)
        st = m["status"] + (f" ({extra})" if extra else "")
        L.append(f"| {m['mechanic']} | `{m['file']}#{m['pointer']}` | `{val.replace('|', '/')}` | {st.replace('|', '/')} | "
                 f"{'`' + m['evidence'] + '`' if m['evidence'] else '-'} | {'-' if m['ran'] is None else m['ran']} |")
    L.append("")
    return L


def render_distinct(d: dict[str, Any]) -> list[str]:
    X = EIGHT[0]
    L = ["", "### Eight distinct champions: which gate each board reaches", "",
         f"Seed {SEEDS[0]}, `{PROFILE}`. Each probe is fought from both seats against both eight-unit boards, and once "
         "more with its unit list reversed. A refusal is reported at its first blocker; every error follows.", "",
         "| Board | Distinct IDs | Against | Seat | Outcome | Stage | First blocker | All errors |",
         "|---|---:|---|---|---|---|---|---|"]
    for n, pr in d["probes"].items():
        for opp, seats in pr["seats"].items():
            for seat, g in seats.items():
                first = f"`{g['first']['entity']} {g['first']['field']}`" if g["first"] else "-"
                errs = ", ".join(f"`{x['entity']} {x['field']}`" for x in g["errors"]) or "-"
                L.append(f"| {n} | {pr['distinct']} | {opp} | {seat.replace('_', ' ')} | {g['outcome']} | "
                         f"{g['stage'] or '-'} | {first} | {errs} |")
    L += ["", "`eight_distinct` keeps Syndra and Elise. `eight_distinct_xayah` replaces Syndra (no source defines the "
          "'behind' her bounce needs) with Xayah. Elise keeps her slot because no other champion has complete 19.1 "
          "evidence. Both boards stop at Elise's first undefined ability field. After it, the replacement board's only "
          "remaining blocker is the trait tier Ionic Spark 3 (Annie, Yunara and Elise). The eight-distinct checkpoint "
          "stays open: no legal level-8 board of eight distinct champion IDs resolves under the bundled evidence.", "",
          "Champion records added for this checkpoint (`" + BOARD_OVERLAY + "`):", "",
          "| Champion | Traits | Role | Stats (value, status) | Ability | Ability fields |", "|---|---|---|---|---|---|"]
    for u, r in d["records"].items():
        st = ", ".join(f"{k} {v['value']} ({v['status']})" for k, v in r["stats"].items())
        fl = ", ".join(f"{k}: {v}" for k, v in r["ability_fields"].items())
        L.append(f"| {u} | {', '.join(r['traits'])} | {r['role']} | {st} | {r['ability']} ({r['ability_status']}) | {fl} |")
    c = d["xayah_replay"]["cast"]
    rp = d["xayah_replay"]
    L += ["", f"Xayah through the real loader, roster check and fight path, on `{XAYAH_BOARD}` (level 7, seven distinct "
          "IDs, so it is not an eight-distinct result):", "",
          "| Profile | Matchup | Fights | Blue | Red | Draw | Timeout | Assumption-dependent | Refused | Refusal fields |",
          "|---|---|---:|---:|---:|---:|---:|---:|---:|---|"]
    for p, res in d["xayah_aggregates"].items():
        for k, g in res.items():
            a, b = d["xayah_pairs"][k]
            ref = ", ".join(f"`{x}`" for x in d["xayah_refusals"][p][k]) or "-"
            L.append(f"| `{p}` | {a} (blue) vs {b} | {g['fights']} | {g['blue']} | {g['red']} | {g['draw']} | "
                     f"{g['timeout']} | {g['assumption_dependent']} | {g['refused']} | {ref} |")
    L += ["", f"Replay: seed {rp['seed']}, {rp['blue']} (blue) vs {rp['red']}: {rp['outcome']} at {rp['duration']} s, "
          f"digest `{rp['digest']}`. Xayah's first cast (t = {c['t']}) targets {c['target']}: {c['feathers_landed']} "
          f"feathers land at {c['per_hit']} raw each (23% x AD + 3 x AP/100), Armor {c['armor_before']} -> "
          f"{c['armor_after']} (one point per feather that leaves the target alive). First hits: "
          + "; ".join(f"raw {h['raw']}, post {h['post']}, HP after {h['hp_after']}" for h in c["first_hits"]) + ".",
          "", "`ability.armor_floor` is a refusal, not a choice: no source says whether Armor can fall below 0, so a "
          "fight in which a feather would take a unit below 0 ends `unsupported` at that event."]
    return L


@V.operation
def write(out: Path = OUT) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    d = collect()
    p = out / "results.json"
    p.write_text(json.dumps(d, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    md = out / "report.md"
    md.write_text(render(d), encoding="utf-8")
    from . import full_board_trials  # the controlled trials share this operation's snapshot and boards
    return [p, md, *full_board_trials.write(out)]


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
