# Giant's Belt pilot and v3 coach training data

The simulator now has one opt-in item: a pilot Giant's Belt that gives its holder +150 HP in combat. Historical fixtures run unchanged. On a matched replay, the Belt turns a 4-5 loss into a win and keeps the coach alive to 6-1 instead of finishing fifth. The v3 corpus has 192 train, 48 validation and 96 blind starts, frozen before any game was played. Train and validation are labeled. The blind split holds inputs only.

The bonus value comes from a set-matched community source; Riot's 19.1 notes do not state it. Treat it as a medium-confidence assumption ([source record](items-19.1/giants_belt_source.json)).

## How the Belt works

A fixture opts in with `"item_profile": "belt-v3"` ([profiles](../rulesets/item_profiles_v3.json)). Without the key, items stay inert labels, and every published state hash, replay and lock is unchanged.

- **Who gets one.** A seat starts with the pilot component `DA_Component_GiantsBelt` in its `item_bench`, or receives it as round loot. Generic loot labels such as `"Giant's Belt"` stay inert.
- **Equip.** When a seat with a loose pilot Belt becomes the acting seat and has a fielded frontline, the lobby equips the Belt to that frontline. The equip keeps the seat's turn, costs no gold, draws no random number and is logged with `"auto": true`. A seat holds at most one equipped Belt.
- **Holder.** The Belt stays on its unit through combines and moves between board and bench. Selling the holder returns the Belt to the item bench, and the next turn equips it again.
- **Combat.** A holder on the board starts each fight with +150 maximum and current HP, added once after star scaling. A benched holder gets nothing.
- **Matched control.** `belt-v3-inert` gives and equips the Belt identically but adds 0 HP.
- **Replay and checkpoints.** Replays skip logged automatic equips and verify that the lobby re-created them. Restoring a checkpoint never equips twice. A Belt from 4-7 loot is equipped at the coach's first 5-1 turn, before its first discretionary action, so it is part of the 5-1 checkpoint prefix.

## Matched replay

[dev-020, seed 0](../examples/items_v3/matched_belt_dev-020_seed0.md): the coach starts with the Belt, opens `keep_later` for Karthus, and auto-equips Taric 1★ at 4-5. Both games are identical move for move until the 4-5 fight.

| | `belt-v3` | `belt-v3-inert` |
|---|---:|---:|
| Taric's starting HP | 850 | 700 |
| First trace difference | Neeko hits Taric at 1.43 s: 805 HP left | same hit: 655 HP left |
| First different event | 10.0 s: Taric casts | 10.0 s: Taric dies |
| 4-5 fight vs seat 3 | coach wins after 18.67 s | coach loses after 21.50 s |
| Coach HP after 4-5 | 44 | 35 |
| End of game | alive at 6-1 with 18 HP | eliminated, 5th |

The first differing lobby action is #100, at 4-7, after the fight. `python -m tft_set19.items_v3 replay` regenerates the record.

## The v3 starts

`python -m tft_set19.starts_v3 --out DIR` builds the corpus, checks it against [the lock](../starts/v3.lock.json) and publishes it atomically. The generator is the v1 generator, unchanged.

| Split | Allocation | Corpus seeds | Starts | Gameplay seeds | Labeled |
|---|---|---|---:|---|---|
| train | development | 42001-42004 | 192 | 61000-61011 | yes |
| validation | development | 42005 | 48 | 62000-62011 | yes |
| blind | held-out | 42101-42104 | 96 | 63000-63015 | no, inputs only |

- **Reserved combinations.** The development allocation never uses the two held-out-only combinations. Train and validation contain none; blind contains 32.
- **Prior starts excluded.** The builder regenerates all 120 earlier starts (72 v1, 48 v2) and checks each against its published hash. A candidate whose **item-stripped hash** equals a prior or accepted start is rejected, and the cell draws its next attempt. That hash removes every item input. HP and gold remain in it, so equal hashes imply equal HP and gold.
- **Near-duplicates.** The **near hash** also drops the coach's starting HP and gold. A near-duplicate of a prior start, or of a start in another v3 split, is rejected. Within one split it would be kept and reported with its HP and gold differences; this build has none.
- **Rejections.** One candidate was infeasible. No candidate was a duplicate or near-duplicate.
- **Exposure groups.** After the original start is generated, the coach's item exposure is set without any random draw: `none` (profile on, no pilot Belt), `start` (Belt on the item bench) or `loot-4-7` (Belt added to the coach's 4-7 reward). Within each split, a family's starts cycle through the three groups, offset by the family's index. Only the family and position are used. Each split is balanced: 64/64/64, 16/16/16 and 32/32/32.
- **What the lock records.** Per start: axes, corpus seed, start seed, attempt, the original state hash, both dedup hashes, the coach's HP and gold, the assigned exposure and the effective state hash of the fixture written. Whether the coach actually equipped a Belt is recorded by the collector, because a coach assigned 4-7 loot can be eliminated before receiving it.

