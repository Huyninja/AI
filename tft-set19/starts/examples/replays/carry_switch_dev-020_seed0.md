# A real switch of the fielded carry

Start `dev-020` (state hash `80ad8d73536c04ac…`), gameplay seed 0, coach plan `pivot`. Every other seat runs its fixture policy.

## Coach actions at 4-5 (with gold)

| Ledger | Action | Gold | Gold after | Detail |
|---:|---|---:|---:|---|
| 0 | buy | -4 | 26 | champion DA_19_Ahri, stars_after [2] |
| 6 | field | +0 | 26 | champion DA_19_Ahri, star 2, replaced {'champion': 'DA_Karthus19', 'star': 1} |

## First board change

Ledger 6 at 4-5: DA_19_Ahri 2★ goes to hex [1, 3], replacing DA_Karthus19 1★ (now on the bench).

Same seed with plan `keep` (no switch): stopped at 6-1, coach eliminated with -6 HP, place 5 (eliminated).

First different round: 4-5: with the switch win vs seat 3 (44 HP, DA_Taric19 1*, DA_19_Ahri 2*); without loss vs seat 3 (35 HP, DA_Taric19 1*, DA_Karthus19 1*).

## Coach by round

| Round | Type | Result | HP | Gold | Lineup |
|---|---|---|---:|---:|---|
| 4-5 | pvp | win vs seat 3 | 44 | 35 | DA_Taric19 1*, DA_19_Ahri 2* |
| 4-6 | pvp | win vs seat 6 | 44 | 46 | DA_Taric19 1*, DA_19_Ahri 2* |
| 4-7 | pve | win (PvE, scenario outcome) | 44 | 58 | DA_Taric19 1*, DA_19_Ahri 2* |
| 5-1 | pvp | win vs seat 4 | 44 | 72 | DA_Taric19 1*, DA_19_Ahri 2* |
| 5-2 | pvp | win vs ghost of 7 | 44 | 86 | DA_Taric19 1*, DA_19_Ahri 2* |
| 5-3 | pvp | loss vs seat 5 | 32 | 86 | DA_Taric19 1*, DA_19_Ahri 2* |
| 5-4 | selection | picks DA_Bard19 (taken from the pool) | 32 | 96 | DA_Taric19 1*, DA_19_Ahri 2* |
| 5-5 | pvp | win vs ghost of 1 | 32 | 107 | DA_Taric19 1*, DA_19_Ahri 2* |
| 5-6 | pvp | win vs seat 1 | 32 | 119 | DA_Taric19 1*, DA_19_Ahri 2* |
| 5-7 | pve | win (PvE, scenario outcome) | 32 | 130 | DA_Taric19 1*, DA_19_Ahri 2* |

## Outcome at the cutoff

Stopped at 6-1: coach alive with 32 HP and 130 gold, place 2 (alive (provisional, by HP)).

## Replay

```sh
python -m tft_set19 starts-replay starts/examples/replays/carry_switch_dev-020_seed0.json
```

The replay re-derives every scripted action, checks the result digest, restores twice from the checkpoint after action 1 (the coach has bought the alternative carry and not yet fielded it) and checks that both continuations reach the same result.
