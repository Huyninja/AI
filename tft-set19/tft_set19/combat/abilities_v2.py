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
    for the rest of combat. No 19.1 source says whether Armor can fall below 0: ``FlexFight2.reduce_armor`` applies
    the profile's ``xayah.armor_floor`` (the evidence default keeps the cut past zero pending and refuses
    ``ability.armor_floor`` at the next Armor read). The 3-star feather count conflicts (30 vs 60) and is refused."""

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
                fight.reduce_armor(f, target, cut)
        deficit = (target.state.get("armor_deficit") or {}).get("points")
        extra = {"armor_deficit_pending": round(deficit, 3)} if deficit else {}
        fight.log("ability_state", f, target=target.uid, feathers_landed=landed, armor_after=round(target.armor, 3),
                  **extra)


class EliseV2(Ability):
    """Recorded (stats, traits, role and ability values agree across the wiki and OP.GG) but not executable: the
    profile excludes her before a fight starts; this refusal guards any path that reaches a cast."""

    needs_target = False

    def cast(self, fight: Fight, f: Fighter, target: Fighter | None) -> None:
        fight.unsupported(f.template.id, "ability.spider_form_health",
                          "Cocoon: 'gaining 280/330/400% AP Health' does not say maximum or current Health")


class GnarV2(Ability):
    """Hard Rock, a passive: 'Every 3rd attack is replaced with a rock that deals 120/180/270% AD physical damage and
    grants Gnar (9% x AP) Attack Speed' (the build card, wiki and OP.GG agree on the text and values).

    Implemented through the basic attack: Gnar counts his own attacks from the start of combat (3rd, 6th, 9th...,
    whatever the target; a retarget does not reset the count), and the counted attack becomes the rock: it takes
    the attack's slot, target and timer, deals ``rock_ad`` x AD physical damage instead of the attack's damage, and
    is counted as an attack. Every attack, the rock included, consumes one crit draw, so later attacks keep the
    draws they would have had.

    Hidden mechanics no source gives, each a profile setting that refuses by default:

    * ``passive.rock_crit`` (``gnar_rock_crit``): whether the rock can critically strike: ``never``, or
      ``attack_roll`` (the draw the attack would have used);
    * ``passive.rock_attack_speed`` (``gnar_rock_attack_speed``): how the Attack Speed accumulates and when it is
      used, one value ``<accumulation>_<timing>``. Accumulation: ``stack`` (each rock adds ``rock_as_ap`` x AP/100
      of his base Attack Speed for the rest of combat) or ``single`` (the first rock adds it once; later rocks add
      nothing, as a bonus that refreshes rather than stacks). Timing: ``now`` (the new speed sets the interval that
      starts with the rock, i.e. the very next attack) or ``after_next`` (the next attack's timer is set at the old
      speed; the new speed applies from the attack after it).

    Gnar never casts. His 0/3 mana bar is read as the display of this counter: a Specialist gains no mana per
    attack under the 19.1 rules, so any mana he does gain (an effect no source ties to the counter) is refused as
    ``passive.mana_counter``."""

    needs_target = True

    def cast(self, fight: Fight, f: Fighter, target: Fighter | None) -> None:
        fight.unsupported(f.template.id, "passive.mana_counter",
                          "Gnar's 0/3 mana bar filled: no source says what mana from other sources does to his counter")

    def replace_attack(self, fight: Fight, f: Fighter) -> None:
        from .sim import NotModeled
        tgt = fight.acquire_target(f)
        if tgt is None:
            return
        d = fight.distance(f, tgt)
        if d > f.range:
            raise NotModeled(f"{f.label} target {tgt.label} is {d} hexes away (range {f.range}); movement is not modelled")
        if f.mana > EPS:
            fight.unsupported(f.template.id, "passive.mana_counter",
                              f"Gnar holds {f.mana:g} mana: no source says whether mana from other sources advances "
                              "or skips his attack counter")
        p = f.template.ability_params
        n = f.state.get("attack_count", 0) + 1
        f.state["attack_count"] = n
        rock = n % p["every"] == 0
        crit = f.crit.next_crit()
        if rock:
            fx = fight.flex
            if fx.gnar_rock_crit == "refuse":
                fight.unsupported(f.template.id, "passive.rock_crit",
                                  f"attack {n} is a rock: no source says whether it can critically strike")
            if fx.gnar_rock_attack_speed == "refuse":
                fight.unsupported(f.template.id, "passive.rock_attack_speed",
                                  "no source says whether the rock's Attack Speed stacks or when it applies")
            crit = crit if fx.gnar_rock_crit == "attack_roll" else False
            raw = p["rock_ad"][f.star - 1] * f.ad * (fight.rules.crit_damage if crit else 1.0)
        else:
            raw = f.ad * (fight.rules.crit_damage if crit else 1.0)
        f.stats["attacks"] += 1
        f.stats["crits"] += crit
        fight.log("attack", f, target=tgt.label, crit=crit, attack_count=n, **({"rock": True} if rock else {}))
        fight.gain_mana(f, fight.rules.mana_per_attack.get(f.role or "", 0.0), "attack")
        fight.deal_damage(f, tgt, raw, "physical", "rock" if rock else "attack")
        before = f.attack_speed
        accumulation, _sep, timing = fight.flex.gnar_rock_attack_speed.partition("_")
        if rock:
            f.state["rocks"] = f.state.get("rocks", 0) + 1
            if accumulation == "stack" or f.state["rocks"] == 1:
                f.attack_speed += p["rock_as_ap"] * f.ap / 100.0 * f.template.stats["attack_speed"]
            fight.log("ability_state", f, detail="rock grants Attack Speed", rocks=f.state["rocks"],
                      attack_speed=round(f.attack_speed, 6))
        now = rock and timing == "now"
        f.next_attack = fight.t + 1.0 / (f.attack_speed if (now or not rock) else before)


V2_ABILITIES = {"annie_v2": AnnieV2(), "yunara_v2": YunaraV2(), "xayah_v2": XayahV2(), "elise_v2": EliseV2(),
                "gnar_v2": GnarV2()}
for _kind, _ability in V2_ABILITIES.items():
    sim.ABILITIES.setdefault(_kind, _ability)
