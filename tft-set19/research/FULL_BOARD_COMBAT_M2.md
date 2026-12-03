# Full-board combat: milestone 2

Milestone 2 asks for full-board combat resolution. Everything here runs headless and offline, on the bundled simulator evidence, through the flex-v2 engine. Results are development replays on fresh seeds 950000–950063. They do not use the v3 blind starts or the v1 certification outcomes. The generated tables are in `examples/full_board/report.md`.

```sh
cd tft-set19
python -m tft_set19.full_board fight examples/full_board/boards/eight_front_anchor.json \
    examples/full_board/boards/eight_back_carry.json --seed 950000
python -m tft_set19.full_board fight examples/full_board/boards/six_front_wall.json \
    examples/full_board/boards/seven_corner_stack.json --seed 950000 [--trace] [--quest blue:DA_IonicSpark19]
python -m tft_set19.full_board publish          # results, report, controlled trials
python -m tft_set19.full_board_trials            # controlled trials only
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
- **Prismatic Quests.** A completed quest is declared with `prismatic_quests` or `--quest SIDE:TRAIT_ID`. Activation is in no record, so the fight is refused by name (`prismatic.quest_activation`). This holds whether the player fields zero, some or all members of the trait.

## Checkpoint 1: two legal formations of more than four units

| Board | Level | Units | Unit gold | Active traits |
|---|---:|---:|---:|---|
| `six_front_wall` | 6 | 6 distinct | 23 | Arcanist 2, Juggernaut 2 |
| `seven_corner_stack` | 7 | 7 (Taric and Yunara duplicated) | 13 | Arcanist 2, Juggernaut 2 |

`six_front_wall` beats `seven_corner_stack` on all 64 seeds from either side. The two boards are not budget-matched (23 vs 13 gold, levels 6 and 7), so this matchup stays a replay benchmark, not a comp ranking. `kda_three` (level 5, K/DA at 3 star levels) is the construction-stage refusal example: `DA_KDA19 tier3.effect`.

The third review's board-state identity redrew every fight involving `seven_corner_stack`, whose custom slot labels had decided the initiative order:
- The cross matchup stays 64/64, and the `six_front_wall` mirror is unchanged.
- The `seven_corner_stack` mirror moved from 30/34 to 41/23 on these 64 seeds: 27 of its 64 labels changed under `flex-v2-board` and 39 under `flex-v2-board-checked`. No other checkpoint-1 label changed, though durations moved in 60 and 59 rows of the two cross matchups. The 8,704 four-unit cases were unchanged.
- Over 448 further seeds the mirror split 230 blue to 218 red. That is an observed split, not a measured side bias: blue's share is 51.3%, with a 95% Wilson interval of 46.7–55.9% and a two-sided binomial p = 0.60 against 50%. A side bias of a few points either way is not excluded.
- Seed 950000 is now blue at 25.5 s (24.281 s before).

## Checkpoint 2: eight units at a matched budget

**Which champions can be fielded.** The bundled patch-specific evidence has complete combat records (stats, role, ability) for seven of the 94 Set 19 champions:
- Ahri, Syndra, Taric, Neeko and Karthus in `combatdata/set19_units.json`
- Annie and Yunara in `combatdata/set19_units_experimental_v2.json`

These records come from the 19.1 wiki and OP.GG extracts in `research/combat-19.1/` and the launch-build cards. Syndra is excluded: her volleyball bounces "to an enemy behind them", and no source defines "behind".

`research/combat-19.1/conflict-verification.md` also transcribes partial one-star stats for eight more units, from the build-6056524 cards and OP.GG: the two Akalis, Alune, Aphelios, Locke, Mel, Miss Fortune and Sona. These cover only the disputed fields (attack speed, armor, MR, mana, range). They have no HP, attack damage, role or ability values, so none of the eight is fieldable. An earlier version of this page wrongly said no other champion had stats in the bundle.

Data Dragon (`research/riot-16.23.1/tft-champion.json`) gives only id, name, tier and cost. Trait membership beyond the unit records is known only for Ionic Spark: Riot's overview lists ten members.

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

The front-anchor board stars and itemizes Taric and Annie; the back-carry board stars and itemizes Karthus and Yunara. `full_board.matched_budget` checks the shared budget (level, unit-gold ceiling, star counts, Belt allowance) for each board on its own, by position, and rejects the checkpoint-1 pair. It also refuses two boards with the same name, because the budget accounting is keyed by name. Previously a later board could replace an earlier one before either was checked. A test covers both orders.

| Profile | Matchup (64 seeds) | Blue | Red | Draw | Timeout | Assumption-dependent | Refused |
|---|---|---:|---:|---:|---:|---:|---:|
| `flex-v2-board` | front anchor (blue) vs back carry | 64 | 0 | 0 | 0 | 0 | 0 |
| `flex-v2-board` | back carry (blue) vs front anchor | 0 | 64 | 0 | 0 | 0 | 0 |
| `flex-v2-board` | front-anchor mirror | 32 | 32 | 0 | 0 | 0 | 0 |
| `flex-v2-board` | back-carry mirror | 38 | 26 | 0 | 0 | 0 | 0 |
| `flex-v2-board-checked` | front anchor (blue) vs back carry | 64 | 0 | 0 | 0 | 0 | 0 |
| `flex-v2-board-checked` | back carry (blue) vs front anchor | 0 | 64 | 0 | 0 | 0 | 0 |
| `flex-v2-board-checked` | front-anchor mirror | 29 | 27 | 0 | 0 | 8 | 0 |
| `flex-v2-board-checked` | back-carry mirror | 21 | 16 | 0 | 0 | 27 | 0 |

**Counts.** The eight-unit dataset has **512 primary records** (2 profiles × 4 pairings × 64 seeds):
- 477 resolved by elimination (248 blue, 229 red)
- 35 assumption-dependent
- 0 timeouts and 0 refusals

The eight-distinct probe below adds one refusal, counted separately. The checkpoint-1 dataset is the other 512 records (474 resolved, 38 assumption-dependent). An earlier version of this page and of PR #10 called "1,024 eight-unit fights completed". That figure added the two datasets together. `full_board.aggregate` now derives every denominator from the primary records, and `results.json` carries the totals.

The head-to-head changes units, duplicates, positions, stars and Belt holders at once, so on its own it says nothing about which choice matters. The controlled trials below separate them.

**Eight distinct champions: refused.** `eight_distinct` is a legal level-8 board: the six, Syndra and Elise (a Riot-listed Ionic Spark member, 1 cost). It returns one structured refusal, counted apart from the 512 primary eight-unit records. The first blocker is `DA_Elise19 combat_record`; the error list continues with:
- `DA_Syndra19 ability.bounce_target`
- the tiers the board would activate as far as membership is recorded: `DA_Choreographer19 tier2.effect` (Ahri, Syndra) and `DA_IonicSpark19 tier3.gift_recipient_selection` (Annie, Yunara, Elise)

The first error is the same from either seat and in any unit order.

The report shows the board's traits as far as membership is recorded, instead of "none":
- **Would run:** Arcanist 2 and Juggernaut 2.
- **Refused by name:** Choreographer 2 and Ionic Spark 3.
- **Incomplete membership:** Elise. Only her Ionic Spark membership is recorded.

**Elise: what the bundle has and what it lacks.**
- **Has:** her Data Dragon id, name and cost (`DA_Elise19`, 1 cost) and Riot's Ionic Spark member list.
- **Lacks:** stats, role, a complete trait list and an ability, in every bundled source: the wiki and OP.GG extracts cover only the six fieldable champions plus Syndra, and `conflict-verification.md` does not mention her.
- **What an executable eight-distinct matchup needs:** the report lists each missing field with its required source (`record_requirements`). In short, a patch-19.1 build-labelled card (or a pinned wiki revision with a Set 19 record) for her 1-star HP, AD, attack speed, armor, MR, range, starting and maximum mana, role and complete trait list. It also needs her ability text and every per-star value, checked against a second source, with any unresolved behaviour recorded as missing.

**Evidence pointers.** The report's last table has one row per value the eight-unit fight reads. Each row gives a JSON pointer that resolves in the file the fight runs on, the value, and an evidence status at the parameter level where the record states one. Each row also counts the primary fights in which the effect ran. Examples:
- Taric's ally-shield radius: 2 hexes, an **assumption** per the record's own interpretation note. It ran in 187 of 256 `flex-v2-board` fights.
- Yunara's orb: AD and AP coefficients in **conflict** (OP.GG gives 17/26/40). Its target and recast behaviour are **missing**.
- Karthus's Requiem impact: 0.90 s after the mana spend, from the `live` timing profile, which the defaults select and which overrides the `original` profile's null. It was observed on launch footage (two ordinary casts).

A test resolves every pointer against the JSON on disk.

## Controlled trials (development results)

`python -m tft_set19.full_board_trials` writes `examples/full_board/trials.md`.

**Design.** Each trial keeps the roster, stars and every other hex and item fixed, and changes one thing. Each variant is fought on the same 64 seeds, from both seats, under both profiles, against two fixed opponents:
- the cross board from the published matchup, which is lopsided
- the trial's own base board, a near-even mirror

Each fight records the surviving-HP margin. A direction needs an exact sign test at p < 0.05, first on the seeds the two boards decide differently, otherwise on the paired margins. A recommendation needs the same direction from both seats under the frozen profile, and the checked profile must not contradict it.

**Results.**
- **Belts on the front-anchor board.**
  - Against the back-carry board, every fight is won either way, and the margins do not differ.
  - Against its own shipped version, moving the Belts from the 2-star Taric/Annie to the 1-star Karthus/Yunara loses: blue 25 vs 32 wins, red 21 vs 32.
  - Scoped preference: keep the Belts on the 2-star front pair, at this budget, against this opponent.
- **Belts on the back-carry board.**
  - Against the front anchor, moving the Belts to the 1-star Taric/Annie still loses almost every fight, but leaves about 940 more HP on the board (both seats p < 0.0001). This is a margin-only preference; outcomes do not change.
  - Against its own shipped version the result depends on the seat (red 47 vs 26 wins, blue even), so there is no recommendation.
- **Positioning on the back-carry board.**
  - Centring the 2-star Belted carries (r4c3, r4c5 instead of the corners) loses about 360 more HP against the front anchor (both seats p < 0.001). Outcomes do not change.
  - Against its own shipped version, no difference is significant.
- **Checksum.** Moving both boards' Belts at once, under the frozen profile, the anchor formation still wins 125/128 (63 as blue, 62 as red), as Codex reported.

These are development replays under assumed movement, order and Annie/Yunara values. They are not training data or certification results.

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

## Follow-up review of PR #10 (at `cdf1bfc`): engine and provenance fixes

| Item | Before (`cdf1bfc`) | After |
|---|---|---|
| 1. Eligibility at death | `eight_back_carry` (blue) vs `six_front_wall`, seed 950061, `flex-v2-experimental-simultaneous`: Yunara_1 started a step at 15.6619 (due 15.9952). Requiem killed her at 15.9 (event 784). `_release` then cleared her move lock before the due actions were read, so she attacked (event 786) for 38.462 + 7.585 orb damage. Blue won at 29.4. | Due actions, the target and pending effects are read at the instant of death, before cleanup. First divergent event: #786, where her `attack` is gone. Blue still wins, at 30.2286. A due reciprocal attack, a due shield and an impact in flight still resolve. Tested from both seats and under both initiatives. |
| 2. Zero-member quest | A lone 1-star Taric vs a lone 1-star Karthus (level 1, r1c4), seed 950000, with blue's Ionic Spark quest declared: blue at 16.9231, quest ignored. | `unsupported`, `DA_IonicSpark19 prismatic.quest_activation`, team blue, reason "no member fielded". The same applies with one member, with members only on the other seat, on both CLIs and under legacy trait profiles. Without a quest the fight is unchanged. |
| 3a. Import order | `lobby` imported, its Belt loader edited (+9,850 HP), then `four_unit_v2` imported: the warm red (25.7333) and a fresh blue (16.8) both reported `386b0439…`. | Each `tft_set19` module is hashed from the bytes it compiled, at import (`tft_set19.LOADED`). In either import order the warm red keeps the pre-edit hash, the fresh blue gets another, `changed_sources()` names `lobby.py`, and `reload()` raises `SourcesChanged`. |
| 3b. Public snapshot | `V.pinned()` yielded the live snapshot. Setting its rules' `time_limit` to 0.1 turned the seed-950000 eight-unit fight into a 0.1 s timeout under the original hash. | `pinned()` yields a read-only view of identity, document hash, generation and file hashes only. |
| 3c. Cold load vs reload | A first load paused after its byte checks while another thread edited the time limit and reloaded. On release the old snapshot overwrote the new one, and later fights ran the old data under the old hash. | Snapshots carry a generation. A load from an older generation serves only its own operation. Later operations stay on the new generation (unresolved at 0.1 s under the new hash). Tested with real `threading.Event`s. |
| 3d. Board and evidence caches | `corrections_v2.records` kept a board hash after the board file was edited; the evidence table read unit JSON from disk. | Board files are read once per operation (`read_board`), and their hashes key the records cache. The evidence table reads the snapshot's documents, so an edit shows up only after `reload()`, together with a new hash. |

**Outcome changes from these fixes.** Only fix 1 changes gameplay.
- **Full board:** over 1,920 fights (3 profiles × 10 pairings × 64 seeds), every label is unchanged. One duration changed: seed 950061 above, 29.4 → 30.2286. With the profile hash set aside, 2 records differ: that fight, and the same seed's simultaneous variant inside its `flex-v2-board-checked` assumption check (label still blue).
- **Four-unit:** all 9,216 fights are identical in outcome, profile outcome, duration and end reason: the 8,704 legacy cases plus 512 `x-identity`. The 1,024 board-profile fights stay rejected.
- **Published files:** no label, duration or sensitivity changed. Digests changed only because the engine sources, and with them the profile hashes, changed.

## Next checkpoint

The next step is to bundle 19.1 records for two more champions (Elise first), from the same sources and with per-field status. Acceptance test: a legal level-8 board of eight distinct fieldable champions either completes, or returns a refusal whose first blocker is a trait tier, never a missing record. Every new value carries an evidence status, and no ability is invented.
