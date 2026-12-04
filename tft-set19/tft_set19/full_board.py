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
# Gnar (review of 9f3c1e0) takes Elise's slot: his record is complete on the build card, wiki and OP.GG, and his
# Pentakill/Trickshot add no tier. The profiles that cite evidence still refuse at his first rock; the gnar-x profiles
# state the rock's hidden mechanics as assumptions (experimental, not evidence). Kennen is the alternative assessed.
GNAR_BOARD = "eight_distinct_gnar"
KENNEN_BOARD = "eight_distinct_kennen"
GNAR_X = "flex-v2-board-gnar-x"
GNAR_X_CHECKED = "flex-v2-board-gnar-x-checked"
GNAR_PROFILES = ("flex-v2-board", "flex-v2-board-checked", GNAR_X, GNAR_X_CHECKED)
DISTINCT_PROBES = (DISTINCT, "eight_distinct_xayah", GNAR_BOARD, KENNEN_BOARD)
XAYAH_BOARD = "seven_distinct_xayah"
BOARD_OVERLAY = "combatdata/set19_units_board_v3.json"
BUDGET = {"level": 8, "unit_gold_ceiling": 20, "stars": {"1": 6, "2": 2, "3": 0}, "belts": 2,
          "note": "matched budget for comp ranking: the same player level, unit-gold ceiling, star counts and item "
                  "allowance (Giant's Belt is the only modelled item). The six_front_wall (23 gold, level 6) vs "
                  "seven_corner_stack (13 gold, level 7) matchup is not budget-matched and stays a replay benchmark."}


