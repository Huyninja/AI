"""The six PR #9 corrections (evidence of 2026-12-03), each varied alone against the v1-equivalent control and then
combined. ``python -m tft_set19.four_unit_v2 corrections`` writes ``examples/four_unit_v2/``.

These are development replays on the PR #9 smoke seeds (940000-940063), not training or certification results.
"""

from __future__ import annotations

import copy
import dataclasses
import json
from pathlib import Path
from typing import Any

from . import four_unit as F1
from . import four_unit_v2 as V
from .combat.board import COLS, hex_distance
from .combat.data import UnitTemplate
from .combat.flex import ROWS
from .combat.flex2 import FlexFight2, Unsupported, cone_hits, resolve_traits

SEEDS = F1.SMOKE_SEEDS
FIXTURE_SEEDS = tuple(range(16))
CONTROL = "flex-v2-x-none"
COMBINED = "flex-v2-experimental"
FIXTURES = V.EXAMPLES / "fixtures"


def load_fixture(name: str) -> dict[str, Any]:
    return json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))


def swap_fixture(fx: dict[str, Any]) -> dict[str, Any]:
    """The same fixture with the two boards on the other sides (setup keys follow their units)."""
    out = copy.deepcopy(fx)
    out["blue"], out["red"] = fx["red"], fx["blue"]
    flip = lambda k: ("red" if k.startswith("blue:") else "blue") + k[k.index(":"):]  # noqa: E731
    out["setup"] = {flip(k): {a: ({**b, "source": flip(b["source"])} if a == "burn" else b) for a, b in v.items()}
                    for k, v in fx["setup"].items()}
    out["name"] = fx["name"] + " (sides swapped)"
    return out


def build(fx: dict[str, Any], profile_name: str, seed: int = 0, trace: bool = True) -> FlexFight2:
    """A fight from a fixture, with the fixture's explicit starting-state ``setup`` applied before the first event."""
    rec, units, rules, flex = V.fight_inputs(profile_name)
    f = FlexFight2(V.board(fx["blue"], profile_name), V.board(fx["red"], profile_name), units, rules, flex=flex,
                   seed=seed, trace=trace)
    by = {u.uid: u for u in f.fighters}
    for uid, attrs in fx.get("setup", {}).items():
        for k, v in attrs.items():
            if k == "burn":  # a Burn already running at t=0: {"source", "fraction", "ticks", "first_tick"}
                f.dots.append({"src": by[v["source"]], "target": by[uid], "fraction": float(v["fraction"]),
                               "next": float(v["first_tick"]), "left": int(v["ticks"]), "seq": 0, "replaced": False})
                f.log("burn", by[v["source"]], target=uid, fraction=float(v["fraction"]), ticks=int(v["ticks"]),
                      first_tick=float(v["first_tick"]), replaced=False, setup=True)
                continue
            setattr(by[uid], k, float(v))
    return f


def run(f: FlexFight2) -> dict[str, Any]:
    try:
        res = f.run()
    except Unsupported as exc:
        return {"outcome": "unsupported", "end_reason": "unsupported", "duration": round(f.t, 4),
                "unsupported": exc.to_dict(), "trace": f.trace}
    outcome = res.winner if res.winner in ("blue", "red") else (
        "draw" if res.end_reason == "mutual_elimination" else "unresolved")
    return {"outcome": outcome, "end_reason": res.end_reason, "duration": res.duration, "units": res.units,
            "trace": res.trace, "cone_audit": res.deciding[0]["cone_audit"], "initiative": sorted(f.rank, key=f.rank.get)}


def first_divergence(a: list[dict], b: list[dict]) -> dict[str, Any] | None:
    k = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), None)
    if k is None:
        return None if len(a) == len(b) else {"index": min(len(a), len(b)), "a": None, "b": None}
    return {"index": k, "a": a[k], "b": b[k]}


# ---------------------------------------------------------------------------
# Paired smoke: the same matchups, seeds and orientations under every profile
# ---------------------------------------------------------------------------

def load_board(name: str) -> dict[str, Any]:
    """A four-unit example board as the current operation sees it (read once per operation; see ``V.read_board``)."""
    return V.read_board(F1.BOARDS / f"{name}.json")


def matchups() -> dict[str, dict[str, Any]]:
    A, B = load_board("taric_front"), load_board("annie_front")
    return {
        "pair": {"a": B, "b": A, "teams_a": None, "label": "annie_front vs taric_front"},
        "formation": {"a": B, "b": F1._in_formation(B, A, "annie_units_in_taric_formation"), "teams_a": None,
                      "label": "annie_front vs the same units in the taric formation"},
        "trait_one_sided": {"a": B, "b": F1._relabel(B, "annie_front (traits off)"), "teams_a": True,
                            "label": "annie_front with trait effects vs annie_front without (mirror)"},
    }


MIRRORS = ("taric_front", "annie_front")


_RECORDS: dict[tuple, dict[str, list[dict[str, Any]]]] = {}


def records(profile_name: str, seeds: tuple[int, ...] = SEEDS) -> dict[str, list[dict[str, Any]]]:
    """Every smoke fight under a profile, one full ``four_unit_v2.fight`` record per (matchup, seed, orientation):
    the three paired matchups with their designated trait settings, then both mirrors. Every table and count in the
    report is derived from these records. All fights in one call use one input snapshot; results are cached by that
    snapshot's identity and the board documents read in this operation (a ``reload()`` of changed inputs or an edited
    board computes them afresh), and each call returns an
    independent copy, so editing a returned record changes nothing else."""
    with V.pinned() as snap:  # the board documents this operation uses are part of the key, read once
        boards = tuple((n, F1.board_sha256(load_board(n))) for n in MIRRORS)
        key = (snap["identity"], boards, profile_name, tuple(seeds))
        if key not in _RECORDS:
            _RECORDS[key] = _records(profile_name, tuple(seeds))
        return copy.deepcopy(_RECORDS[key])


def _records(profile_name: str, seeds: tuple[int, ...]) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = {}
    for key, m in matchups().items():
        recs: list = []
        V.paired(m["a"], m["b"], seeds=seeds, profile_name=profile_name, trait_teams_a=m["teams_a"], records=recs)
        out[key] = [{"matchup": key, **r} for r in recs]
    for name in MIRRORS:
        X = load_board(name)
        out[f"mirror:{name}"] = [{"matchup": f"mirror:{name}", "a_side": "blue",
                                  **V.fight(X, X, seed=sd, profile_name=profile_name)} for sd in seeds]
    return out


