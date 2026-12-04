"""Regenerate combatdata/set19_traits_v2.json from the trait register in the 2026-12-03 handoff (run from tft-set19/).

Identity comes from research/riot-16.23.1/tft-trait.json; the script asserts every pinned id is covered and that the
bundled first breakpoints agree. Mechanics text is copied from the register (build 19.1.0.6056524 transcriptions)."""
import json
R = "https://tft.ninja/sets/19/"
# id: (breakpoints or None, counts, record path, evidence, gaps)
T = {
"DA_Akali_TrueDamage19_UniqueTrait": (None, "units", "traits/freestyle", "Akali A-side passive produces gold; B-side restores player HP.", ["gold payout", "player HP payout"]),
"DA_Alistar19_UniqueTrait": (None, "units", "traits/country", "At combat start the strongest Alistar gains 15% Durability if bonus HP exceeds 450.", ["boundary at exactly 450 vs 451 untested"]),
"DA_Amumu19_UniqueTrait": (None, "units", "traits/emo", "An isolated Amumu gains 25/40/55 armor and MR by star.", ["isolation test timing (combat start adjacency)"]),
"DA_Arcanist19": ([2, 4, 6], "units", "traits/arcanist", "Team/member AP at 2/4/6: 12/25%, 18/50%, 30/75%; member value is the listed total.", ["additive vs multiplicative formula at non-100 AP", "mixed-source stacking"]),
"DA_BaronNashor19_UniqueTrait": (None, "units", "traits/one-monster-band", "Baron costs two fielding slots, is Unstoppable, steals 5/5/30% of AD, AP, AS and crit chance after his first cast.", ["steal targets and duration"]),
"DA_Bodyguard19": ([2, 4, 6], "units", "traits/bodyguard", "While a Bodyguard lives the team gains 15 armor/MR; rows 2/4/6 list 22/55/105 for Bodyguards.", ["whether member values replace or stack with the base"]),
"DA_Choreographer19": ([2, 3, 4, 5], "units", "traits/choreographer", "Pinned rows: front shield 150/225/375/550 or back-row amp 6/9/13/18%; double for members.", ["unpinned tactics table differs at higher tiers (conflict)", "front/back row definition", "shield duration"]),
"DA_Collab19": ([3, 5], "units", "traits/collab", "Inspiration after 8 damage events gives 12% AD/AP at 3 or 22% at 5; 7 inspirations award copies.", ["partner selection", "copy award", "eligible roster per game"]),
"DA_DemonVision19": ([3, 4, 5, 7], "units", "traits/rock", "3: summon the Idol; 4: heal it for 10% of Rock damage; 5: line blast; 7: two bolts per 3 s at 18% repeated damage.", ["Idol stats", "sampling", "blast coefficients"]),
"DA_DrMundo19_UniqueTrait": (None, "units", "traits/record-mogul", "One contract initially and every 4 rounds; holder gains 5% amp; holder kills grant Mundo 25 lasting HP; bench or sale returns the contract.", ["contract assignment choice"]),
"DA_EDM19": ([2], "units", "traits/edm", "Tier 2 changes member spells (Jax, Vi variants); no global coefficient.", ["per-unit spell variants", "higher tiers"]),
"DA_Encore19": ([2, 4], "units", "units/neeko", "Tiers 2 and 4 add a spell projectile at 25% and 50% effectiveness.", ["which projectile effects repeat, spell by spell"]),
"DA_Frontman19": ([2, 4, 6], "units", "traits/frontman", "Team +100 HP; member HP before/after first cast at 2/4/6: 15->25%, 22->40%, 35->60%.", ["interaction with flat HP"]),
"DA_Garen19_UniqueTrait": (None, "units", "traits/synthwave", "At 35% HP Garen shields for 6 s, amount 50% of healing and shielding received so far that combat.", []),
"DA_GlitterBomb19": ([2, 3, 4, 5], "units", "traits/hyperpop", "HP 100/150/200/350 and AS 10/15/20/33%; base Hype 3/6/12/40 by stars plus 1 per takedown; tiers 3/4/5 multiply by 1.5/2.5/3.", ["Hype reward table"]),
"DA_Gwen19_UniqueTrait": (None, "units", "traits/melodic-heart", "Strongest Gwen gets 12 s of protection from attack targeting; allies in her Mist get 10% Durability.", ["Mist radius"]),
"DA_Heartsteel19": ([1, 3, 5, 7], "units", "traits/heartsteel", "Per-member bonuses at 1 (Sett 75 HP, Kayn 7% AD, Ezreal 10% crit, K'Sante 8 armor/MR, Alune 7% AP, Yone 5% omnivamp, Aphelios 6% AS); emblem 3% Durability; Sona 5% healing/shielding; bias choices at 3/5; at 7 members gain another 120% of active bonuses.", ["quest effect record", "bias choice semantics"]),
"DA_Heavenscale19": ([2, 3, 4], "units", "units/wukong", "2: per player level 2% AD/AP and 2 armor/MR; 3: +2% HP per level; 4: choose a scroll.", ["both scroll effects"]),
"DA_Hitmaker19": ([2, 4], "units", "traits/hitmaker", "Members have 12% AD; at 2/4 designate 1/2 most-itemized Big Shots with 20/40% AD.", ["ties for most-itemized", "base/member stacking"]),
"DA_Illbeats19": ([2, 3, 4], "units", "units/illaoi", "Assign 10/15/18 Decibels, team gets 50% of the mix, mix amplified 65% at 4.", ["per-slider stat coefficients"]),
"DA_IonicSpark19": ([3, 5, 7], "units", "traits/ionic-spark", "Ten natural members (Riot): Elise, Yunara, Annie, Lux, Briar, Tibbers, Aurora, Jinx, Shyvana, Gwen. Bonus HP 100/225/400; gifts every 4 s; 3: letter heals 2% HP and grants 7% AS; 5: 22% AD or AP; 7: gold and a consumable every second player combat. Prismatic 10 is quest-gated.", ["first gift time", "recipient selection", "refresh/stacking", "reward tables", "count/quest interaction at 10", "prismatic effect"]),
"DA_Janna19_UniqueTrait": (None, "units", "traits/windblessed", "Strongest Janna's opening tornado knocks enemies up for 1.25/1.75/99 s by star.", ["tornado path and width"]),
"DA_Jazz19": ([2, 3, 4], "units", "units/lucian", "Pinned table: HP/amp per active nonunique trait at 2/3/4: 1/1%, 1.5/1.5%, 2/1.75%.", ["unpinned tactics table differs (conflict); resolve version before strict use"]),
"DA_Juggernaut19": ([2, 4, 6], "units", "traits/juggernaut", "Durability 18-25%, 28-35%, 35-48%, increasing with missing HP.", ["interpolation curve", "HP sampling before or after the hit"]),
"DA_KDA19": ([3, 5, 7, 10, 13, 15, 21], "star_levels", "traits/k-da", "Songs at start and 8 s. 3: -10% mana cost; 5: 12% HP shield 8 s; 7: decaying 45% AS over 8 s; 10: +25% to earlier effects; 13: 0.8 s stun; 15 (pinned): 8% max-HP magic damage over 8 s; 21: 4-star ascension.", ["prismatic eligibility", "15-star conflict with the unpinned table"]),
"DA_Malzahar19_UniqueTrait": (None, "units", "traits/composer", "Five instrument rarities; each instrument grants the team 3% AP (doubled for Malzahar); all five plus 60,000 damage unlock Baron.", ["instrument shop odds"]),
"DA_Manager19": ([2, 3, 4], "units", "traits/manager", "Spotlight holder gains effects at start and every 5 s: 2: 6% AD/AP; 3: also 8 mana; 4: also drops 1 gold.", ["persistence across rounds"]),
"DA_MissFortune19_UniqueTrait": (None, "units", "traits/8-bit", "Miss Fortune contributes triple to the damage score; rewards trigger on exceeding high scores.", ["score thresholds", "reward contents"]),
"DA_Mosher19": ([2, 4, 6], "units", "traits/slayer", "AS 20/35/55% and omnivamp 8/10/12%; missing HP improves the bonus up to 100%.", ["which part scales", "curve"]),
"DA_MysticInstrument19": (None, "inventory", "units/malzahar", "Inventory-only instrument collection linked to Composer and Baron; five instruments; not fieldable champions.", ["per-instrument shop and reward data"]),
"DA_Nidalee19_UniqueTrait": (None, "units", "traits/mariachi", "Nidalee uses Cougar at cast above 75% HP; below 50% she retreats and returns to Human.", ["form-specific abilities", "retreat geometry"]),
"DA_Nunu19_UniqueTrait": (None, "units", "traits/disco", "Team heals 0.8% max HP per second; after 6 casts Disco Fever grants 125% team AS.", ["whose casts count", "buff duration"]),
"DA_OceanSong19": ([3, 5, 7], "units", "units/taric", "Adjacent empowered allies recover 2% HP every 3 s; tier 3/5 gives 1/2 instruments; empowered members gain AS and mana.", ["coefficients omitted on the pinned card", "tier-7 schedule (cross-check table: 25/45% AS, 5/9 mana, 10 s breeze 20% HP and 30 mana; conflict)"]),
"DA_Pentakill19": ([3, 5, 7], "units", "traits/pentakill", "Member AD/AP 15/30/35%; execute up to 2/3/4 enemies below 10% HP; at 7 the first death summons the Iron Maiden.", ["minion and quest variant stats"]),
"DA_Prodigy19": ([2, 3, 4, 5], "units", "traits/prodigy", "Team 1 mana regen; members 2/3/5/6; at 5 the lowest-HP ally heals for 10% of Prodigy spell damage.", ["ties for lowest HP", "tick cadence"]),
"DA_Rakan19_UniqueTrait": (None, "units", "traits/boy-band", "Rakan has 2/2/9 clones by star, each 50% of his max HP and 30% damage, copying enumerated item categories.", ["board capacity for clones", "copied effects"]),
"DA_Rell19_UniqueTrait": (None, "units", "traits/beat-master", "At 50% HP Rell mounts and heals fully over 1.5 s; max mana -45; every third mounted attack deals 70/105/500% of armor+MR as line magic damage.", ["line geometry"]),
"DA_Renegade19": ([2, 3, 4, 5], "units", "traits/renegade", "Crit chance/damage 15/12%, 20/16%, 25/20%, 35/22%; grants Precision; card also lists 10% Durability.", ["tiers the Durability applies to"]),
"DA_RnB19": ([1, 2], "units", "units/rell", "1: team takes 6% less ability damage; 2: 70% of strongest Mel's incoming damage redirected to strongest Rell, Rell heals for 25% of Mel's damage.", []),
"DA_Seraphine19_IndieTrait": (None, "progression", "units/seraphine", "After combat give a random champion; one 3-star moves Seraphine to Rising Star.", ["selection distribution", "subscriber reward amounts"]),
"DA_Seraphine19_RisingStarTrait": (None, "progression", "units/seraphine", "State after the first qualifying 3-star; ability upgrade and subscriber payout.", ["phase coefficients", "payout table"]),
"DA_Seraphine19_SuperstarTrait": (None, "progression", "units/seraphine", "Reached after four qualifying 3-star upgrades.", ["state-specific spell and reward amounts", "duplicate-upgrade accounting"]),
"DA_Sona19_UniqueTrait": (None, "units", "traits/producer", "Sona selects a featured band and converts bonus AD/AS to AP.", ["conversion ratios ('all' is not a proven 1:1)"]),
"DA_Swiftstriker19": ([2, 3, 4, 5], "units", "traits/swiftstriker", "Team +10% AS; members 5/8/15/22% per stack at 2/3/4/5; one stack per 2 s, max five.", ["first stack time"]),
"DA_Teemo19_UniqueTrait": (None, "units", "traits/hype-man", "Each 2,500 damage dealt or taken by a Hyperpop unit stores one extra Hype.", ["separate counters and threshold crossings"]),
"DA_Trickshot19": ([2, 3, 4], "units", "traits/trickshot", "Pinned rows: 1/1/2 bounces at 22/30/30% of preceding damage.", ["unpinned table gives 33% in the latter rows (conflict)", "bounce targeting"]),
"DA_TrueDamage19": ([3, 5], "units", "traits/true-damage", "Every 4 rounds cash out or continue. A-side 3/5: 18/30% bonus true damage, 2/4 Bling per kill, 15/20 per win; another '5' row says 67%, 10, 30. B-side 3: 20 + 4 per consecutive loss, -20% Bling after a win; 5: 2 player HP and 2 XP per round.", ["which '5' row applies", "quest payouts"]),
"DA_TwistedFate19_UniqueTrait": (None, "units", "traits/tango", "Nearest ally partners Twisted Fate; both gain 15% AS; damage applies 1% Burn and 33% Wound for 3 s.", ["partner tie-break"]),
"DA_Virtuosos19": ([2, 4, 6], "units", "traits/classical", "Start at 8/20/35% amp; Captivation +1% per 6 s; 2: captivated enemies deal 10% less; 4: roses heal 10%; 6: 15% chance to acquire a dead enemy.", ["member-specific Captivation"]),
"DA_Zeri19_UniqueTrait": (None, "units", "traits/goth", "On strongest Zeri's first damage to each enemy, bats steal 8% AD from it.", ["per-enemy once-per-combat tracking"]),
}
names = json.load(open("research/riot-16.23.1/tft-trait.json"))["data"]
assert set(names) == set(T), set(names) ^ set(T)
first = json.load(open("combatdata/set19_units.json"))["traits"]["first_breakpoint"]
MEMBERS = {"DA_IonicSpark19": ["DA_Elise19", "DA_Yunara19", "DA_Annie19", "DA_Lux19", "DA_Briar19", "DA_Tibbers19", "DA_Aurora19", "DA_Jinx19", "DA_Shyvana19", "DA_Gwen19"]}  # Riot set overview (natural members)
IMPL = {"DA_Arcanist19": "flex-v2: tiered team/member AP (build_transcription), additive formula (assumption)",
        "DA_Juggernaut19": "flex-v2: Durability endpoints (build_transcription); linear missing-HP curve and pre-hit sampling (assumptions)",
        "DA_IonicSpark19": "flex-v2: thresholds registered; any active tier raises a named unsupported-effect error"}
