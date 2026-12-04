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

**Eight distinct champions: still refused, now at a named ability field.** No legal level-8 board of eight distinct champion IDs resolves under the bundled evidence, so the checkpoint stays open. Each board is probed at seed 950000 against both eight-unit boards, from both seats and with its unit list reversed. Every probe reaches the same gate (`eight.distinct.probes` in `results.json`):

| Board | Champions | Gate | First blocker | Remaining errors |
|---|---|---|---|---|
| `eight_distinct` (original, kept as its own probe) | the six, Syndra, Elise | roster | `DA_Elise19 ability.spider_form_health` | `DA_Syndra19 ability.bounce_target`, `DA_Choreographer19 tier2.effect` (Ahri, Syndra), `DA_IonicSpark19 tier3.gift_recipient_selection` (Annie, Yunara, Elise) |
| `eight_distinct_xayah` (replacement) | the six, Xayah, Elise | roster | `DA_Elise19 ability.spider_form_health` | `DA_IonicSpark19 tier3.gift_recipient_selection` |

The replacement swaps Syndra for Xayah: no source defines the "behind" that Syndra's bounce needs. Elise keeps her slot because no other champion has complete 19.1 evidence (below). With Elise's ability refused, the replacement board's only other blocker is the trait tier Ionic Spark 3. Duplicates never count toward the eight.

**Elise: inventory (wiki revision 4098926 and an OP.GG fetch of 2026-12-03, bundled in `research/combat-19.1/eight_distinct_extract.json`; record in `combatdata/set19_units_board_v3.json`).**