@V.operation
def runs(profile_name: str, seeds: tuple[int, ...] = SEEDS) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, recs in records(profile_name, seeds).items():
        if key.startswith("mirror:"):
            out[key] = [{"seed": r["seed"], "outcome": r["outcome"]} for r in recs]
        else:
            out[key] = [{"seed": r["seed"], "a_side": r["a_side"], "outcome": r["outcome"],
                         "a_result": {"blue": "win" if r["a_side"] == "blue" else "loss",
                                      "red": "win" if r["a_side"] == "red" else "loss"}.get(r["outcome"], r["outcome"])}
                        for r in recs]
    return out


@V.operation
def census(profile_name: str, seeds: tuple[int, ...] = SEEDS) -> dict[str, Any]:
    """Outcome categories, unsupported fields and cone casts over every smoke record; categories must sum to the
    number of fights attempted."""
    recs = [r for rs in records(profile_name, seeds).values() for r in rs]
    cats = {k: sum(r["outcome"] == k for r in recs) for k in V.OUTCOMES}
    assert sum(cats.values()) == len(recs), (cats, len(recs))
    fields: dict[str, int] = {}
    for r in recs:
        if r["unsupported"]:
            fields[r["unsupported"]["field"]] = fields.get(r["unsupported"]["field"], 0) + 1
    assert sum(fields.values()) == cats["unsupported"]
    by_matchup = {k: {c: sum(r["outcome"] == c for r in rs) for c in V.OUTCOMES if any(r["outcome"] == c for r in rs)}
                  for k, rs in records(profile_name, seeds).items()}
    deciding: dict[str, int] = {}
    joint_only: list[int] = []
    for r in recs:
        if r["outcome"] == "assumption_dependent":
            key = r["assumption_check"]["sensitivity"]
            deciding[key] = deciding.get(key, 0) + 1
            if key == "joint_only":
                joint_only.append(r["seed"])
    return {"profile": profile_name, "fights": len(recs), "outcomes": cats, "by_matchup": by_matchup,
            "unsupported_fields": fields, "assumption_dependent_by_sensitivity": dict(sorted(deciding.items())),
            "joint_only_seeds": sorted(joint_only),
            "cone_casts": sum(len(r["cone_audit"] or []) for r in recs)}


def _mirror_tally(rows: list[dict]) -> dict[str, int]:
    return {k: sum(r["outcome"] == k for r in rows) for k in V.OUTCOMES}


def compare(base: str, new: str, seeds: tuple[int, ...] = SEEDS) -> dict[str, Any]:
    """Tallies for both profiles and the number of individual (seed, orientation) outcomes that changed."""
    a, b = runs(base, seeds), runs(new, seeds)
    out: dict[str, Any] = {"base": base, "new": new, "matchups": {}}
    for key in a:
        if key.startswith("mirror:"):
            changed = [x["seed"] for x, y in zip(a[key], b[key]) if x["outcome"] != y["outcome"]]
            out["matchups"][key] = {"base": _mirror_tally(a[key]), "new": _mirror_tally(b[key]),
                                    "changed": len(changed), "changed_seeds": changed[:8], "fights": len(a[key])}
        else:
            changed = [(x["seed"], x["a_side"]) for x, y in zip(a[key], b[key]) if x["a_result"] != y["a_result"]]
            out["matchups"][key] = {"base": V.tally(a[key]), "new": V.tally(b[key]), "changed": len(changed),
                                    "changed_examples": [list(c) for c in changed[:8]], "fights": len(a[key])}
    return out


# ---------------------------------------------------------------------------
# 1. Movement
# ---------------------------------------------------------------------------

def movement() -> dict[str, Any]:
    fx = load_fixture("two_step_walk")
    walks = {}
    for p in (CONTROL, "flex-v2-x-movement"):
        f = build(fx, p)
        r = run(f)
        ev = [e for e in r["trace"] if e.get("unit") == "blue:DA_Taric19" and e["kind"] in ("move_start", "move")]
        starts = [e["t"] for e in ev if e["kind"] == "move_start"]
        arrivals = [e["t"] for e in ev if e["kind"] == "move"]
        walks[p] = {"step_seconds": f.flex.step_seconds, "first_move_delay": f.flex.first_move_delay,
                    "move_starts": starts, "arrivals": arrivals,
                    "two_steps_after_first_start": round(arrivals[1] - starts[0], 4) if len(arrivals) > 1 else None,
                    "first_attack": next((e["t"] for e in r["trace"] if e["kind"] == "attack"
                                          and e.get("unit") == "blue:DA_Taric19"), None)}
    return {"fixture": fx["name"], "walks": walks,
            "paired": [compare(CONTROL, "flex-v2-x-movement"), compare("flex-v2-experimental-step050", COMBINED)]}


# ---------------------------------------------------------------------------
# 2. Annie: shield, cone damage, Burn, Wound
# ---------------------------------------------------------------------------

def _annie_events(r: dict[str, Any]) -> dict[str, Any]:
    t = r["trace"]
    return {
        "shield": next((e for e in t if e["kind"] == "shield" and e.get("unit") == "blue:DA_Annie19"), None),
        "cone": next((e for e in t if e["kind"] == "ability" and e.get("unit") == "blue:DA_Annie19"), None),
        "cone_damage": [e for e in t if e["kind"] == "damage" and e.get("source") == "cone of fire"],
        "burn": [e for e in t if e["kind"] == "burn"],
        "burn_ticks": [{"t": e["t"], "target": e["target_unit"], "post": e["post"]} for e in t
                       if e["kind"] == "damage" and e.get("source") == "burn"],
        "wound": [e for e in t if e["kind"] == "wound"],
    }


