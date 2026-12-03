# Full-board combat: milestone 2

Milestone 2 asks for full-board combat resolution. Everything here runs headless and offline, on the bundled simulator evidence, through the flex-v2 engine. Results are development replays on fresh seeds 950000–950063. They do not use the v3 blind starts or the v1 certification outcomes. The generated tables are in `examples/full_board/report.md`.

```sh
cd tft-set19
python -m tft_set19.full_board fight examples/full_board/boards/eight_front_anchor.json \
    examples/full_board/boards/eight_back_carry.json --seed 950000
python -m tft_set19.full_board fight examples/full_board/boards/six_front_wall.json \
    examples/full_board/boards/seven_corner_stack.json --seed 950000 [--trace] [--quest blue:DA_IonicSpark19]
python -m tft_set19.full_board publish
```

## Profiles and rules that apply to every full-board fight

`flex-v2-board` uses the experimental values (1/3 s per hex, Annie Burn/Wound, catalog traits, board-state unit identity). `flex-v2-board-checked` adds the assumption check: each fight is replayed at 0.5 s per hex and under simultaneous damage, and labelled `assumption_dependent` when the result changes.

- **Legality** (`board_legality`, mandatory, checked by every entry point):
  - an integer player level from 1 to 10
  - fielded units ≤ level
  - no three copies of one champion at one star below 3; the holdings rules would already have combined them during planning
  - malformed placements are named: a null entry, a star of `true` or `2.0`, a boolean coordinate
- **Roster.** A Set 19 champion that Data Dragon lists but no bundled unit record covers is legal on the board. Its fights return `unsupported` at stage `roster`, naming the champion and the missing record. An unknown champion id is a `BoardError`.
- **Identity.** A unit's identity is its side, champion, star, item and starting hex (`combat_id`). The order of a board's `units` and its slot labels change nothing; see the third review in `FOUR_UNIT_COMBAT_V2_CORRECTIONS.md`.
- **Prismatic Quests.** A completed quest is declared with `prismatic_quests` or `--quest SIDE:TRAIT_ID`. Activation is in no record, so the fight is refused by name (`prismatic.quest_activation`).

## Checkpoint 1: two legal formations of more than four units

| Board | Level | Units | Unit gold | Active traits |
|---|---:|---:|---:|---|
| `six_front_wall` | 6 | 6 distinct | 23 | Arcanist 2, Juggernaut 2 |
| `seven_corner_stack` | 7 | 7 (Taric and Yunara duplicated) | 13 | Arcanist 2, Juggernaut 2 |

`six_front_wall` beats `seven_corner_stack` on all 64 seeds from either side. The two boards are not budget-matched (23 vs 13 gold, levels 6 and 7), so this matchup stays a replay benchmark, not a comp ranking. `kda_three` (level 5, K/DA at 3 star levels) is the construction-stage refusal example: `DA_KDA19 tier3.effect`.

The third review's board-state identity redrew every fight involving `seven_corner_stack`, whose custom slot labels had decided the initiative order:
- The cross matchup stays 64/64, and the `six_front_wall` mirror is unchanged.
- The `seven_corner_stack` mirror moved from 30/34 to 41/23 on these 64 seeds. Over 448 further seeds it is 230/218, so the shift is not a side bias.
- Seed 950000 is now blue at 25.5 s (24.281 s before).

## Checkpoint 2: eight units at a matched budget

**Which champions can be fielded.** The bundled patch-specific evidence has combat records (stats, role, ability) for seven of the 94 Set 19 champions: Ahri, Syndra, Taric, Neeko and Karthus in `combatdata/set19_units.json`, and Annie and Yunara in `combatdata/set19_units_experimental_v2.json`. These come from the 19.1 wiki and OP.GG extracts in `research/combat-19.1/` and the launch-build cards. Syndra is excluded: her volleyball bounces "to an enemy behind them", and no source defines "behind". No other champion has stats or an ability in the bundle. Data Dragon (`research/riot-16.23.1/tft-champion.json`) gives only id, name, tier and cost. Trait membership beyond those records is known only for Ionic Spark: Riot's overview lists ten members.

**Which trait tiers keep a matchup executable.** Arcanist 2 and Juggernaut 2 run; their tiers are build transcriptions. Every other active tier is refused by name. With the six fieldable champions, an eight-unit board must therefore:
- keep K/DA below 3 star levels and Ionic Spark at 2 members
- keep Choreographer, Encore, Prodigy, Swiftstriker, Pentakill and Beach Pop at 1
- include two duplicates
- hold no three of a kind

