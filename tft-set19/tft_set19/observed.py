"""Compare a recorded (observed) economy transition with the episode's settlement rules.

This is deliberately separate from the synthetic episode. A real broadcast can include augments,
items and actions outside the Ahri fixture, so the check works on one recorded boundary at a time
and only on fields the record marks ``observed``.

Record format (``tft-set19-observed-economy/1``)::

    {"schema": "tft-set19-observed-economy/1", "source": {...},
     "transitions": [{"id": "...", "boundary": "4-5 -> 4-6", "stage": "4-5",
                      "fields": {"<name>": {"value": ..., "status": "observed" | "inferred" | "unknown",
                                            "note": "..."}}}]}

A boundary runs from the end of the round's combat (before any settlement) to the start of the
next planning phase (before any player action). Field names:

* HUD totals: ``hud_gold_before``, ``hud_gold_after``; ``xp_before``, ``xp_after``, ``level_before``,
  ``level_after``.
* Inputs: ``result`` (win/loss/draw), ``streak_after`` ({"type", "length"}).
* Income components, each a separate fact: ``pvp_win_gold``, ``interest``, ``passive_income``,
  ``streak_gold``, ``other_income`` (augments, items, anything outside the model; may be negative).

A HUD total and the components that should explain it are different facts: a HUD difference is never
split into components, and components are never summed into a HUD value that was not observed.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .episode import load_rules_doc

OBS_SCHEMA = "tft-set19-observed-economy/1"
COMPONENTS = ("pvp_win_gold", "interest", "passive_income", "streak_gold")


class ObservedError(ValueError):
    pass


def _obs(fields: dict[str, Any], name: str) -> tuple[bool, Any]:
    f = fields.get(name)
    if not isinstance(f, dict) or f.get("status") != "observed":
        return False, None
    return True, f.get("value")


def predict_components(fields: dict[str, Any], rules: dict[str, Any]) -> dict[str, tuple[Any, str | None]]:
    """Model prediction per component, from observed inputs only. Value None means "cannot predict" + reason."""
    out: dict[str, tuple[Any, str | None]] = {}
    has_res, res = _obs(fields, "result")
    if has_res:
        counted = rules["draw_counts_as"] if res == "draw" else res
        out["pvp_win_gold"] = (int(rules["pvp_win_gold"]) if counted == "win" else 0, None)
    else:
        out["pvp_win_gold"] = (None, "result not observed")
    has_before, before = _obs(fields, "hud_gold_before")
    has_win, win_obs = _obs(fields, "pvp_win_gold")
    win_gold = win_obs if has_win else out["pvp_win_gold"][0]
    has_other, other = _obs(fields, "other_income")
    if not has_before:
        out["interest"] = (None, "hud_gold_before not observed")
    elif win_gold is None:
        out["interest"] = (None, "post-combat gold unknown: neither pvp_win_gold nor result observed")
    elif not has_other:
        out["interest"] = (None, "other_income not observed: augment or item gold before interest is possible")
    elif int(other or 0) != 0:
        out["interest"] = (None, "other_income is non-zero and its timing relative to interest is not recorded")
    else:
        basis = int(before) + int(win_gold)
        out["interest"] = (min(basis // int(rules["interest_per_gold"]), int(rules["interest_cap"])), None)
    out["passive_income"] = (int(rules["passive_income"]), None)
    has_streak, streak = _obs(fields, "streak_after")
    if has_streak:
        table = rules["streak_gold"]
        n = int(streak["length"])
        out["streak_gold"] = (int(table.get(str(n), table.get("6+", 0) if n >= 6 else 0)), None)
    else:
        out["streak_gold"] = (None, "streak_after not observed")
    return out


def compare_transition(t: dict[str, Any], rules: dict[str, Any]) -> list[dict[str, Any]]:
    fields = t.get("fields", {})
    pred = predict_components(fields, rules)
    rows = []

    def row(field: str, observed: Any, predicted: Any, status: str, reason: str | None = None) -> None:
        rows.append({"transition": t.get("id"), "boundary": t.get("boundary"), "field": field, "observed": observed,
                     "predicted": predicted, "status": status, "reason": reason})

    for c in COMPONENTS:
        has, v = _obs(fields, c)
        p, why = pred[c]
        if not has:
            row(c, None, p, "not_compared", f"{c} not observed")
        elif p is None:
            row(c, v, None, "not_compared", why)
        else:
            row(c, v, p, "match" if v == p else "mismatch")
    hb, before = _obs(fields, "hud_gold_before")
    ha, after = _obs(fields, "hud_gold_after")
    if not (hb and ha):
        row("hud_gold_change", None, None, "not_compared", "both HUD gold totals must be observed at this boundary")
    else:
        obs_delta = int(after) - int(before)
        comp = {c: _obs(fields, c) for c in COMPONENTS + ("other_income",)}
        if all(h for h, _ in comp.values()):
            s = sum(int(v) for _, v in comp.values())
            row("hud_gold_change vs recorded components", obs_delta, s, "match" if s == obs_delta else "mismatch",
                "record-internal consistency")
        else:
            row("hud_gold_change vs recorded components", obs_delta, None, "not_compared",
                "not every component is observed; a HUD total is not split into components")
        has_other, other = comp["other_income"]
        model = [pred[c][0] for c in COMPONENTS]
        if not has_other:
            row("hud_gold_change vs model", obs_delta, None, "not_compared",
                "other_income not observed: augments or actions outside the fixture may change gold")
        elif any(m is None for m in model):
            row("hud_gold_change vs model", obs_delta, None, "not_compared",
                "a model component lacks an observed input: "
                + "; ".join(pred[c][1] for c in COMPONENTS if pred[c][0] is None))
        else:
            p = sum(model) + int(other)
            row("hud_gold_change vs model", obs_delta, p, "match" if p == obs_delta else "mismatch",
                "model components plus the observed other_income")
    names = ("xp_before", "xp_after", "level_before", "level_after")
    vals = {n: _obs(fields, n) for n in names}
    if all(h for h, _ in vals.values()) and vals["level_before"][1] == vals["level_after"][1]:
        d = int(vals["xp_after"][1]) - int(vals["xp_before"][1])
        p = int(rules["auto_xp_per_round"])
        row("xp_change", d, p, "match" if d == p else "mismatch", "no player action happens inside the boundary")
    else:
        row("xp_change", None, None, "not_compared", "needs xp and level observed on both sides with no level-up")
    return rows


def compare_record(record: dict[str, Any], rules_path: str | Path | None = None) -> dict[str, Any]:
    if record.get("schema") != OBS_SCHEMA:
        raise ObservedError(f"observed record schema must be {OBS_SCHEMA!r}")
    doc = load_rules_doc(rules_path)
    rules = {k: v["value"] for k, v in doc["rules"].items()}
    rows = [r for t in record.get("transitions", []) for r in compare_transition(t, rules)]
    counts: dict[str, int] = {}
    for r in rows:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    return {"source": record.get("source"), "rows": rows, "counts": counts,
            "note": "Only fields marked observed at the recorded boundary are compared. Independent of the synthetic episode."}


def render(res: dict[str, Any]) -> str:
    L = ["| Transition | Boundary | Field | Observed | Predicted | Status | Reason |", "|---|---|---|---|---|---|---|"]
    for r in res["rows"]:
        L.append(f"| {r['transition']} | {r['boundary']} | {r['field']} | {r['observed']} | {r['predicted']} | "
                 f"{r['status']} | {r['reason'] or ''} |")
    L.append("")
    L.append("Counts: " + ", ".join(f"{k} {v}" for k, v in sorted(res["counts"].items())) + ". " + res["note"])
    return "\n".join(L)


def cmd_observed(args) -> int:
    rec = json.loads(Path(args.record).read_text(encoding="utf-8"))
    res = compare_record(rec, args.rules)
    print(render(res))
    if args.json:
        Path(args.json).write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
    return 1 if res["counts"].get("mismatch") and args.fail_on_mismatch else 0


def add_parser(sub) -> None:
    o = sub.add_parser("economy-observed", help="compare an observed economy record with the settlement rules")
    o.add_argument("record", help="observed economy record JSON")
    o.add_argument("--rules", help="settlement rules JSON (default rulesets/episode_rules_19_1.json)")
    o.add_argument("--json")
    o.add_argument("--fail-on-mismatch", action="store_true")
    o.set_defaults(func=cmd_observed)
