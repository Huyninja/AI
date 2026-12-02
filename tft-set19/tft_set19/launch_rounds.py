"""Replay the 19.1 launch-day round observations against the headless episode's code paths.

Input: ``research/rounds-19.1/launch-round-transitions.json`` (two Korean launch broadcasts, matches A and B).
These are live matches, not the synthetic Ahri/Taric fixture: each check rebuilds only the observed HUD state
(level, XP, gold, HP, streak, shop occupancy) on the episode fixture and drives the same methods the
episode uses. Nothing here predicts combat; results and HP losses are fed from the record.

Checks:

* ``buy_xp``: replay the observed XP purchases with the observed offer layout (shop must persist).
* ``paid_refresh``: replay the observed refreshes with simulator-supplied offers in the observed slots.
* ``hp_path``: feed each match's round results and HP losses to settlement; save and restore at the
  post-combat checkpoint; HP and streak must change once per fight.
* ``boundary``: start from each observed *before* checkpoint (damage and new streak already on the HUD),
  run the round start, and compare the *after* HUD. Gold is compared as a net visible total only; the
  model's split into interest, base income and streak gold is an assumption the record cannot see.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .episode import Episode, EpisodeError, load_episode, load_rules_doc

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_RECORD = ROOT / "research" / "rounds-19.1" / "launch-round-transitions.json"
BASE_FIXTURE = ROOT / "episodes" / "ahri_pair_vs_taric3_4-5_to_4-6.json"
NAME_TO_ID = {"Swain": "DA_Swain19", "Xayah": "DA_Xayah19", "Lux": "DA_Lux19", "Syndra": "DA_Syndra19"}
MATCH = {"16468804": "A", "16468609": "B"}
# placeholder opponents from the episode fixture; fed outcomes replace their fights, so they never fight here
OPPONENTS = ["../boards/red_taric3.json", "../boards/red_karthus2.json"]


def load_record(path: str | Path | None = None) -> dict[str, Any]:
    rec = json.loads(Path(path or DEFAULT_RECORD).read_text(encoding="utf-8"))
    if rec.get("schema_version") != 1 or rec.get("mode") != "observed_round_transition":
        raise EpisodeError("not a schema_version 1 observed_round_transition record")
    return rec


def _next_stage(stage: str) -> str:
    a, b = stage.split("-")
    return f"{a}-{int(b) + 1}"


def _streak(s: dict[str, Any]) -> dict[str, Any]:
    return {"type": s["kind"], "length": int(s["length"])}


def checkpoint_episode(stage: str, *, level: int, xp: int, gold: int, hp: int, streak: dict[str, Any],
                       offers: list[str | None] | None = None, rounds: list[str] | None = None,
                       seed: int = 19, episode: int = 0) -> Episode:
    """An episode whose state is an observed HUD state. ``offers=None`` leaves the shop empty for the caller."""
    rounds = rounds or [stage]
    patch = {
        "scenario_patch": {"player": {"level": level, "xp": xp, "gold": gold},
                           "current_shop": {"offers": offers if offers is not None else [None] * 5}},
        "episode": {"hp": hp, "streak": streak, "cutoff": _next_stage(rounds[-1]),
                    "rounds": [{"stage": s, "opponent": opp} for s, opp in zip(rounds, OPPONENTS)]},
    }
    return Episode(load_episode(BASE_FIXTURE, "base", patch), seed, episode)


def supply_offers(ep: Episode, occupied_1based: list[int]) -> None:
    """Setup only: draw a simulator shop (stream 'shop 0' of the stage), then return the copies in the slots the
    record shows empty to the pool, so copy accounting stays exact."""
    ep._draw_shop(ep.stage, paid=False)
    s = ep.shop
    for i in range(len(s.shop)):
        if i + 1 not in occupied_1based and s.shop[i] is not None:
            s._give(s.shop[i])
            s.shop[i] = None


def _occupied(ep: Episode) -> list[int]:
    return [i + 1 for i, c in enumerate(ep.shop.shop) if c is not None]


class Rows:
    def __init__(self) -> None:
        self.rows: list[dict[str, Any]] = []

    def add(self, check: str, where: str, field: str, observed: Any, model: Any, note: str = "",
            kind: str = "direct") -> None:
        self.rows.append({"check": check, "where": where, "field": field, "observed": observed, "model": model,
                          "status": "match" if observed == model else "mismatch", "kind": kind, "note": note})


def check_buy_xp(act: dict[str, Any], out: Rows, seed: int = 19) -> None:
    offers = [NAME_TO_ID[n] if n else None for n in act["shop_before_and_after"]]
    s0 = act["samples"][0]
    ep = checkpoint_episode(act["round"], level=act["level"], xp=s0["xp"], gold=s0["gold"], hp=50,
                            streak={"type": "loss", "length": 1}, offers=offers, seed=seed)
    where = f"match {MATCH[act['source']]} {act['round']}"
    out.add("buy_xp", where, "button price", act["button_displayed_price"], ep.spec.cp.xp_cost)
    for k, (a, b) in enumerate(zip(act["samples"], act["samples"][1:])):
        assert {"type": "buy_xp"} in ep.legal_actions()
        ep.step({"type": "buy_xp"})
        snap = ep.snapshot()
        tag = f"{where}, purchase {k + 1}"
        out.add("buy_xp", tag, "gold change", b["gold"] - a["gold"], ep.ledger[-1]["gold_delta"])
        out.add("buy_xp", tag, "gold", b["gold"], snap["gold"])
        out.add("buy_xp", tag, "xp", b["xp"], snap["xp"])
        out.add("buy_xp", tag, "level", act["level"], snap["level"])
        out.add("buy_xp", tag, "shop unchanged (same five positions)", offers, snap["shop"])


def check_paid_refresh(act: dict[str, Any], out: Rows, seed: int = 19) -> None:
    s0 = act["samples"][0]
    ep = checkpoint_episode(act["round"], level=act["level"], xp=act["xp"], gold=s0["gold"], hp=50,
                            streak={"type": "win", "length": 2}, seed=seed)
    supply_offers(ep, s0["occupied_slots"])
    where = f"match {MATCH[act['source']]} {act['round']}"
    out.add("paid_refresh", where, "button price", act["button_displayed_price"], ep.spec.cp.refresh_cost)
    out.add("paid_refresh", f"{where}, sample 0", "occupied slots", s0["occupied_slots"], _occupied(ep))
    changes = {tuple(p) for p in act["offer_identities_changed_between_sample_indices"]}
    for k in range(1, len(act["samples"])):
        a, b = act["samples"][k - 1], act["samples"][k]
        before = list(ep.shop.shop)
        refreshed = (k - 1, k) in changes
        if refreshed:
            ep.step({"type": "refresh"})
        snap = ep.snapshot()
        tag = f"{where}, sample {k - 1} -> {k} ({'refresh' if refreshed else 'no action'})"
        out.add("paid_refresh", tag, "gold change", b["gold"] - a["gold"],
                ep.ledger[-1]["gold_delta"] if refreshed else 0)
        out.add("paid_refresh", tag, "gold", b["gold"], snap["gold"])
        out.add("paid_refresh", tag, "occupied slots", b["occupied_slots"], _occupied(ep))
        out.add("paid_refresh", tag, "offer identities changed", refreshed, ep.shop.shop != before)
        out.add("paid_refresh", tag, "level / xp", [act["level"], act["xp"]], [snap["level"], snap["xp"]])
    out.add("paid_refresh", f"{where}, final", "Buy XP available at 3 gold", False,
            {"type": "buy_xp"} in ep.legal_actions(), note="paid-actions.png shows the 4-gold button greyed at 3 gold")
    out.add("paid_refresh", where, "pool and shop copy accounting errors", [], ep.shop.conservation_errors())


def _pre_fight_streak(result: str, after: dict[str, Any]) -> dict[str, Any]:
    """Inferred: the streak before the fight that produced ``after``. With length 1 the earlier streak was of the
    other kind and its length is unknown; it cannot affect the checks (streak gold uses the new streak)."""
    kind = "win" if result == "win" else "loss"
    if after["kind"] != kind:
        raise EpisodeError("record streak disagrees with the round result")
    if after["length"] > 1:
        return {"type": kind, "length": after["length"] - 1}
    return {"type": "loss" if kind == "win" else "win", "length": 1}


def check_hp_path(src: dict[str, Any], out: Rows, seed: int = 19) -> None:
    m = MATCH[src["vod_id"]]
    rr = src["round_results"]
    bnds = {b["before"]["round"]: b for b in src["boundaries"]}
    first = bnds[rr[0]["round"]]["before"]
    ep = checkpoint_episode(rr[0]["round"], level=first["level"], xp=first["xp"], gold=first["gold"],
                            hp=rr[0]["precombat"]["hp"], streak=_pre_fight_streak(rr[0]["result"], first["streak"]),
                            rounds=[r["round"] for r in rr], seed=seed)
    for r in rr:
        where = f"match {m} {r['round']}"
        out.add("hp_path", where, "HP before the fight", r["precombat"]["hp"], ep.hp)
        rec = ep.settle_combat(outcome={"result": r["result"], "hp_loss": r["hp_loss"],
                                        "source": f"vod {src['vod_id']} round_results"})
        before = bnds[r["round"]]["before"]
        out.add("hp_path", where, "HP after settlement", r["settled"]["hp"], ep.hp)
        out.add("hp_path", where, "streak on the before side", _streak(before["streak"]), ep.streak)
        again = ep.settle_combat(r["round"], outcome={"result": r["result"], "hp_loss": r["hp_loss"]})
        out.add("hp_path", where, "HP after a second settle call", r["settled"]["hp"], ep.hp,
                note="settle_combat is idempotent" if again is rec else "NEW RECORD")
        back = Episode.restore(json.loads(json.dumps(ep.save())))
        back.step({"type": "continue"})
        after = bnds[r["round"]]["after"]
        out.add("hp_path", where, "HP after restore + round start", after["player_hp"], back.hp)
        out.add("hp_path", where, "streak after restore + round start", _streak(after["streak"]), back.streak)
        ep = back


def check_boundary(src: dict[str, Any], b: dict[str, Any], result: str, out: Rows, table: dict[str, Any],
                   prev_table: dict[str, Any] | None, seed: int = 19) -> None:
    m = MATCH[src["vod_id"]]
    bf, af = b["before"], b["after"]
    where = f"match {m} {bf['round']} -> {af['round']}"
    ep = checkpoint_episode(bf["round"], level=bf["level"], xp=bf["xp"], gold=bf["gold"], hp=bf["player_hp"],
                            streak=_streak(bf["streak"]), seed=seed)
    supply_offers(ep, [1, 2, 3, 4, 5])
    shop_before = list(ep.shop.shop)
    ep.settle_combat(outcome={"result": result, "already_applied": True, "source": f"vod {src['vod_id']} boundary"})
    cp = ep.snapshot()
    out.add("boundary", where, "checkpoint reproduces the before HUD (gold, HP, streak, level, XP)",
            [bf["gold"], bf["player_hp"], _streak(bf["streak"]), bf["level"], bf["xp"]],
            [cp["gold"], cp["hp"], cp["streak"], cp["level"], cp["xp"]])
    ep.step({"type": "continue"})
    a = ep.snapshot()
    out.add("boundary", where, "round label", af["round"], a["stage"])
    out.add("boundary", where, "level", af["level"], a["level"])
    out.add("boundary", where, "XP change (auto XP)", b["derived"]["xp_delta"], a["xp"] - cp["xp"])
    out.add("boundary", where, "HP unchanged at the boundary", af["player_hp"], a["hp"])
    out.add("boundary", where, "streak unchanged at the boundary", _streak(af["streak"]), a["streak"])
    out.add("boundary", where, "shop cards changed", b["derived"]["shop_cards_changed"], a["shop"] != [ep._ids(c) for c in shop_before])
    entries = ep.settlements[bf["round"]]["transition"]["entries"]
    split = {e["kind"]: e["gold_delta"] for e in entries if e["gold_delta"]}
    out.add("boundary", where, "net visible gold change", b["derived"]["net_visible_gold"], a["gold"] - cp["gold"],
            kind="assumed decomposition",
            note="model = " + " + ".join(f"{k} {v}" for k, v in split.items()) + "; record income_breakdown is null")
    if prev_table is not None:
        n = int(bf["streak"]["length"])
        prev = int(prev_table.get(str(n), prev_table.get("6+", 0) if n >= 6 else 0))
        cur = int(table.get(str(n), table.get("6+", 0) if n >= 6 else 0))
        out.add("boundary", where, "net visible gold change, previous streak table", b["derived"]["net_visible_gold"],
                a["gold"] - cp["gold"] - cur + prev, kind="assumed decomposition (previous table)",
                note=f"streak {bf['streak']['kind']} {n}: previous table pays {prev}, current {cur}")


def run_checks(path: str | Path | None = None, seed: int = 19) -> dict[str, Any]:
    rec = load_record(path)
    rules = load_rules_doc()["rules"]
    table = rules["streak_gold"]["value"]
    prev_table = rules["streak_gold"].get("previous_value")
    out = Rows()
    for act in rec["planning_actions"]:
        if act["kind"] == "buy_xp":
            check_buy_xp(act, out, seed)
        elif act["kind"] == "paid_refresh":
            check_paid_refresh(act, out, seed)
    for src in rec["sources"]:
        check_hp_path(src, out, seed)
        results = {r["round"]: r["result"] for r in src["round_results"]}
        for b in src["boundaries"]:
            check_boundary(src, b, results[b["before"]["round"]], out, table, prev_table, seed)
    rows = out.rows
    direct = [r for r in rows if r["kind"] == "direct"]
    return {"record": str(Path(path or DEFAULT_RECORD).name), "seed": seed, "rows": rows,
            "direct": {"match": sum(r["status"] == "match" for r in direct), "total": len(direct)},
            "decomposition": {k: {"match": sum(r["status"] == "match" for r in rows if r["kind"] == k),
                                  "total": sum(r["kind"] == k for r in rows)}
                              for k in sorted({r["kind"] for r in rows} - {"direct"})}}


def _fmt(v: Any) -> str:
    if isinstance(v, dict) and set(v) == {"type", "length"}:
        return f"{v['type']} {v['length']}"
    if isinstance(v, list) and len(v) == 5 and all(isinstance(x, (str, type(None))) for x in v):
        return "[" + ", ".join((x or "-").replace("DA_", "").replace("19", "") for x in v) + "]"
    return json.dumps(v) if isinstance(v, (list, dict)) else str(v)


def render(res: dict[str, Any]) -> str:
    L = ["| Check | Where | Field | Observed | Model | Status | Kind | Note |", "|---|---|---|---|---|---|---|---|"]
    for r in res["rows"]:
        L.append(f"| {r['check']} | {r['where']} | {r['field']} | {_fmt(r['observed'])} | {_fmt(r['model'])} | "
                 f"{r['status']} | {r['kind']} | {r['note']} |")
    d = res["direct"]
    L.append("")
    L.append(f"Direct checks: {d['match']} of {d['total']} match. "
             + "; ".join(f"{k}: {v['match']} of {v['total']} match" for k, v in res["decomposition"].items())
             + ". Decomposition rows compare net visible gold only; the income split is a labelled assumption.")
    return "\n".join(L)


def cmd_rounds_observed(args) -> int:
    res = run_checks(args.record, args.seed)
    print(render(res))
    if args.json:
        Path(args.json).write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
    if args.markdown:
        Path(args.markdown).write_text(render(res) + "\n", encoding="utf-8")
    return 0 if res["direct"]["match"] == res["direct"]["total"] else 1


def add_parser(sub) -> None:
    o = sub.add_parser("rounds-observed", help="replay the 19.1 launch round observations through the episode code")
    o.add_argument("record", nargs="?", help="observed round-transition JSON (default research/rounds-19.1/...)")
    o.add_argument("--seed", type=int, default=19, help="seed for simulator-supplied offers")
    o.add_argument("--json")
    o.add_argument("--markdown")
    o.set_defaults(func=cmd_rounds_observed)