def annie() -> dict[str, Any]:
    fx = load_fixture("annie_cast")
    base = run(build(fx, "flex-v2-x-annie"))
    ap150 = copy.deepcopy(fx)
    ap150["setup"]["blue:DA_Annie19"]["ap"] = 150
    mr50 = copy.deepcopy(fx)
    mr50["setup"]["red:near"]["mr"] = 50
    # Wound on a heal: a 100-point heal while wounded and after expiry (no supported unit heals, so the
    # primitive is driven directly at the fixture's state)
    f = build(fx, "flex-v2-x-annie")
    annie_f = next(u for u in f.fighters if u.uid == "blue:DA_Annie19")
    near = next(u for u in f.fighters if u.uid == "red:near")
    far = next(u for u in f.fighters if u.uid == "red:far")
    near.hp = far.hp = 500.0
    f.t = 0.5
    f.apply_wound(annie_f, near, 0.33, 4.0, "inference")
    f.t = 1.0
    wounded = f.heal(near, near, 100.0, "test heal")
    unhit = f.heal(far, far, 100.0, "test heal")
    f.t = 4.5
    expired = f.heal(near, near, 100.0, "test heal")
    strict = run(build(fx, "flex-v2-strict"))
    return {"fixture": fx["name"], "profile": "flex-v2-x-annie",
            "base": _annie_events(base), "ap150": _annie_events(run(build(ap150, "flex-v2-x-annie"))),
            "mr50": _annie_events(run(build(mr50, "flex-v2-x-annie"))),
            "heal_100": {"wounded_at_t1": wounded, "unhit_unit": unhit, "after_expiry_t4_5": expired},
            "strict": {"outcome": strict["outcome"], "unsupported": strict.get("unsupported")},
            "paired": [compare(CONTROL, "flex-v2-x-annie")]}


# ---------------------------------------------------------------------------
# 2b. Cone geometry
# ---------------------------------------------------------------------------

DIRS = ((1, -1, 0), (1, 0, -1), (0, 1, -1), (-1, 1, 0), (-1, 0, 1), (0, -1, 1))  # cube; consecutive = 60 deg apart


def _add(*vs):
    return tuple(sum(c) for c in zip(*vs))


def _mul(k, v):
    return tuple(k * c for c in v)


D = DIRS
CONE_LABELS = {
    "target (ahead, 1)": D[0], "ahead 2": _mul(2, D[0]), "ahead 3": _mul(3, D[0]),
    "flank left 1 (60 deg)": D[1], "flank right 1 (60 deg)": D[5],
    "edge left 2 (30 deg)": _add(D[0], D[1]), "edge right 2 (30 deg)": _add(D[0], D[5]),
    "wide left 2 (60 deg)": _mul(2, D[1]), "wide right 2 (60 deg)": _mul(2, D[5]),
    "side left 1 (120 deg)": D[2], "behind 1 (180 deg)": D[3],
}


def _to_cube(p):
    r, c = p
    x = c - (r - (r & 1)) // 2
    return (x, -x - r, r)


