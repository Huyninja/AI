# Full-board lobby: 4-5 to the 5-5 decision (development calendar slice with a selection round)

Seed 19, whose coach is eliminated at 5-3, and seed 970000, the first development seed whose coach reaches its 5-5 planning decision.

## Seed 19

```
python -m tft_set19.lobby_full_board calendar --fixture lobbies/full_board_dev_4-5_to_5-5.json --seed 19
```

```
Full-board lobby, calendar slice: lobbies/full_board_dev_4-5_to_5-5.json (sha256 e46f5c89d7e7), lobby seed 19
A finite development slice (4-5, 4-6 PvP, 4-7 PvE/loot, 5-1, 5-2, 5-3 PvP, the 5-4 selection round, stop at the coach's first 5-5 planning turn) with scripted opponent policies: not a full match and not a model of human play. Fights are under flex-v2-board (guarantee frozen_assumptions); the round calendar, the 4-7 outcomes and the 5-4 selection picks are labelled assumptions, not a live Set 19 carousel.
Calendar (assumption): 4-5 pvp, 4-6 pvp, 4-7 pve, 5-1 pvp, 5-2 pvp, 5-3 pvp, 5-4 selection, 5-5 pvp; stop at the coach's first 5-5 planning turn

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
== 5-1 pvp: 6 seats [0, 1, 2, 3, 4, 6], rotation [3, 4, 6, 0, 1, 2]
   pairings [[6, 2], [1, 0], [4, 3]], ghost None
   seat 6 vs seat 2: red (4v5 units, fight seed 929142301); seat 6 loss HP 29->13; seat 2 win HP 25->25; standalone digest match
   seat 1 vs seat 0: blue (4v5 units, fight seed 108380591); seat 1 win HP 55->55; seat 0 loss HP 26->9; standalone digest match
   seat 4 vs seat 3: blue (6v4 units, fight seed 416888132); seat 4 win HP 62->62; seat 3 loss HP 30->12; standalone digest match
   after (HP/gold/level/xp): 0: 9/70/7/18  1: 55/67/9/4  2: 25/25/8/10  3: 12/38/6/12  4: 62/63/8/8  6: 13/42/8/58
   copy accounting after settlement: exact
== 5-2 pvp: 6 seats [0, 1, 2, 3, 4, 6], rotation [4, 6, 0, 1, 2, 3]
   pairings [[2, 1], [3, 0], [4, 6]], ghost None
   seat 2 vs seat 1: red (5v4 units, fight seed 130476908); seat 2 loss HP 25->8; seat 1 win HP 55->55; standalone digest match
   seat 3 vs seat 0: red (4v5 units, fight seed 654090441); seat 3 loss HP 12->-1; seat 0 win HP 9->9; standalone digest match
   seat 4 vs seat 6: blue (6v4 units, fight seed 25825383); seat 4 win HP 62->62; seat 6 loss HP 13->-5; standalone digest match
   eliminated seat 6: returned to the pool Ahri 2, Jax 1, Leona 1, Mel 1, RenataGlasc 1, Taric 1, Yorick 1, Yunara 1 (= its holdings and shop before settlement: True)
   eliminated seat 3: returned to the pool Annie 3, Camille 1, Elise 4, Ezreal 1, Gnar 1, Lux 3, Neeko 3, Swain 1, Taric 3, Varus 1, Yunara 3 (= its holdings and shop before settlement: True)
   after (HP/gold/level/xp): 0: 9/81/7/20  1: 55/81/9/6  2: 8/28/8/12  3: -1/30/6/12  4: 62/65/8/10  6: -5/42/8/58
   copy accounting after settlement: exact
== 5-3 pvp: 4 seats [0, 1, 2, 4], rotation [1, 2, 4, 0]
   pairings [[0, 1], [4, 2]], ghost None
   seat 0 vs seat 1: red (5v4 units, fight seed 918500017); seat 0 loss HP 9->-8; seat 1 win HP 55->55; standalone digest match
   seat 4 vs seat 2: blue (5v5 units, fight seed 368450376); seat 4 win HP 62->62; seat 2 loss HP 8->-8; standalone digest match
   eliminated seat 2: returned to the pool Amumu 1, Annie 2, Aurora 1, Elise 1, Graves 1, Karthus 3, Neeko 3, Swain 3, Taric 1, Varus 1 (= its holdings and shop before settlement: True)
   eliminated seat 0: returned to the pool Ahri 2, Annie 1, Jax 1, Karthus 1, Nunu 1, Taric 3, Viego 1, Xayah 1, Yunara 1, Ziggs 1 (= its holdings and shop before settlement: True)
   after (HP/gold/level/xp): 0: -8/81/7/20  1: 55/82/9/6  2: -8/21/8/12  4: 62/51/8/10
   copy accounting after settlement: exact
== 5-4 selection: 2 seats [1, 4], rotation []
   provenance: scenario-specified for this development fixture: no sourced Set 19 selection-round contents, pick rules or item drops; picks constructed (supported champions and the belt-v3 pilot Belt only)
   pick order [1, 4] (lowest HP first, then seat number (assumption)); no income or shop on entry
   seat 1: champion Karthus (taken from the pool), item Component_GiantsBelt
   seat 4: champion None (no pick), item Component_GiantsBelt
   Karthus: pool 22 -> 21; copies held changed seat 1 1->2
   seat 1 items [] -> ['Component_GiantsBelt']; equipped: none
   seat 4 items [] -> ['Component_GiantsBelt']; equipped: none
   after (HP/gold/level/xp): 1: 55/95/9/8  4: 62/64/8/12
   copy accounting after settlement: exact

Coach actions supplied: [] (then hold)
Stopped at the start of 5-5 planning with no coach decision: the coach was eliminated at 5-3 (placement 3)

seat  alive  place  HP   gold (ledger)  lvl  xp   board bench  items
   0  False      3   -8    81 ( 81)     7   20      0     0  Component_GiantsBelt
   1  True       -   55    95 ( 95)     9    8      4     2  Component_GiantsBelt
   2  False      4   -8    21 ( 21)     8   12      0     0  -
   3  False      5   -1    30 ( 30)     6   12      0     0  -
   4  True       -   62    64 ( 64)     8   12      5     0  -
   5  False      7   -2    14 ( 14)     8   44      0     0  -
   6  False      6   -5    42 ( 42)     8   58      0     0  -
   7  False      8   -5    42 ( 42)     9    0      0     0  -

Belt, seat 1: holder none; 1 loose: auto-equip runs at the seat's first turn with a loose Belt; in the 5-5 rotation [4, 1] seat 1 acts after seat 4, so it has not had that turn
Belt, seat 4: holder Taric 2* on the board at [1, 3]

Round-start economy by the round it follows (kinds per live seat; none into a selection round):
   after 4-5: 7 seats, auto_xp, free_shop, interest, passive_income, streak_gold
   after 4-6: 7 seats, auto_xp, free_shop, interest, passive_income, streak_gold
   after 4-7: 6 seats, auto_xp, free_shop, interest, passive_income, streak_gold
   after 5-1: 6 seats, auto_xp, free_shop, interest, passive_income, streak_gold
   after 5-2: 4 seats, auto_xp, free_shop, interest, passive_income, streak_gold
   after 5-3: 0 seats, none
   after 5-4: 2 seats, auto_xp, free_shop, interest, passive_income, streak_gold
Ranks at the stop (null = still in the game): 0: 3, 1: None, 2: 4, 3: 5, 4: None, 5: 7, 6: 6, 7: 8

Copy accounting: exact; formation errors: none; replay from the action log identical: True; save -> restore at the stop identical: True; restore at each of the 6 coach decisions (stage/actions applied before it) and replay the rest: 4-5/0 True, 4-6/1 True, 4-7/2 True, 5-1/3 True, 5-2/4 True, 5-3/5 True
```

