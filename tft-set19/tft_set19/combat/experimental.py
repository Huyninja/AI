"""Experimental abilities for flex-v1-experimental. Importing this module registers them with the shared
ability table; no supported unit record names these kinds, so legacy fights are unaffected."""

from __future__ import annotations

from . import sim
from .sim import Ability, Fight, Fighter


class AnnieWeDidStartTheFire(Ability):
    """Shield self (sources agree), then a cone of fire (damage disputed, shape missing: experimental).
    Burn and Wound are not applied (no bundled definition; no healing exists to wound)."""

    def cast(self, fight: Fight, f: Fighter, target: Fighter | None) -> None:
        p = f.template.ability_params
        i = f.star - 1
        scale = f.ap / 100.0
        fight.add_shield(f, p["shield"][i] * scale, p["duration"], "Annie self")
        hit = [target] + sorted((e for e in fight.enemies(f) if e is not target
                                 and fight.distance(target, e) <= p["cone_radius_hexes"]
                                 and fight.distance(f, e) <= p["cone_length_hexes"]), key=lambda e: e.uid)
        fight.log("ability", f, detail=f"cone of fire hits {len(hit)}", targets=[e.uid for e in hit],
                  per_hit=round(p["cone_damage"][i] * scale, 3))
        for e in hit:
            fight.deal_damage(f, e, p["cone_damage"][i] * scale, "magic", "cone of fire")


EXPERIMENTAL_ABILITIES = {"annie_we_did_start_the_fire": AnnieWeDidStartTheFire()}
for _kind, _ability in EXPERIMENTAL_ABILITIES.items():
    sim.ABILITIES.setdefault(_kind, _ability)
