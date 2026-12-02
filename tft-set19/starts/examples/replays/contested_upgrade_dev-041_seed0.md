# An attempted upgrade under contest

Start `dev-041` (state hash `f55c071c8c4ed9f4…`), gameplay seed 0, coach plan `roll-4-5`. Every other seat runs its fixture policy.

## Coach actions at 4-5 (with gold)

| Ledger | Action | Gold | Gold after | Detail |
|---:|---|---:|---:|---|
| 0 | refresh | -2 | 45 |  |
| 7 | refresh | -2 | 43 |  |
| 13 | refresh | -2 | 41 |  |
| 18 | refresh | -2 | 39 |  |
| 21 | refresh | -2 | 37 |  |
| 22 | refresh | -2 | 35 |  |
| 23 | refresh | -2 | 33 |  |
| 24 | refresh | -2 | 31 |  |
| 25 | refresh | -2 | 29 |  |
| 26 | refresh | -2 | 27 |  |
| 27 | refresh | -2 | 25 |  |
| 28 | refresh | -2 | 23 |  |
| 29 | refresh | -2 | 21 |  |
| 30 | refresh | -2 | 19 |  |
| 31 | refresh | -2 | 17 |  |
| 32 | refresh | -2 | 15 |  |
| 33 | refresh | -2 | 13 |  |
| 34 | refresh | -2 | 11 |  |

## Contest

Contesting seats: seat 3 (seat6_ahri_contest, contester with 2 one-star); seat 7 (seat4_slow_roll_50, collector with 1 one-star).
Opponent purchases of DA_19_Ahri: seat 3 at 4-5 (action 11), seat 6 at 5-6 (action 171).
The coach refreshed 18 times at 4-5; 0 of those shops showed DA_19_Ahri; upgrade completed at 4-5: False.
DA_19_Ahri copies in the shared pool before each coach refresh at 4-5 (lobby actions so far: copies): 1: 5, 9: 4, 16: 4, 22: 4, 27: 4, 30: 4, 31: 4, 32: 4, 33: 4, 34: 4, 35: 4, 36: 4, 37: 4, 38: 4, 39: 4, 40: 4, 41: 4, 42: 4.

## First shop change caused by the contest

seat 3 does not make its first DA_19_Ahri purchase (action 11, 4-5); every other action is replayed as logged.
The coach's free draw 0 at 5-2 (action 105) differs in slots [1]: with the purchase ['DA_Nasus19', 'DA_Shyvana19', 'DA_Camille19', 'DA_RenataGlasc19', 'DA_Locke19'], without ['DA_Nasus19', 'DA_Mel19', 'DA_Camille19', 'DA_RenataGlasc19', 'DA_Locke19']. Pool before that draw: {'DA_19_Ahri': {'with_purchase': 4, 'without': 5}}.

## Coach by round

| Round | Type | Result | HP | Gold | Lineup |
|---|---|---|---:|---:|---|
| 4-5 | pvp | loss vs seat 3 | 52 | 17 | DA_Taric19 1*, DA_19_Ahri 1* |
| 4-6 | pvp | loss vs seat 6 | 42 | 24 | DA_Taric19 1*, DA_19_Ahri 1* |
| 4-7 | pve | win (PvE, scenario outcome) | 42 | 33 | DA_Taric19 1*, DA_19_Ahri 1* |
| 5-1 | pvp | loss vs seat 2 | 28 | 42 | DA_Taric19 1*, DA_19_Ahri 1* |
| 5-2 | pvp | loss vs seat 1 | 14 | 52 | DA_Taric19 1*, DA_19_Ahri 1* |
| 5-3 | pvp | loss vs seat 6 | 1 | 52 | DA_Taric19 1*, DA_19_Ahri 1* |
| 5-4 | selection | picks None (no pick) | 1 | 64 | DA_Taric19 1*, DA_19_Ahri 1* |
| 5-5 | pvp | loss vs seat 3 | -11 | 64 |  |
| 5-6 | pvp | None | -11 | 64 |  |
| 5-7 | pve | None | -11 | 64 |  |

## Outcome at the cutoff

Stopped at 6-1: coach eliminated with -11 HP and 64 gold, place 5 (eliminated).

## Replay

```sh
python -m tft_set19 starts-replay starts/examples/replays/contested_upgrade_dev-041_seed0.json
```

The replay re-derives every scripted action, checks the result digest, restores twice from the checkpoint after action 1 (mid-roll: the coach has made its first paid refresh at 4-5) and checks that both continuations reach the same result.
