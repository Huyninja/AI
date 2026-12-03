"""Controlled trials at the eight-unit matched budget (milestone 2, checkpoint 2 follow-up).

The published head-to-head (``eight_front_anchor`` vs ``eight_back_carry``) changes units, duplicates, positions,
stars and Belt holders at once, so it cannot say which choice matters. Each trial here keeps a board's roster,
hexes, stars and opponent identical and changes one thing:

* ``belts_front_anchor``: ``eight_front_anchor`` with its two Belts on the 2-star Taric and Annie (shipped) or on its
  1-star Karthus and Yunara; opponent ``eight_back_carry`` unchanged.
* ``belts_back_carry``: ``eight_back_carry`` with its Belts on the 2-star Karthus and Yunara (shipped) or on its
  1-star Taric and Annie; opponent ``eight_front_anchor`` unchanged.
* ``position_back_carry``: ``eight_back_carry`` with its 2-star Belted carries in the back corners (shipped, r4c1 and
  r4c7) or moved to r4c3 and r4c5; nothing else changes; opponent ``eight_front_anchor``.

Every variant is fought on the same development seeds (950000-950063) from both seats, under ``flex-v2-board`` and
under ``flex-v2-board-checked``, against two fixed opponents: the cross board (the published matchup, which one side
wins on nearly every seed) and the trial's own base board (a near-even mirror, where a change is visible in the
win counts). Each fight also records the HP margin (trial board's surviving HP minus the opponent's), so a change
that moves margins without flipping outcomes is still measured; paired seeds are compared with a sign test. ``belt_swap_checksum`` moves both boards' Belts at once (a joint change, reported
as an independent check, not a trial). Development results only: not training data and not certification.

``python -m tft_set19.full_board_trials`` writes ``examples/full_board/trials.json`` and ``trials.md``.
"""

from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path
from typing import Any

from . import four_unit_v2 as V
from . import full_board as FB

BELT = "DA_Component_GiantsBelt"
PROFILES = (FB.PROFILE, FB.CHECKED)


def with_belts(doc: dict[str, Any], holders: list[tuple[str, int]], name: str) -> dict[str, Any]:
    """``doc`` with Belts on exactly the units given as (champion, star); nothing else changes."""
    d = copy.deepcopy(doc)
    d["name"] = name
    for u in d["units"]:
        u.pop("item", None)
    for champ, star in holders:
        hits = [u for u in d["units"] if u["champion"] == champ and u["star"] == star]
        if len(hits) != 1:
            raise ValueError(f"{name}: {len(hits)} units are {champ} {star}-star")
        hits[0]["item"] = BELT
    return d


def moved(doc: dict[str, Any], moves: dict[str, tuple[int, int]], name: str) -> dict[str, Any]:
    """``doc`` with the units of the given slots moved to new (row, col); nothing else changes."""
    d = copy.deepcopy(doc)
    d["name"] = name
    for u in d["units"]:
        if u.get("slot") in moves:
            u["row"], u["col"] = moves[u["slot"]]
    return d


def trials() -> dict[str, dict[str, Any]]:
    X, Y = FB.load("eight_front_anchor"), FB.load("eight_back_carry")
    return {
        "belts_front_anchor": {
            "changed": "Belt holders only", "opponent": Y,
            "base": with_belts(X, [("DA_Taric19", 2), ("DA_Annie19", 2)], "front_anchor, Belts on 2-star Taric/Annie"),
            "variant": with_belts(X, [("DA_Karthus19", 1), ("DA_Yunara19", 1)],
                                  "front_anchor, Belts on 1-star Karthus/Yunara")},
        "belts_back_carry": {
            "changed": "Belt holders only", "opponent": X,
            "base": with_belts(Y, [("DA_Karthus19", 2), ("DA_Yunara19", 2)], "back_carry, Belts on 2-star Karthus/Yunara"),
            "variant": with_belts(Y, [("DA_Taric19", 1), ("DA_Annie19", 1)], "back_carry, Belts on 1-star Taric/Annie")},
        "position_back_carry": {
            "changed": "two hexes only", "opponent": X,
            "base": moved(Y, {}, "back_carry, 2-star carries in the corners (r4c1, r4c7)"),
            "variant": moved(Y, {"Karthus_2": (4, 3), "Yunara_2": (4, 5)},
                             "back_carry, 2-star carries centred (r4c3, r4c5)")},
    }


