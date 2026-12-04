"""Player choices from a shared, scenario-defined set of offers during a selection round."""

from __future__ import annotations

import copy
import json
from collections import Counter
from pathlib import Path

from . import lobby as L
from .scenario import deep_merge


def with_file(patch: dict | None, path: Path | None):
    if path is None:
        return patch
    stages = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(stages, dict) or not stages or any(
            not isinstance(r, dict) or r.get("pick_mode") != "player_choice" for r in stages.values()):
        raise L.LobbyError("selection draft file must map stages to player_choice offer records")
    return deep_merge(patch or {}, {"scenario_outcomes": stages})


def configured(spec: L.LobbySpec) -> dict:
    drafts = {}
    stages = {r.stage for r in spec.calendar}
    for name, rule in spec.scenario_outcomes.items():
        if ("offers" in rule or "pick_mode" in rule) and name not in stages:
            raise L.LobbyError(f"selection draft stage {name} is outside this calendar")
    for r in spec.calendar:
        record = spec.scenario_outcomes.get(r.stage, {})
        if "pick_mode" not in record and "offers" not in record:
            continue
        if r.type != "selection" or record.get("pick_mode") != "player_choice" or r.economy_on_entry:
            raise L.LobbyError(f"{r.stage}: player_choice offers require a selection round without entry income")
        offers = record.get("offers")
        if not isinstance(offers, list) or not offers:
            raise L.LobbyError(f"{r.stage}: give a nonempty list of scenario offers")
        checked = []
        component = spec.item_profile["component"] if spec.item_profile else None
        for slot, offer in enumerate(offers):
            if (not isinstance(offer, dict) or set(offer) - {"champion", "item"}
                    or not isinstance(offer.get("champion"), str) or offer["champion"] not in spec.cps[0].index):
                raise L.LobbyError(f"{r.stage} offer {slot}: expected a known champion and optional component")
            if offer.get("item") is not None and offer["item"] != component:
                raise L.LobbyError(f"{r.stage} offer {slot}: unsupported component {offer['item']!r}")
            checked.append({"slot": slot, "champion": offer["champion"], "item": offer.get("item")})
        drafts[r.stage] = checked
    return drafts


def available_offers(offers, before):
    advertised, used = [], Counter()
    # No shop draws occur during this phase. Only advertise offers that can be fulfilled together.
    for offer in offers:
        c = offer["champion"]
        if used[c] < before[c]["pool"]:
            advertised.append(dict(offer))
            used[c] += 1
    return advertised


def open_draft(lb, offers):
    order = sorted(lb.live(), key=lambda seat: (lb.hp[seat], seat))
    wanted = sorted({o["champion"] for o in offers})
    before = {c: {"pool": lb.pool[lb.index[c]], "held": {str(i): L.H.copies_of(lb.sessions[i].units, lb.index[c])
                                                        for i in order}} for c in wanted}
    lb.phase = "selection"
    lb.turn_order, lb.turn_idx = list(order), 0
    lb.planning_actions = {i: 0 for i in order}
    lb.rounds_log.append({"stage": lb.stage, "type": "selection", "order": list(order),
                          "opening": {i: lb.snapshot(i) for i in order},
                          "draft": {"offers": available_offers(offers, before), "picks": [], "before": before,
                                    "items_before": {str(i): list(lb.items[i]) for i in order}}})


def remaining(draft):
    taken = {p["slot"] for p in draft["picks"] if p["slot"] is not None}
    return [o for o in draft["offers"] if o["slot"] not in taken]


def public_view(lb):
    draft = lb.rounds_log[-1]["draft"]
    return {"offers": copy.deepcopy(remaining(draft)),
            "picks": [{k: p[k] for k in ("seat", "slot", "champion", "item")} for p in draft["picks"]]}


def choices(lb, seat):
    s = lb.sessions[seat]
    return [{"type": "hold"}, *({"type": "pick", **o} for o in remaining(lb.rounds_log[-1]["draft"])
                                if L.H.can_place(s.units, s.bench_free, lb.index[o["champion"]], s.cp.combine_free))]


def apply(lb, seat, action):
    if type(seat) is not int or seat != lb.acting_seat():
        raise L.LobbyError(f"seat {seat!r} cannot pick now")
    if not isinstance(action, dict) or action.get("type") not in ("hold", "pick"):
        raise L.LobbyError("selection requires a pick or hold")
    if action["type"] == "pick" and type(action.get("slot")) is not int:
        raise L.LobbyError("selection slot must be a JSON integer")
    legal = next((a for a in choices(lb, seat) if all(k in a and a[k] == v for k, v in action.items())), None)
    if legal is None:
        raise L.LobbyError(f"unavailable selection action {action!r}")
    cid = legal.get("champion")
    item = legal.get("item")
    if cid is None:
        status = "no pick"
    else:
        status = lb._grant_copy(seat, cid, f"{lb.stage} selection")
        if status != "taken from the pool":
            raise L.LobbyError(f"advertised selection could not be fulfilled: {status}")
        if item is not None:
            lb.items[seat].append(item)
        lb._reconcile(seat)
    pick = {"seat": seat, "slot": legal.get("slot"), "champion": cid, "item": item, "status": status}
    lb.rounds_log[-1]["draft"]["picks"].append(pick)
    lb.actions.append({"seat": seat, "stage": lb.stage, **legal})
    lb._log(seat, "selection", "selection_pick", 0, **{k: v for k, v in pick.items() if k != "seat"},
            provenance=lb.spec.scenario_outcomes[lb.stage]["provenance"])
    lb.turn_idx += 1
    if lb.turn_idx == len(lb.turn_order):
        lb._resolve_round()


