# Set 19 combat data: sources, gaps and approximations

Checked on December 2, 2026, the launch day of TFT patch 19.1. The engine reads [unit stats](../combatdata/set19_units.json) and [combat rules](../combatdata/set19_rules.json). Each file defines its evidence labels. The three revised unit fields are labelled `client_transcription`. Their numerical source is a community publication that identifies the game build.

## What Riot publishes for 19.1

| Source | Unit combat data? |
|---|---|
| [19.1 patch notes](https://teamfighttactics.leagueoflegends.com/en-us/news/game-updates/teamfight-tactics-patch-19-1/) (sha256 `f11c06ac…`) | No. The notes cover unlocks, XP, items and system changes, and say: "we're just covering return systems and system changes". |
| [Set 19 overview](https://teamfighttactics.leagueoflegends.com/en-us/news/media/tft-set-19-prismatic-tour-overview/) (sha256 `3dddff1a…`) | Traits and trait breakpoints only. It places Ahri in K/DA and Syndra in Beach Pop. |
| Data Dragon 16.23.1 `tft-champion.json` (bundled, sha256 `5e9aa4d7…`, identical to the live file) | ID, tier and cost only. |
| CommunityDragon 16.23 (live) and PBE 16.24 | No Set 19 unit data. The newest unit files are Set 18 (`da_18_*`). A search of both `files.exported.txt` indexes for `da_19`, `syndra19` and `19_ahri` found only cosmetic particle paths. The 19.1 notes mention "the transition to Unreal", which is consistent with the legacy extraction missing the new set. |

CommunityDragon also has a separate TFT Unreal export. Its public registry identifies champion assets in an earlier preview build. Riot published the Windows launch build separately. A comparison of the live and preview content indexes for revision `6056524` found matching client assets in all four indexes checked. The index hashes establish build provenance. The build-labelled cards supply the field values. [Launch manifest comparison](combat-19.1/launch-build.md) · [Syndra asset paths](combat-19.1/syndra-verification.md)

| Key | Source | Snapshot |
|---|---|---|
| wiki | League of Legends Wiki `Module:TFTUnitData/data`, [revision 4098926](https://wiki.leagueoflegends.com/en-us/Module:TFTUnitData/data?oldid=4098926) (2026-12-02 06:28 UTC) | raw sha256 `facd8577…`; extract `research/combat-19.1/wiki_unitdata_set19_extract.json` |
| opgg | [op.gg/tft/set/19](https://op.gg/tft/set/19), embedded champion records, retrieved 08:17 UTC | page sha256 `bf30334c…`; extract `research/combat-19.1/opgg_set19_extract.json` |
| client transcription | [TFT Ninja launch cards](https://tft.ninja/sets/19/units/ahri), Windows build `19.1.0.6056524` | [Disputed champs and source links](combat-19.1/conflict-verification.md) · [Syndra and star-level check](combat-19.1/syndra-verification.md) |

Mobalytics also has Set 19 champion pages. It answered with a Cloudflare bot challenge, which I did not try to bypass, so it was not used.

Across the 86 units that both sources list, 8 disagree on at least one value:
- attack speed: Ahri, Akali, Locke, Mel, Miss Fortune and Sona
- armor and magic resist: Akali
- starting or maximum mana: Akali, Alune and Aphelios
- range: Sona

The [launch-build recheck](combat-19.1/conflict-verification.md) gives values and sources for all eight names, including both Akali forms. Its table distinguishes the fields preserved in the historical wiki snapshot from those only listed as discrepant in the original audit.

The wiki also contradicts OP.GG on some ability values (for example, Annie's damage repeats her shield values). OP.GG publishes no attack damage for any unit. Single-source values therefore carry real risk.

## Units in the shipped matchups

| Unit (Riot ID) | HP | AD | AS | Armor/MR | Range | Mana | Role | Status |
|---|---|---|---|---|---|---|---|---|
| Ahri (`DA_19_Ahri`) | 850 | 30 | **0.80** | 40/40 | 4 | 0/30 | Magic Caster | AS from launch-build card, corroborated by OP.GG. The simulator retains the wiki's 0.85 for sensitivity. |
| Syndra (`DA_Syndra19`) | 650 | **30** | 0.75 | 35/35 | 4 | 0/30 | **Magic Caster** | One-star AD and role from the build-labelled card. See the Syndra verification. |
| Taric (`DA_Taric19`) | 700 | 65 | 0.65 | 40/40 | 1 | 30/90 | Magic Tank | AD, range and role are wiki-only; everything else agrees |
| Neeko (`DA_Neeko19`) | 500 | 30 | 0.7 | 25/25 | 4 | 0/40 | Magic Caster | AD and role are wiki-only; everything else agrees |
| Karthus (`DA_Karthus19`) | 550 | 30 | 0.75 | 30/30 | 4 | 10/50 | Magic Caster | AD and role are wiki-only; everything else agrees |

Both sources agree on the ability values at 1 and 2 stars:
- **Ahri:** 6 fox-fires at the start, +2 per cast, capped at 14; 28/42 per fox-fire; heart 235/350. OP.GG gives 3-star Ahri a gain of 4, the wiki a flat 2.
- **Taric:** shield 275/350 for 4 s.
- **Neeko:** 3 × 70/105.
- **Karthus:** 440/660/1000, recast at 70% on a kill.

## Syndra and the single-target matchup

The default matchup now runs. One-star Syndra starts with 30 AD and uses the Magic Caster mana rules. Her two-star AD is 45. Both the launch card and OP.GG give 350/525/850 primary damage and 110/165/265 bounce damage. How the game selects an enemy “behind” the first target is still unresolved. The shipped matchup has one enemy and therefore no secondary target. [Syndra evidence](combat-19.1/syndra-verification.md) · [Launch unit card](https://tft.ninja/sets/19/units/syndra)

## Global rules (`combatdata/set19_rules.json`)

| Rule | Value | Status and source |
|---|---|---|
| Star scaling | HP ×1.8, AD ×1.5 per star; ability values per star | Historical Riot: [9.24B](https://teamfighttactics.leagueoflegends.com/en-us/news/game-updates/teamfight-tactics-patch-9-24b-notes/) "3-Star scaling Health & Attack Damage … 1.8x"; [12.14](https://teamfighttactics.leagueoflegends.com/en-gb/news/game-updates/teamfight-tactics-patch-12-14-notes/) "Amount of Attack Damage per star level: 80% ⇒ 50%" |
| Mana per attack by role; caster regeneration | Tank 5, Fighter/Marksman/Assassin 10, Caster 7 + 2/s | Documented: [15.1 Roles Revamped](https://teamfighttactics.leagueoflegends.com/en-us/news/game-updates/teamfight-tactics-patch-15-1-notes-2025/); 16.1 changed only Assassin damage reduction |
| Tank mana from damage taken | Tanks only; 1% of pre-mitigation + 3% of post-mitigation (counted before shield absorption), capped at 42.5 per hit | Recorded per component, with the date each applies from, in [tank_mana_evidence.json](combat-19.1/tank_mana_evidence.json): Tank-only eligibility documented (15.1, 2025-07-29); 1% pre historical Riot ([11.9](https://teamfighttactics.leagueoflegends.com/en-us/news/game-updates/teamfight-tactics-patch-11-9-notes/), 2021-04-27: "1% pre-mitigation and 7% post-mitigation"); 3% post historical Riot (14.23, 2024-11-19, from 5%; the 7% → 5% step is unlocated); shield-absorbed damage counts historical Riot (14.15, 2024-07-30); the 42.5 cap and the 1 s lock community only ([TFT:Mana](https://wiki.leagueoflegends.com/en-us/TFT:Mana?oldid=4052922)). Riot 14.15 also says a unit cannot gain mana while its own self-shield holds; the engine does not implement that. A third-party Set 19 page (tftflow, Experimental "Mana Lock: Shield expires") agrees but was not fetched here and is not Riot confirmation. No 19.1 Riot source restates any of it (16.1, 17.1, 18.1 and 19.1 notes checked): all carry-forwards |
| Targeting | Nearest enemy; ties broken Tank > Fighter/Marksman/Caster/Specialist > Assassin | Documented (15.1). Any tie left after that is refused, not randomized |
| Resists | ×100/(100+resist) | Community ([TFT:Champion](https://wiki.leagueoflegends.com/en-us/TFT:Champion?oldid=4098333)) |
| Crits | 25% chance, basic attacks only; 140% damage | Community. The Set 19 page says 140%; TFT:Champion says "30% bonus" (130%), which is run as a sensitivity |
| Mana lock, overflow, mana on attack | 1 s with no mana after a cast; overflow carried up to one cast; mana granted on attack | Community (TFT:Mana) |
| Cast time | 0.5 s | Simulator assumption informed by the historical V9.15 wiki note. The engine uses one duration for cast lock and impact. It tests 0 s and 1 s as alternatives. |
| First attack timing, attack timer during a cast, instant projectiles, event order at equal times, 60 s time limit | See file | Assumptions |

## Approximations that could change the comparison

All sensitivity runs use 2,000 trials per arm, seed 19 and one change at a time. Results are in `examples/combat_ahri_upgrade_vs_*.txt`.

| Approximation | Tested? | Effect in the shipped matchups |
|---|---|---|
| Ahri attack speed 0.80 vs wiki 0.85 | Yes | Against Karthus 2-star, using 0.85 brings mean durations from 15.21/10.50 s to 14.66/10.21 s for the two arms. |
| Crit damage 140% vs 130% | Yes | No winner changes |
| Cast time 0.5 s (also used for Requiem) | Yes, 0 s and 1 s | See the fight durations and paired winner changes in each saved sensitivity table. |
| First attack after one interval vs immediately | Yes | See the immediate-attack row for each opponent. |
| No crits (deterministic reference) | Yes | Same winners |
| Tank damage-mana rules | Yes, experimental ([examples/tank_mana](../examples/tank_mana/report.md)) | On the Taric 3★ decision (seed 19, 20,000 k, both boards, launch and Dec 2; 80,000 matched fights per variant): the self-shield mana lock and dropping the 1% pre term each remove Taric's second shield and change the winner of 20,843 fights; discarding damage overflow changes 92; removing the cap changes none. Separately, no variant changes the coach's recommended plan in any of the 19 lobbies (38 lobby runs per re-run variant) |
| Caster regeneration continuous vs once per second | No | Shifts cast times by up to 1 s |
| Instant projectiles; attack timer kept through a cast; mana lock counted from the end of the cast | No | Shift event timing; untested |
| Event order at exactly equal times (ability resolution, then attacks; blue first) | No | Matters only for exact ties |
| Movement, traits, items | Out of scope | Refused: a board that needs movement, an unresolved tie or an active trait does not run |

## Recorded fights

We measured visible effect intervals in pre-test footage for Ahri, Neeko and Karthus. The original frames, timecodes and measurement bounds are recorded in the [timing audit](combat-19.1/timing-verification.md). The cropped video lacks a round clock and a readable continuous mana counter. The live per-unit cast locks, Requiem cast-start delay and caster mana tick schedule remain unresolved.
