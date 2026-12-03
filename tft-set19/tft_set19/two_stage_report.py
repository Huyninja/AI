"""Report paired cutoff outcomes and resample whole starts within evaluation family.

The headline estimand is the difference in survival rates across all start-seed
cases. A bootstrap draw samples the original number of starts with replacement
within each family, preserving every seed of every selected start. Both headline
comparisons use the same draw. Percentiles use linear interpolation.
"""

import math
import random
from collections import Counter, defaultdict

from .coach_lab import PLANS


ARMS = (*PLANS, "fixed", "v1", "opening", "two_stage")
HEADLINE = ("fixed", "opening")
BOOTSTRAP_SEED = 5101
BOOTSTRAP_DRAWS = 10_000


def _arm_summary(rows, arm):
    results = [row["arms"][arm] for row in rows]
    n = len(results)
    survived = sum(outcome["alive"] for outcome in results)
    placements = Counter(outcome["placement"] for outcome in results if outcome["placement"] is not None)
    placed = sum(placements.values())
    return {
        "survived": survived, "cases": n, "survival_rate": survived / n if n else None,
        "mean_hp": sum(r["hp"] for r in results) / n if n else None,
        "mean_gold": sum(r["gold"] for r in results) / n if n else None,
        "placement_missing": n - placed,
        "placement_counts": {str(place): count for place, count in sorted(placements.items())},
        "mean_observed_placement": sum(p * count for p, count in placements.items()) / placed if placed else None,
    }


def _directions(deltas):
    return {"two_stage_favored": sum(d > 0 for d in deltas), "other_favored": sum(d < 0 for d in deltas),
            "tied": sum(d == 0 for d in deltas)}


def _paired(rows, comparator):
    deltas = []
    by_start = Counter()
    for row in rows:
        delta = row["arms"]["two_stage"]["alive"] - row["arms"][comparator]["alive"]
        deltas.append(delta)
        by_start[row["start"]] += delta
    return {"survival_gain": sum(deltas) / len(rows) if rows else None,
            "cases": _directions(deltas), "starts": _directions(by_start.values())}


def _group(rows):
    return {"cases": len(rows), "starts": len({r["start"] for r in rows}),
            "reached": sum(r["reached"] for r in rows), "changed": sum(r["changed"] for r in rows),
            "first_action_changed": sum(r["first_action_changed"] for r in rows),
            "arms": {arm: _arm_summary(rows, arm) for arm in ARMS},
            "paired": {arm: _paired(rows, arm) for arm in ARMS if arm != "two_stage"}}


def _percentile(sorted_values, p):
    position = p * (len(sorted_values) - 1)
    lower, upper = math.floor(position), math.ceil(position)
    return sorted_values[lower] + (position - lower) * (sorted_values[upper] - sorted_values[lower])


def _intervals(by_family):
    strata = []
    for _, rows in sorted(by_family.items()):
        starts = defaultdict(lambda: [0, 0, 0])
        for row in rows:
            totals = starts[row["start"]]
            totals[0] += 1
            for i, comparator in enumerate(HEADLINE, start=1):
                totals[i] += row["arms"]["two_stage"]["alive"] - row["arms"][comparator]["alive"]
        strata.append([totals for _, totals in sorted(starts.items())])
    rng = random.Random(BOOTSTRAP_SEED)
    draws = {comparator: [] for comparator in HEADLINE}
    for _ in range(BOOTSTRAP_DRAWS):
        cases = fixed_gain = opening_gain = 0
        for population in strata:
            for n, fixed, opening in rng.choices(population, k=len(population)):
                cases += n
                fixed_gain += fixed
                opening_gain += opening
        draws["fixed"].append(fixed_gain / cases)
        draws["opening"].append(opening_gain / cases)
    result = {}
    for comparator, values in draws.items():
        values.sort()
        result[comparator] = [_percentile(values, 0.025), _percentile(values, 0.975)]
    return result


def summarize(rows):
    """Return JSON-compatible arm summaries, paired differences and promotion result."""
    rows = list(rows)
    if not rows:
        raise ValueError("at least one paired case is required")
    labels = {}
    keys = set()
    by_kind, by_family = defaultdict(list), defaultdict(list)
    for row in rows:
        start = row["start"]
        key = (start, row["seed"])
        if key in keys:
            raise ValueError(f"duplicate start/seed case: {key}")
        keys.add(key)
        pair = (row["kind"], row["family"])
        if labels.setdefault(start, pair) != pair:
            raise ValueError(f"kind or family varies within start: {start}")
        if row["changed"] and not row["reached"]:
            raise ValueError("a stage 5-1 change must occur in a reached case")
        if row["first_action_changed"] and not row["changed"]:
            raise ValueError("a changed first action must occur in a changed case")
        for arm in ARMS:
            if arm not in row["arms"] or row["arms"][arm]["alive"] not in (0, 1):
                raise ValueError(f"missing or invalid paired survival for {arm} at {key}")
        by_kind[row["kind"]].append(row)
        by_family[row["family"]].append(row)
    intervals = _intervals(by_family)
    overall = _group(rows)
    return {
        "overall": overall,
        "conditional": {flag: _group([row for row in rows if row[flag]]) for flag in ("reached", "changed")},
        "by_kind": {label: _group(group) for label, group in sorted(by_kind.items())},
        "by_family": {label: _group(group) for label, group in sorted(by_family.items())},
        "bootstrap": {"seed": BOOTSTRAP_SEED, "draws": BOOTSTRAP_DRAWS, "confidence": 0.95,
                      "unit": "start", "stratify_by": "family", "intervals": intervals},
        "promote": all(overall["paired"][arm]["survival_gain"] > 0 and intervals[arm][0] > 0 for arm in HEADLINE),
    }


