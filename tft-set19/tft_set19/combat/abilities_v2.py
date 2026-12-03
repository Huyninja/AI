"""Abilities for the flex-v2 profiles. Importing this module registers them in ``sim.ABILITIES``; only the v2 unit
overlay (``combatdata/set19_units_experimental_v2.json``) names these kinds, so v1 and legacy fights are unaffected.
Both need a ``FlexFight2`` (they read its profile switches)."""

from __future__ import annotations

from . import sim
from .sim import EPS, Ability, Fight, Fighter


class AnnieV2(Ability):
    """Shield self (325/375/525 x AP/100 for 4 s), then a cone of fire (80/120/180 x AP/100 magic damage to the
    target and every enemy the profile's cone covers). With ``annie_debuffs`` every enemy still alive after the hit
    receives Burn (1% of its maximum HP as true damage per tick) and Wound (33%, inferred from Tango) for 4 s."""

    samples_cone = True

    def cast(self, fight: Fight, f: Fighter, target: Fighter | None) -> None:
        p = f.template.ability_params
        i = f.star - 1
        scale = f.ap / 100.0
        fight.add_shield(f, p["shield"][i] * scale, p["duration"], "Annie self")
        hit = fight.cone_victims(f, target)
        fight.log("ability", f, detail=f"cone of fire hits {len(hit)}", targets=[e.uid for e in hit],
                  per_hit=round(p["cone_damage"][i] * scale, 3))
        for e in hit:
            fight.deal_damage(f, e, p["cone_damage"][i] * scale, "magic", "cone of fire")
        if fight.flex.annie_debuffs:
            for e in hit:
                fight.apply_burn(f, e, p["burn_fraction"], p["burn_seconds"])
                fight.apply_wound(f, e, p["wound_fraction"], p["wound_seconds"], p["wound_status"])


class YunaraV2(Ability):
    """'For the rest of combat, attacks fire an additional orb.' Experimental: the wiki formula (13/20/30% AD +
    3/5/7% AP physical damage) against OP.GG's single 17/26/40; the orb hits the attack's target if it survived."""

    needs_target = False

    def cast(self, fight: Fight, f: Fighter, target: Fighter | None) -> None:
        if fight.flex.strict:
            fight.unsupported(f.template.id, "ability.orb_damage", "OP.GG 17/26/40 vs wiki 13/20/30% AD + 3/5/7% AP")
        already = f.state.get("orbs", False)
        f.state["orbs"] = True
        fight.log("ability", f, detail="orbs already active" if already else "attacks now fire an orb")

    def on_attack(self, fight: Fight, f: Fighter, target: Fighter | None) -> None:
        if not f.state.get("orbs") or target is None or not target.alive:
            return
        p = f.template.ability_params
        i = f.star - 1
        dmg = p["orb_ad"][i] * f.ad + p["orb_ap"][i] * f.ap / 100.0
        fight.deal_damage(f, target, dmg, "physical", "orb")


class XayahV2(Ability):
    """'Summon 30 feathers that strike the target, each dealing (23/35/150% AD + 3/5/16% AP) physical damage and
    reducing Armor by 1' (wiki; OP.GG's single 26/40/166 equals the sum at every star). The feathers land in
    sequence when the cast resolves, as Neeko's streams do; each surviving hit then lowers the target's Armor by 1
    for the rest of combat. No source says whether Armor can fall below 0, so a reduction that would do so is
    refused (``ability.armor_floor``); the 3-star feather count conflicts (30 vs 60) and is refused too."""

    def cast(self, fight: Fight, f: Fighter, target: Fighter | None) -> None:
        p = f.template.ability_params
        i = f.star - 1
        n = p["feathers"][i]
        if n is None:
            fight.unsupported(f.template.id, "ability.feathers", "3-star feather count: wiki 30, OP.GG 60")
        per = p["feather_ad"][i] * f.ad + p["feather_ap"][i] * f.ap / 100.0
        cut = p["armor_per_feather"]
        fight.log("ability", f, detail=f"{n} feathers", target=target.uid, per_hit=round(per, 3),
                  armor_before=round(target.armor, 3))
        landed = 0
        for _ in range(n):
            if not target.alive:
                break
            fight.deal_damage(f, target, per, "physical", "feather")
            landed += 1
            if target.alive:
                if target.armor - cut < -EPS:
                    fight.unsupported(f.template.id, "ability.armor_floor",
                                      f"{target.uid} at {target.armor:g} Armor: no source says whether a feather can "
                                      "take Armor below 0")
                target.armor -= cut
        fight.log("ability_state", f, target=target.uid, feathers_landed=landed, armor_after=round(target.armor, 3))


class EliseV2(Ability):
    """Recorded (stats, traits, role and ability values agree across the wiki and OP.GG) but not executable: the
    profile excludes her before a fight starts; this refusal guards any path that reaches a cast."""

    needs_target = False

    def cast(self, fight: Fight, f: Fighter, target: Fighter | None) -> None:
        fight.unsupported(f.template.id, "ability.spider_form_health",
                          "Cocoon: 'gaining 280/330/400% AP Health' does not say maximum or current Health")


V2_ABILITIES = {"annie_v2": AnnieV2(), "yunara_v2": YunaraV2(), "xayah_v2": XayahV2(), "elise_v2": EliseV2()}
for _kind, _ability in V2_ABILITIES.items():
    sim.ABILITIES.setdefault(_kind, _ability)
