"""Two matched development policies for testing decisions against player-visible contention."""

from __future__ import annotations

from .opponent_policies import make_policy, stage_key
from .selection_draft import scripted_pick


NAMES = ("scout-commit", "scout-pivot")
AHRI = "DA_19_Ahri"
THRESHOLD = 3


def _copies(units, champion):
    return sum(3 ** (u["star"] - 1) for u in units if u["champion"] == champion)


def sightings(view, champion):
    """Latest dated champion count per observed living opponent. Fights reveal only starting boards."""
    scout = view["scouting"]
    live = ({p["seat"] for p in view["standings"] if p["alive"]} if "standings" in view
            else set(scout["available_seats"]))
    by_seat = {}
    for s in scout["last_seen"]:
        if s["seat"] in live:
            by_seat[s["seat"]] = {"seat": s["seat"], "source": "scout", "stage": s["observed_stage"],
                                  "board_copies": _copies(s["board"], champion), "bench_copies": _copies(s["bench"], champion)}
    for fight in view.get("personal_fights", []):
        target = fight["opponent_seat"]
        if target not in live:
            continue
        old = by_seat.get(target)
        # Combat follows scouting during the same round. An earlier bench cannot be added to a later board.
        if old is None or stage_key(fight["stage"]) >= stage_key(old["stage"]):
            by_seat[target] = {"seat": target, "source": "fight", "stage": fight["stage"],
                               "board_copies": _copies(fight["opponent_starting_board"], champion), "bench_copies": None}
    return [by_seat[k] for k in sorted(by_seat)]


def contention(view):
    seen = sightings(view, AHRI)
    # Count only current planning inspections and the last completed PvP round that this policy observed.
    stages = {view["stage"]}
    if view.get("personal_fights"):
        stages.add(view["personal_fights"][-1]["stage"])
    evidence = [s for s in seen if s["stage"] in stages]
    n = sum(s["board_copies"] + (s["bench_copies"] or 0) for s in evidence)
    owned = view["owned_copies"].get(AHRI, 0)
    return {"own_copies": owned, "observed_copies": n, "sightings": evidence, "threshold": THRESHOLD,
            "pivot": n >= THRESHOLD and owned < 2}


class ScoutPolicy:
    def __init__(self, name):
        if name not in NAMES:
            raise ValueError(f"unknown scouting policy {name!r}")
        self.adaptive = name == "scout-pivot"
        self.commit = make_policy("seat6_ahri_contest")
        self.level = make_policy("seat2_fast8")

    def __call__(self, view, choices):
        if view["phase"] == "selection":
            return choices.index(scripted_pick(choices))
        previous = {s["seat"]: stage_key(s["observed_stage"]) for s in view["scouting"]["last_seen"]}
        scouts = [(i, a["seat"]) for i, a in enumerate(choices) if a["type"] == "scout"]
        if scouts and stage_key(view["stage"]) not in previous.values():
            return min(scouts, key=lambda pair: (previous.get(pair[1], (-1, -1)), pair[1]))[0]
        plan = self.level if self.adaptive and contention(view)["pivot"] else self.commit
        return choices.index(plan(view))
