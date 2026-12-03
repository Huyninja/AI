# Full-board combat, milestone 2 checkpoint 1

Development replays on fresh seeds 950000-950063, not training or certification results. Regenerate with `python -m tft_set19.full_board publish`.

Profile `flex-v2-board` (`09a580654c5333432da3b5d9c641f241cb58c032817103911bcca992f67c00da`): the flex-v2-experimental values, with fielded units capped by the declared player level instead of the four-unit comparison fixture.
Assumption-checked companion `flex-v2-board-checked` (`df3478097863eb61e2efe52b6f0442fa777a03a7d20712272915f9d4defcf892`).

## Boards

| Board | Level | Units | Unit gold | Active traits | sha256 |
|---|---:|---:|---:|---|---|
| six_front_wall | 6 | 6 | 23 | Arcanist 2, Juggernaut 2 | `a6719f2e3391f758…` |
| seven_corner_stack | 7 | 7 | 13 | Arcanist 2, Juggernaut 2 | `737d113534307838…` |
| kda_three | 5 | 5 | 17 | none (unsupported: DA_KDA19 tier3.effect) | `92cc31153ec18cc8…` |

## Results

| Profile | Matchup | Outcomes (64 seeds) | Mean duration | Sensitivity |
|---|---|---|---:|---|
| `flex-v2-board` | six_front_wall (blue) vs seven_corner_stack | `{"blue": 64}` | 24.85 | - |
| `flex-v2-board` | seven_corner_stack (blue) vs six_front_wall | `{"red": 64}` | 24.97 | - |
| `flex-v2-board` | six_front_wall mirror | `{"blue": 33, "red": 31}` | 30.41 | - |
| `flex-v2-board` | seven_corner_stack mirror | `{"blue": 41, "red": 23}` | 33.65 | - |
| `flex-v2-board-checked` | six_front_wall (blue) vs seven_corner_stack | `{"blue": 64}` | 24.85 | - |
| `flex-v2-board-checked` | seven_corner_stack (blue) vs six_front_wall | `{"red": 64}` | 24.97 | - |
| `flex-v2-board-checked` | six_front_wall mirror | `{"blue": 20, "red": 24, "assumption_dependent": 20}` | 30.41 | `{"joint_only": 3, "rules.step_seconds.value_only": 13, "rules.order_mode.value_only": 4}` |
| `flex-v2-board-checked` | seven_corner_stack mirror | `{"blue": 28, "red": 18, "assumption_dependent": 18}` | 33.65 | `{"rules.step_seconds.value_only": 13, "each_alone": 2, "joint_only": 1, "rules.order_mode.value_only": 2}` |

## Deterministic replay

Seed 950000, six_front_wall (blue) vs seven_corner_stack: blue at 25.5 s; digest `b71ee2f3627d721f5ce863f0adb7fc3a544e1fe8c45a9c03dfea40377eaba0b6`; repeat in the same process identical: True. Every row in `results.json` carries the digest of its traced record; the test suite replays it in a fresh process.

Exercised: 1054 events, 9 deaths; damage sources `["attack", "burn", "cone of fire", "confetti stream", "fox-fire", "heart", "orb", "requiem", "requiem recast x0.49", "requiem recast x0.7"]`; event kinds `["ability", "ability_state", "action_unlock", "attack", "burn", "cast_resolve", "cast_start", "combat_end", "combat_start", "damage", "death", "impact", "mana", "move", "move_start", "shield", "target", "trait", "wound"]`.

## Refusals

- Over the level cap (six_front_wall declared at level 5): rejected before anything runs: 6 units fielded at level 5; at most 5
- Legal board with an unmodelled trait (kda_three): `{"outcome": "unsupported", "end_reason": "unsupported", "unsupported": {"entity": "DA_KDA19", "field": "tier3.effect", "errors": [{"entity": "DA_KDA19", "field": "tier3.effect", "reason": "K/DA active at 3 (tier 3); effect not implemented", "team": "blue"}], "stage": "construction"}, "blue": {"name": "kda_three", "sha256": "92cc31153ec18cc854f5316d369ca58431122105f5c237b77ed820be81afc4c8"}, "red": {"name": "six_front_wall", "sha256": "a6719f2e3391f7583fbf82aa7bb596b3a83b8a5169357d7ad009c2f848d0028a"}, "seed": 950000, "trial": 0, "profile_sha256": "09a580654c5333432da3b5d9c641f241cb58c032817103911bcca992f67c00da"}`

