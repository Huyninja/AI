"""Play a frozen two-stage coach and trace its first departure from the opening-only game."""

import argparse
import json
from pathlib import Path

from . import coach_lab as lab
from . import paired_policy as policy
from . import two_stage_rollout as rollout
from .lobby import Lobby, load_lobby, replay


def _visible(obs):
    return {key: obs[key] for key in (
        "stage", "hp", "gold", "level", "xp", "xp_to_next", "streak", "board", "bench",
        "bench_free", "shop_locked", "shop_slots", "item_bench", "owned_copies", "refresh_cost",
    )}


def _describe_action(lobby, index, common):
    """Look up the actual legal action and its transaction, excluding settlement after a hold."""
    logged = lobby.actions[index]
    selected = {k: v for k, v in logged.items() if k not in ("stage", "seat")}
    legal = next(a for a in common.legal_actions(logged["seat"]) if
                 all(a.get(k) == v for k, v in selected.items()))
    # Non-hold actions create exactly one planning transaction as their first ledger event.
    # A hold ends the seat's planning. It has no transaction, even if it triggers settlement.
    entry = None
    delta = 0
    if legal["type"] != "hold":
        entry = lobby.ledger[len(common.ledger)]
        if (entry["when"], entry["stage"], entry["seat"], entry["kind"]) != (
            "planning", logged["stage"], logged["seat"], legal["type"]
        ):
            raise ValueError("action and economic ledger disagree at the first divergence")
        delta = entry["gold_delta"]
    return {"action": legal, "gold_delta": delta, "paid_gold": max(0, -delta),
            "ledger_seq": entry["seq"] if entry is not None else None}


def _divergence(continued, chosen, prefix):
    if continued.actions[:len(prefix)] != prefix or chosen.actions[:len(prefix)] != prefix:
        raise ValueError("the two policies did not share the checkpoint's complete action prefix")
    for index in range(len(prefix), min(len(continued.actions), len(chosen.actions))):
        left, right = continued.actions[index], chosen.actions[index]
        if left == right:
            continue
        coach = chosen.spec.coach_seat
        if left["seat"] != coach or right["seat"] != coach or left["stage"] != right["stage"]:
            raise ValueError("paired games first diverged before a common coach decision")
        common = replay(chosen.spec, chosen.seed, chosen.actions[:index])
        for branch in (continued, chosen):
            if branch.ledger[:len(common.ledger)] != common.ledger:
                raise ValueError("economic ledgers differ before the first divergent action")
        return index, {"action_index": index, "stage": right["stage"], "seat": coach,
                       "visible": _visible(common.observation(coach)),
                       "opening_only": _describe_action(continued, index, common),
                       "two_stage": _describe_action(chosen, index, common)}
    if len(continued.actions) != len(chosen.actions) or continued.result() != chosen.result():
        raise ValueError("paired games ended differently without a differing action")
    return len(continued.actions), None


def _endpoint(lobby):
    coach = lobby.spec.coach_seat
    eliminated = next((e["stage"] for e in lobby.ledger if e["kind"] == "eliminated"
                       and e["seat"] == coach), None)
    return {**rollout.outcome(lobby), "lobby_stopped_at": lobby.stage, "eliminated_at": eliminated}


def play(spec, seed, model):
    """Return (JSON decision trace, selected final Lobby) for one fixture and gameplay seed."""
    lab.require_coach_horizon(spec)
    opening_game = Lobby(spec, seed)
    seat = opening_game.advance()
    obs = opening_game.observation(seat)
    choices = lab.options(obs)
    reference = rollout.opening_ref(choices)
    opening = policy.choose(model["opening"], policy.features(obs), choices, reference)
    target = choices[opening]
    original = lab.controller(opening, target)
    first = original(obs)
    if first not in obs["legal_actions"]:
        raise ValueError("illegal opening recommendation")
    schedule = lab.TIMINGS[opening.split("_")[1]]
    cp = rollout.reach(spec, seed, opening, target)
    prefix = cp.branch().actions
    decision = None
    if cp.status == "reached":
        view = cp.observation
        label, controller, proposed, kept, aliases = rollout.decision(cp, model["continuation"])
        arms, _ = rollout.continuations(view, opening, target)
        carry, roll = arms[label]
        decision = {"visible": _visible(view), "label": label, "target": carry,
                    "paid_roll_stage": schedule if label == "continue" else ("5-1" if roll else None),
                    "proposed_first_action": proposed, "continue_first_action": kept, "aliases": aliases}
        chosen = cp.fork(controller)
        continued = opening_game.run(original)
    else:
        # Both policies specify the same game. Finish once, including opponents after coach elimination.
        chosen = continued = opening_game.run(original)
    common_count, difference = _divergence(continued, chosen, prefix)
    if replay(spec, seed, chosen.actions).result() != chosen.result():
        raise ValueError("selected game did not replay identically")
    summary = {"seed": seed, "coach_seat": seat,
               "opening": {"visible": _visible(obs), "plan": opening, "target": target,
                           "paid_roll_stage": schedule, "first_action": first, "reference": reference},
               "checkpoint": {"status": cp.status, "stage": cp.stop_stage, "placement": cp.placement,
                              "prefix_actions": len(prefix)},
               "decision": decision, "shared_prefix_actions": common_count,
               "first_differing_action": difference, "opening_only": _endpoint(continued),
               "two_stage": _endpoint(chosen), "replay_identical": True,
               "replay_actions": len(chosen.actions)}
    return summary, chosen


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture", type=Path)
    parser.add_argument("--model", required=True, type=Path)
    parser.add_argument("--seed", required=True, type=int)
    parser.add_argument("--replay-out", type=Path, help="full selected game for the lobby --replay command")
    args = parser.parse_args(argv)
    summary, chosen = play(load_lobby(args.fixture), args.seed, json.loads(args.model.read_bytes()))
    if args.replay_out is not None:
        args.replay_out.parent.mkdir(parents=True, exist_ok=True)
        args.replay_out.write_bytes((json.dumps(chosen.result(), separators=(",", ":")) + "\n").encode())
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
