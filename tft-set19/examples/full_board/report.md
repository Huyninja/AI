# Full-board combat, milestone 2 checkpoint 1

Development replays on fresh seeds 950000-950063, not training or certification results. Regenerate with `python -m tft_set19.full_board publish`.

Profile `flex-v2-board` (`03be061d26ecae16d646f0f03b13c7716bd3a8dcd4b71527ba62106dba2dc7b7`): the flex-v2-experimental values, with fielded units capped by the declared player level instead of the four-unit comparison fixture.
Assumption-checked companion `flex-v2-board-checked` (`d8dea13982915c4d560a809f723188f714cc22938751c7c6db7d9366bb8bb6d2`).

## Boards

| Board | Level | Units | Unit gold | Active traits | sha256 |
|---|---:|---:|---:|---|---|
| six_front_wall | 6 | 6 | 23 | Arcanist 2, Juggernaut 2 | `a6719f2e3391f758…` |
| seven_corner_stack | 7 | 7 | 13 | Arcanist 2, Juggernaut 2 | `737d113534307838…` |
| kda_three | 5 | 5 | 17 | none (unsupported: DA_KDA19 tier3.effect) | `92cc31153ec18cc8…` |

## Results

Primary records: 512 fights; 474 resolved by elimination (blue 250, red 224, draw 0), 0 timeouts, 38 assumption-dependent, 0 refused.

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

Seed 950000, six_front_wall (blue) vs seven_corner_stack: blue at 25.5 s; digest `eaf8b5a7a84ecf897f2dd121464de29ffa4741dc1c5ef698c7571e49164f1acb`; repeat in the same process identical: True. Every row in `results.json` carries the digest of its traced record; the test suite replays it in a fresh process.

Exercised: 1054 events, 9 deaths; damage sources `["attack", "burn", "cone of fire", "confetti stream", "fox-fire", "heart", "orb", "requiem", "requiem recast x0.49", "requiem recast x0.7"]`; event kinds `["ability", "ability_state", "action_unlock", "attack", "burn", "cast_resolve", "cast_start", "combat_end", "combat_start", "damage", "death", "impact", "mana", "move", "move_start", "shield", "target", "trait", "wound"]`.

## Refusals

- Over the level cap (six_front_wall declared at level 5): rejected before anything runs: 6 units fielded at level 5; at most 5
- Legal board with an unmodelled trait (kda_three): `{"outcome": "unsupported", "end_reason": "unsupported", "unsupported": {"entity": "DA_KDA19", "field": "tier3.effect", "errors": [{"entity": "DA_KDA19", "field": "tier3.effect", "reason": "K/DA active at 3 (tier 3); effect not implemented", "team": "blue"}], "stage": "construction"}, "blue": {"name": "kda_three", "sha256": "92cc31153ec18cc854f5316d369ca58431122105f5c237b77ed820be81afc4c8"}, "red": {"name": "six_front_wall", "sha256": "a6719f2e3391f7583fbf82aa7bb596b3a83b8a5169357d7ad009c2f848d0028a"}, "seed": 950000, "trial": 0, "profile_sha256": "03be061d26ecae16d646f0f03b13c7716bd3a8dcd4b71527ba62106dba2dc7b7"}`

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
| eight_distinct | 8 | 8 | 8 | 15 | `{"1": 8, "2": 0, "3": 0}` | 0 | Arcanist 2, Juggernaut 2 (recorded members); refused: `DA_Choreographer19 tier2.effect`, `DA_IonicSpark19 tier3.gift_recipient_selection`; membership incomplete: none | `DA_Elise19 ability.spider_form_health` | `263d772d66aeab97…` |

Primary records: 512 fights (2 profiles x 4 pairings x 64 seeds): 477 resolved by elimination (blue 248, red 229, draw 0), 0 timeouts, 35 assumption-dependent, 0 refused. The eight-distinct probe below adds one refusal, counted separately.

| Profile | Matchup | Fights | Blue | Red | Draw | Timeout | Assumption-dependent | Refused | Mean duration | Sensitivity |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `flex-v2-board` | eight_front_anchor (blue) vs eight_back_carry | 64 | 64 | 0 | 0 | 0 | 0 | 0 | 22.51 | - |
| `flex-v2-board` | eight_back_carry (blue) vs eight_front_anchor | 64 | 0 | 64 | 0 | 0 | 0 | 0 | 22.53 | - |
| `flex-v2-board` | eight_front_anchor mirror | 64 | 32 | 32 | 0 | 0 | 0 | 0 | 35.33 | - |
| `flex-v2-board` | eight_back_carry mirror | 64 | 38 | 26 | 0 | 0 | 0 | 0 | 24.08 | - |
| `flex-v2-board-checked` | eight_front_anchor (blue) vs eight_back_carry | 64 | 64 | 0 | 0 | 0 | 0 | 0 | 22.51 | - |
| `flex-v2-board-checked` | eight_back_carry (blue) vs eight_front_anchor | 64 | 0 | 64 | 0 | 0 | 0 | 0 | 22.53 | - |
| `flex-v2-board-checked` | eight_front_anchor mirror | 64 | 29 | 27 | 0 | 0 | 8 | 0 | 35.33 | `{"rules.step_seconds.value_only": 5, "rules.order_mode.value_only": 3}` |
| `flex-v2-board-checked` | eight_back_carry mirror | 64 | 21 | 16 | 0 | 0 | 27 | 0 | 24.08 | `{"rules.step_seconds.value_only": 21, "rules.order_mode.value_only": 1, "each_alone": 4, "joint_only": 1}` |

Replay: seed 950000, eight_front_anchor (blue) vs eight_back_carry: blue at 22.6667 s, digest `8ea005c596ffb9f26421b75398279af41ec266ac7a28e99378eea749640dce4d`; 1055 events, 9 deaths, damage sources `["attack", "burn", "cone of fire", "confetti stream", "fox-fire", "orb", "requiem", "requiem recast x0.7"]`.

### Eight distinct champions: refused (1 refusal, 0 completed)

`eight_distinct` (level 8) against eight_front_anchor: `unsupported` at stage `roster`; first blocker `DA_Elise19 ability.spider_form_health`.

| Next missing evidence | Field | Why |
|---|---|---|
| `DA_Elise19` | `ability.spider_form_health` | Elise: Cocoon is recorded (wiki revision 4098926 and OP.GG agree on stats, traits and values) but its first step is undefined: 'gaining 280/330/400% AP Health' does not say maximum or current Health; then the webbing target ('the enemy that dealt the most damage this round') has no tie or zero-damage rule, 'the first enemy hit' has no path, and stun is not modelled |
| `DA_Syndra19` | `ability.bounce_target` | Syndra: her volleyball bounces 'to an enemy behind them'; no source defines 'behind', so any fight with two or more enemies is unresolved |
| `DA_Choreographer19` | `tier2.effect` | Choreographer active at 2 (tier 2); effect not implemented |
| `DA_IonicSpark19` | `tier3.gift_recipient_selection` | Ionic Spark active at 3 (tier 3); needs tier3.gift_recipient_selection, which no record supplies |