def _number(value, fmt):
    return "—" if value is None else format(value, fmt)


def _counts(tallies):
    return " / ".join(str(tallies[key]) for key in ("two_stage_favored", "other_favored", "tied"))


def _points(value):
    return "—" if value is None else f"{100 * value:+.2f}"


def render(report):
    """Render the primary contrasts and descriptive breakdowns from a JSON report."""
    overall = report["overall"]
    status = "met" if report["promote"] else "unmet"
    lines = [
        "# Two-stage coach evaluation", "",
        f"The promotion criterion was **{status}** across {overall['cases']} paired cases from "
        f"{overall['starts']} starts. Promotion requires a strictly positive survival gain and lower "
        "confidence bound against each comparison policy.", "",
        "| Two-stage compared with | Survival gain (pp) | 95% interval (pp) |",
        "|---|---:|---:|",
    ]
    boot = report["bootstrap"]
    for arm in HEADLINE:
        lo, hi = boot["intervals"][arm]
        lines.append(f"| {arm} | {_points(overall['paired'][arm]['survival_gain'])} | "
                     f"[{_points(lo)}, {_points(hi)}] |")
    lines += ["", f"The intervals use {boot['draws']:,} paired bootstrap draws with seed {boot['seed']}. "
              "Each draw resamples whole starts within each family and retains every seed from "
              "each selected start. Bounds are the 2.5th and 97.5th percentiles.", "",
              "## Cutoff outcomes", "",
              "| Policy | Survived / cases | Survival | Mean HP | Mean gold | Mean observed place | "
              "Placement missing | Observed place × count |",
              "|---|---:|---:|---:|---:|---:|---:|---|"]
    for arm, s in overall["arms"].items():
        places = ", ".join(f"{p} × {s['placement_counts'][p]}" for p in sorted(s["placement_counts"], key=int))
        lines.append(f"| {arm} | {s['survived']} / {s['cases']} | {_number(s['survival_rate'], '.2%')} | "
                     f"{_number(s['mean_hp'], '.2f')} | {_number(s['mean_gold'], '.2f')} | "
                     f"{_number(s['mean_observed_placement'], '.2f')} | {s['placement_missing']} | {places or '—'} |")
    lines += ["", "## Paired survival outcomes", "",
              "Triples give the counts favoring the two-stage policy, favoring the comparison policy, "
              "and tied, in that order. Each start is counted once using its net gain across paired seeds.", "",
              "| Two-stage compared with | Survival gain (pp) | Cases | Starts |", "|---|---:|---:|---:|"]
    for arm, paired in overall["paired"].items():
        lines.append(f"| {arm} | {_points(paired['survival_gain'])} | {_counts(paired['cases'])} | "
                     f"{_counts(paired['starts'])} |")
    lines += ["", "## Stage 5-1 and subgroup results", "",
              f"The two-stage policy reached 5-1 in {overall['reached']} cases, changed the continuation in "
              f"{overall['changed']}, and changed the first action in {overall['first_action_changed']}. "
              "Conditional rows compare all policies on the same cases selected by the two-stage trajectory.", "",
              "| Group | Starts | Cases | Reached / changed / first action changed | Two-stage survival | "
              "Gain vs fixed (pp) | Gain vs opening (pp) | Cases vs fixed | Cases vs opening | "
              "Starts vs fixed | Starts vs opening |", "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for key, title in (("conditional", "5-1"), ("by_kind", "Kind"), ("by_family", "Family")):
        for name, group in report[key].items():
            s = group["arms"]["two_stage"]
            fixed, opening = (group["paired"][arm] for arm in HEADLINE)
            lines.append(f"| {title} · {name} | {group['starts']} | {group['cases']} | "
                         f"{group['reached']} / {group['changed']} / {group['first_action_changed']} | "
                         f"{s['survived']} / {s['cases']} ({_number(s['survival_rate'], '.2%')}) | "
                         f"{_points(fixed['survival_gain'])} | {_points(opening['survival_gain'])} | "
                         f"{_counts(fixed['cases'])} | {_counts(opening['cases'])} | "
                         f"{_counts(fixed['starts'])} | {_counts(opening['starts'])} |")
    return "\n".join(lines) + "\n"