## Assumptions these fights rely on

| Rule | Status |
|---|---|
| `combatdata/set19_rules.json star_hp_multiplier` | historical_carry_forward |
| `combatdata/set19_rules.json star_ad_multiplier` | historical_carry_forward |
| `combatdata/set19_rules.json ability_power_base` | community |
| `combatdata/set19_rules.json resist_multiplier` | community |
| `combatdata/set19_rules.json crit_chance` | community |
| `combatdata/set19_rules.json crit_damage` | community |
| `combatdata/set19_rules.json crit_applies_to` | community |
| `combatdata/set19_rules.json mana_from_damage_taken` | historical_carry_forward |
| `combatdata/set19_rules.json mana_gained_on_attack_not_on_hit` | community |
| `combatdata/set19_rules.json mana_lock_after_cast` | community |
| `combatdata/set19_rules.json mana_overflow` | community |
| `combatdata/set19_rules.json cast_time` | assumption |
| `combatdata/set19_rules.json first_attack_delay` | assumption |
| `combatdata/set19_rules.json attack_timer_during_cast` | assumption |
| `combatdata/set19_rules.json projectile_travel` | assumption |
| `combatdata/set19_rules.json movement` | assumption |
| `combatdata/set19_rules.json simultaneous_events` | assumption |
| `combatdata/set19_rules.json combat_time_limit` | assumption |
| `combatdata/set19_rules.json hex_grid` | community |
| `rules.occupancy` | assumption |
| `rules.target_tie` | assumption |
| `rules.unreachable_target` | assumption |
| `rules.movement` | assumption |
| `rules.step_seconds` | assumption |
| `rules.attack_timer_while_moving` | assumption |
| `rules.spell_range` | assumption |
| `rules.waiting` | assumption |
| `rules.simultaneous_events` | assumption |
| `rules.initiative_stream` | assumption |
| `rules.time_limit` | assumption |
| `rules.first_move_delay` | missing |
| `rules.dash` | missing |
| `rules.speed_buffs` | missing |
| `rules.order_mode` | assumption |
| `rules.burn` | assumption |
| `rules.durability` | assumption |
| `rules.unit_identity` | assumption |
| `annie` | {"debuffs": "Burn 1% max HP true per tick (build_transcription), Wound 33% (inference)", "cone_geometry": "missing: every candidate is an assumption", "cone_sample": "missing"} |
| `traits.DA_Arcanist19` | {"tiers": "build_transcription (evidence-2026-12-03 items.arcanist)", "member_value": "listed total, not team plus member", "formula": "assumption: additive AP points (identical to multiplicative at 100 AP)", "recipients": "team amounts to every non-member ally, member amounts to every fielded member copy", "timing": "assumption: once at combat start", "mixed_source_stacking": "assumption: additive"} |
| `traits.DA_Juggernaut19` | {"tiers": "build_transcription", "curve": "assumption: linear in missing HP, maximum at 0 HP", "sampling": "assumption: HP before the hit"} |
| `traits.DA_IonicSpark19` | thresholds 3/5/7 build_transcription; ten natural members (Riot set overview); prismatic 10 needs a completed Prismatic Quest and is refused by name (prismatic.quest_activation) |
| `board_legality` | game rule: the number of fielded champions is capped by player level (levels 1-10). Augments, items or effects that add a board slot are not modelled, so a board over its level is rejected. Three of a kind combine at once (game rule, as implemented in tft_set19/holdings.py). |

## Checkpoint 2: eight units at a matched budget

Budget: level 8, at most 20 unit gold, stars `{"1": 6, "2": 2, "3": 0}`, at most 2 Giant's Belts. matched budget for comp ranking: the same player level, unit-gold ceiling, star counts and item allowance (Giant's Belt is the only modelled item). The six_front_wall (23 gold, level 6) vs seven_corner_stack (13 gold, level 7) matchup is not budget-matched and stays a replay benchmark.

