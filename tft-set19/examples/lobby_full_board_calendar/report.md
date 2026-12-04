# Full-board lobby: 4-5 to the 5-1 decision (development calendar slice)

```
python -m tft_set19.lobby_full_board calendar
```

```
Full-board lobby, calendar slice: lobbies/full_board_dev_4-5_to_5-1.json (sha256 3356bf0b3ef4), lobby seed 19
A finite development slice (4-5, 4-6 PvP, 4-7 PvE/loot, stop at the coach's first 5-1 planning turn) with scripted opponent policies: not a full match and not a model of human play. Fights are under flex-v2-board (guarantee frozen_assumptions); the round calendar and the 4-7 outcomes are labelled assumptions.
Calendar (assumption): 4-5 pvp, 4-6 pvp, 4-7 pve, 5-1 pvp; stop at the coach's first 5-1 planning turn

== 4-5 pvp: 8 seats [0, 1, 2, 3, 4, 5, 6, 7], rotation [0, 1, 2, 3, 4, 5, 6, 7]
   pairings [[4, 5], [3, 2], [7, 6], [1, 0]], ghost None
   seat 4 vs seat 5: blue (5v4 units, fight seed 820423364); seat 4 win HP 62->62; seat 5 loss HP 25->13; standalone digest match
   seat 3 vs seat 2: blue (5v5 units, fight seed 712506017); seat 3 win HP 30->30; seat 2 loss HP 48->39; standalone digest match
   seat 7 vs seat 6: red (2v4 units, fight seed 221402946); seat 7 loss HP 6->-5; seat 6 win HP 44->44; standalone digest match
   seat 1 vs seat 0: blue (4v5 units, fight seed 339390925); seat 1 win HP 55->55; seat 0 loss HP 40->26; standalone digest match
   eliminated seat 7: returned to the pool Amumu 1, Karthus 1, Kayn 1, Neeko 1, RenataGlasc 1, Yone 1, Yorick 1 (= its holdings and shop before settlement: True)
   after (HP/gold/level/xp): 0: 26/39/7/12  1: 55/62/8/30  2: 39/9/8/4  3: 30/39/6/6  4: 62/63/8/2  5: 13/6/8/42  6: 44/18/8/52  7: -5/42/9/0
   copy accounting after settlement: exact
== 4-6 pvp: 7 seats [0, 1, 2, 3, 4, 5, 6], rotation [1, 2, 3, 4, 5, 6, 0]
   pairings [[0, 5], [6, 4], [2, 1]], ghost [3, 6]
   seat 0 vs seat 5: blue (5v4 units, fight seed 149613238); seat 0 win HP 26->26; seat 5 loss HP 13->1; standalone digest match
   seat 6 vs seat 4: red (4v6 units, fight seed 135094839); seat 6 loss HP 44->29; seat 4 win HP 62->62; standalone digest match
   seat 2 vs seat 1: red (5v4 units, fight seed 381253399); seat 2 loss HP 39->25; seat 1 win HP 55->55; standalone digest match
   seat 3 vs ghost of seat 6: blue (4v4 units, fight seed 429010552); seat 3 win HP 30->30; standalone digest match
   ghost: board of seat 6 = its board in seat 6 vs seat 4: True; only seat(s) [3] credited; donor HP change -15 = its real fight's -15
   after (HP/gold/level/xp): 0: 26/49/7/14  1: 55/63/8/44  2: 25/15/8/6  3: 30/36/6/8  4: 62/63/8/4  5: 1/13/8/44  6: 29/24/8/54
   copy accounting after settlement: exact
== 4-7 pve: 7 seats [0, 1, 2, 3, 4, 5, 6], rotation [2, 3, 4, 5, 6, 0, 1]
   provenance: scenario-specified for this development fixture: no sourced Set 19 PvE monster stats or loot tables; results, HP losses and rewards constructed
   seat 0: win, HP 26->26, rewards gold 1, items ['DA_Component_GiantsBelt']
   seat 1: win, HP 55->55, rewards gold 2
   seat 2: win, HP 25->25, rewards gold 1, items ['DA_Component_GiantsBelt']
   seat 3: win, HP 30->30, rewards gold 2
   seat 4: win, HP 62->62, rewards gold 2
   seat 5: loss, HP 1->-2, rewards gold 1
   seat 6: win, HP 29->29, rewards gold 2
   eliminated seat 5: returned to the pool Annie 2, Aurora 1, Bard 1, Gnar 1, Nasus 1, Neeko 3, Swain 1, Taric 1 (= its holdings and shop before settlement: True)
   after (HP/gold/level/xp): 0: 26/60/7/16  1: 55/65/8/58  2: 25/23/8/8  3: 30/41/6/10  4: 62/64/8/6  5: -2/14/8/44  6: 29/33/8/56
   copy accounting after settlement: exact

Coach actions supplied: [] (then hold)
Stopped at 5-1 planning, seat 0 to act (rotation [3, 4, 6, 0, 1, 2]): the coach's 5-1 decision

seat  alive  place  HP   gold (ledger)  lvl  xp   board bench  items
   0  True       -   26    60 ( 60)     7   16      5     1  Component_GiantsBelt
   1  True       -   55    65 ( 65)     8   58      4     1  -
   2  True       -   25    23 ( 23)     8    8      5     2  Component_GiantsBelt
   3  True       -   30    40 ( 40)     6   10      4     3  -
   4  True       -   62    62 ( 62)     8    6      6     0  -
   5  False      7   -2    14 ( 14)     8   44      0     0  -
   6  True       -   29    33 ( 33)     8   56      4     0  -
   7  False      8   -5    42 ( 42)     9    0      0     0  -

Belt, seat 0: holder Taric 2* on the board at [1, 4]; 1 loose: seat 0 already has its one equipped DA_Component_GiantsBelt (belt-v3: max_equipped_per_seat 1)
Belt, seat 2: holder none; 1 loose: auto-equip runs at the seat's first turn with a loose Belt; in the 5-1 rotation [3, 4, 6, 0, 1, 2] seat 2 acts after seat 0, so it has not had that turn
Belt, seat 6: holder Ahri 1* on the board at [4, 5]

Coach's 5-1 observation: HP 26, gold 60, level 7, xp 16
  board: Annie 1* @[1, 3], Taric 2* @[1, 4] (Belt), Karthus 1* @[4, 3], Ahri 1* @[4, 4], Yunara 1* @[4, 5]
  bench: Ahri 1*
  legal actions: bench 5, buy 5, buy_xp 1, field 1, hold 1, lock 1, move 115, refresh 1, sell 6
  keys: bench, bench_free, board, equipment, fielded_board, gold, hp, item_bench, legal_actions, level, owned_copies, phase, refresh_cost, shop, shop_locked, shop_slots, stage, streak, xp, xp_purchase_amount, xp_purchase_cost, xp_to_next

Round-start economy by the round it follows (kinds per live seat; none into a selection round):
   after 4-5: 7 seats, auto_xp, free_shop, interest, passive_income, streak_gold
   after 4-6: 7 seats, auto_xp, free_shop, interest, passive_income, streak_gold
   after 4-7: 6 seats, auto_xp, free_shop, interest, passive_income, streak_gold
Ranks at the stop (null = still in the game): 0: None, 1: None, 2: None, 3: None, 4: None, 5: 7, 6: None, 7: 8

Copy accounting: exact; formation errors: none; replay from the action log identical: True; save -> restore at the stop identical: True; restore at each of the 4 coach decisions (stage/actions applied before it) and replay the rest: 4-5/0 True, 4-6/1 True, 4-7/2 True, 5-1/3 True
```