def _same_except(a: dict[str, Any], b: dict[str, Any], what: str) -> None:
    """Fail unless the two boards differ only in ``what`` (Belt holders, or hexes)."""
    key = (lambda u: (u["champion"], u["star"], u.get("item"))) if what == "hexes" else \
        (lambda u: (u["champion"], u["star"], u["row"], u["col"]))
    if a["level"] != b["level"] or sorted(map(key, a["units"])) != sorted(map(key, b["units"])):
        raise ValueError(f"{a['name']} and {b['name']} differ in more than their {what}")


def margin(o: dict[str, Any], seat: str) -> float:
    """Surviving HP of the trial board's side minus the opponent's (shields excluded) at the end of the fight."""
    hp = {"blue": 0.0, "red": 0.0}
    for u in o.get("survivors") or ():
        hp[u["unit"].split(":", 1)[0]] += u["hp"]
    other = "red" if seat == "blue" else "blue"
    return round(hp[seat] - hp[other], 2)


def sign_test(plus: int, minus: int) -> float:
    """Two-sided exact binomial p-value for ``plus`` vs ``minus`` non-tied pairs at 1/2."""
    from math import comb
    n, k = plus + minus, min(plus, minus)
    if n == 0:
        return 1.0
    return round(min(1.0, 2 * sum(comb(n, i) for i in range(k + 1)) / 2 ** n), 4)


def _side(o: dict[str, Any], seat: str) -> str:
    """The trial board's result in one record: win, loss, draw, timeout, assumption_dependent or refused."""
    out = o["outcome"]
    if out in ("blue", "red"):
        return "win" if out == seat else "loss"
    return {"unresolved": "timeout", "unsupported": "refused"}.get(out, out)


RESULTS = ("win", "loss", "draw", "timeout", "assumption_dependent", "refused")


def run_trial(t: dict[str, Any], seeds=FB.SEEDS) -> dict[str, Any]:
    _same_except(t["base"], t["variant"], "hexes" if t["changed"] == "two hexes only" else "items")
    FB.matched_budget([t["base"], t["variant"]])
    FB.matched_budget([t["opponent"]])
    out: dict[str, Any] = {"changed": t["changed"], "base": t["base"]["name"], "variant": t["variant"]["name"],
                           "opponent": t["opponent"]["name"], "opponents": {}}
    for opp_key, opp in (("cross", t["opponent"]), ("base_mirror", t["base"])):
        o_out: dict[str, Any] = {"opponent": opp["name"], "profiles": {}}
        for p in PROFILES:
            res = {}
            for seat in ("blue", "red"):
                rows = []
                for sd in seeds:
                    r: dict[str, Any] = {"seed": sd}
                    for which in ("base", "variant"):
                        a, b = (t[which], opp) if seat == "blue" else (opp, t[which])
                        o = V.fight(a, b, seed=sd, profile_name=p)
                        r[which] = _side(o, seat)
                        r[which + "_margin"] = margin(o, seat)
                        if o["outcome"] == "assumption_dependent":
                            r[which + "_profile_result"] = _side({"outcome": o["profile_outcome"]}, seat)
                    rows.append(r)
                tally = {w: {k: sum(x[w] == k for x in rows) for k in RESULTS} for w in ("base", "variant")}
                paired = {"both_win": sum(x["base"] == x["variant"] == "win" for x in rows),
                          "variant_only": sum(x["variant"] == "win" and x["base"] != "win" for x in rows),
                          "base_only": sum(x["base"] == "win" and x["variant"] != "win" for x in rows),
                          "neither": sum(x["base"] != "win" and x["variant"] != "win" for x in rows)}
                plus = sum(x["variant_margin"] > x["base_margin"] for x in rows)
                minus = sum(x["variant_margin"] < x["base_margin"] for x in rows)
                diff = [x["variant_margin"] - x["base_margin"] for x in rows]
                paired["sign_test_p"] = sign_test(paired["variant_only"], paired["base_only"])
                res[seat] = {"tally": tally, "paired": paired,
                             "margin": {"base_mean": round(sum(x["base_margin"] for x in rows) / len(rows), 1),
                                        "variant_mean": round(sum(x["variant_margin"] for x in rows) / len(rows), 1),
                                        "mean_difference": round(sum(diff) / len(diff), 1), "variant_higher": plus,
                                        "base_higher": minus, "tied": len(rows) - plus - minus,
                                        "sign_test_p": sign_test(plus, minus)},
                             "rows": rows}
            o_out["profiles"][p] = res
        o_out["scope"] = scope(out, o_out)
        out["opponents"][opp_key] = o_out
    return out