| Board | Level | Units | Distinct | Unit gold | Stars | Belts | Active traits | Refusal | sha256 |
|---|---:|---:|---:|---:|---|---:|---|---|---|
| eight_front_anchor | 8 | 8 | 6 | 20 | `{"1": 6, "2": 2, "3": 0}` | 2 | Arcanist 2, Juggernaut 2 | - | `013e9c4a16a0e497…` |
| eight_back_carry | 8 | 8 | 6 | 20 | `{"1": 6, "2": 2, "3": 0}` | 2 | Arcanist 2, Juggernaut 2 | - | `6f887c6165504aad…` |
| eight_distinct | 8 | 8 | 8 | 15 | `{"1": 8, "2": 0, "3": 0}` | 0 | none | `DA_Elise19 combat_record` | `263d772d66aeab97…` |

| Profile | Matchup | Completed | Refused | Outcomes (64 seeds) | Mean duration | Sensitivity |
|---|---|---:|---:|---|---:|---|
| `flex-v2-board` | eight_front_anchor (blue) vs eight_back_carry | 64 | 0 | `{"blue": 64}` | 22.51 | - |
| `flex-v2-board` | eight_back_carry (blue) vs eight_front_anchor | 64 | 0 | `{"red": 64}` | 22.53 | - |
| `flex-v2-board` | eight_front_anchor mirror | 64 | 0 | `{"blue": 32, "red": 32}` | 35.33 | - |
| `flex-v2-board` | eight_back_carry mirror | 64 | 0 | `{"blue": 38, "red": 26}` | 24.08 | - |
| `flex-v2-board-checked` | eight_front_anchor (blue) vs eight_back_carry | 64 | 0 | `{"blue": 64}` | 22.51 | - |
| `flex-v2-board-checked` | eight_back_carry (blue) vs eight_front_anchor | 64 | 0 | `{"red": 64}` | 22.53 | - |
| `flex-v2-board-checked` | eight_front_anchor mirror | 64 | 0 | `{"blue": 29, "red": 27, "assumption_dependent": 8}` | 35.33 | `{"rules.step_seconds.value_only": 5, "rules.order_mode.value_only": 3}` |
| `flex-v2-board-checked` | eight_back_carry mirror | 64 | 0 | `{"blue": 21, "red": 16, "assumption_dependent": 27}` | 24.08 | `{"rules.step_seconds.value_only": 21, "rules.order_mode.value_only": 1, "each_alone": 4, "joint_only": 1}` |

Replay: seed 950000, eight_front_anchor (blue) vs eight_back_carry: blue at 22.6667 s, digest `8b472af8fdc8ac3957873ca43a894a7ce6c18d43d99a41a0e43d0beb70c65706`; 1055 events, 9 deaths, damage sources `["attack", "burn", "cone of fire", "confetti stream", "fox-fire", "orb", "requiem", "requiem recast x0.7"]`.

### Eight distinct champions: refused (1 refusal, 0 completed)

`eight_distinct` (level 8) against eight_front_anchor: `unsupported` at stage `roster`; first blocker `DA_Elise19 combat_record`.

| Next missing evidence | Field | Why |
|---|---|---|
| `DA_Elise19` | `combat_record` | Elise (1-cost in Data Dragon): no bundled 19.1 stats, role, ability or trait list; the unit records (combatdata/set19_units.json, combatdata/set19_units_experimental_v2.json) cover only DA_19_Ahri, DA_Annie19, DA_Karthus19, DA_Neeko19, DA_Taric19, DA_Yunara19 (fieldable) and DA_Syndra19 (excluded) |
| `DA_Syndra19` | `ability.bounce_target` | Syndra: her volleyball bounces 'to an enemy behind them'; no source defines 'behind', so any fight with two or more enemies is unresolved |
| `DA_Choreographer19` | `tier2.effect` | Choreographer active at 2 (tier 2); effect not implemented |
| `DA_IonicSpark19` | `tier3.gift_recipient_selection` | Ionic Spark active at 3 (tier 3); needs tier3.gift_recipient_selection, which no record supplies |

### Where each mechanic of the eight-unit fight comes from

