# Standard shop and economy evidence for patch 19.1

Checked December 2, 2026, against Riot's English launch notes, set overview, TFT developer documentation, and Data Dragon 16.23.1. The **branch value** column records the input to this audit. A dash means that the cited 19.1 material does not give the requested number or algorithm. The evidence column identifies older numbers independently. “Still assumption” includes the more specific machine-readable status `historical_carry_forward` when an earlier Riot publication supports the value.

## Requested rules

| Rule | Branch value | Direct 19.1 verification | Quoted primary evidence and interpretation | 19.1 status |
|---|---:|---:|---|---|
| `refresh_cost` | 2 gold | — | “Refresh” with coin icon and “2” on [Riot’s historical shop HUD][hud]. The Set 19 data describes free rerolls but gives no base tariff. | Still assumption |
| `xp_purchase_cost` | 4 gold | — | “spend 4 gold to buy more” in [Riot’s standard-mode explanation][standard]. The 19.1 Upward Mobility description specifies only a discount. | Still assumption |
| `xp_purchase_amount` | 4 XP | — | “gain an additional 2” in [19.1 Level Up!][aug]. This is the augment bonus, which does not specify the base XP purchased. | Still assumption |
| `shop_slots` | 5 | — | “5 of a Kind: Mystery Box!” in [Set 19’s Tango description][tour] demonstrates a possible five-card result. The [older shop HUD][hud] visibly contains five champion cards. Neither source explicitly sets a launch-patch ordinary-shop maximum. | Still assumption |
| `xp_to_next_level.2` (2→3) | 2 | — | 2 XP in the third-level entry of [Riot’s historical XP vector][oldbag] quoted below. | Still assumption |
| `xp_to_next_level.3` (3→4) | 6 | — | 6 XP in the fourth-level entry of the [historical vector][oldbag]. | Still assumption |
| `xp_to_next_level.4` (4→5) | 10 | — | 10 XP in the fifth-level entry of the [historical vector][oldbag]. | Still assumption |
| `xp_to_next_level.5` (5→6) | 20 | — | 20 XP in the sixth-level entry of the [historical vector][oldbag]. | Still assumption |
| `xp_to_next_level.6` (6→7) | 36 | — | 36 XP in the seventh-level entry of the [historical vector][oldbag]. | Still assumption |
| `xp_to_next_level.8` (8→9) | 84 | — | “XP From Level 8-9: 64 ⇒ 68” in the [18.2 mid-patch update][xp182]. The latest explicit value found is **68**. | Still assumption, sourced carry-forward of 68 |
| `xp_to_next_level.9` (9→10) | 100 | — | “XP From Level 9-10: 64 ⇒ 68” in the [18.2 mid-patch update][xp182]. The latest explicit value found is **68**. | Still assumption, sourced carry-forward of 68 |
| `bag_size.tier_1` | 30 copies | — | “1-costs: 22 ⇒ 30” in [14.15 Bag Sizes][oldbag]. | Still assumption, historical carry-forward |
| `bag_size.tier_2` | 25 copies | — | “2-costs: 20 ⇒ 25” in [14.15 Bag Sizes][oldbag]. | Still assumption, historical carry-forward |
| `bag_size.tier_3` | 18 copies | — | “3-costs: 17 ⇒ 18” in [14.15 Bag Sizes][oldbag]. | Still assumption, historical carry-forward |
| `bag_size.tier_4` | 10 copies | — | “4-costs: 10” in [14.15 Bag Sizes][oldbag]. | Still assumption, historical carry-forward |
| `bench_capacity` | 9 positions | — | “If your bench is full” in [19.1 Cluttered Mind][aug] establishes a capacity condition. Its value is unspecified. | Still assumption |

The quoted post-change XP vector is “2/2/6/10/20/36/48/76/76” for destination levels “2/3/4/5/6/7/8/9/10.” Read destination level *n+1* for ruleset suffix *n*. Subsequent versions changed the high-level entries. For 7→8, the launch notes supply “56 → 60,” already documented in the branch. [14.15 leveling][oldbag] · [19.1 XP per level][launch]

