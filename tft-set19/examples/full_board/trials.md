# Controlled trials at the eight-unit budget

Development replays on seeds 950000-950063, both seats, paired by seed. Each trial keeps the roster, stars, opponent and every other hex or item fixed and changes one thing. Not training data and not certification. Regenerate with `python -m tft_set19.full_board_trials`.

Profiles: `flex-v2-board` (`42ae7bc869197b7e…`), `flex-v2-board-checked` (`2da335545803be6a…`).

## belts_front_anchor: Belt holders only

Base `front_anchor, Belts on 2-star Taric/Annie`; variant `front_anchor, Belts on 1-star Karthus/Yunara`.

Opponent `eight_back_carry`:

| Profile | Trial seat | Base W/L/D/T/AD/R | Variant W/L/D/T/AD/R | Variant only / base only wins | p | Mean HP margin base → variant | Variant higher / lower / tied | p |
|---|---|---|---|---|---:|---|---|---:|
| `flex-v2-board` | blue | 64/0/0/0/0/0 | 64/0/0/0/0/0 | 0 / 0 | 1.0000 | 3415.3 → 3343.1 | 40 / 24 / 0 | 0.0599 |
| `flex-v2-board` | red | 64/0/0/0/0/0 | 64/0/0/0/0/0 | 0 / 0 | 1.0000 | 3410.6 → 3348.8 | 36 / 28 / 0 | 0.3817 |
| `flex-v2-board-checked` | blue | 64/0/0/0/0/0 | 64/0/0/0/0/0 | 0 / 0 | 1.0000 | 3415.3 → 3343.1 | 40 / 24 / 0 | 0.0599 |
| `flex-v2-board-checked` | red | 64/0/0/0/0/0 | 64/0/0/0/0/0 | 0 / 0 | 1.0000 | 3410.6 → 3348.8 | 36 / 28 / 0 | 0.3817 |

Scope: no recommendation against 'eight_back_carry': no difference in wins or margins.

Opponent `front_anchor, Belts on 2-star Taric/Annie`:

| Profile | Trial seat | Base W/L/D/T/AD/R | Variant W/L/D/T/AD/R | Variant only / base only wins | p | Mean HP margin base → variant | Variant higher / lower / tied | p |
|---|---|---|---|---|---:|---|---|---:|
| `flex-v2-board` | blue | 32/32/0/0/0/0 | 25/39/0/0/0/0 | 2 / 9 | 0.0654 | 101.1 → -563.5 | 17 / 47 / 0 | 0.0002 |
| `flex-v2-board` | red | 32/32/0/0/0/0 | 21/43/0/0/0/0 | 1 / 12 | 0.0034 | -101.1 → -619.3 | 27 / 37 / 0 | 0.2604 |
| `flex-v2-board-checked` | blue | 29/27/0/0/8/0 | 22/35/0/0/7/0 | 1 / 8 | 0.0391 | 101.1 → -563.5 | 17 / 47 / 0 | 0.0002 |
| `flex-v2-board-checked` | red | 27/29/0/0/8/0 | 18/38/0/0/8/0 | 0 / 9 | 0.0039 | -101.1 → -619.3 | 27 / 37 / 0 | 0.2604 |

Scope: prefer 'front_anchor, Belts on 2-star Taric/Annie' (Belt holders only differ; basis: margin, wins) against 'front_anchor, Belts on 2-star Taric/Annie' at the level-8, 20-unit-gold budget; development seeds only.

## belts_back_carry: Belt holders only

Base `back_carry, Belts on 2-star Karthus/Yunara`; variant `back_carry, Belts on 1-star Taric/Annie`.

Opponent `eight_front_anchor`:

| Profile | Trial seat | Base W/L/D/T/AD/R | Variant W/L/D/T/AD/R | Variant only / base only wins | p | Mean HP margin base → variant | Variant higher / lower / tied | p |
|---|---|---|---|---|---:|---|---|---:|
| `flex-v2-board` | blue | 0/64/0/0/0/0 | 0/64/0/0/0/0 | 0 / 0 | 1.0000 | -3410.6 → -2474.2 | 54 / 10 / 0 | <0.0001 |
| `flex-v2-board` | red | 0/64/0/0/0/0 | 1/63/0/0/0/0 | 1 / 0 | 1.0000 | -3415.3 → -2472.1 | 59 / 5 / 0 | <0.0001 |
| `flex-v2-board-checked` | blue | 0/64/0/0/0/0 | 0/64/0/0/0/0 | 0 / 0 | 1.0000 | -3410.6 → -2474.2 | 54 / 10 / 0 | <0.0001 |
| `flex-v2-board-checked` | red | 0/64/0/0/0/0 | 0/63/0/0/1/0 | 0 / 0 | 1.0000 | -3415.3 → -2472.1 | 59 / 5 / 0 | <0.0001 |

Scope: prefer 'back_carry, Belts on 1-star Taric/Annie' (Belt holders only differ; basis: margin) (outcomes unchanged; only the HP margin differs) against 'eight_front_anchor' at the level-8, 20-unit-gold budget; development seeds only.

