"""Paired coach rollouts. The only policy input is an observation and opening history."""
from . import coach_lab as lab
from . import paired_policy as policy
from .planning_checkpoint import reach


def opening_ref(choices):
    return "switch_now" if "switch_now" in choices else "keep_now"


def continuations(obs, opening, target):
    # A visible offer for an already completed target is skipped by the
    # controller. Such a carry must already have a legal field action to pivot.
    legal = [a for a in obs["legal_actions"] if a["type"] != "buy" or
             obs["owned_copies"].get(a["champion"], 0) < 3]
    keep, switch = lab.targets({**obs, "legal_actions": legal})
    descriptions = [("continue", target, opening.endswith("_later")),
                    ("keep_free", keep, False), ("keep_roll", keep, True)]
    if switch is not None:
        descriptions.extend([("switch_free", switch, False), ("switch_roll", switch, True)])
    canonical, aliases, keys = {}, {}, {}
    for label, carry, roll in descriptions:
        effective = roll and obs["owned_copies"].get(carry, 0) < 3
        key = (carry, effective)
        if key not in keys:
            keys[key] = label
            canonical[label] = key
        aliases[label] = keys[key]
    return canonical, aliases


def suffix_policy(label, arms, opening, target):
    if label == "continue":
        return lab.controller(opening, target)
    carry, roll = arms[label]
    return lab.controller("keep_later" if roll else "keep_free", carry)


def outcome(lobby):
    seat = lobby.spec.coach_seat
    # A stopped prefix can already contain the next round's opening entry.
    if lobby.conservation_errors() or any(rd["settlement"]["conservation_errors"]
                                         for rd in lobby.rounds_log if "settlement" in rd):
        raise ValueError("copy conservation failed during coach rollout")
    return {"alive": int(lobby.alive[seat]), "hp": lobby.hp[seat],
            "gold": lobby.sessions[seat].gold, "placement": lobby.placement.get(seat)}


def decision(cp, model):
    obs = cp.observation
    arms, aliases = continuations(obs, cp.opening_plan, cp.opening_target)
    x = policy.features(obs, (cp.opening_plan, cp.opening_target))
    label = policy.choose(model, x, arms, "continue")
    controller = suffix_policy(label, arms, cp.opening_plan, cp.opening_target)
    first = controller(obs)
    original = lab.controller(cp.opening_plan, cp.opening_target)(obs)
    if first not in obs["legal_actions"] or original not in obs["legal_actions"]:
        raise ValueError("controller proposed an illegal checkpoint action")
    return label, controller, first, original, aliases


def paired_checkpoint(start, seed, plan, target, expected):
    cp = reach(start.spec, seed, plan, target)
    data = {"opening": plan, "target": target, "status": cp.status, "prefix": cp.prefix_length,
            "stage": cp.stop_stage}
    if cp.status != "reached":
        if outcome(cp.branch()) != expected:
            raise ValueError("terminal coach outcome differs from full rollout")
        return data
    obs = cp.observation
    arms, aliases = continuations(obs, plan, target)
    results = {label: outcome(cp.fork(suffix_policy(label, arms, plan, target))) for label in arms}
    if results["continue"] != expected:
        raise ValueError("checkpoint continuation differs from ordinary opening")
    return {**data, "x": policy.features(obs, (plan, target)), "reference": "continue",
            "outcomes": {k: v["alive"] for k, v in results.items()}, "aliases": aliases}


def training_case(start, seed, v1):
    lobby, obs = lab.begin(start, seed)
    choices = lab.options(obs)
    reference = opening_ref(choices)
    original = lab.recommend(v1, obs)["plan"]
    results = lab.play_options(start, seed, lobby, obs)
    other = [name for name in choices if name != reference]
    mix = [reference, other[(seed - 34000) % len(other)]]
    checks = {p: paired_checkpoint(start, seed, p, choices[p], results[p]) for p in mix}
    return {"start": start.id, "family": start.family, "seed": seed, "x": policy.features(obs),
            "reference": reference, "choices": choices, "v1": original, "full": results,
            "outcomes": {k: v["alive"] for k, v in results.items()}, "mix": mix, "checks": checks}
