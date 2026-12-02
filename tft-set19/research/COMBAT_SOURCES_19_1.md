# Set 19 combat data: sources, gaps and approximations

Checked on December 2, 2026, launch day of TFT patch 19.1. The machine-readable files the engine reads are `combatdata/set19_units.json` and `combatdata/set19_rules.json`. Each value in them carries its status: *agree*, *single source*, *conflict* or *missing* for unit values; *documented*, *historical carry-forward*, *community* or *assumption* for rules. Extracts of the pages used are in `research/combat-19.1/`.

## What Riot publishes for 19.1

| Source | Unit combat data? |
|---|---|
| [19.1 patch notes](https://teamfighttactics.leagueoflegends.com/en-us/news/game-updates/teamfight-tactics-patch-19-1/) (sha256 `f11c06ac…`) | No. The notes cover unlocks, XP, items and system changes, and say: "we're just covering return systems and system changes". |
| [Set 19 overview](https://teamfighttactics.leagueoflegends.com/en-us/news/media/tft-set-19-prismatic-tour-overview/) (sha256 `3dddff1a…`) | Traits and trait breakpoints only. It places Ahri in K/DA and Syndra in Beach Pop. |
| Data Dragon 16.23.1 `tft-champion.json` (bundled, sha256 `5e9aa4d7…`, identical to the live file) | ID, tier and cost only. |
| CommunityDragon 16.23 (live) and PBE 16.24 | No Set 19 unit data. The newest unit files are Set 18 (`da_18_*`). A search of both `files.exported.txt` indexes for `da_19`, `syndra19` and `19_ahri` found only cosmetic particle paths. The 19.1 notes mention "the transition to Unreal", which is consistent with the legacy extraction missing the new set. |

No Riot or CommunityDragon file gives Set 19 unit stats. The unit values below come from two community and third-party sources. They were captured on launch day and may be revised.

| Key | Source | Snapshot |
|---|---|---|
| wiki | League of Legends Wiki `Module:TFTUnitData/data`, [revision 4098926](https://wiki.leagueoflegends.com/en-us/Module:TFTUnitData/data?oldid=4098926) (2026-12-02 06:28 UTC) | raw sha256 `facd8577…`; extract `research/combat-19.1/wiki_unitdata_set19_extract.json` |
| opgg | [op.gg/tft/set/19](https://op.gg/tft/set/19), embedded champion records, retrieved 08:17 UTC | page sha256 `bf30334c…`; extract `research/combat-19.1/opgg_set19_extract.json` |

Mobalytics also has Set 19 champion pages. It answered with a Cloudflare bot challenge, which I did not try to bypass, so it was not used.

Across the 86 units that both sources list, 8 disagree on at least one value:
- attack speed: Ahri, Akali, Locke, Mel, Miss Fortune and Sona
- armor and magic resist: Akali
- starting or maximum mana: Akali, Alune and Aphelios
- range: Sona

The wiki also contradicts OP.GG on some ability values (for example, Annie's damage repeats her shield values). OP.GG publishes no attack damage for any unit. Single-source values therefore carry real risk.

## Units in the shipped matchups

| Unit (Riot ID) | HP | AD | AS | Armor/MR | Range | Mana | Role | Status |
|---|---|---|---|---|---|---|---|---|
| Ahri (`DA_19_Ahri`) | 850 | 30 | **0.85 (wiki) / 0.8 (OP.GG)** | 40/40 | 4 | 0/30 | Magic Caster | AS conflicts; AD and role are wiki-only; everything else agrees |
| Taric (`DA_Taric19`) | 700 | 65 | 0.65 | 40/40 | 1 | 30/90 | Magic Tank | AD, range and role are wiki-only; everything else agrees |
| Neeko (`DA_Neeko19`) | 500 | 30 | 0.7 | 25/25 | 4 | 0/40 | Magic Caster | AD and role are wiki-only; everything else agrees |
| Karthus (`DA_Karthus19`) | 550 | 30 | 0.75 | 30/30 | 4 | 10/50 | Magic Caster | AD and role are wiki-only; everything else agrees |

Both sources agree on the ability values at 1 and 2 stars:
- **Ahri:** 6 fox-fires at the start, +2 per cast, capped at 14; 28/42 per fox-fire; heart 235/350. OP.GG gives 3-star Ahri a gain of 4, the wiki a flat 2.
- **Taric:** shield 275/350 for 4 s.
- **Neeko:** 3 × 70/105.
- **Karthus:** 440/660/1000, recast at 70% on a kill.

## Syndra: what is missing

The Syndra comparison (`matchups/syndra_upgrade_vs_neeko2.json`) refuses to run (exit code 3) and names these values:

1. **Base attack damage (`DA_Syndra19.ad`).** No reachable source gives it. OP.GG omits AD for every unit, and the wiki's Syndra entries stop at Set 15. It sets her basic-attack damage.
2. **Role (`DA_Syndra19.role`).** No reachable source gives it. It sets her mana per attack (7 as a Caster, 10 as a Marksman or Fighter) and whether she regenerates 2 mana per second, so it sets how often she casts.
3. Everything else is single-sourced from OP.GG: HP 650, AS 0.75, armor/MR 35, range 4, mana 0/30, damage 350/525/850 plus a 110/165/265 bounce. OP.GG's Ahri attack speed already disagrees with the wiki.
4. **Bounce target.** "An enemy behind them with the least items" has no published geometry. The engine therefore only runs Syndra against a single enemy, where no bounce happens.

The comparison can be run with explicit values, for example `--assume DA_Syndra19.ad=40 --assume "DA_Syndra19.role=Magic Caster"`. The report then lists those values as **ASSUMED**.

## Global rules (`combatdata/set19_rules.json`)

| Rule | Value | Status and source |
|---|---|---|
| Star scaling | HP ×1.8, AD ×1.5 per star; ability values per star | Historical Riot: [9.24B](https://teamfighttactics.leagueoflegends.com/en-us/news/game-updates/teamfight-tactics-patch-9-24b-notes/) "3-Star scaling Health & Attack Damage … 1.8x"; [12.14](https://teamfighttactics.leagueoflegends.com/en-gb/news/game-updates/teamfight-tactics-patch-12-14-notes/) "Amount of Attack Damage per star level: 80% ⇒ 50%" |
| Mana per attack by role; caster regeneration | Tank 5, Fighter/Marksman/Assassin 10, Caster 7 + 2/s | Documented: [15.1 Roles Revamped](https://teamfighttactics.leagueoflegends.com/en-us/news/game-updates/teamfight-tactics-patch-15-1-notes-2025/); 16.1 changed only Assassin damage reduction |
| Tank mana from damage taken | 1% of pre-mitigation + 3% of post-mitigation, capped at 42.5 per hit | Historical Riot (14.23: "5% to 3%"); 15.1 limits it to Tanks without restating the rate. The cap is from the wiki ([TFT:Mana](https://wiki.leagueoflegends.com/en-us/TFT:Mana?oldid=4052922)) |
| Targeting | Nearest enemy; ties broken Tank > Fighter/Marksman/Caster/Specialist > Assassin | Documented (15.1). Any tie left after that is refused, not randomized |
| Resists | ×100/(100+resist) | Community ([TFT:Champion](https://wiki.leagueoflegends.com/en-us/TFT:Champion?oldid=4098333)) |
| Crits | 25% chance, basic attacks only; 140% damage | Community. The Set 19 page says 140%; TFT:Champion says "30% bonus" (130%), which is run as a sensitivity |
| Mana lock, overflow, mana on attack | 1 s with no mana after a cast; overflow carried up to one cast; mana granted on attack | Community (TFT:Mana) |
| Cast time | 0.5 s | Historical (V9.15, cited on TFT:Champion). Set 19 per-unit values are unknown; 0 s and 1 s are run as sensitivities |
| First attack timing, attack timer during a cast, instant projectiles, event order at equal times, 60 s time limit | See file | Assumptions |

## Approximations that could change the comparison

All sensitivity runs use 2,000 trials per arm, seed 19 and one change at a time. Results are in `examples/combat_ahri_upgrade_vs_*.txt`.

| Approximation | Tested? | Effect in the shipped matchups |
|---|---|---|
| Ahri attack speed 0.85 vs 0.8 | Yes | No winner changes; durations 0 to +0.6 s longer |
| Crit damage 140% vs 130% | Yes | No winner changes |
| Cast time 0.5 s (also Karthus's unpublished "brief delay") | Yes, 0 s and 1 s | Largest effect on durations (up to −1.9 s and +1.5 s); no winner changes |
| First attack after one interval vs immediately | Yes | Durations shorter by 1.2 to 1.5 s; no winner changes |
| No crits (deterministic reference) | Yes | Same winners |
| Tank damage-mana rate and 42.5 cap | No | Decides when Taric casts. He casts only in some Karthus 2-star fights (the deterministic 2-star run ends with Taric holding a 275 shield) |
| Caster regeneration continuous vs once per second | No | Shifts cast times by up to 1 s |
| Instant projectiles; attack timer kept through a cast; mana lock counted from the end of the cast | No | Shift event timing; untested |
| Event order at exactly equal times (ability resolution, then attacks; blue first) | No | Matters only for exact ties |
| Movement, traits, items | Out of scope | Refused: a board that needs movement, an unresolved tie or an active trait does not run |

## Recorded fights

I found no recorded Set 19 fight with event-level detail (attack and cast times, damage per hit) to compare against. Riot's TFT match API records placements and final units, not combat events. Set 19 went live the day these checks were made.