For the 68-XP recommendations, the September mid-patch section supersedes the original 18.2 release text lower down on the same page. The intervening official notes contain no later transition change for 8→9 or 9→10. This is a dated carry-forward, so both corrected values should retain provenance to 18.2. [18.2 mid-patch][xp182] · [18.3](https://teamfighttactics.leagueoflegends.com/en-us/news/game-updates/teamfight-tactics-patch-18-3/) · [18.4](https://teamfighttactics.leagueoflegends.com/en-us/news/game-updates/teamfight-tactics-patch-18-4/) · [18.5](https://teamfighttactics.leagueoflegends.com/en-us/news/game-updates/teamfight-tactics-patch-18-5/) · [18.6](https://teamfighttactics.leagueoflegends.com/en-us/news/game-updates/teamfight-tactics-patch-18-6/) · [18.7](https://teamfighttactics.leagueoflegends.com/en-us/news/game-updates/teamfight-tactics-patch-18-7/) · [19.1][launch]

## Unlock guarantees

| Interaction | What the primary source establishes | What remains open |
|---|---|---|
| Two guarantees before one refresh | Riot places a single new unlock in the “furthest right slot” of the next roll. [19.1][launch] | No priority, queue length, extra slot assignment, or deferral rule found. |
| Guarantee after all copies are held | Eligible players draw from the “same shared pool.” [19.1][launch] | No exception, retry, drop or substitute behavior found for an exhausted guarantee. |
| Intermediate pass-decay weights | The published endpoint is a “minimum of 20%” of normal. Purchase restores the normal rate. [19.1][launch] | The sequence, step sizes and number of passes to reach that floor remain unverified. The three-owned-copies competition penalty is a separate mechanism. |

## Other assumption keys in the input JSON

| Rule | Branch value | Direct 19.1 verification | Closest primary evidence | 19.1 status |
|---|---|---|---|---|
| `board_slots_equal_level` | true | — | “your team size is 1” in the Solo Leveling augment is a special case. [Augments][aug] | Still assumption for ordinary boards |
| `item_cap_per_unit` | 3 | — | “3 items on an” in Jinx’s unlock documents a reachable item count. It does not set a maximum. [Unlock export][unlock] | Still assumption |
| `guarantee_reserved_before_ordinary_slots` | true | — | See the [rightmost-slot rule][launch] above. Display position does not establish draw order. | Still assumption |
| `refresh_release_order` | release_then_draw | — | “Once the shop refreshes, it returns.” [16.1 shop explanation][shop16] The within-refresh ordering is unspecified. | Still assumption |
| `empty_tier_policy` | renormalize_over_stocked_tiers | — | The [ordinary shop export][rates] has “dropRatesByTier” by level. There is no field for an empty eligible tier. | Still assumption |
| `combine_needs_no_bench_slot` | true | — | The [launch notes][launch] mention a “full bench” in the context of anvil rewards. I found no quoted 19.1 shop rule for the immediate-combine exception. | Still assumption |
| `sell_refund_per_copy` | price | — | “All others sell for 1 less gold than their full gold value.” [10.12 Selling Champions][sell] distinguishes upgraded, higher-tier units from one-star and tier-one units. Treat the simulator’s per-copy refund as an abstraction. | Still assumption |

## What Data Dragon actually exports

I enumerated the complete `16.23.1/data/en_US/` directory in Riot's release archive (301 members). It has 13 top-level `tft-*.json` files, covering arenas, augments, champions, charms, encounters, items, queues, regalia, shop drop rates, stage/round data, tacticians, traits, and unlockables. The shop table describes tier probabilities. The stage table describes rounds by mode, and the unlock file describes champion-specific eligibility conditions. None supplies a global XP threshold table, bag-size table, baseline economy controls, or scheduler for clashing guarantees. [Versioned archive][archive] · [Developer documentation][docs] · [Shop odds][rates] · [Stages][stage] · [Unlocks][unlock]

[launch]: https://teamfighttactics.leagueoflegends.com/en-us/news/game-updates/teamfight-tactics-patch-19-1/
[tour]: https://teamfighttactics.leagueoflegends.com/en-us/news/media/tft-set-19-prismatic-tour-overview/
[oldbag]: https://teamfighttactics.leagueoflegends.com/en-us/news/game-updates/teamfight-tactics-patch-14-15-notes/
[xp182]: https://teamfighttactics.leagueoflegends.com/en-us/news/game-updates/teamfight-tactics-patch-18-2/
[hud]: https://cmsassets.rgpub.io/sanity/images/dsfx7636/news_live/b3978fe413bddf76d9cd16ab8c396b170e2a75af-1600x253.jpg
[standard]: https://teamfighttactics.leagueoflegends.com/en-us/news/game-updates/teamfight-tactics-hyper-roll/
[shop16]: https://teamfighttactics.leagueoflegends.com/en-us/news/game-updates/teamfight-tactics-patch-16-1/
[sell]: https://teamfighttactics.leagueoflegends.com/en-us/news/game-updates/teamfight-tactics-patch-10-12-notes/
[docs]: https://developer.riotgames.com/docs/tft
[archive]: https://ddragon.leagueoflegends.com/cdn/dragontail-16.23.1.tgz
[rates]: https://ddragon.leagueoflegends.com/cdn/16.23.1/data/en_US/tft-shop-drop-rates-data.json
[stage]: https://ddragon.leagueoflegends.com/cdn/16.23.1/data/en_US/tft-stage-round-data.json
[unlock]: https://ddragon.leagueoflegends.com/cdn/16.23.1/data/en_US/tft-unlockable.json
[aug]: https://ddragon.leagueoflegends.com/cdn/16.23.1/data/en_US/tft-augments.json
