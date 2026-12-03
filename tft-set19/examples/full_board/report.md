# Full-board combat, milestone 2 checkpoint 1

Development replays on fresh seeds 950000-950063, not training or certification results. Regenerate with `python -m tft_set19.full_board publish`.

Profile `flex-v2-board` (`484059078696506de82294940b19ef9deea04c7171f2c16e2acb02a582e9ff0a`): the flex-v2-experimental values, with fielded units capped by the declared player level instead of the four-unit comparison fixture.
Assumption-checked companion `flex-v2-board-checked` (`41274ba9ec3ed5c0b74398a920d55598880162d8431c478a04d4fd86ff4ae84b`).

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

Seed 950000, six_front_wall (blue) vs seven_corner_stack: blue at 25.5 s; digest `6454f869e0288250636f58cd1708aa82ac790faaa486c67c722d993ebde3d054`; repeat in the same process identical: True. Every row in `results.json` carries the digest of its traced record; the test suite replays it in a fresh process.

Exercised: 1054 events, 9 deaths; damage sources `["attack", "burn", "cone of fire", "confetti stream", "fox-fire", "heart", "orb", "requiem", "requiem recast x0.49", "requiem recast x0.7"]`; event kinds `["ability", "ability_state", "action_unlock", "attack", "burn", "cast_resolve", "cast_start", "combat_end", "combat_start", "damage", "death", "impact", "mana", "move", "move_start", "shield", "target", "trait", "wound"]`.

## Refusals

- Over the level cap (six_front_wall declared at level 5): rejected before anything runs: 6 units fielded at level 5; at most 5
- Legal board with an unmodelled trait (kda_three): `{"outcome": "unsupported", "end_reason": "unsupported", "unsupported": {"entity": "DA_KDA19", "field": "tier3.effect", "errors": [{"entity": "DA_KDA19", "field": "tier3.effect", "reason": "K/DA active at 3 (tier 3); effect not implemented", "team": "blue"}], "stage": "construction"}, "blue": {"name": "kda_three", "sha256": "92cc31153ec18cc854f5316d369ca58431122105f5c237b77ed820be81afc4c8"}, "red": {"name": "six_front_wall", "sha256": "a6719f2e3391f7583fbf82aa7bb596b3a83b8a5169357d7ad009c2f848d0028a"}, "seed": 950000, "trial": 0, "profile_sha256": "484059078696506de82294940b19ef9deea04c7171f2c16e2acb02a582e9ff0a"}`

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