## Seed 970000

```
python -m tft_set19.lobby_full_board calendar --fixture lobbies/full_board_dev_4-5_to_5-5.json --seed 970000
```

```
Full-board lobby, calendar slice: lobbies/full_board_dev_4-5_to_5-5.json (sha256 e46f5c89d7e7), lobby seed 970000
A finite development slice (4-5, 4-6 PvP, 4-7 PvE/loot, 5-1, 5-2, 5-3 PvP, the 5-4 selection round, stop at the coach's first 5-5 planning turn) with scripted opponent policies: not a full match and not a model of human play. Fights are under flex-v2-board (guarantee frozen_assumptions); the round calendar, the 4-7 outcomes and the 5-4 selection picks are labelled assumptions, not a live Set 19 carousel.
Calendar (assumption): 4-5 pvp, 4-6 pvp, 4-7 pve, 5-1 pvp, 5-2 pvp, 5-3 pvp, 5-4 selection, 5-5 pvp; stop at the coach's first 5-5 planning turn

== 4-5 pvp: 8 seats [0, 1, 2, 3, 4, 5, 6, 7], rotation [0, 1, 2, 3, 4, 5, 6, 7]
   pairings [[5, 0], [4, 7], [6, 2], [1, 3]], ghost None
   seat 5 vs seat 0: red (3v5 units, fight seed 183264364); seat 5 loss HP 25->12; seat 0 win HP 40->40; standalone digest match
   seat 4 vs seat 7: blue (4v2 units, fight seed 15437493); seat 4 win HP 62->62; seat 7 loss HP 6->-8; standalone digest match
   seat 6 vs seat 2: red (3v4 units, fight seed 125460148); seat 6 loss HP 44->33; seat 2 win HP 48->48; standalone digest match
   seat 1 vs seat 3: blue (4v5 units, fight seed 449429254); seat 1 win HP 55->55; seat 3 loss HP 30->16; standalone digest match
   eliminated seat 7: returned to the pool Briar 1, Karthus 1, Kayn 1, Kennen 1, Neeko 1, Shyvana 1, Yuumi 1 (= its holdings and shop before settlement: True)
   after (HP/gold/level/xp): 0: 40/39/7/12  1: 55/62/8/30  2: 48/15/8/4  3: 16/39/6/6  4: 62/62/8/2  5: 12/6/8/42  6: 33/24/8/52  7: -8/42/9/0
   copy accounting after settlement: exact
== 4-6 pvp: 7 seats [0, 1, 2, 3, 4, 5, 6], rotation [1, 2, 3, 4, 5, 6, 0]
   pairings [[0, 6], [4, 3], [2, 1]], ghost [5, 6]
   seat 0 vs seat 6: blue (5v3 units, fight seed 463832509); seat 0 win HP 40->40; seat 6 loss HP 33->20; standalone digest match
   seat 4 vs seat 3: blue (5v4 units, fight seed 500406394); seat 4 win HP 62->62; seat 3 loss HP 16->1; standalone digest match
   seat 2 vs seat 1: red (5v5 units, fight seed 455352819); seat 2 loss HP 48->33; seat 1 win HP 55->55; standalone digest match
   seat 5 vs ghost of seat 6: blue (3v3 units, fight seed 146852458); seat 5 win HP 12->12; standalone digest match
   ghost: board of seat 6 = its board in seat 0 vs seat 6: True; only seat(s) [5] credited; donor HP change -13 = its real fight's -13
   after (HP/gold/level/xp): 0: 40/50/7/14  1: 55/66/8/40  2: 33/20/8/6  3: 1/34/6/8  4: 62/63/8/4  5: 12/12/8/44  6: 20/32/8/54
   copy accounting after settlement: exact
== 4-7 pve: 7 seats [0, 1, 2, 3, 4, 5, 6], rotation [2, 3, 4, 5, 6, 0, 1]
   provenance: scenario-specified for this development fixture: no sourced Set 19 PvE monster stats or loot tables; results, HP losses and rewards constructed
   seat 0: win, HP 40->40, rewards gold 1, items ['DA_Component_GiantsBelt']
   seat 1: win, HP 55->55, rewards gold 2
   seat 2: win, HP 33->33, rewards gold 1, items ['DA_Component_GiantsBelt']
   seat 3: win, HP 1->1, rewards gold 2
   seat 4: win, HP 62->62, rewards gold 2
   seat 5: loss, HP 12->9, rewards gold 1
   seat 6: win, HP 20->20, rewards gold 2
   after (HP/gold/level/xp): 0: 40/62/7/16  1: 55/64/8/58  2: 33/28/8/8  3: 1/41/6/10  4: 62/63/8/6  5: 9/19/8/46  6: 20/43/8/56
   copy accounting after settlement: exact
== 5-1 pvp: 7 seats [0, 1, 2, 3, 4, 5, 6], rotation [3, 4, 5, 6, 0, 1, 2]
   pairings [[6, 4], [1, 5], [2, 3]], ghost [0, 4]
   seat 6 vs seat 4: red (3v4 units, fight seed 505822593); seat 6 loss HP 20->2; seat 4 win HP 62->62; standalone digest match
   seat 1 vs seat 5: blue (5v3 units, fight seed 810223275); seat 1 win HP 55->55; seat 5 loss HP 9->-9; standalone digest match
   seat 2 vs seat 3: red (5v4 units, fight seed 536655744); seat 2 loss HP 33->21; seat 3 win HP 1->1; standalone digest match
   seat 0 vs ghost of seat 4: red (5v4 units, fight seed 332078554); seat 0 loss HP 40->22; standalone digest match
   ghost: board of seat 4 = its board in seat 6 vs seat 4: True; only seat(s) [0] credited; donor HP change 0 = its real fight's 0
   eliminated seat 5: returned to the pool Annie 3, Bard 1, Ekko 1, Ezreal 1, Neeko 4, Olaf 1, Taric 1 (= its holdings and shop before settlement: True)
   after (HP/gold/level/xp): 0: 22/72/7/18  1: 55/66/9/4  2: 21/29/8/10  3: 1/40/6/12  4: 62/64/8/8  5: -9/19/8/46  6: 2/53/8/58
   copy accounting after settlement: exact
== 5-2 pvp: 6 seats [0, 1, 2, 3, 4, 6], rotation [4, 6, 0, 1, 2, 3]
   pairings [[3, 0], [1, 4], [2, 6]], ghost None
   seat 3 vs seat 0: red (4v5 units, fight seed 805886967); seat 3 loss HP 1->-12; seat 0 win HP 22->22; standalone digest match
   seat 1 vs seat 4: blue (5v4 units, fight seed 401575916); seat 1 win HP 55->55; seat 4 loss HP 62->46; standalone digest match
   seat 2 vs seat 6: blue (5v3 units, fight seed 851486985); seat 2 win HP 21->21; seat 6 loss HP 2->-14; standalone digest match
   eliminated seat 6: returned to the pool Ahri 4, Ezreal 1, Graves 1, Lux 1, Taric 1, Yunara 1, Ziggs 1 (= its holdings and shop before settlement: True)
   eliminated seat 3: returned to the pool Amumu 1, Annie 4, Elise 3, Illaoi 1, Lux 3, Neeko 3, Senna 1, Swain 1, Syndra 1, Taric 3, Yunara 3 (= its holdings and shop before settlement: True)
   after (HP/gold/level/xp): 0: 22/83/7/20  1: 55/80/9/6  2: 21/28/8/12  3: -12/30/6/12  4: 46/60/8/10  6: -14/53/8/58
   copy accounting after settlement: exact
== 5-3 pvp: 4 seats [0, 1, 2, 4], rotation [1, 2, 4, 0]
   pairings [[0, 4], [1, 2]], ghost None
   seat 0 vs seat 4: red (5v4 units, fight seed 144985061); seat 0 loss HP 22->8; seat 4 win HP 46->46; standalone digest match
   seat 1 vs seat 2: blue (5v5 units, fight seed 940588146); seat 1 win HP 55->55; seat 2 loss HP 21->6; standalone digest match
   after (HP/gold/level/xp): 0: 8/83/7/20  1: 55/81/9/6  2: 6/20/8/12  4: 46/51/8/10
   copy accounting after settlement: exact
== 5-4 selection: 4 seats [0, 1, 2, 4], rotation []
   provenance: scenario-specified for this development fixture: no sourced Set 19 selection-round contents, pick rules or item drops; picks constructed (supported champions and the belt-v3 pilot Belt only)
   pick order [2, 0, 4, 1] (lowest HP first, then seat number (assumption)); no income or shop on entry
   seat 2: champion Yunara (taken from the pool)
   seat 0: champion Ahri (taken from the pool)
   seat 4: champion None (no pick), item Component_GiantsBelt
   seat 1: champion Karthus (taken from the pool), item Component_GiantsBelt
   Ahri: pool 8 -> 7; copies held changed seat 0 2->3
   Karthus: pool 17 -> 16; copies held changed seat 1 1->2
   Yunara: pool 24 -> 23; copies held changed seat 2 0->1
   seat 1 items [] -> ['Component_GiantsBelt']; equipped: none
   seat 4 items [] -> ['Component_GiantsBelt']; equipped: none
   after (HP/gold/level/xp): 0: 8/93/7/22  1: 55/94/9/8  2: 6/27/8/14  4: 46/61/8/12
   copy accounting after settlement: exact

Coach actions supplied: [] (then hold)
Stopped at 5-5 planning, seat 0 to act (rotation [4, 0, 1, 2]): the coach's 5-5 decision

seat  alive  place  HP   gold (ledger)  lvl  xp   board bench  items
   0  True       -    8    93 ( 93)     7   22      5     0  Component_GiantsBelt
   1  True       -   55    94 ( 94)     9    8      5     2  Component_GiantsBelt
   2  True       -    6    27 ( 27)     8   14      5     2  -
   3  False      5  -12    30 ( 30)     6   12      0     0  -
   4  True       -   46    59 ( 59)     8   12      4     0  -
   5  False      7   -9    19 ( 19)     8   46      0     0  -
   6  False      6  -14    53 ( 53)     8   58      0     0  -
   7  False      8   -8    42 ( 42)     9    0      0     0  -

Belt, seat 0: holder Taric 2* on the board at [1, 4]; 1 loose: seat 0 already has its one equipped DA_Component_GiantsBelt (belt-v3: max_equipped_per_seat 1)
Belt, seat 1: holder none; 1 loose: auto-equip runs at the seat's first turn with a loose Belt; in the 5-5 rotation [4, 0, 1, 2] seat 1 acts after seat 0, so it has not had that turn
Belt, seat 2: holder Taric 1* on the board at [1, 3]
Belt, seat 4: holder Taric 2* on the board at [1, 3]

Coach's 5-5 observation: HP 8, gold 93, level 7, xp 22
  board: Annie 1* @[1, 3], Taric 2* @[1, 4] (Belt), Karthus 1* @[4, 3], Ahri 2* @[4, 4], Yunara 1* @[4, 5]
  bench: (empty)
  legal actions: bench 5, buy 5, buy_xp 1, hold 1, lock 1, move 115, refresh 1, sell 5
  keys: bench, bench_free, board, equipment, fielded_board, gold, hp, item_bench, legal_actions, level, owned_copies, phase, refresh_cost, shop, shop_locked, shop_slots, stage, streak, xp, xp_purchase_amount, xp_purchase_cost, xp_to_next

Round-start economy by the round it follows (kinds per live seat; none into a selection round):
   after 4-5: 7 seats, auto_xp, free_shop, interest, passive_income, streak_gold
   after 4-6: 7 seats, auto_xp, free_shop, interest, passive_income, streak_gold
   after 4-7: 7 seats, auto_xp, free_shop, interest, passive_income, streak_gold
   after 5-1: 6 seats, auto_xp, free_shop, interest, passive_income, streak_gold
   after 5-2: 4 seats, auto_xp, free_shop, interest, passive_income, streak_gold
   after 5-3: 0 seats, none
   after 5-4: 4 seats, auto_xp, free_shop, interest, passive_income, streak_gold
Ranks at the stop (null = still in the game): 0: None, 1: None, 2: None, 3: 5, 4: None, 5: 7, 6: 6, 7: 8

Copy accounting: exact; formation errors: none; replay from the action log identical: True; save -> restore at the stop identical: True; restore at each of the 7 coach decisions (stage/actions applied before it) and replay the rest: 4-5/0 True, 4-6/1 True, 4-7/2 True, 5-1/3 True, 5-2/4 True, 5-3/5 True, 5-5/6 True
```
