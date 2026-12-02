# Two-round economy evidence for the headless simulator

Two different Korean Set 19 launch broadcasts show the same player through 4-5 and 4-6 in each match. The 720p replay samples preserve the round, XP, gold, streak, shop and player HP. Timestamps are elapsed VOD times. The exact executable build is absent from the HUD. [First broadcast](https://chzzk.naver.com/video/16468804?t=02:49:20) · [Second broadcast](https://chzzk.naver.com/video/16468609?t=00:33:09) · [Riot's 19.1 launch notes](https://teamfighttactics.leagueoflegends.com/en-us/news/game-updates/teamfight-tactics-patch-19-1/)

## Four observed boundaries

“Before” is the last sampled second in the finishing round, after combat damage has reached the player's HUD. “After” is the next sampled second in the new round. The HP column compares the start and end of the fight. Orange and blue streak indicators and the player's result mark corroborate the win/loss labels. See [the annotated HUD](round-boundaries.png) and [the machine-readable fixture](launch-round-transitions.json).

| Fight | Result and HP across fight | Boundary times | Gold before → after | XP before → after | Streak already showing before boundary |
|---|---|---|---|---|---|
| A, 4-5 | Win, 66 → 66 | 02:50:28 → 02:50:29 | 11 → 18 (+7) | Level 9, 0 → 2 | 2 wins |
| A, 4-6 | Win, 66 → 66 | 02:51:38 → 02:51:39 | 8 → 14 (+6) | Level 9, 2 → 4 | 3 wins |
| B, 4-5 | Loss, 88 → 79 | 00:34:11 → 00:34:12 | 77 → 87 (+10) | Level 8, 6 → 8 | 1 loss |
| B, 4-6 | Loss, 79 → 71 | 00:35:17 → 00:35:18 | 51 → 62 (+11) | Level 8, 48 → 50 | 2 losses |

All four transitions show +2 XP and a changed shop. Each boundary already shows the new streak count on its **before** side. Applying streak or damage again after restoring such a checkpoint would double-count the previous fight. The samples establish the ordering visible to the player. Within-second server event order remains unresolved.

## Two input-level regression checks

1. **Buy XP.** In match B the HUD shows 58 gold and 40/68 XP at 00:34:21.6, 54 gold and 44/68 XP at 00:34:21.8, then 50 gold and 48/68 XP at 00:34:22.0. Level stays at 8. All five shop positions keep the same contents: Swain, an empty slot, Xayah, Lux, Syndra. The Buy XP button displays 4 gold. The actions directly support 4 gold for 4 XP in this state. [Match B](https://chzzk.naver.com/video/16468609?t=00:34:20)
2. **Paid refresh.** In match A the HUD shows 7 gold with an empty third shop slot at 02:50:45.0. At 02:50:45.2 it shows 5 gold and five new offers. At 02:50:46.0 it is still the same shop with 5 gold. At 02:50:46.2 another shop is displayed with 3 gold. Level 9 and XP 2/68 stay fixed. The refresh button displays 2 gold. Use the observed cost, offer count and spend behavior in the model check. Random offer identities belong to the original match. [Match A](https://chzzk.naver.com/video/16468804?t=02:50:44) · [Paid-action HUD](paid-actions.png)

## Using the observations

- **Code-level checks.** Replay the XP purchases with the observed offer layout. Replay paid refreshes with valid offers supplied by the simulator. Assert the two gold deltas, XP deltas, level, and whether the shop persists or regenerates. Existing source-status records may cite these actions as launch-day observations. They supply a different kind of evidence from written Riot documentation.
- **Round-level checks.** Use the two HP paths to check one-time settlement and save/resume by feeding the known round results and losses to the settlement layer. Check actual automatic XP increments at the two boundaries independently of combat prediction.
- **Gold reconciliation.** These clips support match-specific **net visible changes**. Base income, interest, streak bonus, pickups and other contributing effects were not individually displayed in these observations. `income_breakdown: null` means unknown. In A, gold rises again shortly after both new-round snapshots. A later sample would give a different delta. Keep the totals as observational references and label any assumed decomposition before comparing it with a general income formula.
- **Scope.** Both recordings were used to develop this fixture. Reserve different complete games for held-out validation. The boards and hidden state in these live matches differ from the synthetic Ahri/Taric starting fixture. These four observations do not calibrate the round winner or player-damage estimator.