**The matchup.** `eight_front_anchor` and `eight_back_carry` share one budget:
- level 8, eight units over the same six champions
- 20 unit gold
- two 2-star and six 1-star units
- two Giant's Belts

The front-anchor board stars and itemizes Taric and Annie; the back-carry board stars and itemizes Karthus and Yunara. `full_board.matched_budget` checks the shared budget (level, unit-gold ceiling, star counts, Belt allowance) and rejects the checkpoint-1 pair.

| Profile | Matchup (64 seeds) | Completed | Refused | Outcomes |
|---|---|---:|---:|---|
| `flex-v2-board` | front anchor (blue) vs back carry | 64 | 0 | blue 64 |
| `flex-v2-board` | back carry (blue) vs front anchor | 64 | 0 | red 64 |
| `flex-v2-board` | front-anchor mirror | 64 | 0 | blue 32, red 32 |
| `flex-v2-board` | back-carry mirror | 64 | 0 | blue 38, red 26 |
| `flex-v2-board-checked` | front anchor (blue) vs back carry | 64 | 0 | blue 64 |
| `flex-v2-board-checked` | back carry (blue) vs front anchor | 64 | 0 | red 64 |
| `flex-v2-board-checked` | front-anchor mirror | 64 | 0 | blue 29, red 27, assumption_dependent 8 |
| `flex-v2-board-checked` | back-carry mirror | 64 | 0 | blue 21, red 16, assumption_dependent 27 |

At an equal budget, putting the stars and Belts on the front line wins every seed from either side, and that result does not depend on movement speed or event order. The mirrors are near even. In the back-carry mirror, 27 of 64 fights depend on those two assumptions.

**Eight distinct champions: refused.** `eight_distinct` is a legal level-8 board: the six, Syndra and Elise (a Riot-listed Ionic Spark member, 1 cost). It returns one structured refusal, counted apart from the 1,024 completed eight-unit fights. The first blocker is `DA_Elise19 combat_record`; the error list continues with:
- `DA_Syndra19 ability.bounce_target`
- the tiers the board would activate as far as membership is recorded: `DA_Choreographer19 tier2.effect` (Ahri, Syndra) and `DA_IonicSpark19 tier3.gift_recipient_selection` (Annie, Yunara, Elise)

The first error is the same from either seat and in any unit order.

The report's last table gives the file, field and evidence status of every value the eight-unit fight reads.

## Remaining evidence gaps

1. **Champion records.** Six of 94 champions are fieldable.
   - To field an eighth distinct champion, the bundle needs that champion's 19.1 HP, AD, attack speed, armor, MR, range, starting and maximum mana, role, trait list and ability values.
   - Elise is the first such champion on the refused board.
   - Syndra needs a definition of "behind".
2. **Traits.**
   - Arcanist 2 and Juggernaut 2 run, with an additive AP formula, a linear Durability curve and HP sampling that are all assumptions.
   - Every other active tier is refused by name. The next ones a larger board hits are Ionic Spark 3 (`tier3.gift_recipient_selection`), Choreographer 2, K/DA 3, Beach Pop 3 and Pentakill 3.
3. **Items.** Only Giant's Belt (+150 HP).
4. **Augments, emblems and Prismatic Quests.** None are modelled; a completed quest is refused by name.
5. **Movement and order.** 1/3 s per hex comes from one observed walk. First-move delay, dashes, speed buffs, the server's event order and simultaneous-damage handling are assumptions. The checked profile shows that close fights depend on them.
6. **Abilities.**
   - Annie's Burn schedule and cone shape are missing, and her Wound percentage is inferred.
   - Yunara's orb values conflict between sources.
   - Taric's ally radius (2 hexes) and his equal-distance ally tie are assumptions.
7. **Rules.** The cast time, first-attack delay, star multipliers, mana rules and the 60 s time limit carry community, historical or assumption statuses in `combatdata/set19_rules.json`. No late-combat damage ramp is in the bundle.

## Next checkpoint

The next step is to bundle 19.1 records for two more champions (Elise first), from the same sources and with per-field status. Acceptance test: a legal level-8 board of eight distinct fieldable champions either completes, or returns a refusal whose first blocker is a trait tier, never a missing record. Every new value carries an evidence status, and no ability is invented.
