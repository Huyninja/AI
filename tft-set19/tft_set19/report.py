"""Plain-text rendering of an experiment result."""

from __future__ import annotations

from typing import Any

from .ruleset import load_ruleset

_NAMES: dict[str, str] | None = None


def _name(cid: str | None) -> str:
    global _NAMES
    if cid is None:
        return "-"
    if _NAMES is None:
        try:
            _NAMES = {c.id: c.name for c in load_ruleset().champions.values()}
        except Exception:  # pragma: no cover - names are cosmetic
            _NAMES = {}
    return _NAMES.get(cid, cid)


def _pct(x: float, digits: int = 1) -> str:
    return f"{100 * x:.{digits}f}%"


def _short_path(p: str) -> str:
    parts = p.replace("\\", "/").split("/")
    return "/".join(parts[-2:])


def _holdings(h: list[dict]) -> str:
    if not h:
        return "none"
    agg: dict[tuple, int] = {}
    for u in h:
        key = (u["champion"], u["star"], u["location"], u["items"])
        agg[key] = agg.get(key, 0) + 1
    parts = []
    for (cid, star, loc, items), n in agg.items():
        it = f", {items} item{'s' if items != 1 else ''}" if items else ""
        parts.append(f"{n}x {_name(cid)} {star}-star ({loc}{it})")
    return "; ".join(parts)


def _copies(d: dict) -> str:
    return ", ".join(f"{_name(k)} {v}" for k, v in d.items()) if d else "none"


