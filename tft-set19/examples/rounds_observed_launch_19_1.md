| Check | Where | Field | Observed | Model | Status | Kind | Note |
|---|---|---|---|---|---|---|---|
| buy_xp | match B 4-6 | button price | 4 | 4 | match | direct |  |
| buy_xp | match B 4-6, purchase 1 | gold change | -4 | -4 | match | direct |  |
| buy_xp | match B 4-6, purchase 1 | gold | 54 | 54 | match | direct |  |
| buy_xp | match B 4-6, purchase 1 | xp | 44 | 44 | match | direct |  |
| buy_xp | match B 4-6, purchase 1 | level | 8 | 8 | match | direct |  |
| buy_xp | match B 4-6, purchase 1 | shop unchanged (same five positions) | [Swain, -, Xayah, Lux, Syndra] | [Swain, -, Xayah, Lux, Syndra] | match | direct |  |
| buy_xp | match B 4-6, purchase 2 | gold change | -4 | -4 | match | direct |  |
| buy_xp | match B 4-6, purchase 2 | gold | 50 | 50 | match | direct |  |
| buy_xp | match B 4-6, purchase 2 | xp | 48 | 48 | match | direct |  |
| buy_xp | match B 4-6, purchase 2 | level | 8 | 8 | match | direct |  |
| buy_xp | match B 4-6, purchase 2 | shop unchanged (same five positions) | [Swain, -, Xayah, Lux, Syndra] | [Swain, -, Xayah, Lux, Syndra] | match | direct |  |
| paid_refresh | match A 4-6 | button price | 2 | 2 | match | direct |  |
| paid_refresh | match A 4-6, sample 0 | occupied slots | [1, 2, 4, 5] | [1, 2, 4, 5] | match | direct |  |
| paid_refresh | match A 4-6, sample 0 -> 1 (refresh) | gold change | -2 | -2 | match | direct |  |
| paid_refresh | match A 4-6, sample 0 -> 1 (refresh) | gold | 5 | 5 | match | direct |  |
| paid_refresh | match A 4-6, sample 0 -> 1 (refresh) | occupied slots | [1, 2, 3, 4, 5] | [1, 2, 3, 4, 5] | match | direct |  |
| paid_refresh | match A 4-6, sample 0 -> 1 (refresh) | offer identities changed | True | True | match | direct |  |
| paid_refresh | match A 4-6, sample 0 -> 1 (refresh) | level / xp | [9, 2] | [9, 2] | match | direct |  |
| paid_refresh | match A 4-6, sample 1 -> 2 (no action) | gold change | 0 | 0 | match | direct |  |
| paid_refresh | match A 4-6, sample 1 -> 2 (no action) | gold | 5 | 5 | match | direct |  |
| paid_refresh | match A 4-6, sample 1 -> 2 (no action) | occupied slots | [1, 2, 3, 4, 5] | [1, 2, 3, 4, 5] | match | direct |  |
| paid_refresh | match A 4-6, sample 1 -> 2 (no action) | offer identities changed | False | False | match | direct |  |
| paid_refresh | match A 4-6, sample 1 -> 2 (no action) | level / xp | [9, 2] | [9, 2] | match | direct |  |
| paid_refresh | match A 4-6, sample 2 -> 3 (refresh) | gold change | -2 | -2 | match | direct |  |
| paid_refresh | match A 4-6, sample 2 -> 3 (refresh) | gold | 3 | 3 | match | direct |  |
| paid_refresh | match A 4-6, sample 2 -> 3 (refresh) | occupied slots | [1, 2, 3, 4, 5] | [1, 2, 3, 4, 5] | match | direct |  |
| paid_refresh | match A 4-6, sample 2 -> 3 (refresh) | offer identities changed | True | True | match | direct |  |
| paid_refresh | match A 4-6, sample 2 -> 3 (refresh) | level / xp | [9, 2] | [9, 2] | match | direct |  |
| paid_refresh | match A 4-6, final | Buy XP available at 3 gold | False | False | match | direct | paid-actions.png shows the 4-gold button greyed at 3 gold |
| paid_refresh | match A 4-6 | pool and shop copy accounting errors | [] | [] | match | direct |  |
| hp_path | match A 4-5 | HP before the fight | 66 | 66 | match | direct |  |
| hp_path | match A 4-5 | HP after settlement | 66 | 66 | match | direct |  |
| hp_path | match A 4-5 | streak on the before side | win 2 | win 2 | match | direct |  |
| hp_path | match A 4-5 | HP after a second settle call | 66 | 66 | match | direct | settle_combat is idempotent |
| hp_path | match A 4-5 | HP after restore + round start | 66 | 66 | match | direct |  |
| hp_path | match A 4-5 | streak after restore + round start | win 2 | win 2 | match | direct |  |
| hp_path | match A 4-6 | HP before the fight | 66 | 66 | match | direct |  |
| hp_path | match A 4-6 | HP after settlement | 66 | 66 | match | direct |  |
| hp_path | match A 4-6 | streak on the before side | win 3 | win 3 | match | direct |  |
| hp_path | match A 4-6 | HP after a second settle call | 66 | 66 | match | direct | settle_combat is idempotent |
| hp_path | match A 4-6 | HP after restore + round start | 66 | 66 | match | direct |  |
| hp_path | match A 4-6 | streak after restore + round start | win 3 | win 3 | match | direct |  |
| boundary | match A 4-5 -> 4-6 | checkpoint reproduces the before HUD (gold, HP, streak, level, XP) | [11, 66, {"type": "win", "length": 2}, 9, 0] | [11, 66, {"type": "win", "length": 2}, 9, 0] | match | direct |  |
| boundary | match A 4-5 -> 4-6 | round label | 4-6 | 4-6 | match | direct |  |
| boundary | match A 4-5 -> 4-6 | level | 9 | 9 | match | direct |  |
| boundary | match A 4-5 -> 4-6 | XP change (auto XP) | 2 | 2 | match | direct |  |
| boundary | match A 4-5 -> 4-6 | HP unchanged at the boundary | 66 | 66 | match | direct |  |
| boundary | match A 4-5 -> 4-6 | streak unchanged at the boundary | win 2 | win 2 | match | direct |  |
| boundary | match A 4-5 -> 4-6 | shop cards changed | True | True | match | direct |  |
| boundary | match A 4-5 -> 4-6 | net visible gold change | 7 | 7 | match | assumed decomposition | model = interest 1 + passive_income 5 + streak_gold 1; record income_breakdown is null |
| boundary | match A 4-5 -> 4-6 | net visible gold change, previous streak table | 7 | 6 | mismatch | assumed decomposition (previous table) | streak win 2: previous table pays 0, current 1 |
| boundary | match A 4-6 -> 4-7 | checkpoint reproduces the before HUD (gold, HP, streak, level, XP) | [8, 66, {"type": "win", "length": 3}, 9, 2] | [8, 66, {"type": "win", "length": 3}, 9, 2] | match | direct |  |
| boundary | match A 4-6 -> 4-7 | round label | 4-7 | 4-7 | match | direct |  |
| boundary | match A 4-6 -> 4-7 | level | 9 | 9 | match | direct |  |
| boundary | match A 4-6 -> 4-7 | XP change (auto XP) | 2 | 2 | match | direct |  |
| boundary | match A 4-6 -> 4-7 | HP unchanged at the boundary | 66 | 66 | match | direct |  |
| boundary | match A 4-6 -> 4-7 | streak unchanged at the boundary | win 3 | win 3 | match | direct |  |
| boundary | match A 4-6 -> 4-7 | shop cards changed | True | True | match | direct |  |
| boundary | match A 4-6 -> 4-7 | net visible gold change | 6 | 6 | match | assumed decomposition | model = passive_income 5 + streak_gold 1; record income_breakdown is null |
| boundary | match A 4-6 -> 4-7 | net visible gold change, previous streak table | 6 | 6 | match | assumed decomposition (previous table) | streak win 3: previous table pays 1, current 1 |
| hp_path | match B 4-5 | HP before the fight | 88 | 88 | match | direct |  |
| hp_path | match B 4-5 | HP after settlement | 79 | 79 | match | direct |  |
| hp_path | match B 4-5 | streak on the before side | loss 1 | loss 1 | match | direct |  |
| hp_path | match B 4-5 | HP after a second settle call | 79 | 79 | match | direct | settle_combat is idempotent |
| hp_path | match B 4-5 | HP after restore + round start | 79 | 79 | match | direct |  |
| hp_path | match B 4-5 | streak after restore + round start | loss 1 | loss 1 | match | direct |  |
| hp_path | match B 4-6 | HP before the fight | 79 | 79 | match | direct |  |
| hp_path | match B 4-6 | HP after settlement | 71 | 71 | match | direct |  |
| hp_path | match B 4-6 | streak on the before side | loss 2 | loss 2 | match | direct |  |
| hp_path | match B 4-6 | HP after a second settle call | 71 | 71 | match | direct | settle_combat is idempotent |
| hp_path | match B 4-6 | HP after restore + round start | 71 | 71 | match | direct |  |
| hp_path | match B 4-6 | streak after restore + round start | loss 2 | loss 2 | match | direct |  |
| boundary | match B 4-5 -> 4-6 | checkpoint reproduces the before HUD (gold, HP, streak, level, XP) | [77, 79, {"type": "loss", "length": 1}, 8, 6] | [77, 79, {"type": "loss", "length": 1}, 8, 6] | match | direct |  |
| boundary | match B 4-5 -> 4-6 | round label | 4-6 | 4-6 | match | direct |  |
| boundary | match B 4-5 -> 4-6 | level | 8 | 8 | match | direct |  |
| boundary | match B 4-5 -> 4-6 | XP change (auto XP) | 2 | 2 | match | direct |  |
| boundary | match B 4-5 -> 4-6 | HP unchanged at the boundary | 79 | 79 | match | direct |  |
| boundary | match B 4-5 -> 4-6 | streak unchanged at the boundary | loss 1 | loss 1 | match | direct |  |
| boundary | match B 4-5 -> 4-6 | shop cards changed | True | True | match | direct |  |
| boundary | match B 4-5 -> 4-6 | net visible gold change | 10 | 10 | match | assumed decomposition | model = interest 5 + passive_income 5; record income_breakdown is null |
| boundary | match B 4-5 -> 4-6 | net visible gold change, previous streak table | 10 | 10 | match | assumed decomposition (previous table) | streak loss 1: previous table pays 0, current 0 |
| boundary | match B 4-6 -> 4-7 | checkpoint reproduces the before HUD (gold, HP, streak, level, XP) | [51, 71, {"type": "loss", "length": 2}, 8, 48] | [51, 71, {"type": "loss", "length": 2}, 8, 48] | match | direct |  |
| boundary | match B 4-6 -> 4-7 | round label | 4-7 | 4-7 | match | direct |  |
| boundary | match B 4-6 -> 4-7 | level | 8 | 8 | match | direct |  |
| boundary | match B 4-6 -> 4-7 | XP change (auto XP) | 2 | 2 | match | direct |  |
| boundary | match B 4-6 -> 4-7 | HP unchanged at the boundary | 71 | 71 | match | direct |  |
| boundary | match B 4-6 -> 4-7 | streak unchanged at the boundary | loss 2 | loss 2 | match | direct |  |
| boundary | match B 4-6 -> 4-7 | shop cards changed | True | True | match | direct |  |
| boundary | match B 4-6 -> 4-7 | net visible gold change | 11 | 11 | match | assumed decomposition | model = interest 5 + passive_income 5 + streak_gold 1; record income_breakdown is null |
| boundary | match B 4-6 -> 4-7 | net visible gold change, previous streak table | 11 | 10 | mismatch | assumed decomposition (previous table) | streak loss 2: previous table pays 0, current 1 |

Direct checks: 82 of 82 match. assumed decomposition: 4 of 4 match; assumed decomposition (previous table): 2 of 4 match. Decomposition rows compare net visible gold only; the income split is a labelled assumption.
