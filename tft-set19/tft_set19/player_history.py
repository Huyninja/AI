"""Public standings and the fights a single simulated player personally observed."""

from __future__ import annotations


def standings(lb):
    return [{"seat": i, "hp": max(0, lb.hp[i]), "alive": lb.alive[i], "placement": lb.placement.get(i)}
            for i in range(8)]


def personal_fights(lb, seat):
    result = []
    for entry in lb.rounds_log:
        settlement = entry.get("settlement", {})
        for fight in settlement.get("fights", []):
            own = next((p for p in fight["outcomes"] if p["seat"] == seat), None)
            if own is None:
                continue
            side = "red" if fight["blue"] == seat else "blue"
            opponent = fight["ghost_of"] if "ghost_of" in fight else fight[side]
            units = [{k: u[k] for k in ("champion", "star", "row", "col", "item") if k in u}
                     for u in fight[f"{side}_board"]["units"]]
            result.append({"stage": entry["stage"], "opponent_seat": opponent, "ghost": "ghost_of" in fight,
                           "result": own["result"], "hp_before": own["hp_before"], "hp_after": max(0, own["hp_after"]),
                           "opponent_starting_board": units})
    return result
