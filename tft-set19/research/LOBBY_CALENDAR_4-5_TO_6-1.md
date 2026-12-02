# Eight-seat lobby on the round calendar: 4-5 to entry to 6-1

Starting commit: `5d80d5f`. The lobby now runs on an explicit round calendar from 4-5 planning to entry to 6-1. It stops early when one seat remains, and in the new mode only fielded units fight. The original two-round fixture (`lobbies/ahri_lobby_4-5.json`) has no calendar and behaves exactly as before: its sample replay and the seed-115 shop-effect output are byte-identical, and a test checks this.

## Round calendar (`calendars/set19_4-5_to_6-1.json`, status: assumption)

| Stage | 4-5 | 4-6 | 4-7 | 5-1 | 5-2 | 5-3 | 5-4 | 5-5 | 5-6 | 5-7 | then 6-1 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Type | PvP | PvP | PvE | PvP | PvP | PvP | selection | PvP | PvP | PvE | cutoff |

The layout (PvE at x-7, selection at x-4) is carried over from recent sets. No 19.1 source in this repository restates it.

| Round type | Planning | Income, XP and new shop on entry | Streak | Settlement |
|---|---|---|---|---|
| PvP | yes | yes | updates | Simulated combat between paired seats, or a ghost when the count is odd. Damage, win gold and streaks come from `rulesets/episode_rules_19_1.json`. |
| PvE | yes | yes | unchanged | **Scenario outcome** per seat (result, HP loss, rewards), labelled with its provenance. |
| Selection | no | no | unchanged | **Scenario pick** per seat, labelled with its provenance. The copy comes from the shared pool; lowest HP picks first, then seat number. |

PvE monsters and loot and selection-round contents have no sourced 19.1 rules. A fixture must supply `scenario_outcomes` for every PvE and selection round, each with a `provenance` label. Loading fails if one is missing, or if a PvP round is given an outcome. Every record carries the label.

Rewarded or picked champions leave the shared pool. If none is left, the record says "unavailable"; if the seat has no room, it says "not taken". Copy accounting holds throughout. Items go on the seat's `item_bench` (the observation shows it), and combat applies no item effects.

**Early termination:** when one seat remains after any settlement, the game ends at once. That seat places 1st and the record says where it ended. Seats alive at the cutoff get a provisional HP ranking in `standing`; eliminated seats keep their final places.

## Fielded mode (`"field_mode": "fielded"`)

- **Who fights:** only units on the board. A board holds at most one frontline (Taric, row 1 col 4) and one carry (Ahri, Karthus or Neeko, row 1 col 3). These are the roster hexes for which every pairing resolves without movement, target ties or active traits.
- **Moving units:** `field` (bench index) puts a roster unit on its role's hex. If that hex is taken, it swaps, and the listed action names the unit it `replaces`. `bench` (board index) needs a free bench slot.
- **What can't be fielded:** units outside the roster and a K/DA 3★ are never fieldable, and a fixture that puts one on a board is refused at load time.
- **Scripted seats:** one new policy rule (in `opponent_policies.py`) fills an empty hex first, then swaps only for a higher star level. It never loops.
- **Legacy fixtures:** these keep `auto_lineup`, where the best roster lineup is chosen from all holdings.

## Scenarios

| Fixture | Ahri holders at start | Ahri left in the pool |
|---|---|---|
| `lobbies/ahri_lobby_4-5_to_6-1_contested.json` | coach 2, seat 6 2 (the `seat6_ahri_contest` policy), seat 4 1 | 5 |
| `lobbies/ahri_lobby_4-5_to_6-1_uncontested.json` | coach 2 only (seat 6 plays Karthus) | 8 |

The rest is shared:
- **Starting state:** constructed, not from a real game. Low HP on seats 3, 5 and 7 makes stage-5 eliminations likely.
- **4-7 PvE outcomes:** gold for most seats, an item for the coach, a Neeko copy for seat 5, and a 4 HP loss for seat 3.
- **5-4 selection:** the coach (and seat 6 in the contested lobby) picks Ahri.
- **5-7 PvE outcomes:** gold, and losses for seats 3 and 7.

## A choice at 4-5 that decides survival in stage 5

```bash
python -m tft_set19 lobby-choice lobbies/ahri_lobby_4-5_to_6-1_uncontested.json --seed 31
```

Saved as `examples/lobby_calendar/choice_4-5_uncontested_seed31.{txt,md}`. Both full runs are in `choice_4-5_uncontested_seed31_runs/`, and each replays with `lobby --replay` (result identical).

The same lobby and seed are played with two coach plans that differ only at 4-5:
- **`ahri_roll_4_5`:** refresh to 10 gold for the third Ahri at 4-5.
- **`ahri_hold_4_5`:** hold at 4-5.

Afterwards both plans play identically: buy Ahri when offered, field, level 8 and never roll.

| | Roll at 4-5 | Hold at 4-5 |
|---|---|---|
| 4-5 actions | 10 refreshes, buy Ahri (combines to 2★) | hold |
| After 4-5 | Taric 1★ + Ahri 2★, 24 HP, 12 gold | Taric 1★ + Ahri 1★, 24 HP, 39 gold |
| 5-1 (vs the ghost of seat 2) | win, 24 HP | loss, 12 HP |
| 5-2 (vs seat 4) | win, 24 HP | loss, −1 HP: **eliminated, 4th place** |
| 5-4 selection | picks Ahri from the pool | (out) |
| Entry to 6-1 | alive, 11 HP, 2nd of the two survivors by HP | 4th |

The 27 gold kept by holding does not buy back the fights Ahri 1★ loses in stage 5.

## Saves, restores and replay

- **What a save holds:** the calendar index, phase, turn order, item benches, shared pool and every seat's session.
- **Restore points tested:**
  - during 4-7 planning (a PvE round)
  - during 5-3 planning, when the selection round settles right after
  - during 5-5 and 5-7 planning
  - all match the uninterrupted run
- **Sample save:** `examples/lobby_calendar/uncontested_seed31_save_after_160.json` is taken during 5-2 planning and restores to the full roll run.
- **Replays:** whole calendar runs replay from their action logs. Policies re-derive the scripted actions, and coach actions come from the log.

Sample runs, with seed 19 and the coach on `ahri_roll_4_5`:
- `examples/lobby_calendar/contested_seed19.{txt,json}`
- `examples/lobby_calendar/uncontested_seed19.{txt,json}`

## Tests (`tests/test_lobby_calendar.py`, 20 tests)

- **Fixtures:** calendar order and types; the contested and uncontested Ahri holders; outcomes and provenance required for special rounds; fielded-mode boards refused when unsupported.
- **Fielding:** field, bench and swap actions; only fielded units in the lineup; non-roster units never fieldable.
- **Full runs:** both scenarios reach 6-1 with copy accounting after every action, stage-5 eliminations, and 8 distinct places.
- **Special rounds:** PvE leaves streaks unchanged; entering selection pays nothing; the contested selection pick goes to the lowest HP seat and the next Ahri player finds none left; a PvE champion reward comes from the pool.
- **Early end:** the game stops when one seat remains.
- **Save and replay:** save/restore at four points, including across special rounds; replay of a calendar run; the legacy sample replays unchanged.
- **Choice at 4-5:** the seed-31 effect in stage 5, plus the CLI.

## Not done here

- The calendar, PvE and selection outcomes, and economy values are labelled assumptions or scenario inputs, not sourced 19.1 rules.
- Augments, items in combat, movement, traits and real carousel contents are not modelled.
- Codex owns independent validation and policy benchmarking in separate files.