## The data

Both labeled splits were collected with the `belt-v3` profile on 4 CPU workers. The manifests list every shard with its SHA-256 and the source hashes of the simulator that made it ([train](../coach_data_v3/train/manifest.json), [validation](../coach_data_v3/validation/manifest.json), [coverage reports](../coach_data_v3/train/report.json)).

| | Train | Validation |
|---|---:|---:|
| Starts × gameplay seeds | 192 × 12 = 2,304 | 48 × 12 = 576 |
| 4-5 rows | 2,304 | 576 |
| Checkpoint attempts (reference + rotating opening) | 4,608 | 1,152 |
| Reached 5-1 (one 5-1 row each) | 3,975 | 1,042 |
| Coach eliminated before 5-1 | 633 | 110 |
| Distinct visible inputs (stage, x, mask) | 2,951 | 802 |
| Belt equipped at the decision, 4-5 / 5-1 | 33.3% / 66.5% | 33.3% / 67.1% |
| 4-5 rows with a masked action (illegal or alias) | 1,992 | 468 |
| 5-1 rows with only one canonical action | 1,449 | 373 |
| Rows where canonical actions disagree on survival, 4-5 | 363 (15.8%) | 108 (18.8%) |
| Rows where canonical actions disagree on survival, 5-1 | 521 (13.1%) | 163 (15.6%) |
| Wall / CPU time | 165 s / 654 s | 42 s / 162 s |
| Manifest digest | `33642d7b…` | `594f3217…` |

Every 5-1 row has an alias, because `continue` always reproduces one of the explicit actions. Every `continue` fork was checked against the uninterrupted game; none differed.

**Assigned exposure and actual equips agree.** In train, all 1,307 `start` checkpoints hold the Belt (equipped at 4-5) and all 1,336 `loot-4-7` checkpoints hold it (equipped at 5-1, inside the checkpoint prefix). None of the 1,332 `none` checkpoints does: incidental generic loot never activated a Belt. Of the 1,536 `loot-4-7` trajectories, 200 ended before 5-1; 8 were eliminated at 4-7 itself and never received the Belt. Validation is the same pattern (348 / 351 / 0). The groups use different starts, so their elimination counts are not a measure of the Belt's effect; the matched replay is.

**Restartability.** A 6-start validation run gave the same manifest digest with 1 worker, 4 workers, and an interrupted copy (one shard truncated, two deleted, a stray temporary file) resumed with 2 workers. A shard whose signature (schema, sources, start record, seeds) does not match is rebuilt.

## Interface

`tft_set19.coach_data_v3.encode(stage, observation, history=None)` returns `{"x", "mask", "reference"}` ([schema](../coach_data_v3/schema.json)).

- `x`: the 50 `paired_policy.features`, a 5-1 stage flag and 7 item features (58 values).
- `mask`: 1 marks a canonical legal action. Illegal actions and legal aliases are 0; row provenance tells them apart.
- `reference`: the fixed fallback, `switch_now` (or `keep_now` without a visible alternative) at 4-5, `continue` at 5-1.
- Each row adds `alive`, one label per canonical action and `null` for masked ones. Aliases are decided by construction: the same target and the same effective roll window. Sharing a first move, or one sampled result, never makes two actions aliases.

## Run from a clean checkout

Run in `tft-set19/` with Python 3.10 or newer.

```sh
# Simulator checks, the matched replay and the historical replays
python -m pytest -q
python -m tft_set19.items_v3 replay            # rewrites examples/items_v3/
python -m tft_set19 lobby lobbies/ahri_lobby_4-5.json --replay examples/lobby/ahri_lobby_seed19.json

# Materialize the locked v3 starts (about 12 s); re-running re-verifies an existing build
python -m tft_set19.starts_v3 --out /tmp/v3-starts

# Label train and validation (about 3.5 min wall on 4 CPUs); interrupted runs resume
python -m tft_set19.coach_collect_v3 collect --corpus /tmp/v3-starts --split train --out coach_data_v3/train --workers 4
python -m tft_set19.coach_collect_v3 collect --corpus /tmp/v3-starts --split validation --out coach_data_v3/validation --workers 4
python -m tft_set19.coach_collect_v3 report coach_data_v3/train
```

The blind split (`/tmp/v3-starts/blind.json`, 96 fixtures, gameplay seeds 63000-63015) is never collected here. The collector refuses it.

Reading rows:

```python
from tft_set19.coach_collect_v3 import iter_rows
for row, provenance in iter_rows("coach_data_v3/train"):   # checks every shard's SHA-256
    x, mask, reference, alive = row["x"], row["mask"], row["reference"], row["alive"]
```