out = {"schema": "tft-set19-traits/v2", "patch": "19.1", "build_label": "19.1.0.6056524 (community build transcriptions; some cards carry a PBE footer)",
       "identity_source": "research/riot-16.23.1/tft-trait.json (Data Dragon 16.23.1, Standard19: 50 trait ids)",
       "evidence_file": "research/evidence/set19_evidence_2026-12-03.json",
       "note": "Identity for all 50 ids comes from the pinned export. Mechanics are build transcriptions; 'gaps' lists what is still missing. A trait whose effect is not implemented is refused by name when active. Never average conflicting values.",
       "status_legend": {"identity_only": "known id and name; no executable effect", "implemented_experimental": "an executable effect in a flex-v2 experimental profile", "registered_inactive_only": "thresholds known; inactive counts are accepted, any active tier is refused by name"},
       "traits": {}}
for tid in names:
    bp, counts, rec, ev, gaps = T[tid]
    nm = names[tid]["name"]
    kind = "unique" if tid.endswith("_UniqueTrait") else ("progression" if counts == "progression" else "inventory" if counts == "inventory" else "standard")
    if kind == "unique":
        bp = [1]
    old = first.get(nm)
    if old and bp:
        assert old["value"] == bp[0], (nm, old, bp)
    status = "implemented_experimental" if tid in ("DA_Arcanist19", "DA_Juggernaut19") else "registered_inactive_only" if tid == "DA_IonicSpark19" else "identity_only"
    e = {"name": nm, "kind": kind, "breakpoints": bp, "counts": counts if counts in ("units", "star_levels") else None,
         "breakpoint_status": "build_transcription" if bp and kind != "unique" else ("unique trait: active at 1 (assumption from the _UniqueTrait id)" if kind == "unique" else "missing"),
         "members_known": MEMBERS.get(tid), "record": R + rec, "evidence": ev, "gaps": gaps, "status": status}
    if tid in IMPL:
        e["implementation"] = IMPL[tid]
    if tid == "DA_IonicSpark19":
        e["prismatic"] = {"count": 10, "quest_gated": True, "status": "build_transcription",
                          "activation": "a completed Prismatic Quest (Riot); the count requirement is unresolved"}
    out["traits"][tid] = e
json.dump(out, open("combatdata/set19_traits_v2.json", "w"), indent=1, ensure_ascii=False)
open("combatdata/set19_traits_v2.json", "a").write("\n")
print(len(out["traits"]))
