"""Nested family-grouped selection for the preregistered two-stage coach."""

from collections import Counter, defaultdict
from functools import cache

from . import paired_policy
from .coach_lab import PLANS
from .starts import ECONOMIES, SITUATIONS
from .two_stage_rollout import opening_ref


ORDER = ("fixed", "guarded", "knn")
FOLDS = tuple(range(4))
FAMILY_FOLDS = {
    f"{economy}-{situation}": (i + j) % 4
    for i, economy in enumerate(ECONOMIES) for j, situation in enumerate(SITUATIONS)
}


def fold(family):
    """Use the generator's economy and situation order for stable grouped folds."""
    if family not in FAMILY_FOLDS:
        raise ValueError(f"unrecognized development family: {family}")
    return FAMILY_FOLDS[family]


def _checkpoints(rows):
    reached = []
    for row in rows:
        reference = opening_ref(row["choices"])
        other = [plan for plan in PLANS if plan in row["choices"] and plan != reference]
        mixture = [reference, other[(row["seed"] - 34000) % len(other)]]
        if row["reference"] != reference or row["mix"] != mixture or set(row["checks"]) != set(mixture):
            raise ValueError("development checkpoint mixture differs from preregistration")
        for plan in mixture:
            cp = row["checks"][plan]
            if cp["status"] == "reached":
                if cp["reference"] != "continue" or cp["outcomes"]["continue"] != row["outcomes"][plan]:
                    raise ValueError("checkpoint continue outcome differs from the selected opening")
                reached.append({"start": row["start"], "seed": row["seed"], "x": cp["x"],
                                "reference": "continue", "outcomes": cp["outcomes"]})
    return reached


def _predictions(model, rows):
    # The opening can repeat across seeds. Cache only by the actual inputs to
    # choose, so two different choice sets cannot share a prediction in error.
    @cache
    def predict(x, feasible, reference):
        return paired_policy.choose(model, x, feasible, reference)

    return [predict(tuple(r["x"]), tuple(p for p in PLANS if p in r["choices"]), r["reference"]) for r in rows]


def _oof_summary(rows, oof):
    survival = Counter({"learned": 0, "fixed": 0, "v1": 0})
    changes = {name: {"changed": 0, "helped": 0, "harmed": 0, "tied": 0} for name in ("fixed", "v1")}
    for row in rows:
        plans = {"learned": oof[row["start"], row["seed"]], "fixed": row["reference"], "v1": row["v1"]}
        scored = {name: row["outcomes"][plan] for name, plan in plans.items()}
        survival.update(scored)
        for name, counts in changes.items():
            if plans[name] != plans["learned"]:
                counts["changed"] += 1
                delta = scored["learned"] - scored[name]
                counts[{1: "helped", -1: "harmed", 0: "tied"}[delta]] += 1
    return {"cases": len(rows), "survived": dict(survival),
            "survival_rate": {name: wins / len(rows) for name, wins in survival.items()},
            "opening_changes": changes}


def _start_diagnostics(rows, oof):
    grouped = defaultdict(list)
    for row in rows:
        grouped[row["start"]].append(row)
    result = {}
    for start, members in sorted(grouped.items()):
        # Report both within-seed discordance and an aggregate survival tie:
        # opposite effects on different seeds can cancel in the totals.
        totals = dict.fromkeys(PLANS, 0)
        discriminating = 0
        for row in members:
            outcomes = row["outcomes"]
            discriminating += len(set(outcomes.values())) > 1
            for plan in PLANS:
                actual = plan if plan in outcomes else plan.replace("switch_", "keep_")
                totals[plan] += outcomes[actual]
        result[start] = {
            "family": members[0]["family"], "fold": fold(members[0]["family"]),
            "discriminating_cases": discriminating, "wholly_tied": discriminating == 0,
            "aggregate_survival_tied": len(set(totals.values())) == 1, "plan_survived": totals,
            **_oof_summary(members, oof),
        }
    return result