def settlement(lb):
    entry = lb.rounds_log[-1]
    draft = entry["draft"]
    stock = {c: {"pool_before": b["pool"], "pool_after": lb.pool[lb.index[c]],
                 "held_before": {int(i): n for i, n in b["held"].items()},
                 "held_after": {i: L.H.copies_of(lb.sessions[i].units, lb.index[c]) for i in entry["order"]}}
             for c, b in draft["before"].items()}
    items = {i: {"before": draft["items_before"][str(i)], "after": list(lb.items[i]),
                 "holder_after": lb.equipment(i)["holder"] if lb.spec.item_profile else None} for i in entry["order"]
             if draft["items_before"][str(i)] != lb.items[i]}
    return {"provenance": lb.spec.scenario_outcomes[lb.stage]["provenance"], "mode": "player_choice",
            "pick_order": list(entry["order"]), "pick_order_rule": "lowest HP first, then seat number (assumption)",
            "offers": copy.deepcopy(draft["offers"]), "picks": copy.deepcopy(draft["picks"]),
            "stock": stock, "items": items, "economy_on_entry": False}


def validate_restored(lb):
    if lb.phase != "selection":
        return
    if lb.stage not in lb.spec.drafts:
        raise L.LobbyError("selection save refers to an unconfigured draft")
    entry = lb.rounds_log[-1]
    draft = entry.get("draft")
    if not isinstance(draft, dict) or not isinstance(draft.get("picks"), list):
        raise L.LobbyError("selection save is missing its draft")
    order = sorted(lb.live(), key=lambda i: (lb.hp[i], i))
    actions = [a for a in lb.actions if a["stage"] == lb.stage]
    if (entry.get("stage") != lb.stage or entry.get("order") != order or lb.turn_order != order
            or type(lb.turn_idx) is not int or not 0 <= lb.turn_idx < len(order)
            or len(actions) != lb.turn_idx or len(draft["picks"]) != lb.turn_idx):
        raise L.LobbyError("selection save contains an inconsistent stage or turn order")
    offers = lb.spec.drafts[lb.stage]
    taken = set()
    acquired = Counter()
    items = {i: [] for i in order}
    for seat, action, pick in zip(order, actions, draft["picks"]):
        slot = action.get("slot")
        if slot is None and action.get("type") == "hold":
            offer = {"slot": None, "champion": None, "item": None}
            expected = {"type": "hold"}
            status = "no pick"
        elif type(slot) is int and 0 <= slot < len(offers) and slot not in taken:
            offer = offers[slot]
            expected = {"type": "pick", **offer}
            status = "taken from the pool"
            taken.add(slot)
            acquired[seat, offer["champion"]] += 1
            if offer["item"] is not None:
                items[seat].append(offer["item"])
        else:
            raise L.LobbyError("selection save contains an invalid or repeated pick")
        if action != {"seat": seat, "stage": lb.stage, **expected} or pick != {"seat": seat, **offer, "status": status}:
            raise L.LobbyError("selection save claim differs from its action")
    before = {}
    for c in {o["champion"] for o in offers}:
        ix = lb.index[c]
        held = {str(i): L.H.copies_of(lb.sessions[i].units, ix) - acquired[i, c] for i in order}
        before[c] = {"pool": lb.pool[ix] + sum(acquired[i, c] for i in order), "held": held}
    advertised = available_offers(offers, before)
    if (draft.get("before") != before or draft.get("offers") != advertised
            or not taken <= {o["slot"] for o in advertised}
            or not isinstance(draft.get("items_before"), dict)
            or any(not isinstance(draft["items_before"].get(str(i)), list)
                   or draft["items_before"][str(i)] + items[i] != lb.items[i] for i in order)):
        raise L.LobbyError("selection save offers or starting inventory differ from the remaining stock")


def scripted_pick(actions):
    return next((a for a in actions if a["type"] == "pick"), actions[0])


DRAFT_CONTROLS = ("pick-first", "pick-belt")


def draft_control(name, actions):
    if name == "pick-belt":
        for i, action in enumerate(actions):
            if action["type"] == "pick" and action["item"] is not None:
                return i
    return actions.index(scripted_pick(actions))


class WithSelection:
    def __init__(self, planning):
        self.planning = planning

    def __call__(self, view):
        if view["phase"] == "selection":
            return scripted_pick(view["legal_actions"])
        return self.planning(view)
