# Full-board combat: milestone 2, checkpoint 1

Milestone 2 asks for full-board combat resolution. This checkpoint fights two legal formations of more than four units each, headless, through the same flex-v2 engine as the four-unit corrections. It adds a normal public fight command and checks that replays are deterministic. Everything runs offline on the bundled simulator evidence. Results are development replays on fresh seeds 950000–950063. They do not use the v3 blind starts or the v1 certification outcomes.

## What runs

| Item | Where |
|---|---|
| Profiles | `flex-v2-board` uses the `flex-v2-experimental` values (1/3 s per hex, Annie Burn/Wound, catalog traits). There is no four-unit comparison fixture; instead `board_legality` requires a declared player level of 1–10 and caps the fielded units at that level. `flex-v2-board-checked` is the same profile, replayed at 0.5 s per hex and under simultaneous damage. It returns `assumption_dependent` when either changes the result. |
| Boards | `examples/full_board/boards/six_front_wall.json`: level 6, six distinct champions. `seven_corner_stack.json`: level 7, seven units with duplicate Taric and Yunara. Both activate only Arcanist 2 and Juggernaut 2. `kda_three.json`: a legal level-5 board whose K/DA reaches 3 star levels; its fights return `unsupported`. |
| Command | `python -m tft_set19.full_board fight BLUE.json RED.json --seed N [--trace] [--profile P]` validates both boards, fights, and prints the full JSON record with its digest. `python -m tft_set19.four_unit_v2 fight … --profile flex-v2-board --comp` gives the same record without the digest. |
| Published replays | `python -m tft_set19.full_board publish` writes `examples/full_board/results.json` and `report.md` (about 18 s). |
| Tests | `tests/test_four_unit_v2.py`: legality and distinctness, an observable result, identical replays in one process and in a fresh process (different `PYTHONHASHSEED`), named refusals, and a byte-identical regeneration of the published results. |

```sh
cd tft-set19
python -m tft_set19.full_board fight examples/full_board/boards/six_front_wall.json \
    examples/full_board/boards/seven_corner_stack.json --seed 950000
python -m tft_set19.full_board publish
```

The results table is in `examples/full_board/report.md`.

- six_front_wall beats seven_corner_stack on all 64 seeds from either side, with a mean of about 25 s. Both mirrors are near even.
- Under `flex-v2-board-checked`, 20 of 64 six_front_wall mirrors and 23 of 64 seven_corner_stack mirrors are `assumption_dependent`, mostly on movement speed. The cross matchup is not affected.
- For the coach, this means close full-board fights are often decided by the two global assumptions that the evidence has not settled.

## Remaining evidence gaps for full boards

1. **Roster.** Only six champions can be fielded: Taric, Ahri, Karthus, Neeko, Annie and Yunara. Syndra is excluded, because "behind" is undefined in her ability. Elise has no combat record. The other 87 Set 19 units have no combat record, so a board that fields one is rejected as unknown to the profile's roster.
2. **Traits.** Two of 50 traits execute: Arcanist and Juggernaut.
   - Their tiers are build transcriptions. The additive AP formula, the Durability curve and the HP sampling are assumptions.
   - Every other trait is refused by name once active: K/DA at 3 star levels, Ionic Spark at 3 members, Beach Pop and Pentakill at 3, and Choreographer, Encore, Prodigy and Swiftstriker at 2.
   - With the current roster, a legal board of more than six units must use duplicates. K/DA and Ionic Spark limit which stars and combinations stay supported.
3. **Items.** Only Giant's Belt (+150 HP, one per unit) is modelled. There are no completed items, no other components and no item stats or effects.
4. **Augments, emblems and Prismatic Quests.** None are modelled. A completed quest is accepted as input only to refuse the prismatic tier by name. Augments that add a board slot are not modelled, so a board over its level is rejected.
5. **Movement.** The 1/3 s per hex value comes from one observed walk. The first-move delay, dashes and speed buffs are missing. Pathing, waiting and unreachable-target rules are assumptions, and the checked profile shows that close fights depend on them.
6. **Event order.** The order of same-time events and the treatment of simultaneous damage are assumptions. Riot documents only the role tiebreak used in targeting.
7. **Abilities.**
   - Annie's Burn tick schedule and cone shape are missing, and her Wound percentage is inferred.
   - Yunara's orb coefficients conflict between sources.
   - Cast time (0.5 s), first-attack delay, the attack timer during casts and projectile travel are assumptions in `combatdata/set19_rules.json`.
   - Star multipliers and mana from damage carry forward from earlier sets.
   - AP base, resist multiplier, crit, mana lock and mana overflow come from community sources.
8. **Combat length.** The 60 s time limit is an assumption. A timeout or a stalemate is reported as `unresolved`. No late-combat damage ramp or other overtime rule is in the bundled evidence or the engine.
9. **Board geometry.** The hex grid (4 rows × 7 columns per side) comes from a community source.

The report's "Assumptions these fights rely on" table lists each of these rule entries with its status, generated from the profile and the rules file.

## Next checkpoint

The next milestone-2 checkpoint should extend the roster and traits with the most-fielded Set 19 units. The acceptance test: a board of eight units at level 8, without duplicates, either fights to an observable result or returns a structured refusal naming the first missing record. Every newly added value must carry an evidence status.