# What a champion's combat record must carry before it can be fielded, field by field as the loader
# (``combat.data.load_units``) and the engine read it, with the source that supplies it. ``read_as`` names the
# record key; ``engine`` says what reads it. Elise's, Xayah's and Gnar's records (combatdata/set19_units_board_v3.json)
# follow it, from the build-labelled cards (tft.ninja, "Source: Game files (patch 19.1, build 19.1.0.6056524)"),
# the pinned wiki revision and an OP.GG fetch (research/combat-19.1/eight_distinct_extract.json). Several of these
# sites may render the same underlying game data, so two of them agreeing is not two independent observations; the
# records name each source's lineage. Crit chance and crit damage are global rules (combatdata/set19_rules.json),
# not unit fields, and 2/3-star HP and AD come from the global star multipliers there.
RECORD_REQUIREMENTS = [
    {"field": "name, cost", "read_as": ["name", "cost"], "engine": "labels; unit gold for the board budget",
     "source": "the build card (cost) and Data Dragon (research/riot-16.23.1/tft-champion.json)"},
    {"field": "traits (complete list)", "read_as": ["traits.value"], "engine": "trait counts and breakpoints",
     "source": "the build card, the wiki and OP.GG agreeing"},
    {"field": "role", "read_as": ["role.value"],
     "engine": "role category (last word): mana per attack, mana from damage taken, caster regeneration, targeting "
               "tie-break",
     "source": "the build card (OP.GG's record carries no role)"},
    {"field": "stats: hp, ad, attack_speed, armor, mr, range, mana_start, mana_max (1-star)",
     "read_as": [f"stats.{k}.value" for k in ("hp", "ad", "attack_speed", "armor", "mr", "range", "mana_start",
                                               "mana_max")],
     "engine": "the fighter's base stats; HP and AD scale by the global star multipliers",
     "source": "the build card, checked against the wiki or OP.GG (OP.GG has no attack damage)"},
    {"field": "stats: status and alternatives", "read_as": ["stats.<k>.status", "stats.<k>.alternatives"],
     "engine": "reported with each fight's inputs; a value with no source is a roster refusal",
     "source": "this record's own comparison of the sources"},
    {"field": "ability: kind, name, params", "read_as": ["ability.kind", "ability.name", "ability.params"],
     "engine": "the implementation and every numeric parameter per star it reads",
     "source": "the build card's ability text and values, checked against a second source; an unresolved behaviour "
               "is recorded as missing and refused at the point a fight needs it, never invented"},
    {"field": "ability: fields (per-field status)", "read_as": [],
     "engine": "not read by the engine: the evidence behind each parameter and each refusal "
               "(mechanics_sources points at it)",
     "source": "as above, one status per field (per star where the stars differ)"},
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
PARAM_FIELDS = {"DA_Xayah19": {"feathers": "feathers", "feather_ad": "feather_damage", "feather_ap": "feather_damage",
                              "armor_per_feather": "armor_reduction"},
                "DA_Elise19": {"spider_form_health": "spider_form_health", "web_damage": "web_damage",
                               "heal": "subsequent_heal", "stun_seconds": "stun"},
                "DA_Annie19": {"shield": "shield", "duration": "shield_duration", "cone_damage": "cone_damage",
                               "cone_length_hexes": "cone_shape", "cone_radius_hexes": "cone_shape", "burn_fraction": "burn",
                               "burn_seconds": "burn", "wound_fraction": "wound", "wound_seconds": "wound",
                               "wound_status": "wound"},
                "DA_Yunara19": {"orb_ad": "orb_damage", "orb_ap": "orb_damage"}}
# Parameter-level statuses the records state only in prose: (status, evidence pointer within the same file).
PARAM_NOTES = {("DA_Taric19", "ally_radius_hexes"): ("assumption", "/units/DA_Taric19/ability/interpretation/0")}


# The key a mechanics row points at inside an ability field, first match wins.
FIELD_KEYS = ("choice", "value", "text", "missing")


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
                if fields[fld].get("per_star"):
                    st = "per star: " + ", ".join(f"{x['star']}-star {x['status']}" for x in fields[fld]["per_star"])
            else:
                st, evidence = ab.get("status"), f"{f}#{_ptr('units', c, 'ability', 'status')}"
            row(f"{c} {ab['name']}: {k}", f, _ptr("units", c, "ability", "params", k), st, evidence=evidence,
                ran_n=_ran(c, k, ran))
        for fld, e in fields.items():
            if fld in set(PARAM_FIELDS.get(c, {}).values()) and "choice" not in e:
                continue  # already listed through its parameters
            # The field's value where it has one; a missing field points at what is missing, a text field at its
            # text: every row resolves in the source document, refused fields included.
            key = next((k for k in FIELD_KEYS if k in e), None)
            note = None
            if e.get("alternatives"):
                note = f"alternatives {json.dumps(V._thaw(e['alternatives']))}"
            if e.get("refusal"):
                note = ((note + "; ") if note else "") + f"refused as {e['refusal']}"
            row(f"{c} {ab['name']}: {fld}", f, _ptr("units", c, "ability", "fields", fld, *([key] if key else [])),
                e["status"], evidence=f"{f}#{_ptr('units', c, 'ability', 'fields', fld)}",
                ran_n=_ran(c, f"fields.{fld}", ran), note=note)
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
    if o["assumption_check"] is not None:
        out["variant_replays"] = len(o["assumption_check"]["variants"])
    res = assumption_resolution(o)
    if res is not None:
        out["assumption"] = res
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


def assumption_summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Primary fights and their assumption-dependent labels split by cause, kept apart from the variant replays
    behind them (each checked fight replays every alternative setting once)."""
    ad = [r for r in rows if r["outcome"] == "assumption_dependent"]
    unfinished: dict[str, int] = {}
    for r in ad:
        for u in r["assumption"]["unfinished"]:
            k = f"refused {u['field']}" if u["outcome"] == "unsupported" else u["outcome"]
            unfinished[k] = unfinished.get(k, 0) + 1
    return {"primary_fights": len(rows), "primary_refused": sum(r["outcome"] == "unsupported" for r in rows),
            "primary_timeouts": sum(r["outcome"] == "unresolved" for r in rows),
            "assumption_dependent": len(ad),
            **{c: sum(r["assumption"]["class"] == c for r in ad) for c in ("winner_change", "incomplete", "mixed")},
            "variant_replays": sum(r.get("variant_replays", 0) for r in rows),
            "unfinished_variants_in_assumption_dependent": dict(sorted(unfinished.items())),
            "seeds": {c: [r["seed"] for r in ad if r["assumption"]["class"] == c]
                      for c in ("winner_change", "incomplete", "mixed")}}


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
            "assumption": {k: assumption_summary(rows) for k, rows in results[CHECKED].items()},
            "replay": {"seed": SEEDS[0], "digest": digest(first), "outcome": first["outcome"],
                       "duration": first["duration"], "mechanics": _mechanics(first)},
            "distinct_refusal": {k: refusal[k] for k in ("outcome", "end_reason", "unsupported", "blue", "red", "seed",
                                                         "profile_sha256")},
            "distinct_counts": _counts([refusal]),
            "distinct_traits": V.recorded_traits(load(DISTINCT), PROFILE),
            "next_missing_evidence": nxt,
            "distinct": collect_distinct(),
            "gnar": collect_gnar(),
            "record_requirements": RECORD_REQUIREMENTS,
            "mechanics_sources": mechanics_sources(EIGHT, ran=ran)}


def _gate(o: dict[str, Any]) -> dict[str, Any]:
    """Which gate one fight reached: its outcome, the stage and first blocker of a refusal, and every error."""
    u = o["unsupported"]
    return {"outcome": o["outcome"], "duration": o["duration"], "stage": u["stage"] if u else None,
            "first": {"entity": u["entity"], "field": u["field"]} if u else None,
            "errors": [{"entity": e["entity"], "field": e["field"], "team": e.get("team")} for e in u["errors"]]
            if u else []}


XAYAH_ABILITY = "Feathers Flying Like Leaves on the Wind"


def xayah_cast(traced: dict[str, Any], n: int = 0) -> dict[str, Any] | None:
    """Xayah's ``n``-th cast in a traced fight, from the events attributable to it: the cast_resolve that names her
    ability (so a custom slot label is found as well as the default one), her ``ability`` record, then only the
    feather damage events from that caster to that target and the target's death, up to her ``ability_state``.
    Other units' events at the same instant (mana gains, deaths elsewhere) are skipped, not treated as the end of the
    cast. A cast cut off by a refusal ends without an ``ability_state``: the partial trace is returned with
    ``status`` ``interrupted`` and the refusal. ``None`` when Xayah never casts."""
    t = traced["trace"]
    starts = [i for i, e in enumerate(t) if e["kind"] == "cast_resolve" and e.get("ability") == XAYAH_ABILITY]
    if len(starts) <= n:
        return None
    k = starts[n]
    caster = t[k]["unit"]
    out: dict[str, Any] = {"t": t[k]["t"], "caster": caster, "target": None, "per_hit": None, "armor_before": None,
                           "armor_after": None, "feathers_landed": 0, "hits": [], "target_died": False,
                           "status": "interrupted", "refusal": None}
    j = k + 1
    while j < len(t):
        e = t[j]
        if e["kind"] == "unsupported":
            out["refusal"] = {x: e.get(x) for x in ("t", "entity", "field", "reason")}
            break
        if e.get("unit") == caster and e["kind"] == "ability" and out["target"] is None:
            out.update(target=e["target"], per_hit=e["per_hit"], armor_before=e["armor_before"])
        elif e.get("unit") == caster and e["kind"] == "ability_state":
            out.update(armor_after=e["armor_after"], feathers_landed=e["feathers_landed"], status="complete")
            break
        elif e["kind"] == "damage" and e.get("unit") == caster and e.get("source") == "feather" \
                and e.get("target_unit") == out["target"]:
            out["hits"].append({x: e[x] for x in ("raw", "post", "absorbed", "hp_after", "durability") if x in e})
        elif e["kind"] == "death" and out["target"] is not None and e.get("unit") == out["target"]:
            out["target_died"] = True
        j += 1
    if out["status"] == "interrupted":
        out["feathers_landed"] = len(out["hits"])
    out["first_hits"] = out["hits"][:3]
    return out


def _xayah_cast(traced: dict[str, Any]) -> dict[str, Any] | None:
    return xayah_cast(traced, 0)


def setting_id(changed: dict[str, Any]) -> str:
    """A checked setting's identity: the exact engine field/value combination (``repr`` of each value), or
    ``baseline`` for the profile's own values."""
    if not changed:
        return "baseline"
    return " + ".join(f"{V.ENGINE_FIELDS[p][0]}={v!r}" if isinstance(v, float) else f"{V.ENGINE_FIELDS[p][0]}={v}"
                      for p, v in changed.items())


FINISHED = ("blue", "red", "draw")


def assumption_resolution(o: dict[str, Any]) -> dict[str, Any] | None:
    """Why an ``assumption_dependent`` fight is one, from its record: each setting (the baseline run and every
    alternative the engine replayed) with its outcome and any structured refusal, then a class:

    * ``winner_change``: every setting finishes (win, loss or draw by elimination) and two give different results;
    * ``incomplete``: the settings that finish agree on one result, and at least one setting does not finish
      (a refusal or a timeout), so the label says only that some setting cannot complete;
    * ``mixed``: finishing settings disagree and some other setting does not finish.

    ``None`` for any other outcome."""
    if o["outcome"] != "assumption_dependent":
        return None
    ac = o["assumption_check"]
    settings = [{"setting": "baseline", "changed": {}, "outcome": o["profile_outcome"], "end_reason": o["end_reason"],
                 "unsupported": None}]
    settings += [{"setting": setting_id(v["changed"]), "changed": v["changed"], "outcome": v["outcome"],
                  "end_reason": v["end_reason"], "unsupported": v["unsupported"]} for v in ac["variants"]]
    done = sorted({x["outcome"] for x in settings if x["outcome"] in FINISHED})
    unfinished = [x for x in settings if x["outcome"] not in FINISHED]
    cls = ("winner_change" if len(done) > 1 and not unfinished else "mixed" if len(done) > 1 else "incomplete")
    return {"class": cls, "finished_results": done,
            "unfinished": [{"setting": x["setting"], "outcome": x["outcome"],
                            "field": (x["unsupported"] or {}).get("field")} for x in unfinished],
            "settings": settings}


# Hand-checkable first casts: lethal (the target dies on the third feather), complete with another unit's mana events
# interleaved between the feathers, and interrupted by the Armor-floor refusal before Xayah's ability_state.
XAYAH_CAST_CASES = (("lethal", XAYAH_BOARD, EIGHT[0], 950000), ("complete", EIGHT[0], XAYAH_BOARD, 950000),
                    ("interrupted", EIGHT[1], XAYAH_BOARD, 950016))


def _cast_case(label: str, blue: str, red: str, seed: int) -> dict[str, Any]:
    o = fight(load(blue), load(red), seed=seed, trace=True)
    c = xayah_cast(o)
    return {"case": label, "blue": blue, "red": red, "seed": seed, "outcome": o["outcome"], "digest": digest(o),
            "cast": {k: v for k, v in c.items() if k != "hits"}, "hits": len(c["hits"])}


def gnar_trace(traced: dict[str, Any], rocks: int = 2) -> list[dict[str, Any]]:
    """Gnar's attacks in a traced fight, up to and including the attack after his ``rocks``-th rock: time, count,
    target, crit flag, raw and post-mitigation damage, and the Attack Speed each rock leaves. Only Gnar logs an
    ``attack_count``; his damage event follows his attack event."""
    t = traced["trace"]
    out: list[dict[str, Any]] = []
    seen = 0
    for i, e in enumerate(t):
        if e["kind"] == "attack" and "attack_count" in e:
            dmg = next((x for x in t[i + 1:] if x["kind"] == "damage" and x.get("unit") == e["unit"]
                        and x["t"] == e["t"]), None)
            out.append({"t": e["t"], "unit": e["unit"], "attack": e["attack_count"], "rock": bool(e.get("rock")),
                        "target": e["target"], "crit": e["crit"], "raw": dmg and dmg["raw"], "post": dmg and dmg["post"],
                        "source": dmg and dmg["source"]})
            if seen == rocks:
                break
            seen += bool(e.get("rock"))
        elif e["kind"] == "ability_state" and e.get("detail") == "rock grants Attack Speed" and out:
            out[-1]["attack_speed_after"] = e["attack_speed"]
        elif e["kind"] == "unsupported" and out:
            out.append({"t": e["t"], "refusal": {k: e[k] for k in ("entity", "field", "reason")}})
            break
    return out


def collect_gnar() -> dict[str, Any]:
    """The eight-distinct Gnar board from both seats against both eight-unit boards on every seed, under the two
    evidence profiles and the two experimental gnar-x profiles; the gate the evidence profiles reach; a replay with
    two rocks."""
    g = GNAR_BOARD
    pairs = {**{f"gnar_blue_vs_{o}": (g, o) for o in EIGHT}, **{f"{o}_blue_vs_gnar": (o, g) for o in EIGHT}}
    results = {p: {k: matchup(a, c, p, effects=True) for k, (a, c) in pairs.items()} for p in GNAR_PROFILES}
    first = fight(load(g), load(EIGHT[0]), seed=SEEDS[0], trace=True)
    gate = {"seed": SEEDS[0], "outcome": first["outcome"], "unsupported": first["unsupported"],
            "duration": first["duration"], "gnar_attacks": gnar_trace(first)}
    rp = next(sd for sd in SEEDS if _gnar_replay_ok(sd))
    rec = fight(load(g), load(EIGHT[0]), seed=rp, profile_name=GNAR_X, trace=True)
    b = load(g)
    return {"board": V.comp(b, PROFILE), "distinct": len({u["champion"] for u in b["units"]}),
            "traits": V.recorded_traits(b, PROFILE), "pairs": {k: list(v) for k, v in pairs.items()},
            "profiles": {p: {"sha256": V.profile(p)["sha256"], "evidence": p in (PROFILE, CHECKED)}
                         for p in GNAR_PROFILES},
            "results": results,
            "aggregates": {p: {k: aggregate(rows) for k, rows in r.items()} for p, r in results.items()},
            "refusals": {p: {k: _count_fields(rows) for k, rows in r.items()} for p, r in results.items()},
            "assumption": {p: {k: assumption_summary(rows) for k, rows in r.items()} for p, r in results.items()
                           if V.profile(p).get("assumption_check")},
            "rockless_resolved": {p: {k: [r["seed"] for r in rows if r["outcome"] in FINISHED
                                          and not (r.get("effects") or {}).get("damage:rock")]
                                      for k, rows in r.items()} for p, r in results.items()},
            "evidence_gate": gate,
            "replay": {"seed": rp, "blue": g, "red": EIGHT[0], "profile": GNAR_X, "outcome": rec["outcome"],
                       "duration": rec["duration"], "digest": digest(rec), "distinct": 8,
                       "command": f"python -m tft_set19.full_board fight examples/full_board/boards/{g}.json "
                                  f"examples/full_board/boards/{EIGHT[0]}.json --seed {rp} --profile {GNAR_X} --gnar",
                       "gnar_attacks": gnar_trace(rec), "rocks": sum(e["kind"] == "damage" and e["source"] == "rock"
                                                                     for e in rec["trace"])},
            "mechanics_sources": mechanics_sources((g,), GNAR_X)}


def _gnar_replay_ok(seed: int) -> bool:
    rec = fight(load(GNAR_BOARD), load(EIGHT[0]), seed=seed, profile_name=GNAR_X, trace=True)
    return rec["outcome"] in FINISHED and sum(e["kind"] == "damage" and e["source"] == "rock" for e in rec["trace"]) >= 2


def _count_fields(rows: list[dict[str, Any]]) -> dict[str, int]:
    out: dict[str, int] = {}
    for r in rows:
        if r["unsupported"]:
            out[r["unsupported"]] = out.get(r["unsupported"], 0) + 1
    return dict(sorted(out.items()))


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
            "xayah_assumption": {p: {k: assumption_summary(rows) for k, rows in r.items()} for p, r in results.items()},
            "mechanics_sources": {n: mechanics_sources((n,)) for n in (XAYAH_BOARD, *DISTINCT_PROBES)},
            "xayah_replay": {"seed": SEEDS[0], "blue": xb, "red": EIGHT[0], "outcome": first["outcome"],
                             "duration": first["duration"], "digest": digest(first), "cast": _xayah_cast(first)},
            "xayah_casts": [_cast_case(*c) for c in XAYAH_CAST_CASES],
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
    L += render_gnar(e["gnar"])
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
          "remaining blocker is the trait tier Ionic Spark 3 (Annie, Yunara and Elise). `eight_distinct_gnar` puts "
          "Gnar in Elise's slot: it passes the roster and stops in combat at his first rock (see below). "
          "`eight_distinct_kennen` stops at the roster. The eight-distinct checkpoint stays open under the evidence "
          "profiles: no legal level-8 board of eight distinct champion IDs resolves under the bundled evidence.", "",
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
    L += ["", f"Assumption-dependent labels under `{CHECKED}`, by cause. *Winner change*: every setting finishes and two "
          "give different results. *Incomplete*: the settings that finish agree and at least one setting cannot "
          "finish (a refusal or timeout), so the label means only that. *Mixed*: both. Primary fights and the "
          "variant replays behind them are counted apart.", "",
          "| Matchup | Primary fights | Assumption-dependent | Winner change | Incomplete | Mixed | Variant replays | "
          "Unfinished alternatives | Incomplete seeds |", "|---|---:|---:|---:|---:|---:|---:|---|---|"]
    for k, g in d["xayah_assumption"][CHECKED].items():
        a, b = d["xayah_pairs"][k]
        un = ", ".join(f"{n} × {x}" for x, n in g["unfinished_variants_in_assumption_dependent"].items()) or "-"
        sd = ", ".join(str(x) for x in g["seeds"]["incomplete"]) or "-"
        L.append(f"| {a} (blue) vs {b} | {g['primary_fights']} | {g['assumption_dependent']} | {g['winner_change']} | "
                 f"{g['incomplete']} | {g['mixed']} | {g['variant_replays']} | {un} | {sd} |")
    L += ["", f"Replay: seed {rp['seed']}, {rp['blue']} (blue) vs {rp['red']}: {rp['outcome']} at {rp['duration']} s, "
          f"digest `{rp['digest']}`. Xayah's first cast (t = {c['t']}) targets {c['target']}: {c['feathers_landed']} "
          f"feathers land at {c['per_hit']} raw each (23% x AD + 3 x AP/100), Armor {c['armor_before']} -> "
          f"{c['armor_after']} (one point per feather that leaves the target alive). First hits: "
          + "; ".join(f"raw {h['raw']}, post {h['post']}, HP after {h['hp_after']}" for h in c["first_hits"]) + ".",
          "", "First casts by case (only events attributable to Xayah, her target and that cast; a cast cut off by a "
          "refusal is shown up to the refusal):", "",
          "| Case | Fight (seed) | Target | Per feather | Feathers landed | Armor | Target died | Status | Refusal |",
          "|---|---|---|---:|---:|---|---|---|---|"]
    for x in d["xayah_casts"]:
        cc = x["cast"]
        ref = f"`{cc['refusal']['field']}` at {cc['refusal']['t']} s" if cc["refusal"] else "-"
        L.append(f"| {x['case']} | {x['blue']} (blue) vs {x['red']} ({x['seed']}) | {cc['target']} | {cc['per_hit']} | "
                 f"{cc['feathers_landed']} | {cc['armor_before']} -> {cc['armor_after'] if cc['armor_after'] is not None else 'n/a'} | "
                 f"{cc['target_died']} | {cc['status']} | {ref} |")
    L += ["", "`ability.armor_floor` is a refusal, not a choice: no source says whether Armor can fall below 0. A "
          "feather whose cut would pass 0 leaves Armor at 0 with the rest pending, and the fight ends `unsupported` "
          "at the next hit that reads that unit's Armor (the first event the rule decides). `tft_set19.xayah_floor` "
          "replays the opt-in alternatives (cap at 0; League's negative-Armor formula) as experiments only."]
    return L


def render_gnar(g: dict[str, Any]) -> list[str]:
    gate, rp = g["evidence_gate"], g["replay"]
    u = gate["unsupported"]
    L = ["", "### Gnar as the eighth champion", "",
         f"`{GNAR_BOARD}`: level 8, {g['distinct']} distinct champion IDs (the seven-distinct Xayah roster with Gnar in "
         "Elise's slot, r1c5). Active traits: " + ", ".join(f"{t['name']} {t['tier']}" for t in g["traits"]["active"])
         + ". Gnar's record (`" + BOARD_OVERLAY + "`) agrees across the build card, wiki and OP.GG on every stat, "
         "trait and the passive's values; per field:", "",
         "| Field | Status | Value or what is missing |", "|---|---|---|"]
    fields = V._snapshot()["docs"][BOARD_OVERLAY]["units"]["DA_Gnar19"]["ability"]["fields"]
    for k, f in fields.items():
        val = f.get("value", f.get("missing"))
        L.append(f"| {k} | {f['status']} | {json.dumps(V._thaw(val), ensure_ascii=False) if not isinstance(val, str) else val} |")
    L += ["", f"**Evidence gate.** Under `{PROFILE}` (seed {gate['seed']}, vs {EIGHT[0]}) the fight reaches combat and "
          f"stops at Gnar's first rock: `{u['entity']} {u['field']}` at {gate['duration']} s, after his attacks "
          + ", ".join(f"{a['attack']} at {a['t']} s" for a in gate["gnar_attacks"] if "attack" in a)
          + ". The first missing mechanic is whether the rock can critically strike; how its Attack Speed stacks and "
          "when it applies is the next. No evidence profile resolves a fight in which Gnar throws a rock.", "",
          "Every seed, both seats, both eight-unit opponents. *gnar-x* profiles are experimental (the rock never crits; "
          "its Attack Speed stacks and applies at once); their results do not close the evidence milestone.", "",
          "| Profile | Matchup | Fights | Blue | Red | Draw | Timeout | Assumption-dependent | Refused | Refusal fields | "
          "Resolved without a rock |", "|---|---|---:|---:|---:|---:|---:|---:|---:|---|---|"]
    for p, res in g["aggregates"].items():
        for k, a in res.items():
            x, y = g["pairs"][k]
            ref = ", ".join(f"{n} × `{f}`" for f, n in g["refusals"][p][k].items()) or "-"
            rl = g["rockless_resolved"][p][k]
            L.append(f"| `{p}`{' (experimental)' if not g['profiles'][p]['evidence'] else ''} | {x} (blue) vs {y} | "
                     f"{a['fights']} | {a['blue']} | {a['red']} | {a['draw']} | {a['timeout']} | "
                     f"{a['assumption_dependent']} | {a['refused']} | {ref} | {len(rl)} |")
    L += ["", "Assumption-dependent labels by cause under the checked profiles (winner change / incomplete / mixed; "
          "alternatives that cannot finish; primary fights and variant replays apart):", "",
          "| Profile | Matchup | Primary | Refused | Timeouts | Assumption-dependent | Winner change | Incomplete | Mixed | "
          "Variant replays | Unfinished alternatives |", "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|"]
    for p, res in g["assumption"].items():
        for k, a in res.items():
            x, y = g["pairs"][k]
            un = ", ".join(f"{n} × {f}" for f, n in a["unfinished_variants_in_assumption_dependent"].items()) or "-"
            L.append(f"| `{p}` | {x} (blue) vs {y} | {a['primary_fights']} | {a['primary_refused']} | "
                     f"{a['primary_timeouts']} | {a['assumption_dependent']} | {a['winner_change']} | {a['incomplete']} | "
                     f"{a['mixed']} | {a['variant_replays']} | {un} |")
    L += ["", f"**Replay** (experimental `{rp['profile']}`; eight distinct champions vs {rp['red']}): seed {rp['seed']}, "
          f"{rp['outcome']} at {rp['duration']} s, {rp['rocks']} rocks, digest `{rp['digest']}`. Command:", "",
          f"    {rp['command']}", "",
          "Gnar's attacks to the attack after his second rock (1-star: 40 AD, 0.7 attacks/s; a rock deals 1.2 x 40 = 48 "
          "raw and adds 0.09 x AP/100 x 0.7 Attack Speed, 0.07056 here because Arcanist 2 gives him 112 AP; the next "
          "interval is 1 / the new Attack Speed):", "",
          "| t (s) | Attack | Rock | Target | Crit | Raw | Post-mitigation | Attack Speed after |",
          "|---:|---:|---|---|---|---:|---:|---:|"]
    for a in rp["gnar_attacks"]:
        if "attack" not in a:
            continue
        L.append(f"| {a['t']} | {a['attack']} | {'rock' if a['rock'] else '-'} | {a['target']} | {a['crit']} | "
                 f"{a['raw']} | {a['post']} | {a.get('attack_speed_after', '-')} |")
    L += ["", f"`{KENNEN_BOARD}` (Kennen in Elise's slot) is the alternative assessed: refused before combat "
          "(`DA_Kennen19 passive.damage_reduction_order`; his card shows no mana either), an earlier gate than Gnar's "
          "first rock. No other champion checked has a record the evidence profiles can field: Shyvana's 19.1 build "
          "card, like the wiki and OP.GG, shows no HP (`stats.hp`), and Zoe's card leaves the path of her redirected "
          "ball undefined (`research/combat-19.1/eight_distinct_extract.json`, `checked_not_used`).", "",
          "**Rock evidence and coaching sensitivity.** The sources searched for the rock's crit, stacking and timing "
          "rules, and what each establishes, are in `research/combat-19.1/gnar_rock_evidence.json` (none states "
          "them). `python -m tft_set19.gnar_rules` plays the eight plausible rule settings against two planning "
          "choices on this roster (experimental; `examples/full_board/gnar_rules.md`)."]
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
    f.add_argument("--gnar", action="store_true",
                   help="print the outcome, distinct champions per side and Gnar's attacks up to his second rock")
    f.add_argument("--quest", action="append", metavar="SIDE:TRAIT_ID",
                   help="a completed Prismatic Quest for that side (repeatable), e.g. blue:DA_IonicSpark19")
    sub.add_parser("publish", help="write examples/full_board/")
    args = ap.parse_args(argv)
    if args.cmd == "fight":
        load_ = lambda p: json.loads(p.read_text(encoding="utf-8"))  # noqa: E731
        rec = fight(load_(args.blue), load_(args.red), seed=args.seed, profile_name=args.profile, trace=True,
                    prismatic_quests=parse_quests(args.quest))
        if args.gnar:
            sides = {s: sorted({u["champion"] for u in load_(p)["units"]}) for s, p in (("blue", args.blue),
                                                                                       ("red", args.red))}
            print(json.dumps({"outcome": rec["outcome"], "duration": rec["duration"], "digest": digest(rec),
                              "unsupported": rec["unsupported"], "distinct_champions": {s: len(c) for s, c in
                                                                                       sides.items()},
                              "champions": sides, "gnar_attacks": gnar_trace(rec)}, indent=1, ensure_ascii=False))
            return 0
        out = rec if args.trace else {k: v for k, v in rec.items() if k != "trace"}
        print(json.dumps({**out, "digest": digest(rec)}, indent=1, ensure_ascii=False))
    else:
        for p in write():
            print(p)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
