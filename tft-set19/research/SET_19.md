# TFT Set 19 shop and economy research

Launch snapshot checked on December 2, 2026. TFT patch **19.1**, Prismatic Tour. Riot's corresponding Data Dragon directory is **16.23.1**. The eight saved English JSON files also report that version internally. Keep both version numbers when reproducing a result. [Riot launch notes](https://teamfighttactics.leagueoflegends.com/en-us/news/game-updates/teamfight-tactics-patch-19-1/) · [Riot Data Dragon documentation](https://developer.riotgames.com/docs/tft#data-dragon)

## The starting pool

Joining the two exports by champion ID gives 94 champion records and 32 distinct quest unlocks. Every unlock ID matched a champion. The two Akalis have different IDs. Counting display names would lose that distinction. The four seven-gold champions are Baron Nashor, Rakan, Smeech and Sona. Each uses legendary shop odds. [Champion data](https://ddragon.leagueoflegends.com/cdn/16.23.1/data/en_US/tft-champion.json) · [Unlock data](https://ddragon.leagueoflegends.com/cdn/16.23.1/data/en_US/tft-unlockable.json)

| Purchase price | Shop tier | Available without a quest | Quest unlocks |
|---|---:|---:|---:|
| 1 | 1 | 14 | 1 |
| 2 | 2 | 13 | 5 |
| 3 | 3 | 14 | 2 |
| 4 | 4 | 13 | 9 |
| 5 | 5 | 8 | 11 |
| 7 | 5 | 0 | 4 |

## What a level buys

These are percentages per ordinary slot. The JSON contains levels 1 through 11. The rows below cover the midgame prototype. Reaching level 8 from level 7 takes 60 XP in this patch. A player's current XP determines how much remains to buy. [Riot shop table](https://ddragon.leagueoflegends.com/cdn/16.23.1/data/en_US/tft-shop-drop-rates-data.json) · [Riot launch notes](https://teamfighttactics.leagueoflegends.com/en-us/news/game-updates/teamfight-tactics-patch-19-1/)

| Player level | Tier 1 | Tier 2 | Tier 3 | Tier 4 | Tier 5 |
|---|---:|---:|---:|---:|---:|
| 6 | 30 | 40 | 25 | 5 | 0 |
| 7 | 16 | 30 | 43 | 10 | 1 |
| 8 | 15 | 20 | 32 | 30 | 3 |
| 9 | 10 | 17 | 25 | 33 | 15 |

**A hand-calculated check.** Start a fresh ordinary slot with exactly the 13 natural four-costs eligible, equal quantities of all 13, and equal weights. Ahri's probability at level 7 is 10% divided by 13, or **0.76923%**. At level 8 it is 30% divided by 13, or **2.30769%**. These are per-slot probabilities for this controlled scenario. A player who already owns an Ahri pair starts from a different pool. [Champion data](https://ddragon.leagueoflegends.com/cdn/16.23.1/data/en_US/tft-champion.json) · [Unlock data](https://ddragon.leagueoflegends.com/cdn/16.23.1/data/en_US/tft-unlockable.json) · [Shop table](https://ddragon.leagueoflegends.com/cdn/16.23.1/data/en_US/tft-shop-drop-rates-data.json)

## What changes the shop

- Each player qualifies for unlocks individually. A newly unlocked unit gets the rightmost slot on the next roll. Players who qualify for the same champion draw from its shared supply, and selling a copy releases it. Legendary units have nine copies per champion. [19.1 unlock rules](https://teamfighttactics.leagueoflegends.com/en-us/news/game-updates/teamfight-tactics-patch-19-1/)
- Repeatedly passing an unlocked champion while owning none reduces its appearance weight to a floor of 20% of normal. Buying it restores that weight. A separate reduction applies to four- and five-cost unlockables once the player holds three copies and fewer than four players have unlocked the unit. At four unlockers that reduction disappears. The launch notes supply thresholds but omit the intermediate multipliers. [19.1 unlock rules](https://teamfighttactics.leagueoflegends.com/en-us/news/game-updates/teamfight-tactics-patch-19-1/)
- Tibbers provides a reproducible timing test. The data requires a two-star Annie holding an item, fielded in combat, and marks the unlock as post-combat. A bench inventory check alone would unlock him too early. [Unlock data](https://ddragon.leagueoflegends.com/cdn/16.23.1/data/en_US/tft-unlockable.json) · [Set overview](https://teamfighttactics.leagueoflegends.com/en-us/news/media/tft-set-19-prismatic-tour-overview/)
- The Malzahar trait can put instruments in the shop. A baseline scenario consisting entirely of ordinary champion slots should declare that condition explicitly. [Set overview](https://teamfighttactics.leagueoflegends.com/en-us/news/media/tft-set-19-prismatic-tour-overview/)

## Product boundary

Riot lists dynamic in-match prescriptions and opponent-board tracking among its unapproved uses. The detailed simulation fits a practice scenario or post-game review. For an in-match display, Riot gives static information available before the game as an approved example. [TFT game policy](https://developer.riotgames.com/docs/tft#game-policy)

## Snapshot contents

The adjacent `riot-16.23.1` directory contains English champion, unlock, shop odds, stage/round, trait, encounter, augment and item exports. Each filename maps to the same name under Riot's versioned CDN directory. The champion file supplies identity, tier and price. Additional sources will be needed to validate combat behavior before using simulated placement odds. Riot also links a video introduction to the set. [Data Dragon](https://developer.riotgames.com/docs/tft#data-dragon) · [Official Prismatic Tour Dev Drop](https://www.youtube.com/watch?v=ehNDT_IYjSQ)
