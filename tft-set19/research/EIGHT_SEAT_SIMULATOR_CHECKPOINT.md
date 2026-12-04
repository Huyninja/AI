# Eight-player simulator evidence, December 4, 2026

The simulator accepts decisions for any of eight players in a shared lobby from 4-5 onward. Each paired comparison changes only the focal player's policy. The seven other players and gameplay seed are held fixed.

## Matched policy runs

| Development experiment | Paired runs | Candidate better | Worse | Tied | Overlapping rank intervals | Excluded | Mean placement gain bounds, all pairs |
|---|---:|---:|---:|---:|---:|---:|---:|
| Fixed opening, fast leveling vs. Ahri | 4,096 | 201 | 689 | 3,044 | 16 | 146 | -0.237 to -0.035 |
| Fixed opening, first offer vs. Belt preference | 2,048 | 6 | 3 | 1,891 | 0 | 148 | -0.164 to +0.181 |
| 64 openings, fast leveling vs. Ahri | 4,096 | 294 | 711 | 2,388 | 1 | 702 | -0.797 to +0.509 |
| Fixed opening with Xayah agreement | 4,096 | 201 | 695 | 3,044 | 17 | 139 | -0.236 to -0.036 |
| 64 openings with Xayah agreement | 4,096 | 300 | 719 | 2,395 | 1 | 681 | -0.795 to +0.506 |
| 64 openings, commit vs. scouting-based pivot | 2,048 | 79 | 15 | 1,623 | 0 | 331 | -0.810 to +0.926 |
| 64 openings, launch Ahri, four matched seeds | 2,048 | 141 | 346 | 1,223 | 3 | 335 | -0.753 to +0.539 |
| Same games with December 2 Ahri | 2,048 | 139 | 347 | 1,231 | 2 | 329 | -0.765 to +0.523 |
| 64 openings, original player damage, two matched seeds | 1,024 | 80 | 174 | 607 | 2 | 161 | -0.833 to +0.487 |
| Same games with one HP per survivor | 1,024 | 74 | 175 | 583 | 9 | 183 | -0.928 to +0.548 |

The 53,248 episodes form 26,624 pairs. Several experiments reuse seeds and openings to isolate a rule. The candidate appears second in each comparison. Positive gain means a better finish. The bounds allow each unplaced player every remaining feasible rank, including in excluded pairs. They quantify missing placements. Sampling error is a separate uncertainty.

Each physical seat plays each of eight boards with each of eight economic situations once across the 64 layouts. The scripted opponents and future rewards stay assigned to their original seats. When the focal player is away from the designated coach seat, that seat holds. Play ends upon victory, an unsupported fight or the 7-1 cutoff.

## Which changes affected decisions?

The two scouting policies inspect the same way and use only the acting player's observations. Switching to fast leveling after seeing at least three opposing copies of Ahri while owning fewer than two improved 79 placements and worsened 15. There were 1,623 ties and 331 excluded pairs. The all-pair bounds span zero. The frequency of these situations against human opponents is unknown.

At 5-4, choosing the offer carrying a Belt changed placement in nine comparable pairs. Replaying all nine showed the seat took Taric with a Belt instead of Ahri. Six improved and three worsened. The champion and the item both changed.

On the original opening, testing both Xayah armor-floor assumptions let 91 previously unsupported episodes reach a finish or the cutoff. It made 7 additional pairs comparable. Each of the 7,949 previously completed endpoints and every previously earned placement kept its HP, stage and outcome.

On the 64 rotated openings, testing both Xayah armor-floor assumptions let 126 previously unsupported episodes reach a finish or the cutoff. It made 21 additional pairs comparable. Each of the 7,003 previously completed endpoints and every previously earned placement kept its HP, stage and outcome.

Riot reduced Ahri's 1★ and 2★ Foxfire damage on December 2. In 2,048 matched pairs, 56 fast-leveling and 55 Ahri episodes changed a known final placement. A previous advantage became a tie in 28 pairs. A tie became a strict advantage in 20. There were 0 direct reversals from one policy beating the other to the opposite result. [Riot's 19.1 mid-patch update](https://teamfighttactics.leagueoflegends.com/en-us/news/game-updates/teamfight-tactics-patch-19-1/).

The original settlement charges the stage base plus 1/2/3 HP for each surviving 1★/2★/3★ enemy. Riot's 16.1 notes specify one additional HP per surviving enemy. With the same stage base, in 1,024 pairs, 230 fast-leveling and 219 Ahri episodes changed a known placement. Fifty-six ties became clear preferences and 46 clear preferences became ties. No pair switched directly from favoring one strategy to favoring the other. [Riot's player-damage rules](https://teamfighttactics.leagueoflegends.com/en-us/news/game-updates/teamfight-tactics-patch-16-1/).

Two losses from a Set 19 launch broadcast match the flat formula. At 4-5, two opposing champions remained and the player's HP went from 88 to 86 to 79. At 4-6, one remained and HP went from 79 to 78 to 71. The survivors' star levels are unknown. An identified upgraded survivor with all other survivors counted would distinguish the formulas. Both rounds come from the development footage. [4-5 loss](https://chzzk.naver.com/video/16468609?t=00:33:58) · [4-6 loss](https://chzzk.naver.com/video/16468609?t=00:35:07) · [Frame timestamps and readings](rounds-19.1/survivor-damage-observations.json).

In opening 2, seed 991000, both strategies finished sixth for seat 7 under the original damage rule. With one HP per survivor, fast leveling still placed sixth and Ahri placed fifth. Separate runs of the seat comparison command reproduced all four placements.

~~~bash
python -m tft_set19.seat_comparison lobbies/full_board_dev_4-5_through_stage6.json --opening-case 2 --first-seed 991000 --seeds 1 --baseline seat2_fast8 --candidate seat6_ahri_contest --experimental-kda-three agreement --experimental-xayah-floor agreement --balance 19.1-2026-12-02 --json original.json
python -m tft_set19.seat_comparison lobbies/full_board_dev_4-5_through_stage6.json --opening-case 2 --first-seed 991000 --seeds 1 --baseline seat2_fast8 --candidate seat6_ahri_contest --experimental-kda-three agreement --experimental-xayah-floor agreement --balance 19.1-2026-12-02 --player-damage flat_survivors --json flat.json
~~~

## Reproduction

Run each experiment from the given revision's tft-set19 directory. The [machine-readable results](../examples/seat_sweep/december4_summary.json) list the command, Python version, code revision, fixture and combat-profile hashes, manifest identity, seed range, and group counts. They include all nine changed draft replays and up to four examples of each strict preference reversal. Each shard was checked against its manifest and all combined tables were recomputed from the underlying seat records.

After generating the manifests and caches, run the following comparisons. The preservation check fails if a previously earned placement or completed endpoint changes.

~~~bash
python -m tft_set19.sweep_audit opening-balanced-64x8.json opening-floor-64x8.json --before-cache opening-cases --after-cache floor-openings --output floor-audit.json --require-preserved
python -m tft_set19.sweep_audit board-balance-launch.json board-balance-dated.json --before-cache dated-openings --after-cache dated-openings --output patch-audit.json
python -m tft_set19.sweep_audit player-damage-current.json player-damage-flat.json --before-cache damage-openings --after-cache damage-openings --output damage-audit.json
~~~

These runs cover a reduced roster, scripted opponents and scenario-specific economy, loot and calendar assumptions. The next milestone starts all eight players at 3-2 and carries their choices into the existing 4-5 and later rounds.