def render(result: dict[str, Any]) -> str:
    L: list[str] = []
    sc = result["scenario"]
    L.append(f"TFT shop and economy experiment | Set {result['set']}, patch {result['patch']} | "
             f"Riot Data Dragon {result['data_version']} | {result['tool']}")
    L.append(f"Scenario : {sc['name']} ({_short_path(sc['file'])}, sha256 {sc['sha256'][:12]})")
    L.append(f"Run      : seed {result['seed']} | {result['trials_per_run']:,} trials per run | "
             f"workers {result['workers']} | total runtime {result['runtime_seconds_total']:.2f} s (measured) | "
             f"Python {result['python']}")
    L.append(f"Outcomes : {result['outcome_kind']}")

    for v in result["variants"]:
        L.append("")
        L.append("=" * 100)
        L.append(f"Variant: {v['name']} - {v['description']}")
        L.append("=" * 100)
        st = v["start"]
        L.append(f"Start    : level {st['level']} ({st['xp']} XP), {st['gold']} gold, "
                 f"{st['bench_free_slots']} free bench slots")
        L.append(f"Holdings : {_holdings(st['holdings'])}")
        L.append(f"Lobby    : opponents hold {_copies(st['opponents_held'])} | unseen {_copies(st['unseen_held'])} | "
                 f"other shops {_copies(st['other_shops_reserved'])}")
        L.append(f"Unlocks  : unlocked {', '.join(_name(c) for c in st['unlocked']) or 'none'} | pending guarantees "
                 f"{', '.join(_name(c) for c in st['pending_guarantees']) or 'none'} | special shop slots "
                 f"{st['special_shop_slots']}")
        shop = st["current_shop"]
        if isinstance(shop, list):
            shop_s = "[" + ", ".join(_name(c) for c in shop) + "] (already resolved)"
        else:
            shop_s = str(shop)
        L.append(f"Shop now : {shop_s}")
        tl = v["timeline"]
        eco = tl["economy"]
        if eco.get("model") == "fixture":
            L.append("Timeline : FIXTURE income and XP events (explicit, identical for every branch; not a full "
                     "round-economy model)")
        else:
            L.append(f"Timeline : base_plus_interest economy (assumption: base {eco['base']}, 1 per "
                     f"{eco['interest_per_gold']} gold up to {eco['interest_cap']}, streak {eco['streak_bonus']})")
        for ph in tl["phases"]:
            if ph["index"] == 0:
                L.append(f"  phase 0 '{ph['label']}': planning in progress")
                continue
            steps = []
            for s in tl["round_start_order"]:
                if s == "income":
                    steps.append(f"income +{ph['income']}" if eco.get("model") == "fixture" else "income (model)")
                elif s == "auto_xp" and ph["auto_xp"]:
                    steps.append(f"auto XP +{ph['auto_xp']}")
                elif s == "free_shop" and ph["free_shop"]:
                    steps.append("free shop (0 gold)")
                elif s == "opponent_purchases" and ph["opponent_purchases"]:
                    steps.append("opponents buy " + _copies(ph["opponent_purchases"]))
            extra = f"; resolved unlocks {', '.join(map(_name, ph['resolved_unlocks']))}" if ph["resolved_unlocks"] else ""
            L.append(f"  combat (participation only) -> phase {ph['index']} '{ph['label']}': "
                     + " -> ".join(steps) + extra)
        L.append(f"  deadline: {tl['deadline']}")
        for w in v["warnings"]:
            L.append(f"WARNING  : {w}")
        for e in v["edits"]:
            L.append(f"EDIT     : {e}")

        L.append("")
        rows = []
        for b in v["branches"]:
            if b["blocked"] and not b["runs"]:
                rows.append((b["name"], None))
            for r in b["runs"]:
                rows.append((b["name"] if r["label"] == "base" else f"{b['name']} [{r['label']}]", r))
        w = max([30] + [len(lbl) for lbl, _ in rows])
        hdr = (f"{'branch':<{w}} {'P(buy)':>7} {'95% CI (Wilson)':>17} {'P(see)':>7} {'end gold':>11} "
               f"{'rolls $':>8} {'XP $':>6} {'units $':>8} {'rolls':>6} {'secs':>6}")
        L.append(hdr)
        L.append("-" * len(hdr))
        for lbl, r in rows:
            if r is None:
                L.append(f"{lbl:<{w}} NOT RUN - unresolved rule (see notes)")
                continue
            m, se = r["mean"], r["stderr"]
            lo, hi = r["p_bought_ci95_wilson"]
            gold = f"{m['end_gold']:.2f}±{1.96 * se['end_gold']:.2f}"
            L.append(
                f"{lbl:<{w}} {_pct(r['p_bought']):>7} {('[' + _pct(lo) + ', ' + _pct(hi) + ']'):>17} "
                f"{_pct(r['p_seen_enough']):>7} {gold:>11} {m['spend_roll']:>8.2f} {m['spend_xp']:>6.2f} "
                f"{m['spend_units']:>8.2f} {m['rolls']:>6.2f} {r['runtime_seconds']:>6.2f}"
            )
        L.append("  P(buy) = owned the goal copies by the deadline. P(see) = target offers seen >= copies needed. "
                 "Money columns are means; end gold ± is a 95% normal interval.")
        for b in v["branches"]:
            plan = "; ".join(
                f"phase {s['phase']}: {s['do']}" + (f" to level {s['level']}" if s.get("level") else "")
                + (f" x{s['times']}" if s.get("times") else "") + (f" (max {s['max_rolls']})" if s.get("max_rolls") is not None else "")
                for s in b["plan"]
            ) or "no actions"
            tgt = b["target"]
            L.append(f"  {b['name']}: target {_name(tgt['champion'])} ({tgt['champion']}) to {tgt['owned_copies_goal']} "
                     f"copies (needs {b['copies_needed']}); reserve {b['min_gold_reserve']} gold; plan: {plan}")
            if b["description"]:
                L.append(f"      {b['description']}")
            for r in b["runs"]:
                lv = ", ".join(f"L{k}: {_pct(n / r['trials'], 1)}" for k, n in r["end_level"].items())
                hp = ", ".join(
                    ("no hit" if k == "-1" else f"phase {k}") + f" {_pct(n / r['trials'], 1)}" for k, n in r["hit_phase"].items()
                )
                extra = f"; planned XP failed in {r['xp_plan_failed']} trials" if r["xp_plan_failed"] else ""
                L.append(f"      [{r['label']}] end level {lv}; hits by phase {hp}; "
                         f"mean unbuyable sightings {r['mean']['unbuyable_sightings']:.3f}{extra}")
            for n in b["notes"]:
                L.append(f"      NOTE: {n}")
            for x in b["blocked"]:
                L.append(f"      UNRESOLVED: {x}")

        L.append("")
        L.append("Why the targets have different upgrade odds (exact, one fresh ordinary slot at the next refresh):")
        for t in v["targets"]:
            parts = []
            for lv, p in t["p_slot_by_level"].items():
                parts.append(f"level {lv}: {t['tier_odds_by_level'][lv]}% x {t['pool_at_next_refresh']}/"
                             f"{t['tier_pool_at_next_refresh']} = {p['exact']} = {_pct(p['value'], 3)}")
            L.append(f"  {t['name']} (tier {t['shop_tier']}, {t['price']} gold, {t['bag_size']}-copy pool; you own "
                     f"{t['owned_copies']}, others hold {t['outside_copies']}; {t['eligible_in_tier']} eligible "
                     f"tier-{t['shop_tier']} champions): " + "; ".join(parts))
        if len(v["targets"]) > 1:
            L.append("  The odds differ because each target sits in a different tier (different level odds), shares its "
                     "tier with a different number of champions and copies, has a different bag size and remaining "
                     "stock, and costs a different amount, which changes how many shops the same gold buys.")
        L.append("  These are odds of acquiring a unit, not of winning fights. A two-star 3-cost and a two-star "
                 "4-cost differ in stats, traits, items and board fit, so upgrade odds alone cannot rank their "
                 "combat value; combat simulation is a later milestone.")

        L.append("")
        L.append("Rules used (value, evidence status):")
        by_status: dict[str, list[str]] = {}
        for r in v["rules_used"]:
            by_status.setdefault(r["status"], []).append(f"{r['key']}={r['value']}")
        for status in ("documented", "historical_carry_forward", "assumption", "scenario_override"):
            if status in by_status:
                L.append(f"  {status:<25} " + ", ".join(by_status[status]))
        ov = v["mechanics_overrides"]
        L.append("Mechanics overrides : " + ("none" if not ov else "; ".join(
            f"SCENARIO OVERRIDE {o['key']}={o['value']} ({o['note']})" for o in ov)))
        a = v["assumptions"]
        L.append("Scenario assumptions:")
        for k in ("unseen_holdings", "opponent_purchases_before_deadline"):
            if k in a:
                L.append(f"  {k}: {a[k]}")
        for k, val in a.items():
            if k not in ("unseen_holdings", "opponent_purchases_before_deadline"):
                L.append(f"  {k}: {'not set (an affected branch returns an explanation or sensitivity run)' if val is None else val}")

    if len(result["variants"]) > 1:
        L.append("")
        L.append("Variant comparison, P(buy) [95% CI]:")
        names = [v["name"] for v in result["variants"]]
        branch_names = [b["name"] for b in result["variants"][0]["branches"]]
        L.append(f"  {'branch':<30}" + "".join(f"{n:>28}" for n in names))
        for bn in branch_names:
            row = f"  {bn:<30}"
            for v in result["variants"]:
                b = next((x for x in v["branches"] if x["name"] == bn), None)
                if not b or not b["runs"]:
                    row += f"{'n/a':>28}"
                    continue
                r = b["runs"][0]
                lo, hi = r["p_bought_ci95_wilson"]
                row += f"{_pct(r['p_bought']) + ' [' + _pct(lo) + ', ' + _pct(hi) + ']':>28}"
            L.append(row)

    L.append("")
    L.append("Coverage: run `python -m tft_set19 coverage` for the full mechanics coverage table.")
    return "\n".join(L)