Traits of `eight_distinct` as far as membership is recorded: counts `{"DA_Arcanist19": 2, "DA_OceanSong19": 2, "DA_Choreographer19": 2, "DA_Encore19": 1, "DA_Frontman19": 1, "DA_IonicSpark19": 3, "DA_Juggernaut19": 2, "DA_KDA19": 2, "DA_Pentakill19": 1, "DA_Prodigy19": 1, "DA_Swiftstriker19": 1}`; would run Arcanist 2, Juggernaut 2; refused `DA_Choreographer19 tier2.effect`, `DA_IonicSpark19 tier3.gift_recipient_selection`. Incomplete membership: none (every fielded champion has a unit record).

What a missing combat record must carry before the champion can be fielded:

| Field | Required source |
|---|---|
| name, cost | the build card (cost) and Data Dragon (research/riot-16.23.1/tft-champion.json) |
| traits (complete list) | the build card, the wiki and OP.GG agreeing |
| role | the build card (OP.GG's record carries no role) |
| stats: hp, ad, attack_speed, armor, mr, range, mana_start, mana_max (1-star) | the build card, checked against the wiki or OP.GG (OP.GG has no attack damage) |
| stats: status and alternatives | this record's own comparison of the sources |
| ability: kind, name, params | the build card's ability text and values, checked against a second source; an unresolved behaviour is recorded as missing and refused at the point a fight needs it, never invented |
| ability: fields (per-field status) | as above, one status per field (per star where the stars differ) |

### Eight distinct champions: which gate each board reaches

Seed 950000, `flex-v2-board`. Each probe is fought from both seats against both eight-unit boards, and once more with its unit list reversed. A refusal is reported at its first blocker; every error follows.

| Board | Distinct IDs | Against | Seat | Outcome | Stage | First blocker | All errors |
|---|---:|---|---|---|---|---|---|
| eight_distinct | 8 | eight_front_anchor | blue | unsupported | roster | `DA_Elise19 ability.spider_form_health` | `DA_Elise19 ability.spider_form_health`, `DA_Syndra19 ability.bounce_target`, `DA_Choreographer19 tier2.effect`, `DA_IonicSpark19 tier3.gift_recipient_selection` |
| eight_distinct | 8 | eight_front_anchor | red | unsupported | roster | `DA_Elise19 ability.spider_form_health` | `DA_Elise19 ability.spider_form_health`, `DA_Syndra19 ability.bounce_target`, `DA_Choreographer19 tier2.effect`, `DA_IonicSpark19 tier3.gift_recipient_selection` |
| eight_distinct | 8 | eight_front_anchor | blue units reversed | unsupported | roster | `DA_Elise19 ability.spider_form_health` | `DA_Elise19 ability.spider_form_health`, `DA_Syndra19 ability.bounce_target`, `DA_Choreographer19 tier2.effect`, `DA_IonicSpark19 tier3.gift_recipient_selection` |
| eight_distinct | 8 | eight_back_carry | blue | unsupported | roster | `DA_Elise19 ability.spider_form_health` | `DA_Elise19 ability.spider_form_health`, `DA_Syndra19 ability.bounce_target`, `DA_Choreographer19 tier2.effect`, `DA_IonicSpark19 tier3.gift_recipient_selection` |
| eight_distinct | 8 | eight_back_carry | red | unsupported | roster | `DA_Elise19 ability.spider_form_health` | `DA_Elise19 ability.spider_form_health`, `DA_Syndra19 ability.bounce_target`, `DA_Choreographer19 tier2.effect`, `DA_IonicSpark19 tier3.gift_recipient_selection` |
| eight_distinct | 8 | eight_back_carry | blue units reversed | unsupported | roster | `DA_Elise19 ability.spider_form_health` | `DA_Elise19 ability.spider_form_health`, `DA_Syndra19 ability.bounce_target`, `DA_Choreographer19 tier2.effect`, `DA_IonicSpark19 tier3.gift_recipient_selection` |
| eight_distinct_xayah | 8 | eight_front_anchor | blue | unsupported | roster | `DA_Elise19 ability.spider_form_health` | `DA_Elise19 ability.spider_form_health`, `DA_IonicSpark19 tier3.gift_recipient_selection` |
| eight_distinct_xayah | 8 | eight_front_anchor | red | unsupported | roster | `DA_Elise19 ability.spider_form_health` | `DA_Elise19 ability.spider_form_health`, `DA_IonicSpark19 tier3.gift_recipient_selection` |
| eight_distinct_xayah | 8 | eight_front_anchor | blue units reversed | unsupported | roster | `DA_Elise19 ability.spider_form_health` | `DA_Elise19 ability.spider_form_health`, `DA_IonicSpark19 tier3.gift_recipient_selection` |
| eight_distinct_xayah | 8 | eight_back_carry | blue | unsupported | roster | `DA_Elise19 ability.spider_form_health` | `DA_Elise19 ability.spider_form_health`, `DA_IonicSpark19 tier3.gift_recipient_selection` |
| eight_distinct_xayah | 8 | eight_back_carry | red | unsupported | roster | `DA_Elise19 ability.spider_form_health` | `DA_Elise19 ability.spider_form_health`, `DA_IonicSpark19 tier3.gift_recipient_selection` |
| eight_distinct_xayah | 8 | eight_back_carry | blue units reversed | unsupported | roster | `DA_Elise19 ability.spider_form_health` | `DA_Elise19 ability.spider_form_health`, `DA_IonicSpark19 tier3.gift_recipient_selection` |
| eight_distinct_gnar | 8 | eight_front_anchor | blue | unsupported | combat | `DA_Gnar19 passive.rock_crit` | `DA_Gnar19 passive.rock_crit` |
| eight_distinct_gnar | 8 | eight_front_anchor | red | unsupported | combat | `DA_Gnar19 passive.rock_crit` | `DA_Gnar19 passive.rock_crit` |
| eight_distinct_gnar | 8 | eight_front_anchor | blue units reversed | unsupported | combat | `DA_Gnar19 passive.rock_crit` | `DA_Gnar19 passive.rock_crit` |
| eight_distinct_gnar | 8 | eight_back_carry | blue | unsupported | combat | `DA_Gnar19 passive.rock_crit` | `DA_Gnar19 passive.rock_crit` |
| eight_distinct_gnar | 8 | eight_back_carry | red | unsupported | combat | `DA_Gnar19 passive.rock_crit` | `DA_Gnar19 passive.rock_crit` |
| eight_distinct_gnar | 8 | eight_back_carry | blue units reversed | unsupported | combat | `DA_Gnar19 passive.rock_crit` | `DA_Gnar19 passive.rock_crit` |
| eight_distinct_kennen | 8 | eight_front_anchor | blue | unsupported | roster | `DA_Kennen19 passive.damage_reduction_order` | `DA_Kennen19 passive.damage_reduction_order` |
| eight_distinct_kennen | 8 | eight_front_anchor | red | unsupported | roster | `DA_Kennen19 passive.damage_reduction_order` | `DA_Kennen19 passive.damage_reduction_order` |
| eight_distinct_kennen | 8 | eight_front_anchor | blue units reversed | unsupported | roster | `DA_Kennen19 passive.damage_reduction_order` | `DA_Kennen19 passive.damage_reduction_order` |
| eight_distinct_kennen | 8 | eight_back_carry | blue | unsupported | roster | `DA_Kennen19 passive.damage_reduction_order` | `DA_Kennen19 passive.damage_reduction_order` |
| eight_distinct_kennen | 8 | eight_back_carry | red | unsupported | roster | `DA_Kennen19 passive.damage_reduction_order` | `DA_Kennen19 passive.damage_reduction_order` |
| eight_distinct_kennen | 8 | eight_back_carry | blue units reversed | unsupported | roster | `DA_Kennen19 passive.damage_reduction_order` | `DA_Kennen19 passive.damage_reduction_order` |

`eight_distinct` keeps Syndra and Elise. `eight_distinct_xayah` replaces Syndra (no source defines the 'behind' her bounce needs) with Xayah. Elise keeps her slot because no other champion has complete 19.1 evidence. Both boards stop at Elise's first undefined ability field. After it, the replacement board's only remaining blocker is the trait tier Ionic Spark 3 (Annie, Yunara and Elise). `eight_distinct_gnar` puts Gnar in Elise's slot: it passes the roster and stops in combat at his first rock (see below). `eight_distinct_kennen` stops at the roster. The eight-distinct checkpoint stays open under the evidence profiles: no legal level-8 board of eight distinct champion IDs resolves under the bundled evidence.

Champion records added for this checkpoint (`combatdata/set19_units_board_v3.json`):

| Champion | Traits | Role | Stats (value, status) | Ability | Ability fields |
|---|---|---|---|---|---|
| DA_Elise19 | Ionic Spark, Frontman | Magic Tank | hp 700 (agree), ad 50 (agree), attack_speed 0.6 (agree), armor 40 (agree), mr 40 (agree), range 1 (agree), mana_start 60 (agree), mana_max 120 (agree) | Cocoon (refused) | spider_form_health: missing, webbing_target: missing, webbing_path: missing, stun: agree, web_damage: agree, subsequent_heal: agree |
| DA_Xayah19 | Gu Feng, Hitmaker | Attack Caster | hp 850 (agree), ad 55 (agree), attack_speed 0.8 (agree), armor 40 (agree), mr 40 (agree), range 4 (agree), mana_start 0 (agree), mana_max 60 (agree) | Feathers Flying Like Leaves on the Wind (experimental) | feathers: per_star, feather_damage: single_source, armor_reduction: agree, armor_reduction_order: assumption, armor_reduction_duration: assumption, armor_floor: missing, feather_timing: engine_convention, dead_target: text |
| DA_Gnar19 | Pentakill, Trickshot | Hybrid Specialist | hp 500 (agree), ad 40 (agree), attack_speed 0.7 (agree), armor 25 (agree), mr 25 (agree), range 4 (agree), mana_start 0 (agree), mana_max 3 (agree) | Hard Rock (experimental) | attack_count: text, rock_replaces_attack: text, rock_damage: agree, rock_attack_speed: agree, rock_attack_speed_stacking: missing, rock_crit: missing, mana_counter: assumption, rock_mana_and_on_hit: assumption |
| DA_Kennen19 | True Damage, Bodyguard | Magic Tank | hp 700 (single_source), ad 45 (single_source), attack_speed 0.65 (single_source), armor 45 (single_source), mr 45 (single_source), range 1 (single_source), mana_start None (missing), mana_max None (missing) | Kennen passive (refused) | damage_reduction: missing, zap_timing: missing, zap_damage: single_source |

Xayah through the real loader, roster check and fight path, on `seven_distinct_xayah` (level 7, seven distinct IDs, so it is not an eight-distinct result):

| Profile | Matchup | Fights | Blue | Red | Draw | Timeout | Assumption-dependent | Refused | Refusal fields |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| `flex-v2-board` | seven_distinct_xayah (blue) vs eight_front_anchor | 64 | 0 | 63 | 0 | 0 | 0 | 1 | `ability.armor_floor` |
| `flex-v2-board` | seven_distinct_xayah (blue) vs eight_back_carry | 64 | 0 | 59 | 0 | 0 | 0 | 5 | `ability.armor_floor` |
| `flex-v2-board` | eight_front_anchor (blue) vs seven_distinct_xayah | 64 | 61 | 0 | 0 | 0 | 0 | 3 | `ability.armor_floor` |
| `flex-v2-board` | eight_back_carry (blue) vs seven_distinct_xayah | 64 | 61 | 0 | 0 | 0 | 0 | 3 | `ability.armor_floor` |
| `flex-v2-board-checked` | seven_distinct_xayah (blue) vs eight_front_anchor | 64 | 0 | 55 | 0 | 0 | 8 | 1 | `ability.armor_floor` |
| `flex-v2-board-checked` | seven_distinct_xayah (blue) vs eight_back_carry | 64 | 0 | 55 | 0 | 0 | 4 | 5 | `ability.armor_floor` |
| `flex-v2-board-checked` | eight_front_anchor (blue) vs seven_distinct_xayah | 64 | 54 | 0 | 0 | 0 | 7 | 3 | `ability.armor_floor` |
| `flex-v2-board-checked` | eight_back_carry (blue) vs seven_distinct_xayah | 64 | 52 | 0 | 0 | 0 | 9 | 3 | `ability.armor_floor` |

Assumption-dependent labels under `flex-v2-board-checked`, by cause. *Winner change*: every setting finishes and two give different results. *Incomplete*: the settings that finish agree and at least one setting cannot finish (a refusal or timeout), so the label means only that. *Mixed*: both. Primary fights and the variant replays behind them are counted apart.

| Matchup | Primary fights | Assumption-dependent | Winner change | Incomplete | Mixed | Variant replays | Unfinished alternatives | Incomplete seeds |
|---|---:|---:|---:|---:|---:|---:|---|---|
| seven_distinct_xayah (blue) vs eight_front_anchor | 64 | 8 | 0 | 8 | 0 | 189 | 16 × refused ability.armor_floor | 950017, 950020, 950021, 950029, 950035, 950044, 950055, 950058 |
| seven_distinct_xayah (blue) vs eight_back_carry | 64 | 4 | 0 | 4 | 0 | 177 | 8 × refused ability.armor_floor | 950029, 950042, 950049, 950063 |
| eight_front_anchor (blue) vs seven_distinct_xayah | 64 | 7 | 0 | 7 | 0 | 183 | 13 × refused ability.armor_floor | 950005, 950018, 950026, 950029, 950034, 950042, 950062 |
| eight_back_carry (blue) vs seven_distinct_xayah | 64 | 9 | 0 | 9 | 0 | 183 | 18 × refused ability.armor_floor | 950007, 950015, 950020, 950021, 950024, 950034, 950035, 950044, 950051 |

Replay: seed 950000, seven_distinct_xayah (blue) vs eight_front_anchor: red at 20.9 s, digest `dbf824f7700986bd67ea1b5ae08a2955a368e692a09ad113871281ba685fbd96`. Xayah's first cast (t = 9.25) targets red:Taric_1: 3 feathers land at 16.01 raw each (23% x AD + 3 x AP/100), Armor 40 -> 38 (one point per feather that leaves the target alive). First hits: raw 16.01, post 8.604, HP after 15.44; raw 16.01, post 8.656, HP after 6.784; raw 16.01, post 8.709, HP after 0.0.

First casts by case (only events attributable to Xayah, her target and that cast; a cast cut off by a refusal is shown up to the refusal):

| Case | Fight (seed) | Target | Per feather | Feathers landed | Armor | Target died | Status | Refusal |
|---|---|---|---:|---:|---|---|---|---|
| lethal | seven_distinct_xayah (blue) vs eight_front_anchor (950000) | red:Taric_1 | 16.01 | 3 | 40 -> 38 | True | complete | - |
| complete | eight_front_anchor (blue) vs seven_distinct_xayah (950000) | blue:Annie_2 | 16.01 | 30 | 45 -> 15 | False | complete | - |
| interrupted | eight_back_carry (blue) vs seven_distinct_xayah (950016) | blue:Yunara_2 | 16.01 | 26 | 25 -> n/a | False | interrupted | `ability.armor_floor` at 9.25 s |

`ability.armor_floor` is a refusal, not a choice: no source says whether Armor can fall below 0. A feather whose cut would pass 0 leaves Armor at 0 with the rest pending, and the fight ends `unsupported` at the next hit that reads that unit's Armor (the first event the rule decides). `tft_set19.xayah_floor` replays the opt-in alternatives (cap at 0; League's negative-Armor formula) as experiments only.