def _to_offset(v):
    x, _y, z = v
    return (z, x + (z - (z & 1)) // 2)


def _rot(v):
    x, y, z = v
    return (-z, -x, -y)


def _mirror(v):
    x, y, z = v
    return (x, z, y)


def _on_board(p):
    return 0 <= p[0] < ROWS and 0 <= p[1] < COLS


def transforms():
    out = []
    for m in (False, True):
        for k in range(6):
            def tf(v, k=k, m=m):
                if m:
                    v = _mirror(v)
                for _ in range(k):
                    v = _rot(v)
                return v
            out.append((f"{'mirror + ' if m else ''}rotate {60 * k}", tf))
    return out


def cone_fixture(labels: dict[str, tuple] = CONE_LABELS, tf=lambda v: v) -> dict[str, Any] | None:
    """Place Annie on the first board hex where every transformed label lands on the board."""
    for r in range(ROWS):
        for c in range(COLS):
            cc = _to_cube((r, c))
            pos = {k: _to_offset(_add(cc, tf(v))) for k, v in labels.items()}
            if all(_on_board(p) for p in pos.values()):
                return {"caster": (r, c), "positions": pos}
    return None


def cone_table() -> dict[str, Any]:
    geoms = V.profile(CONTROL)["cone_geometries"]
    params = V._engine(CONTROL)[1]["DA_Annie19"].ability_params
    out: dict[str, Any] = {"labels": list(CONE_LABELS), "geometries": {}, "equivariant": {}}
    base = cone_fixture()
    tgt = "target (ahead, 1)"
    for g, geom in geoms.items():
        foes = {k: p for k, p in base["positions"].items()}
        hit = set(cone_hits(geom, base["caster"], foes[tgt], foes, params)) | {tgt}
        out["geometries"][g] = sorted(hit, key=list(CONE_LABELS).index)
        same = []
        for name, tf in transforms():
            fxt = cone_fixture(tf=tf)
            if fxt is None:
                continue
            p = fxt["positions"]
            h = set(cone_hits(geom, fxt["caster"], p[tgt], p, params)) | {tgt}
            same.append(h == hit)
        out["equivariant"][g] = {"transforms": len(same), "all_same": all(same)}
    out["caster_hex"] = list(base["caster"])
    return out


def cone_audit_summary(profile_name: str = CONTROL) -> dict[str, Any]:
    """Every Annie cone in the profile's smoke records (paired matchups with their trait settings, and both
    mirrors): how often the candidate shapes pick different victims."""
    geoms = list(V.profile(profile_name)["cone_geometries"])
    casts = disagree = 0
    differs = {g: 0 for g in geoms}
    by_matchup: dict[str, dict[str, int]] = {}
    example = None
    for key, recs in records(profile_name).items():
        bm = by_matchup.setdefault(key, {"casts": 0, "disagree": 0})
        for o in recs:
            for c in o["cone_audit"] or []:
                casts += 1
                bm["casts"] += 1
                disagree += not c["agree"]
                bm["disagree"] += not c["agree"]
                for g in geoms:
                    differs[g] += c["sets"][g] != c["sets"]["near_target_v1"]
                if not c["agree"] and example is None:
                    example = {"matchup": key, "seed": o["seed"], "a_on": o["a_side"], **c}
    assert casts == census(profile_name)["cone_casts"]
    return {"profile": profile_name, "casts": casts, "casts_where_shapes_disagree": disagree,
            "casts_differing_from_near_target_v1": differs, "by_matchup": by_matchup, "first_disagreement": example}


def cone() -> dict[str, Any]:
    alts = [p for p in V.profile_names() if p.startswith("flex-v2-x-cone-")]
    return {"fixture_table": cone_table(), "audit": cone_audit_summary(CONTROL),
            "paired": [compare(CONTROL, p) for p in alts]}


# ---------------------------------------------------------------------------
# 3. Arcanist (and Juggernaut)
# ---------------------------------------------------------------------------

def arcanist_replay(seed: int = F1.TRAIT_SEED) -> dict[str, Any]:
    A, B = load_board("taric_front"), load_board("annie_front")
    profs = {"old (+20, v1)": CONTROL, "corrected (12/25%)": "flex-v2-x-arcanist", "disabled": "flex-v2-x-arcanist-off"}
    res = {k: V.fight(B, A, seed=seed, profile_name=p, trace=True) for k, p in profs.items()}
    strip = {k: [e for e in r["trace"] if e["kind"] != "trait"] for k, r in res.items()}
    trait = {k: next((e for e in r["trace"] if e["kind"] == "trait"), None) for k, r in res.items()}
    pairs = {}
    for x, y in (("old (+20, v1)", "corrected (12/25%)"), ("corrected (12/25%)", "disabled")):
        d = first_divergence(strip[x], strip[y])
        dmg = next(({"a": p, "b": q} for p, q in zip(strip[x], strip[y]) if p["kind"] == "damage" and p != q), None)
        pairs[f"{x} vs {y}"] = {"first_changed_event": d, "first_changed_damage": dmg}
    return {"blue": B["name"], "red": A["name"], "seed": seed, "profiles": profs,
            "first_changed_stat": {k: (v or {}).get("values") for k, v in trait.items()},
            "pairs": pairs, "results": {k: {x: r[x] for x in ("outcome", "end_reason", "duration")} for k, r in res.items()}}


def _arc_template(i: int) -> UnitTemplate:
    return UnitTemplate(id=f"TEST_ARC_{i}", name=f"Arcanist test {i}", cost=1, traits=("Arcanist",), role="Magic Caster",
                        stats={"hp": 500, "ad": 30, "attack_speed": 0.7, "armor": 20, "mr": 20, "range": 4,
                               "mana_start": 0, "mana_max": 999},
                        stat_status={}, stat_alternatives={}, ability_kind="none", ability_params={}, ability_name="none")


def arcanist_tiers(profile_name: str = "flex-v2-x-arcanist", start_ap: float = 100.0,
                   formula: str | None = None) -> list[dict[str, Any]]:
    """Tiers 2, 4 and 6 with membership-only test champions (TEST_ARC_k; not real Set 19 units), one non-member
    ally and one enemy, through the real resolver. A duplicate of TEST_ARC_1 is always fielded."""
    from .combat.board import Board, Placement
    rec, units, rules, flex = V.fight_inputs(profile_name)
    if formula:
        flex = dataclasses.replace(flex, trait_impls=tuple(dataclasses.replace(i, formula=formula)
                                                           for i in flex.trait_impls))
    units = dict(units, **{f"TEST_ARC_{i}": _arc_template(i) for i in range(1, 7)})
    out = []
    for n in (1, 2, 3, 4, 5, 6):
        ps = [Placement(f"TEST_ARC_{i}", 1, 4, i, f"arc{i}") for i in range(1, n + 1)]
        ps += [Placement("TEST_ARC_1", 2, 3, 1, "arc1_dup"), Placement("DA_Neeko19", 1, 3, 3, "ally")]
        foe = Board("foe", [Placement("DA_Neeko19", 1, 4, 4, "enemy")])
        f = _with_start_ap(Board("arc", ps), foe, units, rules, flex, start_ap)
        act = next((t for t in f.trait_log if t["team"] == "blue"), None)
        out.append({"distinct_arcanists": n, "fielded_arcanist_copies": n + 1,
                    "tier": act["breakpoint"] if act else None,
                    "ap": {u.uid: round(u.ap, 4) for u in f.fighters}})
    return out


def _with_start_ap(blue, red, units, rules, flex, start_ap):
    """A FlexFight2 whose units start at ``start_ap`` before trait effects (to separate additive from
    multiplicative AP)."""
    class _F(FlexFight2):
        def check_traits(self):
            for u in self.fighters:
                u.ap = start_ap
            return super().check_traits()
    return _F(blue, red, units, rules, flex=flex, seed=0)


def juggernaut_curve() -> list[dict[str, Any]]:
    from .combat.flex2 import durability_at
    rows = []
    for tier, rng in ((2, (0.18, 0.25)), (4, (0.28, 0.35)), (6, (0.35, 0.48))):
        for missing in (0.0, 0.5, 1.0):
            rows.append({"tier": tier, "missing_hp": missing, "durability": round(durability_at(rng, missing), 4)})
    return rows


def arcanist() -> dict[str, Any]:
    return {"replay": arcanist_replay(), "tiers_at_100_ap": arcanist_tiers(),
            "tier2_at_120_ap": {"additive": arcanist_tiers(start_ap=120.0)[1],
                                "multiplicative": arcanist_tiers(start_ap=120.0, formula="multiplicative")[1]},
            "juggernaut": juggernaut_curve(),
            "paired": [compare(CONTROL, "flex-v2-x-arcanist"), compare(CONTROL, "flex-v2-x-arcanist-off"),
                       compare("flex-v2-x-arcanist", "flex-v2-x-arcanist-off"),
                       compare(COMBINED, "flex-v2-experimental-arcanist-off")]}


# ---------------------------------------------------------------------------
# 4. Event order
# ---------------------------------------------------------------------------

def _order_key(name: str, r: dict[str, Any]) -> Any:
    t = r["trace"]
    if name == "hex_claim":
        e = next((e for e in t if e["kind"] == "move_start"), None)  # the first mover reserves the middle hex
        return f"{e['unit']} takes {e['dest']}" if e else None
    if name == "lethal_impact_vs_shield":
        shield = next((i for i, e in enumerate(t) if e["kind"] == "shield"), None)
        hit = next((i for i, e in enumerate(t) if e["kind"] == "damage" and e.get("source") == "requiem"), None)
        if shield is None:
            return "no shield (Taric died first)"
        return "shield before impact" if hit is None or shield < hit else "impact before shield"
    if name == "mutual_lethal":
        return [e["unit"] for e in t if e["kind"] == "attack"]
    if name in ("mutual_burn", "burn_vs_impact"):  # which lethal effects at the shared instant resolved, in order
        return [f"{e['unit']} {e['source']}" for e in t if e["kind"] == "damage" and e.get("post", 0) > 0
                and e.get("source") in ("burn", "requiem")]
    return None


def order_fixture(name: str) -> dict[str, Any]:
    fx = load_fixture(name)
    out: dict[str, Any] = {"fixture": name, "description": fx["description"], "orientations": {}}
    for label, f_ in (("as written", fx), ("sides swapped", swap_fixture(fx))):
        per = {}
        for p in (CONTROL, "flex-v2-x-order"):
            rows = []
            for sd in FIXTURE_SEEDS:
                r = run(build(f_, p, seed=sd))
                rows.append({"seed": sd, "outcome": r["outcome"], "end_reason": r["end_reason"],
                             "first_in_initiative": r["initiative"][0], "decided_by": _order_key(name, r),
                             "trace": r["trace"]})
            per[p] = rows
        div = []
        for a, b in zip(per[CONTROL], per["flex-v2-x-order"]):
            d = first_divergence(a["trace"], b["trace"])
            div.append({"seed": a["seed"], "sequential": a["outcome"], "simultaneous": b["outcome"],
                        "first_divergent_event": d})
        out["orientations"][label] = {
            "by_profile": {p: {"outcomes": {k: sum(r["outcome"] == k for r in rows) for k in V.OUTCOMES},
                               "decided_by": [{"seed": r["seed"], "first_in_initiative": r["first_in_initiative"],
                                               "decided_by": r["decided_by"], "outcome": r["outcome"]} for r in rows]}
                           for p, rows in per.items()},
            "sequential_vs_simultaneous": div}
    return out


def shield_settlement(profile_name: str = "flex-v2-experimental-simultaneous") -> dict[str, Any]:
    """``mutual_burn`` with blue at full mana and both Burn ticks moved to the cast end (0.5 s): blue's Burn kills
    red, and blue's self-shield resolves at the same instant as red's lethal tick. The declared order (time, kind,
    initiative) decides which comes first once red is eliminated."""
    out = {}
    for label, fx in (("as written", load_fixture("mutual_burn")), ("sides swapped", swap_fixture(load_fixture("mutual_burn")))):
        rows = []
        for sd in FIXTURE_SEEDS:
            f = build(fx, profile_name, seed=sd)
            blue, red = f.fighters
            blue.mana = blue.mana_max
            for d in f.dots:
                d["next"] = f.rules.cast_time
            r = run(f)
            rows.append({"seed": sd, "first_in_initiative": r["initiative"][0], "outcome": r["outcome"],
                         "duration": r["duration"],
                         "at_0_5": [{k: e[k] for k in ("kind", "unit", "target_unit", "source", "post", "absorbed",
                                                         "amount", "winner") if k in e}
                                    for e in r["trace"] if abs(e["t"] - 0.5) < 1e-9 and e["kind"] in
                                    ("damage", "death", "shield", "combat_end")]})
        out[label] = rows
    return out


def burn_x_juggernaut() -> dict[str, Any]:
    """A 10-point true Burn tick on a 1,000-HP, unshielded unit with 18% Durability (Juggernaut 2 at full HP),
    under each declared value of ``rules.durability.value.true_damage`` and under strict."""
    out = {}
    for label, p in (("exempt (default)", COMBINED), ("reduced", None), ("strict", "flex-v2-strict")):
        f = build(load_fixture("mutual_lethal"), p or COMBINED, trace=True)
        if p is None:
            f.flex = dataclasses.replace(f.flex, durability_true_damage="reduced")
        blue, red = f.fighters
        red.max_hp = red.hp = 1000.0
        red.state["durability"] = ((0.18, 0.25), 1.0, "DA_Juggernaut19")
        try:
            f.deal_damage(blue, red, 10.0, "true", "burn")
            out[label] = {"hp_lost": round(1000.0 - red.hp, 3)}
        except Unsupported as exc:
            out[label] = {"unsupported": exc.to_dict()}
    return out


def order() -> dict[str, Any]:
    A, B = load_board("taric_front"), load_board("annie_front")
    a = V.fight(B, A, seed=F1.TRAIT_SEED, profile_name=CONTROL, trace=True)
    b = V.fight(B, A, seed=F1.TRAIT_SEED, profile_name="flex-v2-x-order", trace=True)
    return {"fixtures": [order_fixture(n) for n in ("hex_claim", "lethal_impact_vs_shield", "mutual_lethal",
                                                    "mutual_burn", "burn_vs_impact")],
            "burn_x_juggernaut": burn_x_juggernaut(), "shield_settlement": shield_settlement(),
            "pair_seed": {"seed": F1.TRAIT_SEED, "first_divergent_event": first_divergence(a["trace"], b["trace"]),
                          "sequential": a["outcome"], "simultaneous": b["outcome"]},
            "paired": [compare(CONTROL, "flex-v2-x-order"), compare(COMBINED, "flex-v2-experimental-simultaneous")]}


# ---------------------------------------------------------------------------
# 5. Board allowance
# ---------------------------------------------------------------------------

def allowance_cases() -> dict[str, dict[str, Any]]:
    A, B = load_board("taric_front"), load_board("annie_front")

    def edit(doc, name, **unit_changes):
        d = copy.deepcopy(doc)
        d["name"] = name
        for i, ch in unit_changes.items():
            d["units"][int(i[1:])].update(ch)
        return d
    eighteen = {"name": "eighteen_gold", "units": [
        {"champion": "DA_Annie19", "star": 2, "row": 1, "col": 4, "item": F1.BELT},
        {"champion": "DA_Karthus19", "star": 2, "row": 4, "col": 3, "slot": "k1"},
        {"champion": "DA_Karthus19", "star": 1, "row": 4, "col": 5, "slot": "k2"},
        {"champion": "DA_19_Ahri", "star": 1, "row": 4, "col": 6}]}
    return {
        "taric_front (14 gold)": A,
        "annie_front (17 gold, at the ceiling)": B,
        "18 gold (Annie 2, Karthus 2, Karthus 1, Ahri 1)": eighteen,
        "third two-star unit (Taric 2, Karthus 2, Annie 2, Neeko 1; 16 gold)": {"name": "third_two_star", "units": [
            {"champion": "DA_Taric19", "star": 2, "row": 1, "col": 4, "item": F1.BELT},
            {"champion": "DA_Annie19", "star": 2, "row": 1, "col": 3},
            {"champion": "DA_Karthus19", "star": 2, "row": 4, "col": 3},
            {"champion": "DA_Neeko19", "star": 1, "row": 4, "col": 5}]},
        "second Belt": edit(A, "second_belt", u1={"item": F1.BELT}),
        "fifth unit": {**A, "name": "five_units",
                       "units": A["units"] + [{"champion": "DA_Neeko19", "star": 1, "row": 3, "col": 1, "slot": "n2"}]},
    }


def allowance() -> dict[str, Any]:
    out: dict[str, Any] = {}
    for p in (COMBINED, "flex-v2-open"):
        rows = {}
        for label, doc in allowance_cases().items():
            try:
                c = V.comp(doc, p)
                rows[label] = {"accepted": True, "unit_gold": c["unit_gold"], "belt_holders": c["belt_holders"]}
            except V.BoardError as exc:
                rows[label] = {"accepted": False, "reasons": str(exc).split("\n")[1:]}
        out[p] = {"profile_sha256": V.profile(p)["sha256"], "fixture": V.profile(p)["comparison_fixture"], "cases": rows}
    return out


# ---------------------------------------------------------------------------
# 6. Ionic Spark
# ---------------------------------------------------------------------------

IONIC_NATURAL = ("DA_Elise19", "DA_Yunara19", "DA_Annie19", "DA_Lux19", "DA_Briar19", "DA_Tibbers19", "DA_Aurora19",
                 "DA_Jinx19", "DA_Shyvana19", "DA_Gwen19")  # Riot set overview order


def ionic_cases() -> list[dict[str, Any]]:
    """Membership-only fixtures through the real resolver, with Riot's ten natural members (only the Ionic Spark
    trait is listed for each: their other traits are not needed). Prismatic Quest state is a separate input."""
    cat = V.catalog()["traits"]
    impls = {i.trait_id: i for i in V.trait_impls(V.profile(COMBINED))}
    IS = "Ionic Spark"
    member = {c: (c, [IS]) for c in IONIC_NATURAL}
    member["DA_Annie19"] = ("DA_Annie19", [IS, "Arcanist", "Juggernaut"])
    member["DA_Yunara19"] = ("DA_Yunara19", [IS, "Swiftstriker"])
    first = lambda n: [(member[c], 1) for c in IONIC_NATURAL[:n]]  # noqa: E731

    def side(*specs):
        return [{"uid": f"u{i}", "champion": c, "star": s, "traits": tr} for i, ((c, tr), s) in enumerate(specs)]
    A, E, Y = member["DA_Annie19"], member["DA_Elise19"], member["DA_Yunara19"]
    cases = {
        "0 members": (side(), ()),
        "1: Annie": (side((A, 1)), ()),
        "2: Annie + Elise": (side((A, 1), (E, 1)), ()),
        "2: Annie + Yunara": (side((A, 1), (Y, 1)), ()),
        "2: Annie + Elise + duplicate Annie": (side((A, 1), (E, 1), (A, 2)), ()),
        "2: Annie 3★ + Elise 1★ (stars add nothing)": (side((A, 3), (E, 1)), ()),
        "3: Elise + Yunara + Annie": (side(*first(3)), ()),
        "4: four natural members": (side(*first(4)), ()),
        "5: five natural members": (side(*first(5)), ()),
        "5: five natural members + duplicate Lux": (side(*first(5), (member["DA_Lux19"], 2)), ()),
        "6: six natural members": (side(*first(6)), ()),
        "7: seven natural members": (side(*first(7)), ()),
        "10: all natural members, quest absent": (side(*first(10)), ()),
        "10: all natural members, quest complete": (side(*first(10)), ("DA_IonicSpark19",)),
        "3: three members, quest complete": (side(*first(3)), ("DA_IonicSpark19",)),
        "10: all natural members, another trait's quest": (side(*first(10)), ("DA_KDA19",)),
    }
    out = []
    for label, (us, quests) in cases.items():
        r = resolve_traits(us, cat, impls, prismatic_quests=frozenset(quests))
        ion = [e for e in r["errors"] if e["entity"] == "DA_IonicSpark19"]
        out.append({"case": label, "prismatic_quests": list(quests), "ionic_count": r["counts"].get("DA_IonicSpark19", 0),
                    "ionic_active_effect": any(a["trait_id"] == "DA_IonicSpark19" for a in r["active"]),
                    "ionic_error": ion[0] if ion else None,
                    "other_errors": [e for e in r["errors"] if e["entity"] != "DA_IonicSpark19"]})
    unknown = resolve_traits(side((("TEST_U1", ["Made-up Trait"]), 1), (("TEST_U2", ["Made-up Trait"]), 1)), cat, impls)
    out.append({"case": "generic: an unknown trait on two champions", "errors": unknown["errors"]})
    return out


def ionic_fight() -> dict[str, Any]:
    blue = {"name": "annie_yunara", "units": [{"champion": "DA_Annie19", "star": 1, "row": 1, "col": 4},
                                               {"champion": "DA_Yunara19", "star": 1, "row": 4, "col": 4}]}
    red = {"name": "taric_neeko", "units": [{"champion": "DA_Taric19", "star": 1, "row": 1, "col": 4},
                                            {"champion": "DA_Neeko19", "star": 1, "row": 4, "col": 4}]}
    out = {}
    for p in ("flex-v1-experimental", COMBINED):
        if p.startswith("flex-v1"):
            try:
                r = F1.fight(blue, red, seed=0, profile_name=p)
                out[p] = {"outcome": r["winner"]}
            except Exception as exc:  # v1 roster has no Yunara
                out[p] = {"outcome": "refused", "reason": str(exc).split("\n")[-1].strip()}
            continue
        r = V.fight(blue, red, seed=0, profile_name=p, trace=True)
        out[p] = {"outcome": r["outcome"], "end_reason": r["end_reason"], "duration": r["duration"],
                  "traits": r["traits"], "ionic_events": [e for e in r["trace"] if "Ionic" in json.dumps(e)][:3],
                  "orb_hits": sum(e["kind"] == "damage" and e.get("source") == "orb" for e in r["trace"])}
    return {"blue": blue, "red": red, "seed": 0, "results": out}


def ionic() -> dict[str, Any]:
    return {"resolver": ionic_cases(), "fight": ionic_fight()}


# ---------------------------------------------------------------------------
# Combined profile, hashes, report
# ---------------------------------------------------------------------------

def hashes() -> dict[str, Any]:
    return {"v1": {n: F1.profile(n)["sha256"] for n in F1.profile_names()},
            "v2": {n: V.profile(n)["sha256"] for n in V.profile_names()},
            "boards": {n: F1.board_sha256(load_board(n)) for n in ("taric_front", "annie_front")}}


def combined() -> dict[str, Any]:
    strict = census("flex-v2-strict")
    return {"paired": [compare(CONTROL, COMBINED), compare(COMBINED, "flex-v2-experimental-step050"),
                       compare(COMBINED, "flex-v2-experimental-simultaneous"), compare(COMBINED, "flex-v2-strict")],
            "census": {p: census(p) for p in (CONTROL, COMBINED, "flex-v2-strict")},
            "strict_unsupported_fields": strict["unsupported_fields"]}


@V.operation
def collect() -> dict[str, Any]:
    return {"schema": "tft-four-unit-corrections/v1", "evidence": "research/evidence/set19_evidence_2026-12-03.json",
            "seeds": [SEEDS[0], SEEDS[-1]], "control": CONTROL, "combined": COMBINED, "hashes": hashes(),
            "movement": movement(), "annie": annie(), "cone": cone(), "arcanist": arcanist(), "order": order(),
            "allowance": allowance(), "ionic": ionic(), "combined_profile": combined()}


def _t(d: dict[str, int], keys=("win", "loss", "draw", "unresolved", "unsupported")) -> str:
    return "/".join(str(d[k]) for k in keys)


def render_paired(cmp: dict[str, Any]) -> list[str]:
    L = [f"`{cmp['base']}` → `{cmp['new']}` (W/L/D/U/unsupported for the first board; mirrors: blue/red/draw/U/unsupported)", "",
         "| Matchup | Base on blue | Base on red | New on blue | New on red | Changed outcomes |", "|---|---|---|---|---|---:|"]
    for key, m in cmp["matchups"].items():
        if key.startswith("mirror:"):
            L.append(f"| {key} | {_t(m['base'], V.OUTCOMES)} |  | {_t(m['new'], V.OUTCOMES)} |  | "
                     f"{m['changed']} / {m['fights']} |")
        else:
            L.append(f"| {key} | {_t(m['base']['blue'])} | {_t(m['base']['red'])} | {_t(m['new']['blue'])} | "
                     f"{_t(m['new']['red'])} | {m['changed']} / {m['fights']} |")
    return L + [""]


def _j(x: Any) -> str:
    return "`" + json.dumps(x, ensure_ascii=False) + "`"


def render(d: dict[str, Any]) -> str:
    L = ["# PR #9 evidence corrections: paired development replays", "",
         "Generated by `python -m tft_set19.four_unit_v2 corrections` from "
         "`research/evidence/set19_evidence_2026-12-03.json`. Seeds 940000-940063, both orientations; "
         f"control `{CONTROL}` reproduces `flex-v1-experimental` exactly. These are development replays, not training "
         "or certification results.", ""]
    mv = d["movement"]
    L += ["## 1. Movement", "", "Two unobstructed steps (fixture `two_step_walk`):", ""]
    for p, w in mv["walks"].items():
        L.append(f"- `{p}`: step {w['step_seconds']:.4f} s, first-move delay {w['first_move_delay']} s; steps start "
                 f"{w['move_starts']}, arrive {w['arrivals']}; two steps take {w['two_steps_after_first_start']} s.")
    L.append("")
    for c in mv["paired"]:
        L += render_paired(c)
    an = d["annie"]
    b = an["base"]
    L += ["## 2. Annie", "", f"Fixture `annie_cast` under `{an['profile']}` (Annie 2★, 100 AP; target MR 0, max HP 1,000):", "",
          f"- Shield: {_j({k: b['shield'][k] for k in ('t', 'amount', 'expires')})}",
          f"- Cone damage: {_j([{k: e[k] for k in ('t', 'raw', 'post', 'target_unit')} for e in b['cone_damage']])}",
          f"- Burn: {_j([{k: e[k] for k in ('t', 'target', 'fraction', 'first_tick', 'last_tick')} for e in b['burn']])}",
          f"- Burn ticks: {_j(b['burn_ticks'])} (total {round(sum(x['post'] for x in b['burn_ticks']), 3)})",
          f"- Wound: {_j([{k: e[k] for k in ('t', 'target', 'fraction', 'expires')} for e in b['wound']])}",
          f"- 150 AP: shield {an['ap150']['shield']['amount']}, hit {an['ap150']['cone_damage'][0]['raw']}. "
          f"MR 50: hit raw {an['mr50']['cone_damage'][0]['raw']}, post {an['mr50']['cone_damage'][0]['post']}.",
          f"- A 100-point heal: wounded {an['heal_100']['wounded_at_t1']}, unhit unit {an['heal_100']['unhit_unit']}, "
          f"after expiry {an['heal_100']['after_expiry_t4_5']}.",
          f"- Strict profile: {an['strict']['outcome']} {_j(an['strict']['unsupported'])}", ""]
    for c in an["paired"]:
        L += render_paired(c)
    cn = d["cone"]
    ft = cn["fixture_table"]
    L += ["### Cone geometry", "", f"Annie on global hex {ft['caster_hex']}, target one hex ahead. Hit sets:", "",
          "| Geometry | Hit | Same under all rotations and mirrors |", "|---|---|---|"]
    for g, hit in ft["geometries"].items():
        eq = ft["equivariant"][g]
        L.append(f"| {g} | {', '.join(hit)} | {eq['all_same']} ({eq['transforms']} transforms) |")
    au = cn["audit"]
    L += ["", f"In the control smoke fights Annie cast {au['casts']} cones; the candidate shapes disagreed on "
          f"{au['casts_where_shapes_disagree']}. Casts whose victims differ from `near_target_v1`: "
          f"{_j(au['casts_differing_from_near_target_v1'])}. By matchup (paired matchups with their trait settings, "
          f"then both mirrors): {_j(au['by_matchup'])}.", ""]
    if au["first_disagreement"]:
        L += [f"First disagreement: {_j(au['first_disagreement'])}", ""]
    for c in cn["paired"]:
        L += render_paired(c)
    ar = d["arcanist"]
    rp = ar["replay"]
    L += ["## 3. Arcanist and Juggernaut", "",
          f"Replay {rp['blue']} (blue) vs {rp['red']} (red), seed {rp['seed']}:", ""]
    for k, v in rp["first_changed_stat"].items():
        L.append(f"- {k}: AP at combat start {_j(v)}; result {_j(rp['results'][k])}")
    for k, v in rp["pairs"].items():
        fe = v["first_changed_event"]
        L.append(f"- {k}: first changed event #{fe['index'] if fe else '-'} "
                 f"{_j(fe['a']) if fe else ''} vs {_j(fe['b']) if fe else ''}")
    L += ["", "Tiers with membership-only test champions (`TEST_ARC_k`, plus a duplicate of `TEST_ARC_1`, one "
          "non-member ally `ally` and an enemy):", ""]
    for r in ar["tiers_at_100_ap"]:
        L.append(f"- {r['distinct_arcanists']} distinct ({r['fielded_arcanist_copies']} copies): tier {r['tier']}; AP {_j(r['ap'])}")
    L += ["", f"Tier 2 from 120 starting AP: additive {_j(ar['tier2_at_120_ap']['additive']['ap'])}; multiplicative "
          f"{_j(ar['tier2_at_120_ap']['multiplicative']['ap'])}.", "",
          f"Juggernaut Durability (linear assumption): {_j(ar['juggernaut'])}", ""]
    for c in ar["paired"]:
        L += render_paired(c)
    od = d["order"]
    L += ["## 4. Event order", ""]
    for fx in od["fixtures"]:
        L += [f"### {fx['fixture']}", "", fx["description"], ""]
        for o, v in fx["orientations"].items():
            for p, s in v["by_profile"].items():
                deciders = sorted({json.dumps(x['decided_by']) for x in s["decided_by"]})
                L.append(f"- {o}, `{p}`: outcomes {_j(s['outcomes'])}; deciding orders seen {', '.join(deciders)}")
            ch = [x for x in v["sequential_vs_simultaneous"] if x["sequential"] != x["simultaneous"]]
            ex = next((x for x in v["sequential_vs_simultaneous"] if x["first_divergent_event"]), None)
            L.append(f"- {o}: outcome changed on {len(ch)}/{len(v['sequential_vs_simultaneous'])} seeds; first divergence "
                     f"(seed {ex['seed'] if ex else '-'}): {_j(ex['first_divergent_event']) if ex else 'none'}")
        L.append("")
    L += [f"Burn tick (10 true) on a 1,000-HP unit with 18% Durability: {_j(od['burn_x_juggernaut'])}", ""]
    L += ["Settlement after elimination (`mutual_burn`, blue at full mana, both ticks at the 0.5 s cast end, "
          "`flex-v2-experimental-simultaneous`):", ""]
    for label, rows in od["shield_settlement"].items():
        L.append(f"- {label}: {_j({k: sum(r['outcome'] == k for r in rows) for k in ('blue', 'red', 'draw')})}; "
                 f"seed {rows[0]['seed']} ({rows[0]['first_in_initiative']} first): {_j(rows[0]['at_0_5'])}")
    L.append("")
    ps = od["pair_seed"]
    L += [f"Pair at seed {ps['seed']}: sequential {ps['sequential']}, simultaneous {ps['simultaneous']}; first divergence "
          f"{_j(ps['first_divergent_event'])}", ""]
    for c in od["paired"]:
        L += render_paired(c)
    al = d["allowance"]
    L += ["## 5. Board allowance", ""]
    for p, v in al.items():
        L += [f"`{p}` (`{v['profile_sha256'][:16]}…`, comparison fixture {'none' if v['fixture'] is None else 'on'}):", ""]
        for k, c in v["cases"].items():
            L.append(f"- {k}: {'accepted, ' + str(c['unit_gold']) + ' gold' if c['accepted'] else 'rejected: ' + '; '.join(x.strip(' -') for x in c['reasons'])}")
        L.append("")
    io = d["ionic"]
    L += ["## 6. Ionic Spark", "", "Natural members (Riot): " + ", ".join(IONIC_NATURAL) + ".", "",
          "| Case | Prismatic Quest | Ionic count | Ionic effect | Ionic error |", "|---|---|---:|---|---|"]
    for r in io["resolver"]:
        if "ionic_count" in r:
            err = f"{r['ionic_error']['field']}" if r["ionic_error"] else "none"
            L.append(f"| {r['case']} | {', '.join(r['prismatic_quests']) or 'none'} | {r['ionic_count']} | "
                     f"{r['ionic_active_effect']} | {err} |")
        else:
            L.append(f"| {r['case']} | | | | {', '.join(e['entity'] + ' ' + e['field'] for e in r['errors'])} |")
    L += ["", f"Direct fight Annie + Yunara vs Taric + Neeko, seed 0: {_j({k: {x: v.get(x) for x in ('outcome', 'end_reason', 'reason')} for k, v in io['fight']['results'].items()})}", ""]
    cb = d["combined_profile"]
    L += ["## Combined profile", ""]
    for c in cb["paired"]:
        L += render_paired(c)
    L += ["Census over every smoke record (three paired matchups × 64 seeds × 2 orientations, then two mirrors × 64 "
          "seeds); categories sum to the fights attempted:", "",
          "| Profile | Fights | Outcomes | Unsupported fields | Assumption-dependent by sensitivity | Cone casts |",
          "|---|---:|---|---|---|---:|"]
    for p, c in cb["census"].items():
        L.append(f"| `{p}` | {c['fights']} | {_j({k: v for k, v in c['outcomes'].items() if v})} | "
                 f"{_j(c['unsupported_fields'])} | {_j(c['assumption_dependent_by_sensitivity'])} | {c['cone_casts']} |")
    L += ["", "Sensitivity: `<path>_only` means changing that assumption alone changes the result and changing the other "
          "alone does not; `each_alone` means changing either alone does; `joint_only` means only changing both together "
          f"does (seeds {cb['census']['flex-v2-strict']['joint_only_seeds']}).", "",
          f"Strict by matchup: {_j(cb['census']['flex-v2-strict']['by_matchup'])}", "", "## Hashes", ""]
    for grp, hs in d["hashes"].items():
        for n, h in hs.items():
            L.append(f"- {grp} `{n}`: `{h}`")
    L += ["", "```sh", "python -m tft_set19.four_unit_v2 corrections", "python -m tft_set19.four_unit_v2 profiles", "```", ""]
    return "\n".join(L)


def _strip_traces(d: Any) -> Any:
    """Keep the published JSON small: per-seed fixture traces are reproducible from the command."""
    if isinstance(d, dict):
        return {k: _strip_traces(v) for k, v in d.items() if k != "trace"}
    if isinstance(d, list):
        return [_strip_traces(v) for v in d]
    return d


@V.operation
def write(out: Path = V.EXAMPLES) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    d = collect()
    p = out / "corrections.json"
    p.write_text(json.dumps(_strip_traces(d), indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    md = out / "corrections_report.md"
    md.write_text(render(d), encoding="utf-8")
    return [p, md]