SIGNIFICANCE = 0.05


def scope(tr: dict[str, Any], opp: dict[str, Any]) -> dict[str, Any]:
    """Per seat and profile, a direction needs an exact sign test at p < 0.05: first on the seeds the two boards
    decide differently (one wins, the other does not), otherwise on the paired HP margins. A recommendation needs the
    same direction from both seats under the frozen profile, and the checked profile must not point the other way.
    Its scope is this budget, these boards, this opponent and these development seeds."""
    verdicts = []
    for p, res in opp["profiles"].items():
        for seat, r in res.items():
            pr, m = r["paired"], r["margin"]
            if sign_test(pr["variant_only"], pr["base_only"]) < SIGNIFICANCE:
                verdicts.append((p, seat, "variant" if pr["variant_only"] > pr["base_only"] else "base", "wins"))
            elif m["sign_test_p"] < SIGNIFICANCE:
                verdicts.append((p, seat, "variant" if m["variant_higher"] > m["base_higher"] else "base", "margin"))
            else:
                verdicts.append((p, seat, "even", "wins and margin"))
    frozen = {v for p, _s, v, _w in verdicts if p == FB.PROFILE}
    checked = {v for p, _s, v, _w in verdicts if p == FB.CHECKED}
    if len(frozen) == 1 and "even" not in frozen and checked <= frozen | {"even"}:
        better = tr["variant"] if frozen == {"variant"} else tr["base"]
        basis = sorted({w for p, _s, _v, w in verdicts if p == FB.PROFILE})
        outcome_note = "" if "wins" in basis else " (outcomes unchanged; only the HP margin differs)"
        text = (f"prefer '{better}' ({tr['changed']} differ; basis: {', '.join(basis)}){outcome_note} against "
                f"'{opp['opponent']}' at the level-8, 20-unit-gold budget; development seeds only")
    else:
        better = None
        text = ("no recommendation against '" + opp["opponent"] + "': " +
                ("no difference in wins or margins" if frozen == {"even"} else
                 "the two seats or the two rule sets disagree"))
    return {"verdicts": [list(v) for v in verdicts], "prefer": better, "text": text,
            "applies_to": {"budget": {k: FB.BUDGET[k] for k in ("level", "unit_gold_ceiling", "stars", "belts")},
                           "opponent": opp["opponent"], "seeds": [FB.SEEDS[0], FB.SEEDS[-1]],
                           "profiles": list(PROFILES)}}


def belt_swap_checksum(profile_name: str = FB.PROFILE, seeds=FB.SEEDS) -> dict[str, Any]:
    """Both boards' Belts moved at once: the front anchor's onto its 1-star Karthus/Yunara, the back carry's onto its
    1-star Taric/Annie; everything else fixed. Counts the anchor formation's wins over both orientations."""
    X = with_belts(FB.load("eight_front_anchor"), [("DA_Karthus19", 1), ("DA_Yunara19", 1)], "front_anchor (Belts back)")
    Y = with_belts(FB.load("eight_back_carry"), [("DA_Taric19", 1), ("DA_Annie19", 1)], "back_carry (Belts front)")
    blue = [V.fight(X, Y, seed=sd, profile_name=profile_name)["outcome"] for sd in seeds]
    red = [V.fight(Y, X, seed=sd, profile_name=profile_name)["outcome"] for sd in seeds]
    return {"profile": profile_name, "anchor_wins_as_blue": blue.count("blue"), "anchor_wins_as_red": red.count("red"),
            "anchor_wins": blue.count("blue") + red.count("red"), "fights": len(blue) + len(red),
            "outcomes_anchor_blue": {k: blue.count(k) for k in sorted(set(blue))},
            "outcomes_anchor_red": {k: red.count(k) for k in sorted(set(red))}}