| Mechanic | File | Field | Status |
|---|---|---|---|
| DA_19_Ahri hp | `combatdata/set19_units.json` | `units.DA_19_Ahri.stats.hp` | agree |
| DA_19_Ahri ad | `combatdata/set19_units.json` | `units.DA_19_Ahri.stats.ad` | agree |
| DA_19_Ahri attack_speed | `combatdata/set19_units.json` | `units.DA_19_Ahri.stats.attack_speed` | client_transcription |
| DA_19_Ahri armor | `combatdata/set19_units.json` | `units.DA_19_Ahri.stats.armor` | agree |
| DA_19_Ahri mr | `combatdata/set19_units.json` | `units.DA_19_Ahri.stats.mr` | agree |
| DA_19_Ahri range | `combatdata/set19_units.json` | `units.DA_19_Ahri.stats.range` | agree |
| DA_19_Ahri mana_start | `combatdata/set19_units.json` | `units.DA_19_Ahri.stats.mana_start` | agree |
| DA_19_Ahri mana_max | `combatdata/set19_units.json` | `units.DA_19_Ahri.stats.mana_max` | agree |
| DA_19_Ahri role | `combatdata/set19_units.json` | `units.DA_19_Ahri.role` | agree |
| DA_19_Ahri ability Burn it Down (ahri_burn_it_down) | `combatdata/set19_units.json` | `units.DA_19_Ahri.ability` | agree |
| DA_Annie19 hp | `combatdata/set19_units_experimental_v2.json` | `units.DA_Annie19.stats.hp` | agree |
| DA_Annie19 ad | `combatdata/set19_units_experimental_v2.json` | `units.DA_Annie19.stats.ad` | single_source |
| DA_Annie19 attack_speed | `combatdata/set19_units_experimental_v2.json` | `units.DA_Annie19.stats.attack_speed` | agree |
| DA_Annie19 armor | `combatdata/set19_units_experimental_v2.json` | `units.DA_Annie19.stats.armor` | agree |
| DA_Annie19 mr | `combatdata/set19_units_experimental_v2.json` | `units.DA_Annie19.stats.mr` | agree |
| DA_Annie19 range | `combatdata/set19_units_experimental_v2.json` | `units.DA_Annie19.stats.range` | single_source |
| DA_Annie19 mana_start | `combatdata/set19_units_experimental_v2.json` | `units.DA_Annie19.stats.mana_start` | agree |
| DA_Annie19 mana_max | `combatdata/set19_units_experimental_v2.json` | `units.DA_Annie19.stats.mana_max` | agree |
| DA_Annie19 role | `combatdata/set19_units_experimental_v2.json` | `units.DA_Annie19.role` | single_source |
| DA_Annie19 ability We DID Start the Fire (annie_v2) | `combatdata/set19_units_experimental_v2.json` | `units.DA_Annie19.ability` | experimental (cone shape missing; burn tick schedule missing; wound inferred) |
| DA_Karthus19 hp | `combatdata/set19_units.json` | `units.DA_Karthus19.stats.hp` | agree |
| DA_Karthus19 ad | `combatdata/set19_units.json` | `units.DA_Karthus19.stats.ad` | single_source |
| DA_Karthus19 attack_speed | `combatdata/set19_units.json` | `units.DA_Karthus19.stats.attack_speed` | agree |
| DA_Karthus19 armor | `combatdata/set19_units.json` | `units.DA_Karthus19.stats.armor` | agree |
| DA_Karthus19 mr | `combatdata/set19_units.json` | `units.DA_Karthus19.stats.mr` | agree |
| DA_Karthus19 range | `combatdata/set19_units.json` | `units.DA_Karthus19.stats.range` | agree |
| DA_Karthus19 mana_start | `combatdata/set19_units.json` | `units.DA_Karthus19.stats.mana_start` | agree |
| DA_Karthus19 mana_max | `combatdata/set19_units.json` | `units.DA_Karthus19.stats.mana_max` | agree |
| DA_Karthus19 role | `combatdata/set19_units.json` | `units.DA_Karthus19.role` | single_source |
| DA_Karthus19 ability Requiem (karthus_requiem) | `combatdata/set19_units.json` | `units.DA_Karthus19.ability` | agree |
| DA_Neeko19 hp | `combatdata/set19_units.json` | `units.DA_Neeko19.stats.hp` | agree |
| DA_Neeko19 ad | `combatdata/set19_units.json` | `units.DA_Neeko19.stats.ad` | single_source |
| DA_Neeko19 attack_speed | `combatdata/set19_units.json` | `units.DA_Neeko19.stats.attack_speed` | agree |
| DA_Neeko19 armor | `combatdata/set19_units.json` | `units.DA_Neeko19.stats.armor` | agree |
| DA_Neeko19 mr | `combatdata/set19_units.json` | `units.DA_Neeko19.stats.mr` | agree |
| DA_Neeko19 range | `combatdata/set19_units.json` | `units.DA_Neeko19.stats.range` | agree |
| DA_Neeko19 mana_start | `combatdata/set19_units.json` | `units.DA_Neeko19.stats.mana_start` | agree |
| DA_Neeko19 mana_max | `combatdata/set19_units.json` | `units.DA_Neeko19.stats.mana_max` | agree |
| DA_Neeko19 role | `combatdata/set19_units.json` | `units.DA_Neeko19.role` | single_source |
| DA_Neeko19 ability K/DA Fan Club (neeko_fan_club) | `combatdata/set19_units.json` | `units.DA_Neeko19.ability` | agree |
| DA_Taric19 hp | `combatdata/set19_units.json` | `units.DA_Taric19.stats.hp` | agree |
| DA_Taric19 ad | `combatdata/set19_units.json` | `units.DA_Taric19.stats.ad` | single_source |
| DA_Taric19 attack_speed | `combatdata/set19_units.json` | `units.DA_Taric19.stats.attack_speed` | agree |
| DA_Taric19 armor | `combatdata/set19_units.json` | `units.DA_Taric19.stats.armor` | agree |
| DA_Taric19 mr | `combatdata/set19_units.json` | `units.DA_Taric19.stats.mr` | agree |
| DA_Taric19 range | `combatdata/set19_units.json` | `units.DA_Taric19.stats.range` | single_source |
| DA_Taric19 mana_start | `combatdata/set19_units.json` | `units.DA_Taric19.stats.mana_start` | agree |
| DA_Taric19 mana_max | `combatdata/set19_units.json` | `units.DA_Taric19.stats.mana_max` | agree |
| DA_Taric19 role | `combatdata/set19_units.json` | `units.DA_Taric19.role` | single_source |
| DA_Taric19 ability Good Reverberations (taric_good_reverberations) | `combatdata/set19_units.json` | `units.DA_Taric19.ability` | agree |
| DA_Yunara19 hp | `combatdata/set19_units_experimental_v2.json` | `units.DA_Yunara19.stats.hp` | agree |
| DA_Yunara19 ad | `combatdata/set19_units_experimental_v2.json` | `units.DA_Yunara19.stats.ad` | single_source |
| DA_Yunara19 attack_speed | `combatdata/set19_units_experimental_v2.json` | `units.DA_Yunara19.stats.attack_speed` | agree |
| DA_Yunara19 armor | `combatdata/set19_units_experimental_v2.json` | `units.DA_Yunara19.stats.armor` | agree |
| DA_Yunara19 mr | `combatdata/set19_units_experimental_v2.json` | `units.DA_Yunara19.stats.mr` | agree |
| DA_Yunara19 range | `combatdata/set19_units_experimental_v2.json` | `units.DA_Yunara19.stats.range` | agree |
| DA_Yunara19 mana_start | `combatdata/set19_units_experimental_v2.json` | `units.DA_Yunara19.stats.mana_start` | agree |
| DA_Yunara19 mana_max | `combatdata/set19_units_experimental_v2.json` | `units.DA_Yunara19.stats.mana_max` | agree |
| DA_Yunara19 role | `combatdata/set19_units_experimental_v2.json` | `units.DA_Yunara19.role` | single_source |
| DA_Yunara19 ability Cultivation of Teen Spirit (yunara_v2) | `combatdata/set19_units_experimental_v2.json` | `units.DA_Yunara19.ability` | experimental |
| DA_Arcanist19 tier 2 | `combatdata/set19_flex_v2.json` | `traits.implementations.DA_Arcanist19.tiers` | {"tiers": "build_transcription (evidence-2026-12-03 items.arcanist)", "member_value": "listed total, not team plus member", "formula": "assumption: additive AP points (identical to multiplicative at 100 AP)", "recipients": "team amounts to every non-member ally, member amounts to every fielded member copy", "timing": "assumption: once at combat start", "mixed_source_stacking": "assumption: additive"} |
| DA_Juggernaut19 tier 2 | `combatdata/set19_flex_v2.json` | `traits.implementations.DA_Juggernaut19.tiers` | {"tiers": "build_transcription", "curve": "assumption: linear in missing HP, maximum at 0 HP", "sampling": "assumption: HP before the hit"} |
| Giant's Belt +HP | `rulesets/item_profiles_v3.json` | `profiles.belt-v3.bonus.hp` | sourced, medium confidence |
| rules.step_seconds | `combatdata/set19_flex_v2.json` | `rules.step_seconds.value` | assumption |
| rules.first_move_delay | `combatdata/set19_flex_v2.json` | `rules.first_move_delay.value` | missing |
| rules.order_mode | `combatdata/set19_flex_v2.json` | `rules.order_mode.value` | assumption |
| rules.unit_identity | `combatdata/set19_flex_v2.json` | `rules.unit_identity.value` | assumption |
| rules.durability | `combatdata/set19_flex_v2.json` | `rules.durability.value` | assumption |
| ability_power_base | `combatdata/set19_rules.json` | `rules.ability_power_base` | community |
| attack_timer_during_cast | `combatdata/set19_rules.json` | `rules.attack_timer_during_cast` | assumption |
| cast_time | `combatdata/set19_rules.json` | `rules.cast_time` | assumption |
| caster_mana_per_second | `combatdata/set19_rules.json` | `rules.caster_mana_per_second` | documented |
| combat_time_limit | `combatdata/set19_rules.json` | `rules.combat_time_limit` | assumption |
| crit_applies_to | `combatdata/set19_rules.json` | `rules.crit_applies_to` | community |
| crit_chance | `combatdata/set19_rules.json` | `rules.crit_chance` | community |
| crit_damage | `combatdata/set19_rules.json` | `rules.crit_damage` | community |
| first_attack_delay | `combatdata/set19_rules.json` | `rules.first_attack_delay` | assumption |
| hex_grid | `combatdata/set19_rules.json` | `rules.hex_grid` | community |
| mana_from_damage_taken | `combatdata/set19_rules.json` | `rules.mana_from_damage_taken` | historical_carry_forward |
| mana_gained_on_attack_not_on_hit | `combatdata/set19_rules.json` | `rules.mana_gained_on_attack_not_on_hit` | community |
| mana_lock_after_cast | `combatdata/set19_rules.json` | `rules.mana_lock_after_cast` | community |
| mana_overflow | `combatdata/set19_rules.json` | `rules.mana_overflow` | community |
| mana_per_attack | `combatdata/set19_rules.json` | `rules.mana_per_attack` | documented |
| movement | `combatdata/set19_rules.json` | `rules.movement` | assumption |
| projectile_travel | `combatdata/set19_rules.json` | `rules.projectile_travel` | assumption |
| resist_multiplier | `combatdata/set19_rules.json` | `rules.resist_multiplier` | community |
| simultaneous_events | `combatdata/set19_rules.json` | `rules.simultaneous_events` | assumption |
| star_ad_multiplier | `combatdata/set19_rules.json` | `rules.star_ad_multiplier` | historical_carry_forward |
| star_hp_multiplier | `combatdata/set19_rules.json` | `rules.star_hp_multiplier` | historical_carry_forward |
| targeting | `combatdata/set19_rules.json` | `rules.targeting` | documented |
| level cap and three-of-a-kind combine | `combatdata/set19_flex_v2.json` | `profiles.flex-v2-board.set.board_legality` | game rule: the number of fielded champions is capped by player level (levels 1-10). Augments, items or effects that add a board slot are not modelled, so a board over its level is rejected. Three of a kind combine at once (game rule, as implemented in tft_set19/holdings.py). |
