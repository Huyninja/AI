# Full-board PvP lobby: one settled round (development checkpoint)

Development fixture and seeds; outcomes are under the flex-v2-board profile (guarantee frozen_assumptions), not certified results.

```
python -m tft_set19.lobby_full_board replay        # this round, the cross-check and the next observation
python -m tft_set19.lobby_full_board positioning   # the matched comparison below
python -m tft_set19.lobby_full_board publish       # rewrites this directory
```

## The round

```
Full-board lobby replay: lobbies/full_board_dev_4-5.json (sha256 cfbdd2d18d8f), lobby seed 19
Round 4-5: pairings [[4, 5], [3, 2], [7, 6], [1, 0]], ghost None; combat {'mode': 'full_board', 'profile': 'flex-v2-board', 'guarantee': ['frozen_assumptions']}

seat 4 vs seat 5  (fight seed 820423364)
  blue  Taric2*@r1c3, Annie2*@r1c5, Yunara1*@r4c3, Karthus1*@r4c4, Yunara1*@r4c6  [level 8]
  red   Annie1*@r1c3, Taric1*@r1c4, Annie1*@r1c5, Neeko2*@r3c4  [level 8]
  outcome blue (elimination, 26.8571 s); survivors' stars blue [1, 1, 1, 2] red []
  seat 4: win, HP 62 -> 62, streak win 3
  seat 5: loss, HP 25 -> 13, streak loss 4
  standalone resolver: same record (digest e10947b4121e)
seat 3 vs seat 2  (fight seed 712506017)
  blue  Annie1*@r1c2, Annie1*@r1c3, Taric2*@r1c4, Neeko2*@r2c4, Yunara2*@r4c3  [level 6]
  red   Taric1*@r1c4, Annie1*@r1c5, Neeko1*@r3c3, Neeko1*@r4c3, Karthus2*@r4c4  [level 8]
  outcome blue (elimination, 36.5 s); survivors' stars blue [2] red []
  seat 3: win, HP 30 -> 30, streak win 1
  seat 2: loss, HP 48 -> 39, streak loss 1
  standalone resolver: same record (digest 720275847423)
seat 7 vs seat 6  (fight seed 221402946)
  blue  Neeko1*@r3c4, Karthus1*@r4c4  [level 9]
  red   Taric1*@r1c4, Yunara1*@r4c3, Ahri1*@r4c4, Ahri1*@r4c5  [level 8]
  outcome red (elimination, 8.5714 s); survivors' stars blue [] red [1, 1, 1, 1]
  seat 7: loss, HP 6 -> -5, streak loss 5
  seat 6: win, HP 44 -> 44, streak win 1
  standalone resolver: same record (digest 8002f1695e9d)
seat 1 vs seat 0  (fight seed 339390925)
  blue  Annie2*@r1c3, Taric3*@r1c4, Karthus1*@r4c2, Yunara1*@r4c4  [level 8]
  red   Annie1*@r1c3, Taric2*@r1c4+Belt, Karthus1*@r4c3, Ahri1*@r4c4, Yunara1*@r4c5  [level 7]
  outcome blue (elimination, 28.4167 s); survivors' stars blue [1, 1, 2, 3] red []
  seat 1: win, HP 55 -> 55, streak win 4
  seat 0: loss, HP 40 -> 26, streak loss 3
  standalone resolver: same record (digest 1f202b090677)

Eliminated: [{'seat': 7, 'hp': -5, 'placement': 8, 'copies_returned': {'DA_Amumu19': 1, 'DA_Karthus19': 1, 'DA_Kayn19': 1, 'DA_Neeko19': 1, 'DA_RenataGlasc19': 1, 'DA_Yone19': 1, 'DA_Yorick19': 1}}]; copy accounting errors: none; formation errors: none
Replay from the action log identical: True; save -> restore identical: True

Next planning observation (coach seat, 4-6): gold 39, level 7, HP 26, streak loss 3
  board: DA_Annie19 1* @[1, 3], DA_Taric19 2* @[1, 4] (Belt), DA_Karthus19 1* @[4, 3], DA_19_Ahri 1* @[4, 4], DA_Yunara19 1* @[4, 5]
  bench: DA_19_Ahri 1*
  shop: DA_Draven19, DA_Olaf19, DA_Swain19, DA_Syndra19, DA_Kennen19
  legal actions: 136 (bench 5, buy 5, buy_xp 1, field 1, hold 1, lock 1, move 115, refresh 1, sell 6)
  keys: bench, bench_free, board, equipment, fielded_board, gold, hp, item_bench, legal_actions, level, owned_copies, phase, refresh_cost, shop, shop_locked, shop_slots, stage, streak, xp, xp_purchase_amount, xp_purchase_cost, xp_to_next
```

## Positioning: the coach's two placements of the same holdings

Lobby seeds 970000-970063 (64 lobbies). Placement A_fixture: the fixture's hexes. Placement B_annie_back: [{"type": "move", "index": 0, "hex": [4, 2]}] (Annie from the front row to the back row). Every seed is matched: same pairings, opponent boards and fight seeds in 64 of 64; the same fielded holdings in 64 of 64.

| Placement | Coach wins | Losses | Draws | Coach HP change (sum) | Opponent HP change (sum) |
|---|---:|---:|---:|---:|---:|
| A_fixture | 50 | 14 | 0 | -165 | -606 |
| B_annie_back | 51 | 13 | 0 | -155 | -597 |

The coach's result differs in 3 of 64 matched lobbies (2 loss → win, 1 win → loss). The coach's HP change differs in 7 and the opponent's in 23 of 64. One fight per lobby and two placements are a small development sample: this measures the integration, not a positioning rule.