### Gnar as the eighth champion

`eight_distinct_gnar`: level 8, 8 distinct champion IDs (the seven-distinct Xayah roster with Gnar in Elise's slot, r1c5). Active traits: Arcanist 2, Juggernaut 2. Gnar's record (`combatdata/set19_units_board_v3.json`) agrees across the build card, wiki and OP.GG on every stat, trait and the passive's values; per field:

| Field | Status | Value or what is missing |
|---|---|---|
| attack_count | text | every 3rd attack: attacks 3, 6, 9... counted from the start of combat |
| rock_replaces_attack | text | the counted attack is the rock: same slot, target and timer; the rock's damage replaces the attack's |
| rock_damage | agree | [1.2, 1.8, 2.7] |
| rock_attack_speed | agree | 0.09 |
| rock_attack_speed_stacking | missing | whether each rock's Attack Speed stacks (for the rest of combat) or is granted once, and whether the very next attack uses it or only the attack after |
| rock_crit | missing | whether the rock can critically strike (every unit has a 25% crit chance under the rules) |
| mana_counter | assumption | the 0/3 mana bar displays the attack counter; Gnar never casts. A Specialist gains no mana under the rules, and any mana he does gain is refused (passive.mana_counter) |
| rock_mana_and_on_hit | assumption | the rock counts as an attack: it gains the attack's mana (none for a Specialist) and consumes the attack's crit draw |

**Evidence gate.** Under `flex-v2-board` (seed 950000, vs eight_front_anchor) the fight reaches combat and stops at Gnar's first rock: `DA_Gnar19 passive.rock_crit` at 4.2857 s, after his attacks 1 at 1.4286 s, 2 at 2.8571 s. The first missing mechanic is whether the rock can critically strike; how its Attack Speed stacks and when it applies is the next. No evidence profile resolves a fight in which Gnar throws a rock.

Every seed, both seats, both eight-unit opponents. *gnar-x* profiles are experimental (the rock never crits; its Attack Speed stacks and applies at once); their results do not close the evidence milestone.

| Profile | Matchup | Fights | Blue | Red | Draw | Timeout | Assumption-dependent | Refused | Refusal fields | Resolved without a rock |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|---|
| `flex-v2-board` | eight_distinct_gnar (blue) vs eight_front_anchor | 64 | 0 | 0 | 0 | 0 | 0 | 64 | 64 × `passive.rock_crit` | 0 |
| `flex-v2-board` | eight_distinct_gnar (blue) vs eight_back_carry | 64 | 0 | 0 | 0 | 0 | 0 | 64 | 64 × `passive.rock_crit` | 0 |
| `flex-v2-board` | eight_front_anchor (blue) vs eight_distinct_gnar | 64 | 0 | 0 | 0 | 0 | 0 | 64 | 64 × `passive.rock_crit` | 0 |
| `flex-v2-board` | eight_back_carry (blue) vs eight_distinct_gnar | 64 | 0 | 0 | 0 | 0 | 0 | 64 | 64 × `passive.rock_crit` | 0 |
| `flex-v2-board-checked` | eight_distinct_gnar (blue) vs eight_front_anchor | 64 | 0 | 0 | 0 | 0 | 0 | 64 | 64 × `passive.rock_crit` | 0 |
| `flex-v2-board-checked` | eight_distinct_gnar (blue) vs eight_back_carry | 64 | 0 | 0 | 0 | 0 | 0 | 64 | 64 × `passive.rock_crit` | 0 |
| `flex-v2-board-checked` | eight_front_anchor (blue) vs eight_distinct_gnar | 64 | 0 | 0 | 0 | 0 | 0 | 64 | 64 × `passive.rock_crit` | 0 |
| `flex-v2-board-checked` | eight_back_carry (blue) vs eight_distinct_gnar | 64 | 0 | 0 | 0 | 0 | 0 | 64 | 64 × `passive.rock_crit` | 0 |
| `flex-v2-board-gnar-x` (experimental) | eight_distinct_gnar (blue) vs eight_front_anchor | 64 | 0 | 39 | 0 | 0 | 0 | 25 | 25 × `ability.armor_floor` | 0 |
| `flex-v2-board-gnar-x` (experimental) | eight_distinct_gnar (blue) vs eight_back_carry | 64 | 0 | 56 | 0 | 0 | 0 | 8 | 8 × `ability.armor_floor` | 0 |
| `flex-v2-board-gnar-x` (experimental) | eight_front_anchor (blue) vs eight_distinct_gnar | 64 | 46 | 0 | 0 | 0 | 0 | 18 | 18 × `ability.armor_floor` | 0 |
| `flex-v2-board-gnar-x` (experimental) | eight_back_carry (blue) vs eight_distinct_gnar | 64 | 59 | 0 | 0 | 0 | 0 | 5 | 5 × `ability.armor_floor` | 0 |
| `flex-v2-board-gnar-x-checked` (experimental) | eight_distinct_gnar (blue) vs eight_front_anchor | 64 | 0 | 35 | 0 | 0 | 4 | 25 | 25 × `ability.armor_floor` | 0 |
| `flex-v2-board-gnar-x-checked` (experimental) | eight_distinct_gnar (blue) vs eight_back_carry | 64 | 0 | 44 | 0 | 0 | 12 | 8 | 8 × `ability.armor_floor` | 0 |
| `flex-v2-board-gnar-x-checked` (experimental) | eight_front_anchor (blue) vs eight_distinct_gnar | 64 | 39 | 0 | 0 | 0 | 7 | 18 | 18 × `ability.armor_floor` | 0 |
| `flex-v2-board-gnar-x-checked` (experimental) | eight_back_carry (blue) vs eight_distinct_gnar | 64 | 47 | 0 | 0 | 0 | 12 | 5 | 5 × `ability.armor_floor` | 0 |

Assumption-dependent labels by cause under the checked profiles (winner change / incomplete / mixed; alternatives that cannot finish; primary fights and variant replays apart):

| Profile | Matchup | Primary | Refused | Timeouts | Assumption-dependent | Winner change | Incomplete | Mixed | Variant replays | Unfinished alternatives |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `flex-v2-board-checked` | eight_distinct_gnar (blue) vs eight_front_anchor | 64 | 64 | 0 | 0 | 0 | 0 | 0 | 0 | - |
| `flex-v2-board-checked` | eight_distinct_gnar (blue) vs eight_back_carry | 64 | 64 | 0 | 0 | 0 | 0 | 0 | 0 | - |
| `flex-v2-board-checked` | eight_front_anchor (blue) vs eight_distinct_gnar | 64 | 64 | 0 | 0 | 0 | 0 | 0 | 0 | - |
| `flex-v2-board-checked` | eight_back_carry (blue) vs eight_distinct_gnar | 64 | 64 | 0 | 0 | 0 | 0 | 0 | 0 | - |
| `flex-v2-board-gnar-x-checked` | eight_distinct_gnar (blue) vs eight_front_anchor | 64 | 25 | 0 | 4 | 0 | 4 | 0 | 585 | 32 × refused ability.armor_floor |
| `flex-v2-board-gnar-x-checked` | eight_distinct_gnar (blue) vs eight_back_carry | 64 | 8 | 0 | 12 | 0 | 12 | 0 | 840 | 80 × refused ability.armor_floor |
| `flex-v2-board-gnar-x-checked` | eight_front_anchor (blue) vs eight_distinct_gnar | 64 | 18 | 0 | 7 | 0 | 7 | 0 | 690 | 52 × refused ability.armor_floor |
| `flex-v2-board-gnar-x-checked` | eight_back_carry (blue) vs eight_distinct_gnar | 64 | 5 | 0 | 12 | 0 | 12 | 0 | 885 | 94 × refused ability.armor_floor |

**Replay** (experimental `flex-v2-board-gnar-x`; eight distinct champions vs eight_front_anchor): seed 950000, red at 18.3333 s, 2 rocks, digest `650d8aa892b35aa2406f1c82429e1f8f03d2f176d9b895cee7f0364cd3aed042`. Command:

    python -m tft_set19.full_board fight examples/full_board/boards/eight_distinct_gnar.json examples/full_board/boards/eight_front_anchor.json --seed 950000 --profile flex-v2-board-gnar-x --gnar

Gnar's attacks to the attack after his second rock (1-star: 40 AD, 0.7 attacks/s; a rock deals 1.2 x 40 = 48 raw and adds 0.09 x AP/100 x 0.7 Attack Speed, 0.07056 here because Arcanist 2 gives him 112 AP; the next interval is 1 / the new Attack Speed):

| t (s) | Attack | Rock | Target | Crit | Raw | Post-mitigation | Attack Speed after |
|---:|---:|---|---|---|---:|---:|---:|
| 1.4286 | 1 | - | red:Taric2* | False | 40.0 | 23.394 | - |
| 2.8571 | 2 | - | red:Taric2* | True | 56.0 | 32.554 | - |
| 4.2857 | 3 | rock | red:Taric2* | False | 48.0 | 27.72 | 0.77056 |
| 5.5835 | 4 | - | red:Taric2* | False | 40.0 | 22.912 | - |
| 6.8812 | 5 | - | red:Taric2* | False | 40.0 | 22.75 | - |
| 8.179 | 6 | rock | red:Taric2* | False | 48.0 | 26.673 | 0.84112 |

`eight_distinct_kennen` (Kennen in Elise's slot) is the alternative assessed: refused before combat (`DA_Kennen19 passive.damage_reduction_order`; his card shows no mana either), an earlier gate than Gnar's first rock. No other champion checked has a record the evidence profiles can field: Shyvana's 19.1 build card, like the wiki and OP.GG, shows no HP (`stats.hp`), and Zoe's card leaves the path of her redirected ball undefined (`research/combat-19.1/eight_distinct_extract.json`, `checked_not_used`).

**Rock evidence and coaching sensitivity.** The sources searched for the rock's crit, stacking and timing rules, and what each establishes, are in `research/combat-19.1/gnar_rock_evidence.json` (none states them). `python -m tft_set19.gnar_rules` plays the eight plausible rule settings against two planning choices on this roster (experimental; `examples/full_board/gnar_rules.md`).

### Where each mechanic of the eight-unit fight comes from

Pointers resolve in the snapshot's copy of each file. *Ran* counts the `flex-v2-board` primary fights (of 256) in which the effect occurred.

| Mechanic | Pointer | Value | Status | Evidence | Ran |
|---|---|---|---|---|---:|
| DA_19_Ahri hp | `combatdata/set19_units.json#/units/DA_19_Ahri/stats/hp/value` | `850` | agree | - | - |
| DA_19_Ahri ad | `combatdata/set19_units.json#/units/DA_19_Ahri/stats/ad/value` | `30` | agree | - | - |
| DA_19_Ahri attack_speed | `combatdata/set19_units.json#/units/DA_19_Ahri/stats/attack_speed/value` | `0.8` | client_transcription | - | - |
| DA_19_Ahri armor | `combatdata/set19_units.json#/units/DA_19_Ahri/stats/armor/value` | `40` | agree | - | - |
| DA_19_Ahri mr | `combatdata/set19_units.json#/units/DA_19_Ahri/stats/mr/value` | `40` | agree | - | - |
| DA_19_Ahri range | `combatdata/set19_units.json#/units/DA_19_Ahri/stats/range/value` | `4` | agree | - | - |
| DA_19_Ahri mana_start | `combatdata/set19_units.json#/units/DA_19_Ahri/stats/mana_start/value` | `0` | agree | - | - |
| DA_19_Ahri mana_max | `combatdata/set19_units.json#/units/DA_19_Ahri/stats/mana_max/value` | `30` | agree | - | - |
| DA_19_Ahri role | `combatdata/set19_units.json#/units/DA_19_Ahri/role/value` | `"Magic Caster"` | agree | - | - |
| DA_19_Ahri Burn it Down: foxfire_start | `combatdata/set19_units.json#/units/DA_19_Ahri/ability/params/foxfire_start` | `6` | agree | `combatdata/set19_units.json#/units/DA_19_Ahri/ability/status` | 256 |
| DA_19_Ahri Burn it Down: foxfire_gain | `combatdata/set19_units.json#/units/DA_19_Ahri/ability/params/foxfire_gain` | `[2, 2, 4]` | agree | `combatdata/set19_units.json#/units/DA_19_Ahri/ability/status` | 256 |
| DA_19_Ahri Burn it Down: foxfire_cap | `combatdata/set19_units.json#/units/DA_19_Ahri/ability/params/foxfire_cap` | `14` | agree | `combatdata/set19_units.json#/units/DA_19_Ahri/ability/status` | 256 |
| DA_19_Ahri Burn it Down: foxfire_damage | `combatdata/set19_units.json#/units/DA_19_Ahri/ability/params/foxfire_damage` | `[28, 42, 400]` | agree | `combatdata/set19_units.json#/units/DA_19_Ahri/ability/status` | 256 |
| DA_19_Ahri Burn it Down: heart_damage | `combatdata/set19_units.json#/units/DA_19_Ahri/ability/params/heart_damage` | `[235, 350, 2000]` | agree | `combatdata/set19_units.json#/units/DA_19_Ahri/ability/status` | 78 |
| DA_19_Ahri Burn it Down: split_radius_hexes | `combatdata/set19_units.json#/units/DA_19_Ahri/ability/params/split_radius_hexes` | `2` | agree | `combatdata/set19_units.json#/units/DA_19_Ahri/ability/status` | 256 |
| DA_Annie19 hp | `combatdata/set19_units_experimental_v2.json#/units/DA_Annie19/stats/hp/value` | `900` | agree | - | - |
| DA_Annie19 ad | `combatdata/set19_units_experimental_v2.json#/units/DA_Annie19/stats/ad/value` | `50` | single_source | - | - |
| DA_Annie19 attack_speed | `combatdata/set19_units_experimental_v2.json#/units/DA_Annie19/stats/attack_speed/value` | `0.6` | agree | - | - |
| DA_Annie19 armor | `combatdata/set19_units_experimental_v2.json#/units/DA_Annie19/stats/armor/value` | `45` | agree | - | - |
| DA_Annie19 mr | `combatdata/set19_units_experimental_v2.json#/units/DA_Annie19/stats/mr/value` | `45` | agree | - | - |
| DA_Annie19 range | `combatdata/set19_units_experimental_v2.json#/units/DA_Annie19/stats/range/value` | `1` | single_source | - | - |
| DA_Annie19 mana_start | `combatdata/set19_units_experimental_v2.json#/units/DA_Annie19/stats/mana_start/value` | `20` | agree | - | - |
| DA_Annie19 mana_max | `combatdata/set19_units_experimental_v2.json#/units/DA_Annie19/stats/mana_max/value` | `80` | agree | - | - |
| DA_Annie19 role | `combatdata/set19_units_experimental_v2.json#/units/DA_Annie19/role/value` | `"Magic Tank"` | single_source | - | - |
| DA_Annie19 We DID Start the Fire: shield | `combatdata/set19_units_experimental_v2.json#/units/DA_Annie19/ability/params/shield` | `[325, 375, 525]` | agree | `combatdata/set19_units_experimental_v2.json#/units/DA_Annie19/ability/fields/shield` | 192 |
| DA_Annie19 We DID Start the Fire: duration | `combatdata/set19_units_experimental_v2.json#/units/DA_Annie19/ability/params/duration` | `4.0` | agree | `combatdata/set19_units_experimental_v2.json#/units/DA_Annie19/ability/fields/shield_duration` | 192 |
| DA_Annie19 We DID Start the Fire: cone_damage | `combatdata/set19_units_experimental_v2.json#/units/DA_Annie19/ability/params/cone_damage` | `[80, 120, 180]` | build_transcription | `combatdata/set19_units_experimental_v2.json#/units/DA_Annie19/ability/fields/cone_damage` | 192 |
| DA_Annie19 We DID Start the Fire: cone_length_hexes | `combatdata/set19_units_experimental_v2.json#/units/DA_Annie19/ability/params/cone_length_hexes` | `2` | missing | `combatdata/set19_units_experimental_v2.json#/units/DA_Annie19/ability/fields/cone_shape` | 192 |
| DA_Annie19 We DID Start the Fire: cone_radius_hexes | `combatdata/set19_units_experimental_v2.json#/units/DA_Annie19/ability/params/cone_radius_hexes` | `1` | missing | `combatdata/set19_units_experimental_v2.json#/units/DA_Annie19/ability/fields/cone_shape` | 192 |
| DA_Annie19 We DID Start the Fire: burn_fraction | `combatdata/set19_units_experimental_v2.json#/units/DA_Annie19/ability/params/burn_fraction` | `0.01` | build_transcription | `combatdata/set19_units_experimental_v2.json#/units/DA_Annie19/ability/fields/burn` | 190 |
| DA_Annie19 We DID Start the Fire: burn_seconds | `combatdata/set19_units_experimental_v2.json#/units/DA_Annie19/ability/params/burn_seconds` | `4.0` | build_transcription | `combatdata/set19_units_experimental_v2.json#/units/DA_Annie19/ability/fields/burn` | 190 |
| DA_Annie19 We DID Start the Fire: wound_fraction | `combatdata/set19_units_experimental_v2.json#/units/DA_Annie19/ability/params/wound_fraction` | `0.33` | inference | `combatdata/set19_units_experimental_v2.json#/units/DA_Annie19/ability/fields/wound` | 190 |
| DA_Annie19 We DID Start the Fire: wound_seconds | `combatdata/set19_units_experimental_v2.json#/units/DA_Annie19/ability/params/wound_seconds` | `4.0` | inference | `combatdata/set19_units_experimental_v2.json#/units/DA_Annie19/ability/fields/wound` | 190 |
| DA_Annie19 We DID Start the Fire: wound_status | `combatdata/set19_units_experimental_v2.json#/units/DA_Annie19/ability/params/wound_status` | `"inference"` | inference | `combatdata/set19_units_experimental_v2.json#/units/DA_Annie19/ability/fields/wound` | 190 |
| DA_Annie19 We DID Start the Fire: cone_shape | `combatdata/set19_units_experimental_v2.json#/units/DA_Annie19/ability/fields/cone_shape/choice` | `"near_target_v1 (named approximation: the target plus ene...` | missing | `combatdata/set19_units_experimental_v2.json#/units/DA_Annie19/ability/fields/cone_shape` | 192 |
| DA_Karthus19 hp | `combatdata/set19_units.json#/units/DA_Karthus19/stats/hp/value` | `550` | agree | - | - |
| DA_Karthus19 ad | `combatdata/set19_units.json#/units/DA_Karthus19/stats/ad/value` | `30` | single_source | - | - |
| DA_Karthus19 attack_speed | `combatdata/set19_units.json#/units/DA_Karthus19/stats/attack_speed/value` | `0.75` | agree | - | - |
| DA_Karthus19 armor | `combatdata/set19_units.json#/units/DA_Karthus19/stats/armor/value` | `30` | agree | - | - |
| DA_Karthus19 mr | `combatdata/set19_units.json#/units/DA_Karthus19/stats/mr/value` | `30` | agree | - | - |
| DA_Karthus19 range | `combatdata/set19_units.json#/units/DA_Karthus19/stats/range/value` | `4` | agree | - | - |
| DA_Karthus19 mana_start | `combatdata/set19_units.json#/units/DA_Karthus19/stats/mana_start/value` | `10` | agree | - | - |
| DA_Karthus19 mana_max | `combatdata/set19_units.json#/units/DA_Karthus19/stats/mana_max/value` | `50` | agree | - | - |
| DA_Karthus19 role | `combatdata/set19_units.json#/units/DA_Karthus19/role/value` | `"Magic Caster"` | single_source | - | - |
| DA_Karthus19 Requiem: damage | `combatdata/set19_units.json#/units/DA_Karthus19/ability/params/damage` | `[440, 660, 1000]` | agree | `combatdata/set19_units.json#/units/DA_Karthus19/ability/status` | 256 |
| DA_Karthus19 Requiem: recast_effectiveness | `combatdata/set19_units.json#/units/DA_Karthus19/ability/params/recast_effectiveness` | `0.7` | agree | `combatdata/set19_units.json#/units/DA_Karthus19/ability/status` | 251 |
| DA_Neeko19 hp | `combatdata/set19_units.json#/units/DA_Neeko19/stats/hp/value` | `500` | agree | - | - |
| DA_Neeko19 ad | `combatdata/set19_units.json#/units/DA_Neeko19/stats/ad/value` | `30` | single_source | - | - |
| DA_Neeko19 attack_speed | `combatdata/set19_units.json#/units/DA_Neeko19/stats/attack_speed/value` | `0.7` | agree | - | - |
| DA_Neeko19 armor | `combatdata/set19_units.json#/units/DA_Neeko19/stats/armor/value` | `25` | agree | - | - |
| DA_Neeko19 mr | `combatdata/set19_units.json#/units/DA_Neeko19/stats/mr/value` | `25` | agree | - | - |
| DA_Neeko19 range | `combatdata/set19_units.json#/units/DA_Neeko19/stats/range/value` | `4` | agree | - | - |
| DA_Neeko19 mana_start | `combatdata/set19_units.json#/units/DA_Neeko19/stats/mana_start/value` | `0` | agree | - | - |
| DA_Neeko19 mana_max | `combatdata/set19_units.json#/units/DA_Neeko19/stats/mana_max/value` | `40` | agree | - | - |
| DA_Neeko19 role | `combatdata/set19_units.json#/units/DA_Neeko19/role/value` | `"Magic Caster"` | single_source | - | - |
| DA_Neeko19 K/DA Fan Club: streams | `combatdata/set19_units.json#/units/DA_Neeko19/ability/params/streams` | `3` | agree | `combatdata/set19_units.json#/units/DA_Neeko19/ability/status` | 256 |
| DA_Neeko19 K/DA Fan Club: stream_damage | `combatdata/set19_units.json#/units/DA_Neeko19/ability/params/stream_damage` | `[70, 105, 155]` | agree | `combatdata/set19_units.json#/units/DA_Neeko19/ability/status` | 256 |
| DA_Neeko19 K/DA Fan Club: ap_on_kill | `combatdata/set19_units.json#/units/DA_Neeko19/ability/params/ap_on_kill` | `1` | agree | `combatdata/set19_units.json#/units/DA_Neeko19/ability/status` | 256 |
| DA_Taric19 hp | `combatdata/set19_units.json#/units/DA_Taric19/stats/hp/value` | `700` | agree | - | - |
| DA_Taric19 ad | `combatdata/set19_units.json#/units/DA_Taric19/stats/ad/value` | `65` | single_source | - | - |
| DA_Taric19 attack_speed | `combatdata/set19_units.json#/units/DA_Taric19/stats/attack_speed/value` | `0.65` | agree | - | - |
| DA_Taric19 armor | `combatdata/set19_units.json#/units/DA_Taric19/stats/armor/value` | `40` | agree | - | - |
| DA_Taric19 mr | `combatdata/set19_units.json#/units/DA_Taric19/stats/mr/value` | `40` | agree | - | - |
| DA_Taric19 range | `combatdata/set19_units.json#/units/DA_Taric19/stats/range/value` | `1` | single_source | - | - |
| DA_Taric19 mana_start | `combatdata/set19_units.json#/units/DA_Taric19/stats/mana_start/value` | `30` | agree | - | - |
| DA_Taric19 mana_max | `combatdata/set19_units.json#/units/DA_Taric19/stats/mana_max/value` | `90` | agree | - | - |
| DA_Taric19 role | `combatdata/set19_units.json#/units/DA_Taric19/role/value` | `"Magic Tank"` | single_source | - | - |
| DA_Taric19 Good Reverberations: shield | `combatdata/set19_units.json#/units/DA_Taric19/ability/params/shield` | `[275, 350, 500]` | agree | `combatdata/set19_units.json#/units/DA_Taric19/ability/status` | 192 |
| DA_Taric19 Good Reverberations: duration | `combatdata/set19_units.json#/units/DA_Taric19/ability/params/duration` | `4.0` | agree | `combatdata/set19_units.json#/units/DA_Taric19/ability/status` | 192 |
| DA_Taric19 Good Reverberations: ally_radius_hexes | `combatdata/set19_units.json#/units/DA_Taric19/ability/params/ally_radius_hexes` | `2` | assumption | `combatdata/set19_units.json#/units/DA_Taric19/ability/interpretation/0` | 187 |
| DA_Yunara19 hp | `combatdata/set19_units_experimental_v2.json#/units/DA_Yunara19/stats/hp/value` | `500` | agree | - | - |
| DA_Yunara19 ad | `combatdata/set19_units_experimental_v2.json#/units/DA_Yunara19/stats/ad/value` | `50` | single_source | - | - |
| DA_Yunara19 attack_speed | `combatdata/set19_units_experimental_v2.json#/units/DA_Yunara19/stats/attack_speed/value` | `0.7` | agree | - | - |
| DA_Yunara19 armor | `combatdata/set19_units_experimental_v2.json#/units/DA_Yunara19/stats/armor/value` | `25` | agree | - | - |
| DA_Yunara19 mr | `combatdata/set19_units_experimental_v2.json#/units/DA_Yunara19/stats/mr/value` | `25` | agree | - | - |
| DA_Yunara19 range | `combatdata/set19_units_experimental_v2.json#/units/DA_Yunara19/stats/range/value` | `4` | agree | - | - |
| DA_Yunara19 mana_start | `combatdata/set19_units_experimental_v2.json#/units/DA_Yunara19/stats/mana_start/value` | `50` | agree | - | - |
| DA_Yunara19 mana_max | `combatdata/set19_units_experimental_v2.json#/units/DA_Yunara19/stats/mana_max/value` | `80` | agree | - | - |
| DA_Yunara19 role | `combatdata/set19_units_experimental_v2.json#/units/DA_Yunara19/role/value` | `"Attack Marksman"` | single_source | - | - |
| DA_Yunara19 Cultivation of Teen Spirit: orb_ad | `combatdata/set19_units_experimental_v2.json#/units/DA_Yunara19/ability/params/orb_ad` | `[0.13, 0.2, 0.3]` | conflict | `combatdata/set19_units_experimental_v2.json#/units/DA_Yunara19/ability/fields/orb_damage` | 256 |
| DA_Yunara19 Cultivation of Teen Spirit: orb_ap | `combatdata/set19_units_experimental_v2.json#/units/DA_Yunara19/ability/params/orb_ap` | `[3, 5, 7]` | conflict | `combatdata/set19_units_experimental_v2.json#/units/DA_Yunara19/ability/fields/orb_damage` | 256 |
| DA_Yunara19 Cultivation of Teen Spirit: orb_damage | `combatdata/set19_units_experimental_v2.json#/units/DA_Yunara19/ability/fields/orb_damage/choice` | `"experimental: the wiki's two explicit components"` | conflict (alternatives [[17, 26, 40]]) | `combatdata/set19_units_experimental_v2.json#/units/DA_Yunara19/ability/fields/orb_damage` | 256 |
| DA_Yunara19 Cultivation of Teen Spirit: orb_target | `combatdata/set19_units_experimental_v2.json#/units/DA_Yunara19/ability/fields/orb_target/choice` | `"the attack's target, if it survived the attack"` | missing | `combatdata/set19_units_experimental_v2.json#/units/DA_Yunara19/ability/fields/orb_target` | 256 |
| DA_Yunara19 Cultivation of Teen Spirit: recast | `combatdata/set19_units_experimental_v2.json#/units/DA_Yunara19/ability/fields/recast/choice` | `"a second cast changes nothing"` | missing | `combatdata/set19_units_experimental_v2.json#/units/DA_Yunara19/ability/fields/recast` | 240 |
| DA_Karthus19 Requiem impact after mana spend (s) | `combatdata/set19_rules.json#/timing_profiles/live/requiem_impact_after_spend` | `0.9` | observed (launch footage, two ordinary casts) (timing profile 'live' selected at combatdata/set19_flex_v2.json#/defaults/timing_profile; overrides the 'original' profile's value null; the on-kill recast keeps the cast time) | `combatdata/set19_rules.json#/timing_profiles/live/quote` | 256 |
| DA_Arcanist19 tier 2 | `combatdata/set19_flex_v2.json#/defaults/traits/implementations/DA_Arcanist19/tiers/0` | `{"count": 2, "team": {"ap": 12}, "members": {"ap": 25}}` | {"tiers": "build_transcription (evidence-2026-12-03 items.arcanist)", "member_value": "listed total, not team plus member", "formula": "assumption: additive AP points (identical to multiplicative at 100 AP)", "recipients": "team amounts to every non-member ally, member amounts to every fielded member copy", "timing": "assumption: once at combat start", "mixed_source_stacking": "assumption: additive"} (default) | - | - |
| DA_Juggernaut19 tier 2 | `combatdata/set19_flex_v2.json#/defaults/traits/implementations/DA_Juggernaut19/tiers/0` | `{"count": 2, "range": [0.18, 0.25], "max_at": 1.0}` | {"tiers": "build_transcription", "curve": "assumption: linear in missing HP, maximum at 0 HP", "sampling": "assumption: HP before the hit"} (default) | - | - |
| Giant's Belt +HP | `rulesets/item_profiles_v3.json#/profiles/belt-v3/bonus/hp` | `150` | sourced, medium confidence | - | - |
| rules.step_seconds | `combatdata/set19_flex_v2.json#/profiles/flex-v2-board/set/rules.step_seconds.value` | `0.3333333333333333` | assumption (profile override) | - | - |
| rules.first_move_delay | `combatdata/set19_flex_v2.json#/defaults/rules/first_move_delay/value` | `0.0` | missing (default) | - | - |
| rules.order_mode | `combatdata/set19_flex_v2.json#/defaults/rules/order_mode/value` | `"sequential"` | assumption (default) | - | - |
| rules.unit_identity | `combatdata/set19_flex_v2.json#/profiles/flex-v2-board/set/rules.unit_identity.value` | `"board_state"` | assumption (profile override) | - | - |
| rules.durability | `combatdata/set19_flex_v2.json#/defaults/rules/durability/value` | `{"curve": "linear_missing_hp", "sampling": "before_hit", ...` | assumption (default) | - | - |
| ability_power_base | `combatdata/set19_rules.json#/rules/ability_power_base/value` | `100` | community | - | - |
| attack_timer_during_cast | `combatdata/set19_rules.json#/rules/attack_timer_during_cast/value` | `"keeps running; an attack that falls due during a cast ha...` | assumption | - | - |
| cast_time | `combatdata/set19_rules.json#/rules/cast_time/value` | `0.5` | assumption | - | - |
| caster_mana_per_second | `combatdata/set19_rules.json#/rules/caster_mana_per_second/value` | `2` | documented | - | - |
| combat_time_limit | `combatdata/set19_rules.json#/rules/combat_time_limit/value` | `60.0` | assumption | - | - |
| crit_applies_to | `combatdata/set19_rules.json#/rules/crit_applies_to/value` | `"basic attacks only"` | community | - | - |
| crit_chance | `combatdata/set19_rules.json#/rules/crit_chance/value` | `0.25` | community | - | - |
| crit_damage | `combatdata/set19_rules.json#/rules/crit_damage/value` | `1.4` | community | - | - |
| first_attack_delay | `combatdata/set19_rules.json#/rules/first_attack_delay/value` | `"one attack interval (1 / attack speed)"` | assumption | - | - |
| hex_grid | `combatdata/set19_rules.json#/rules/hex_grid/value` | `"8 rows x 7 columns, odd rows offset right; each side pla...` | community | - | - |
| mana_from_damage_taken | `combatdata/set19_rules.json#/rules/mana_from_damage_taken/value` | `{"applies_to_roles": ["Tank"], "pre_mitigation": 0.01, "p...` | historical_carry_forward | - | - |
| mana_gained_on_attack_not_on_hit | `combatdata/set19_rules.json#/rules/mana_gained_on_attack_not_on_hit/value` | `true` | community | - | - |
| mana_lock_after_cast | `combatdata/set19_rules.json#/rules/mana_lock_after_cast/value` | `1.0` | community | - | - |
| mana_overflow | `combatdata/set19_rules.json#/rules/mana_overflow/value` | `"carry over, at most one cast"` | community | - | - |
| mana_per_attack | `combatdata/set19_rules.json#/rules/mana_per_attack/value` | `{"Tank": 5, "Fighter": 10, "Assassin": 10, "Marksman": 10...` | documented | - | - |
| movement | `combatdata/set19_rules.json#/rules/movement/value` | `"not modelled"` | assumption | - | - |
| projectile_travel | `combatdata/set19_rules.json#/rules/projectile_travel/value` | `"instant"` | assumption | - | - |
| resist_multiplier | `combatdata/set19_rules.json#/rules/resist_multiplier/value` | `"100 / (100 + resist)"` | community | - | - |
| simultaneous_events | `combatdata/set19_rules.json#/rules/simultaneous_events/value` | `"ability resolution, then attacks; within a kind, board o...` | assumption | - | - |
| star_ad_multiplier | `combatdata/set19_rules.json#/rules/star_ad_multiplier/value` | `1.5` | historical_carry_forward | - | - |
| star_hp_multiplier | `combatdata/set19_rules.json#/rules/star_hp_multiplier/value` | `1.8` | historical_carry_forward | - | - |
| targeting | `combatdata/set19_rules.json#/rules/targeting/value` | `"nearest enemy by hex distance; equal distance broken by ...` | documented | - | - |
| level cap and three-of-a-kind combine | `combatdata/set19_flex_v2.json#/profiles/flex-v2-board/set/board_legality` | `{"level": "required", "levels": [1, 10], "max_units": "le...` | game rule: the number of fielded champions is capped by player level (levels 1-10). Augments, items or effects that add a board slot are not modelled, so a board over its level is rejected. Three of a kind combine at once (game rule, as implemented in tft_set19/holdings.py). (profile override) | - | - |