| Field | Value | Status |
|---|---|---|
| HP, attack speed, armor, MR | 700, 0.6, 40, 40 | agree (wiki and OP.GG) |
| Starting / maximum mana | 60 / 120 | agree |
| AD, range | 50, 1 | wiki only (OP.GG's stats omit AD, and range for melee units) |
| Role | Magic Tank | wiki only |
| Traits | Ionic Spark, Frontman | agree (Frontman 1 is inactive; with Annie and Yunara she makes Ionic Spark 3) |
| Cocoon values per star | Spider Form 280/330/400% AP Health; web 90/135/200% AP magic damage; 1.5 s stun; later casts heal 230/300/350% AP | agree |
| `ability.spider_form_health` (first blocker) | "gaining ... Health": maximum, current or both? Renekton's Set 19 text says "max Health"; Elise's does not | missing |
| `ability.webbing_target` | "the enemy that dealt the most damage this round": no tie-break, no rule when no enemy has dealt damage | missing |
| `ability.webbing_path` | "Stunning the first enemy hit": no path or width between Elise and that enemy | missing |
| Stun | 1.5 s in both sources | the engine has no stun state |

The refusal follows her ability's cast order, so the first undefined step is named first. Neither tft.ninja nor a build-labelled card could be fetched (the proxy refused tft.ninja).

**Xayah: the distinct champion with the strongest usable evidence.**
- **Agreeing values:** wiki and OP.GG agree on HP 850, attack speed 0.8, armor and MR 40, range 4, mana 0/60, Gu Feng + Hitmaker (both inactive alone) and the ability text. OP.GG prints one 26/40/166 per feather; that equals the wiki's AD% + AP% at every star (23+3, 35+5, 150+16). The wiki alone gives the split and AD 55.
- **Refused:** a 3-star cast, because the feather count conflicts (30 vs 60, `ability.feathers`). Also a feather cut past 0 Armor (`ability.armor_floor`): no source says whether Armor can go negative. The cut past 0 is kept pending and the fight is refused at the next hit that reads that unit's Armor (see the Armor-floor section below).
- **Conventions:** feathers land in sequence when the cast resolves, as Neeko's streams and Ahri's fox-fires do. Each hit that leaves the target alive removes 1 Armor for the rest of combat; the text gives no duration.
- **Hand check:** 1-star, 55 AD, 100 AP → 0.23 × 55 + 3 = 15.65 raw per feather. Against 40 Armor the k-th feather deals 15.65 × 100 / (140 − k), from 11.179 to 14.099, and Armor ends at 10. It is tested from both seats.
- **On a full board:** `seven_distinct_xayah` (level 7) runs through the real loader, roster check and fight path from both seats. With the unit list reversed it gives the same outcome, duration and survivors. Against the two eight-unit boards (64 seeds each, both seats) it is refused at `ability.armor_floor` in 1, 5, 3 and 3 fights under `flex-v2-board`. Every other fight completes. It is not an eight-distinct result.

**Other champions checked and not used** (wiki revision 4098926, and OP.GG where it has a record): Gnar (passive only; nothing says whether the rock can crit, gains mana or counts as an attack), Shyvana (`stats.hp` missing in both sources; Ionic Spark 3), Zoe ("first enemy hit" has no path, like Elise's web), Galio (OP.GG only, no Set 19 wiki record; Elise's most-damage target rule plus stun), Samira, Katarina and Thresh (Captivate is undefined). Champions whose singleton trait activates at 1 (Heartsteel, Emo, Country, 8-Bit, Tango) would reach an unsupported tier, but their abilities are not specified fully either.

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

The two builds are paired by seed, seat, opponent and rules profile.

**How a pair is read** (reviews of `6fa1a08` and `50b98d3`). `trials.json` keeps gameplay records (`rows`) apart from the analysis (`win_rate`, `margin`, `verdict`, `scope`).
- **Seeds.** The selection is read once, and duplicates count once. Every arm, seat, profile and the checksum use the same tuple. An empty selection is an error. The JSON lists the seeds explicitly, so a sparse selection can be reconstructed, and every scope names exactly the seeds evaluated.
- **Win rate.** A pair counts only when both builds resolve to a win, loss or draw.
  - Assumption-dependent, timeout and refused pairs are excluded, with their reason.
  - A draw counts as not a win.
  - The exact two-sided sign test runs on the eligible pairs in which exactly one build wins.
- **Surviving HP: the profile run.**
  - The mean difference is the mean of the paired variant-minus-base differences, rounded once for display.
  - A refused fight has no margin, not 0. A timeout's HP is labelled separately.
  - Under `flex-v2-board`, the margin is measured at the profile's own settings, and its sensitivity is **unverified**.
- **Surviving HP: by setting.** Under `flex-v2-board-checked`, both builds are replayed under every setting the profile checks: movement ⅓ or 0.5 s/hex, crossed with sequential or simultaneous damage, which includes the joint alternative.
  - The replays use the same boards, seed and engine inputs as `four_unit_v2.fight`.
  - Each replay is cross-checked against the engine's own record: the profile run's result and margin, and every alternative's outcome. All 768 checked rows match.
  - A margin conclusion holds there only if every setting shows a significant difference in the same direction.
  - Each seed is classified across settings: higher in every setting, lower in every setting, reversing, or tied. A reversing seed can support the baseline result, but it is never called robust.
- **Wording.**
  - *Smaller loss* only when both builds lose on every supporting pair (under every setting, under the checked profile). *Larger win* only when both win.
  - Loss-to-win flips, and pairs whose results vary by setting, are counted separately.
  - An identical-outcomes claim states its eligible denominator. Empty input, or pairs that are all refused, disputed or timed out, give no outcome conclusion.
- **Precision.** p-values are exact and stored at full precision. For example, 150 vs 117 gives p = 0.04998318, which is significant. Markdown shows them to four significant figures.

**Seed 950002** (back-carry positioning vs the front anchor, blue, rerun here). Blue loses all four fights. The event order does not change these margins.

| Movement | Corners | Centre | Loses less |
|---|---:|---:|---|
| ⅓ s/hex (baseline) | −3780.46 | −3882.86 | corners |
| 0.5 s/hex | −3953.04 | −3500.77 | centre |

At `50b98d3`, this seed was listed as supporting the corners under the checked profile. That fight compared winners across settings and kept only the baseline survivors. It is now one of 12 seeds whose direction reverses.

**Margins by setting** (`flex-v2-board-checked`; variant higher / lower on the 64 pairs):

| Trial (opponent), seat | Baseline | Simultaneous | 0.5 s/hex | Both | Seeds: variant always / base always / reversing |
|---|---|---|---|---|---|
| Front-anchor Belts (vs back carry), blue | 40/24, p = 0.05994 | 39/25, p = 0.1034 | 41/23, p = 0.03277 | 41/23, p = 0.03277 | 32 / 17 / 15 |
| Front-anchor Belts (vs back carry), red | 36/28, p = 0.3817 | 39/25, p = 0.1034 | 37/27, p = 0.2604 | 37/27, p = 0.2604 | 26 / 15 / 23 |
| Front-anchor Belts (vs own base), blue | 17/47, p = 0.0002 | 18/45, p = 0.0009 | 14/49, p = 1.1e−5 | 16/47, p = 0.0001 | 7 / 34 / 22 |
| Back-carry Belts (vs front anchor), blue | 54/10, p = 2.0e−8 | 51/13, p = 1.9e−6 | 56/7, p = 1.4e−10 | 55/8, p = 9.8e−10 | 51 / 5 / 7 |
| Back-carry Belts (vs front anchor), red | 59/5, p = 9.0e−13 | 60/4, p = 7.4e−14 | 57/7, p = 7.6e−11 | 58/6, p = 9.0e−12 | 54 / 2 / 8 |
| Back-carry positioning (vs front anchor), blue | 18/46, p = 0.0006 | 18/46, p = 0.0006 | 17/47, p = 0.0002 | 18/46, p = 0.0006 | 12 / 40 / 12 |
| Back-carry positioning (vs front anchor), red | 17/47, p = 0.0002 | 16/48, p = 7.7e−5 | 20/44, p = 0.0037 | 23/41, p = 0.03277 | 14 / 41 / 9 |

**Which conclusions survive, by seat:**

| Trial (opponent) | Advice at `50b98d3` | Now | What changed |
|---|---|---|---|
| Front-anchor Belts (vs back carry) | No recommendation | No recommendation | Blue's margin favours the 1★ Belts only at 0.5 s/hex (41/23, p = 0.03277), not at baseline (p = 0.05994). Red does not corroborate under any setting. This is reported per seat and is not advice. |
| Front-anchor Belts (vs own base) | Keep Belts on 2★ Taric/Annie | Same. Red: win rate under both profiles. Blue: margin only, significant under every checked setting (34 seeds always higher, 22 reversing) | The blue basis is now a breakdown of results (23 smaller losses, 15 larger wins, 9 loss-to-win flips), not a single phrase |
| Back-carry Belts (vs front anchor) | Belts on 1★ Taric/Annie, a smaller loss | Same, robust under every setting on both seats | Red: 58 smaller losses and 1 loss-to-win flip, so it is not called a smaller loss outright. Under the checked profile, 53 smaller losses and 1 seed whose result varies by setting |
| Back-carry Belts (vs own base) | No recommendation (red only) | No recommendation (red only) | None |
| Back-carry positioning (vs front anchor) | Corners, a smaller loss | Corners, a smaller loss, robust under every setting on both seats (blue 40 seeds always, 12 reversing including 950002; red 41 always, 9 reversing) | The per-seed evidence now excludes reversing seeds |
| Back-carry positioning (vs own base) | Inconclusive | Inconclusive under every setting | None |

None of the three recommendations changed direction. Each is now qualified by its per-seat evidence across settings.

Every conclusion is scoped to its two boards, its opponent, the level-8 / 20-unit-gold / two-Belt budget, both seats, `flex-v2-board` and `flex-v2-board-checked` with the four checked settings, and the seeds evaluated (950000–950063).

**Checksum.** Moving both boards' Belts at once, under the frozen profile, the anchor formation still wins 125/128 (63 as blue, 62 as red), as Codex reported.

Neither interpretation change touched gameplay. Every per-seed result, profile-run margin, baseline-assumption result and tally in the 1,536 paired rows is identical to `6fa1a08` and `50b98d3`. The new per-setting fields come from replays, added alongside the original records.

These are development replays under assumed movement, order and Annie/Yunara values. They are not training data or certification results.

## Remaining evidence gaps

1. **Champion records.** Seven of 94 champions are fieldable on the board profiles (the six plus Xayah; Xayah refuses 3-star casts and sub-zero Armor).
   - Elise is recorded but refused at `ability.spider_form_health`, then `webbing_target`, `webbing_path` and stun.
   - Syndra needs a definition of "behind".
   - An eighth fieldable champion needs a complete 19.1 record and ability; none of those checked has one.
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

## Gnar's rock rules vs coaching choices (experimental, not evidence)

**Evidence search** (`research/combat-19.1/gnar_rock_evidence.json`). No reachable source states whether the rock can crit, whether its Attack Speed stacks, or whether the very next attack uses it.
- The 19.1 build card and the wiki give only the text and values.
- CommunityDragon's newest export is 16.23, before 19.1, and has no Set 19 units.
- Mobalytics returned 403, and LoLCHESS, Blitz, MetaTFT and TFTable were unreachable from this environment.
- The 19.1 notes say nothing about it, and no video could be inspected.

The evidence profiles therefore still refuse at Gnar's first rock.

**Rules played.** `flex-v2-board-gnar-rules` replays every fight under 8 settings: the rock never crits or uses the attack's own draw, × its Attack Speed stacks per rock or is granted once, × applied to the very next attack or from the attack after. Movement and order stay at the baseline. Every attack, the rock included, consumes one crit draw under every setting, so all units' n-th attacks see the same draw. Moving Gnar's hex changes only his own stream.

**Choices on the same roster** (`eight_distinct_gnar`; both arms of a choice have identical accounting: 16 gold, eight 1-star units):
- position: Gnar r1c5 (front) vs r4c4 (back);
- Belts: Taric + Annie vs Gnar + Annie.

Seeds 950000–950063, both seats, vs `eight_front_anchor` and `eight_back_carry`; `python -m tft_set19.gnar_rules`.

| Choice | Opponent | Seat | Settled pairs per setting (of 64) | Significant settings | Prefers | Mean margin difference (variant − base) | Unresolved arm-seeds (all / some settings) |
|---|---|---|---:|---:|---|---:|---:|
| position | front anchor | blue | 34–36 | 0 / 8 | none | −39 to −3 | 35 / 2 |
| position | front anchor | red | 36 | 0 / 8 | none | +43 to +56 | 35 / 0 |
| position | back carry | blue | 34–37 | 0 / 8 | none | +171 to +304 | 29 / 5 |
| position | back carry | red | 41–43 | 8 / 8 | back row (smaller loss), p 0.0015–0.044 | +302 to +463 | 20 / 9 |
| Belts | front anchor | blue | 25 | 6 / 8 | Taric + Annie under 6 settings; p 0.064 under `stack_after_next` and `single_now` | −230 to −200 | 68 / 0 |
| Belts | front anchor | red | 27 | 0 / 8 | none | −175 to −164 | 65 / 1 |
| Belts | back carry | blue | 41–42 | 8 / 8 | Taric + Annie, p ≤ 0.00032 | −623 to −540 | 24 / 5 |
| Belts | back carry | red | 42 | 0 / 8 | none | −433 to −335 | 25 / 0 |

**Result.** No recommendation reverses, and no arm's winner changes, across the 8 rule settings.
- 7 of 8 cells agree under every setting; the eighth (Belts vs front anchor, blue) is significant under 6 of 8 settings.
- The sign of the mean margin difference never changes within a cell.
- 2,226 of the 2,268 settled pairs are losses for both arms, so every preference is a smaller loss.
- Three levels, counted apart (`gnar_rules.md`, "How to read this"): 0 of 8 cells reverse a recommendation; the observed lean is stable in 7 of 8 cells; 13 of 512 paired seeds reverse which arm did better between settings. On a loss the margin is minus the HP the opponent kept, so a higher margin is a smaller loss. The mean difference and the sign count point different ways in 5 cell-settings; the sign test uses the count.
- 13 pair-seeds reverse which arm did better between settings. The most informative is reproduced by `python -m tft_set19.gnar_rules seed --choice gnar_position --opponent eight_back_carry --seat red --seed 950000`.
- All 2,500 refused arm-fights (of 8,192) are Xayah's `ability.armor_floor`; none are Gnar's.
- 715 arm-seeds are verified against the engine's own assumption check. 309 have an engine baseline refused at Xayah, so their alternatives are replays only.

These are development replays under stated assumptions. They are not coach labels, training data or an evidence-backed result.

## Xayah's Armor floor (experimental, not evidence)

**Rule.** Riot's 19.1 text for Xayah says each feather is "reducing Armor by 1". No reachable 19.1 source states a TFT-wide Armor floor, a negative-Armor formula or a Xayah-specific minimum (`research/combat-19.1/xayah_armor_floor_evidence.json`):
- the TFT wiki gives only the generic multiplier 100/(100 + Armor);
- a 2023 TFT guide (about patch 13.16, host unreachable, search snippet only) says Armor can only be reduced to 0;
- League of Legends' Armor page gives 2 − 100/(100 − Armor) below 0, but that is another game.

The evidence profiles therefore still refuse `ability.armor_floor`, now at the first event the rule decides. A cut past 0 leaves Armor at 0 with the rest pending, and the fight stops at the next hit that reads that unit's Armor. In the v2 engine only physical damage reads Armor, and only Xayah writes it during combat. Order (damage, then the cut if the target lives) and duration (rest of combat) stay stated assumptions and are not varied.

**Traced refusal** (`gnar_position` vs `eight_front_anchor`, blue, seed 950003, Gnar front, baseline rocks):
- Red's 2-star Annie starts at 45 Armor (her base value; no trait adds Armor) with Juggernaut Durability.
- Xayah's first cast (9.25 s, 16.01 raw per feather) lands 30 feathers and takes her to 15.
- The second cast (18.0 s) takes her to 0 at feather 15. Feather 16 hits at 0 Armor for 12.101 and she survives at 135.451 HP, so its cut is the first past 0 (1 point pending).
- Feather 17 reads her Armor, and the fight is refused there.
- Capped at 0, she dies at feather 28 of that cast. Under League's formula she dies at feather 27 (−11 Armor, ×1.0990). Both fights end in the same loss, −4059.74.

**Alternatives played** (`flex-v2-board-gnar-floor`, opt in): `cap_zero` and `below_zero_league`, each × Gnar's 8 rock settings (16 settings), plus `refuse` × 8 replayed for comparison. These are the same boards, seeds and seats as `gnar_rules`; `python -m tft_set19.xayah_floor`.

| Choice | Opponent | Seat | Floor refusals | Settled by both alternatives | HP-only differences (cap vs League) | Winner changes (cap vs League) | Per-seed action reversals | Preferences: refuse / cap / League |
|---|---|---|---:|---:|---:|---:|---:|---|
| position | front anchor | blue | 290 | 290 | 206 | 0 | 0 | none / none / none |
| position | front anchor | red | 280 | 280 | 221 | 0 | 2 (seed 950034) | none / none / none |
| position | back carry | blue | 250 | 250 | 118 | 0 | 0 | none / none or back / none or back |
| position | back carry | red | 198 | 198 | 102 | 0 | 0 | back / back / back |
| Belts | front anchor | blue | 544 | 544 | 405 | 0 | 0 | none or Taric+Annie / Taric+Annie / Taric+Annie |
| Belts | front anchor | red | 524 | 524 | 396 | 0 | 0 | none / Taric+Annie / Taric+Annie |
| Belts | back carry | blue | 214 | 214 | 92 | 0 | 0 | Taric+Annie / same / same |
| Belts | back carry | red | 200 | 200 | 76 | 8 (seed 950005) | 0 | none / Taric+Annie / Taric+Annie |

**Result.**
- **Refusals recovered:** the old rule refused all 2,500 of 8,192 arm-fights. Deferring the refusal to the next Armor read finishes none of them: in all 2,500 a later hit actually read the pending Armor reduction, so the evidence rule still stops there. Both alternatives settle all 2,500, leaving no blocker.
- **Denominators:** settled pairs per floor rule rise from 2,268 under `refuse` to 4,096 under each alternative. All 512 paired seeds settle under all 16 alternative settings.
- **Direction:** no setting in any cell prefers the opposite arm.
- **Significance:** three Belt cells become significant for Taric + Annie once the refused fights settle; the direction is unchanged. In position vs back carry (blue), back is significant at the floor baseline but not under the Gnar settings `single_now` and `attack_roll`. These are 2 of 40 one-field changes and 4 of 80 interactions, all driven by Gnar's rules; the floor-only change moves nothing.
- **Win-rate change:** one, cap vs League. Belts vs back carry (red), seed 950005: the Taric + Annie arm loses by 906.68 when capped and wins by 594.60 under the League rule, under all 8 Gnar settings (8 arm-fights). Base wins go from 8 to 9 of 64, the win-rate p-value from 0.070 to 0.039, and the arm preferred stays the same. `python -m tft_set19.xayah_floor replay --choice gnar_belt --opponent eight_back_carry --seat red --seed 950005 --arm base --gnar baseline` traces it. Yunara crosses 0 at feather 26; at −5 Armor she dies at 14.29 s instead of 14.5 s, and Xayah's next cast goes to Karthus instead.
- **HP only:** 1,616 arm-fights end with the same winner and different HP; 6,568 are identical.
- **Gnar winner changes, now visible:** two arm-seeds (950022 and 950050, back carry) change winner across Gnar's settings once the floor is settled. Under `refuse` both were hidden by a refusal.
- **Cross-check:** all 1,024 arm-seeds match the floor profile's own assumption check.

None of this is a coach label or training data. It shows which rule matters, not what the game does.

## Next checkpoint

Open: a legal level-8 board of eight distinct fieldable champions. Elise's four ability gaps are listed above. Closing the first one (maximum or current Health) still leaves the webbing target, its path and stun. A build-labelled 19.1 card or a second source that defines them would let `eight_distinct_xayah` advance to its trait blocker, Ionic Spark 3. Every new value carries an evidence status, and no ability is invented. The closest board, `eight_distinct_gnar`, is legal and fights until Gnar's first rock; its first blocker is `DA_Gnar19 passive.rock_crit`, then `passive.rock_attack_speed`, and Xayah's `ability.armor_floor` still refuses part of its fights after that (2,500 of 8,192 development arm-fights; any qualified 19.1 statement of the floor would settle all of them, and the cap and League rules disagree on one winner). Shyvana (no HP on any source, including her 19.1 card), Zoe (ball path) and Kennen (damage-reduction order) are blocked earlier.