@V.operation
def collect() -> dict[str, Any]:
    return {"schema": "tft-full-board-trials/v1", "profiles": {p: V.profile(p)["sha256"] for p in PROFILES},
            "seeds": [FB.SEEDS[0], FB.SEEDS[-1]], "budget": FB.BUDGET,
            "trials": {k: run_trial(t) for k, t in trials().items()},
            "belt_swap_checksum": belt_swap_checksum()}


def _p(x: float) -> str:
    return "<0.0001" if x < 0.0001 else f"{x:.4f}"


def render(d: dict[str, Any]) -> str:
    L = ["# Controlled trials at the eight-unit budget", "",
         "Development replays on seeds " f"{d['seeds'][0]}-{d['seeds'][1]}, both seats, paired by seed. Each trial "
         "keeps the roster, stars, opponent and every other hex or item fixed and changes one thing. Not training "
         "data and not certification. Regenerate with `python -m tft_set19.full_board_trials`.", "",
         "Profiles: " + ", ".join(f"`{p}` (`{h[:16]}…`)" for p, h in d["profiles"].items()) + ".", ""]
    for k, tr in d["trials"].items():
        L += [f"## {k}: {tr['changed']}", "", f"Base `{tr['base']}`; variant `{tr['variant']}`.", ""]
        for opp in tr["opponents"].values():
            L += [f"Opponent `{opp['opponent']}`:", "",
                  "| Profile | Trial seat | Base W/L/D/T/AD/R | Variant W/L/D/T/AD/R | Variant only / base only wins | p | "
                  "Mean HP margin base → variant | Variant higher / lower / tied | p |",
                  "|---|---|---|---|---|---:|---|---|---:|"]
            for p, res in opp["profiles"].items():
                for seat, r in res.items():
                    f = lambda t: "/".join(str(t[x]) for x in RESULTS)  # noqa: E731
                    pr, m = r["paired"], r["margin"]
                    L.append(f"| `{p}` | {seat} | {f(r['tally']['base'])} | {f(r['tally']['variant'])} | "
                             f"{pr['variant_only']} / {pr['base_only']} | {_p(pr['sign_test_p'])} | "
                             f"{m['base_mean']} → {m['variant_mean']} | "
                             f"{m['variant_higher']} / {m['base_higher']} / {m['tied']} | {_p(m['sign_test_p'])} |")
            L += ["", f"Scope: {opp['scope']['text']}.", ""]
    c = d["belt_swap_checksum"]
    L += ["## Checksum: both boards' Belts moved at once", "",
          f"Under `{c['profile']}`, with the front anchor's Belts on its 1-star Karthus/Yunara and the back carry's on "
          f"its 1-star Taric/Annie, the anchor formation wins {c['anchor_wins']}/{c['fights']} "
          f"({c['anchor_wins_as_blue']} as blue, {c['anchor_wins_as_red']} as red). This is a joint change, not a "
          "controlled trial.", "", "W/L/D/T/AD/R: win, loss, draw (mutual elimination), timeout, assumption-dependent, "
          "refused, for the trial board. p: two-sided exact sign test (wins: seeds decided differently; margin: paired "
          "seeds with different margins); a direction counts at p < 0.05. HP margin: the trial board's surviving HP minus the opponent's at the end "
          "(shields excluded; for an assumption-dependent fight, the profile run's margin).", ""]
    return "\n".join(L)


@V.operation
def write(out: Path = FB.OUT) -> list[Path]:
    d = collect()
    p = out / "trials.json"
    p.write_text(json.dumps(d, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    md = out / "trials.md"
    md.write_text(render(d), encoding="utf-8")
    return [p, md]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m tft_set19.full_board_trials", description=__doc__.split("\n")[0])
    ap.parse_args(argv)
    for p in write():
        print(p)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