def plan_folds(rows):
    """Fit frozen models; return OOF opening predictions and matching continuation models.

    Returns (opening, continuation, {(start, seed): plan}, {fold: continuation}, diagnostics).
    Only development case rows from training_case are consumed. Validation sees
    all opening cases, even when a checkpoint was never reached.
    """
    rows = sorted(rows, key=lambda row: (row["start"], row["seed"]))
    by_fold = {f: [] for f in FOLDS}
    seen = set()
    families = {}
    for row in rows:
        start, family = row["start"], row["family"]
        key = (start, row["seed"])
        if key in seen or families.setdefault(start, family) != family:
            raise ValueError("duplicate paired case or inconsistent family for development start")
        seen.add(key)
        by_fold[fold(family)].append(row)
    if not all(by_fold.values()):
        raise ValueError("development selection requires cases in each of the four family folds")
    checks = {f: _checkpoints(by_fold[f]) for f in FOLDS}

    @cache
    def opening_model(training_folds, variant):
        return paired_policy.fit((row for f in training_folds for row in by_fold[f]), "switch_now", variant)

    @cache
    def predict(training_folds, validation, variant):
        return _predictions(opening_model(training_folds, variant), by_fold[validation])

    def select(candidate_folds):
        # Each candidate sees exactly the same validation cases. Priority order
        # breaks equal aggregate wins across all included validation folds.
        scores = dict.fromkeys(ORDER, 0)
        for held in candidate_folds:
            train = tuple(f for f in candidate_folds if f != held)
            for variant in ORDER:
                plans = predict(train, held, variant)
                scores[variant] += sum(row["outcomes"][p] for row, p in zip(by_fold[held], plans))
        return {"chosen": max(ORDER, key=scores.get), "survived": scores,
                "cases": sum(len(by_fold[f]) for f in candidate_folds)}

    def continuation_model(training_folds):
        return paired_policy.fit((row for f in training_folds for row in checks[f]), "continue", "guarded")

    oof = {}
    continuations = {}
    folds = {}
    for held in FOLDS:
        train = tuple(f for f in FOLDS if f != held)
        inner = select(train)
        selected = predict(train, held, inner["chosen"])
        oof.update({(row["start"], row["seed"]): p for row, p in zip(by_fold[held], selected)})
        continuations[held] = continuation_model(train)
        folds[str(held)] = {
            "inner_selection": inner,
            "training_families": sorted({r["family"] for f in train for r in by_fold[f]}),
            "validation_families": sorted({r["family"] for r in by_fold[held]}),
            "training_reached_checkpoints": sum(len(checks[f]) for f in train),
            "validation": _oof_summary(by_fold[held], oof),
        }

    final = select(FOLDS)
    starts = _start_diagnostics(rows, oof)
    attempts = [cp for row in rows for cp in row["checks"].values()]
    reached = [cp for cp in attempts if cp["status"] == "reached"]
    counts = {
        "starts": len(starts), "families": len(set(families.values())), "cases": len(rows),
        "distinct_opening_observations": len({tuple(row["x"]) for row in rows}),
        "full_opening_rollouts": sum(len(row["outcomes"]) for row in rows),
        "checkpoint_attempts": len(attempts), "checkpoint_statuses": dict(sorted(Counter(
            cp["status"] for cp in attempts).items())),
        "reached_fit_checkpoints": len(reached),
        "distinct_continuation_observations": len({tuple(cp["x"]) for cp in reached}),
        "canonical_continuation_rollouts": sum(len(cp["outcomes"]) for cp in reached),
        "wholly_tied_starts": sum(start["wholly_tied"] for start in starts.values()),
        "discriminating_starts": sum(not start["wholly_tied"] for start in starts.values()),
        "aggregate_tied_starts": sum(start["aggregate_survival_tied"] for start in starts.values()),
    }
    diagnostics = {"variant_order": list(ORDER), "full_selection": final, "folds": folds,
                   "grouped_oof": _oof_summary(rows, oof), "per_start": starts, "counts": counts}
    return opening_model(FOLDS, final["chosen"]), continuation_model(FOLDS), oof, continuations, diagnostics