Opponent `back_carry, Belts on 2-star Karthus/Yunara`:

| Profile | Trial seat | Base W/L/D/T/AD/R | Variant W/L/D/T/AD/R | Variant only / base only wins | p | Mean HP margin base → variant | Variant higher / lower / tied | p |
|---|---|---|---|---|---:|---|---|---:|
| `flex-v2-board` | blue | 38/26/0/0/0/0 | 36/28/0/0/0/0 | 7 / 9 | 0.8036 | 192.4 → 271.9 | 30 / 33 / 1 | 0.8013 |
| `flex-v2-board` | red | 26/38/0/0/0/0 | 47/17/0/0/0/0 | 26 / 5 | 0.0002 | -192.4 → 661.8 | 44 / 20 / 0 | 0.0037 |
| `flex-v2-board-checked` | blue | 21/16/0/0/27/0 | 27/18/0/0/19/0 | 13 / 7 | 0.2632 | 192.4 → 271.9 | 30 / 33 / 1 | 0.8013 |
| `flex-v2-board-checked` | red | 16/21/0/0/27/0 | 39/10/0/0/15/0 | 27 / 4 | <0.0001 | -192.4 → 661.8 | 44 / 20 / 0 | 0.0037 |

Scope: no recommendation against 'back_carry, Belts on 2-star Karthus/Yunara': the two seats or the two rule sets disagree.

## position_back_carry: two hexes only

Base `back_carry, 2-star carries in the corners (r4c1, r4c7)`; variant `back_carry, 2-star carries centred (r4c3, r4c5)`.

Opponent `eight_front_anchor`:

| Profile | Trial seat | Base W/L/D/T/AD/R | Variant W/L/D/T/AD/R | Variant only / base only wins | p | Mean HP margin base → variant | Variant higher / lower / tied | p |
|---|---|---|---|---|---:|---|---|---:|
| `flex-v2-board` | blue | 0/64/0/0/0/0 | 0/64/0/0/0/0 | 0 / 0 | 1.0000 | -3410.6 → -3773.1 | 18 / 46 / 0 | 0.0006 |
| `flex-v2-board` | red | 0/64/0/0/0/0 | 0/64/0/0/0/0 | 0 / 0 | 1.0000 | -3415.3 → -3782.9 | 17 / 47 / 0 | 0.0002 |
| `flex-v2-board-checked` | blue | 0/64/0/0/0/0 | 0/64/0/0/0/0 | 0 / 0 | 1.0000 | -3410.6 → -3773.1 | 18 / 46 / 0 | 0.0006 |
| `flex-v2-board-checked` | red | 0/64/0/0/0/0 | 0/64/0/0/0/0 | 0 / 0 | 1.0000 | -3415.3 → -3782.9 | 17 / 47 / 0 | 0.0002 |

Scope: prefer 'back_carry, 2-star carries in the corners (r4c1, r4c7)' (two hexes only differ; basis: margin) (outcomes unchanged; only the HP margin differs) against 'eight_front_anchor' at the level-8, 20-unit-gold budget; development seeds only.

Opponent `back_carry, 2-star carries in the corners (r4c1, r4c7)`:

| Profile | Trial seat | Base W/L/D/T/AD/R | Variant W/L/D/T/AD/R | Variant only / base only wins | p | Mean HP margin base → variant | Variant higher / lower / tied | p |
|---|---|---|---|---|---:|---|---|---:|
| `flex-v2-board` | blue | 38/26/0/0/0/0 | 47/17/0/0/0/0 | 18 / 9 | 0.1221 | 192.4 → 512.1 | 39 / 25 / 0 | 0.1034 |
| `flex-v2-board` | red | 26/38/0/0/0/0 | 34/30/0/0/0/0 | 20 / 12 | 0.2153 | -192.4 → 70.1 | 36 / 28 / 0 | 0.3817 |
| `flex-v2-board-checked` | blue | 21/16/0/0/27/0 | 26/10/0/0/28/0 | 15 / 10 | 0.4244 | 192.4 → 512.1 | 39 / 25 / 0 | 0.1034 |
| `flex-v2-board-checked` | red | 16/21/0/0/27/0 | 25/19/0/0/20/0 | 20 / 11 | 0.1496 | -192.4 → 70.1 | 36 / 28 / 0 | 0.3817 |

Scope: no recommendation against 'back_carry, 2-star carries in the corners (r4c1, r4c7)': no difference in wins or margins.

## Checksum: both boards' Belts moved at once

Under `flex-v2-board`, with the front anchor's Belts on its 1-star Karthus/Yunara and the back carry's on its 1-star Taric/Annie, the anchor formation wins 125/128 (63 as blue, 62 as red). This is a joint change, not a controlled trial.

W/L/D/T/AD/R: win, loss, draw (mutual elimination), timeout, assumption-dependent, refused, for the trial board. p: two-sided exact sign test (wins: seeds decided differently; margin: paired seeds with different margins); a direction counts at p < 0.05. HP margin: the trial board's surviving HP minus the opponent's at the end (shields excluded; for an assumption-dependent fight, the profile run's margin).
