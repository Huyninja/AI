# Four-unit combat v1: flexible formations, a second frontline and one trait

This note covers the opt-in four-versus-four path: `tft_set19/combat/flex.py`, `tft_set19/combat/experimental.py`, `tft_set19/four_unit.py`, `combatdata/set19_flex.json` and `combatdata/set19_units_experimental.json`. The legacy direct engine (`sim.py`), board model (`board.py`), lobby, 2v2 tournament and Belt replay don't load any of these files. Their fingerprinted sources are unchanged, and `test_legacy_sources_match_the_training_manifest` checks this.

All evidence comes from the simulator and its bundled records. Nothing here was fitted or tuned on win rates. The two boards were fixed for coverage before any result was looked at.

## What is implemented and what is supported

| Item | Implemented | Supported by bundled data |
|---|---|---|
| Movement and retargeting (`flex-v1`) | Yes. Occupied hexes, one-hex steps, BFS routing, waiting, retarget on death or when unreachable, a side-neutral initiative tiebreak, stable-id traces. | **Partly.** "Nearest enemy, role tiebreak" is documented. Step time (0.5 s), event order, occupancy, waiting and tie rules are **assumptions** with no bundled source. Each one is labelled in `set19_flex.json`. |
| Second frontline (Annie) | Yes, in `flex-v1-experimental` only. | **No.** Her stats match Taric's support level: hp, AS, armor, MR and mana agree across sources, while AD and range come from a single source. Her ability is blocked on three points. **Cone damage** conflicts: OP.GG gives 80/120/180 and the wiki repeats the shield values 325/375/525. **Cone shape** is missing. **Burn/Wound** are missing (not applied). The supported unit file (`set19_units.json`) has one tank, Taric; the other four units are casters. Annie is the only second frontline that was audited. So **no supported second frontline exists yet**. The supported roster stays Taric, Ahri, Karthus and Neeko. |
| Trait effect (Arcanist 2) | Yes, in `flex-v1-experimental`. `flex-v1-experimental-arcanist-off` is the matched control. | **Partly.** The breakpoint (2) is documented. The magnitude (+20 AP) is **experimental**: no bundled record states any trait effect. Recipients, timing and stacking are assumptions. |
| Unsupported active traits | Refused by name (`NotModeled: unsupported active traits: …`). Examples: Juggernaut for Taric + Annie; K/DA for Ahri 2★ + Neeko. A trait with no breakpoint record is refused on 2+ distinct champions. | Ionic Spark (Annie) has no breakpoint record. A single Ionic Spark unit is allowed (assumption). No second Ionic Spark champion is bundled, so the refusal path for this trait is only exercised through the generic rule. |

## Rules (flex-v1)

- **Grid.** Global 8×7 hexes with odd rows offset right. Blue holds rows 0–3 and red rows 4–7. Red's local coordinates are the 180° rotation of blue's, so mirrored boards are exact mirrors.
- **Step.** A unit moves one adjacent free hex per step, along a shortest free path to any free hex within range of its target. A step lasts 0.5 s. At step start the unit reserves the destination; it frees its origin on arrival. Step ties go first to the step nearer the target, then to an initiative draw.
- **Target.** Nearest by hex distance, then role (Tank first, Assassin last), then an initiative draw among the tied units sorted by stable id. A unit keeps its target until the target dies. If no free path reaches the target, the unit switches to the nearest reachable enemy (reason `unreachable`). If none is reachable, it waits.
- **Waiting.** A blocked unit retries only when occupancy changes (an arrival or a death). If every unit is waiting, the fight ends as `stalemate` (unresolved). A guard raises after 10,000 events at one instant, so a zero-time loop can't run on silently.
- **Simultaneous events.** Order by time, then kind (impact / cast end / arrival, then cast start, then attack, then step), then a per-fight initiative permutation.
- **Randomness.** Initiative uses `sha256("tft-set19-flex-initiative|seed|trial")`. Crit streams keep the legacy keys (side and starting hex), so the two are independent. A test checks that changing initiative leaves the crit draws unchanged.
- **Spells.** A targeted spell starts only when its target is in range. A self-cast spell (Taric) starts anywhere.
- **Board allowance** (assumption, shared by both comps):
  - 4 units at level 4
  - stars 1–2, with at most two 2★ units
  - at most one Belt (belt-v3, +150 HP)
  - unit gold ≤ 17, where unit gold = cost × 3^(star−1)

## Arcanist effect (experimental)

| Aspect | Value | Status |
|---|---|---|
| Counting | Unique champions on the side. A duplicate counts once. | documented, same rule as the legacy refusal |
| Breakpoint | 2 | documented (`traits.first_breakpoint`) |
| Recipients | Every fielded Arcanist on that side, duplicates included | assumption |
| Magnitude | +20 Ability Power | experimental: no bundled source |
| Timing | Once at combat start, before the first event | assumption |
| Stacking | Applied once per unit; only the first breakpoint exists | assumption |

## Hashes

| Object | SHA-256 |
|---|---|
| profile `flex-v1` | `09fabf3ec9eb0ebf7b63ecaa2fd66d96cc9bec8e9d4441ef278e303d0ef7eb8d` |
| profile `flex-v1-experimental` | `d7f2b4702d663d73492d5fa13f2d61b70e6d3731d3d94fe1bff56f740f440649` |
| profile `flex-v1-experimental-arcanist-off` | `295eba896d2e62f65354a9cfbb2cc526ea58005a6cb10aa9c2f5309c532d7cc7` |
| board `taric_front` | `b4aa343fd682ec5b40a9bd5fea95d8fd4a66ef89efcb60cac4435baaf3eb5387` |
| board `annie_front` | `0d3502debd31e82d525b3111f1314f62b9aa97e145804df25a5de20828fc91f5` |

A profile hash covers the profile entry plus the LF-normalised unit files and engine sources it loads.

## Results (seeds 940000–940063, both orientations)

See `examples/four_unit/comps_report.md` for the full tables. Counts are the challenger's W/L/D/U.

| Comparison | On blue | On red |
|---|---|---|
| annie_front vs taric_front | 64/0/0/0 | 64/0/0/0 |
| Units only: Annie units vs Taric units in the same formation, Arcanist off | 64/0/0/0 | 64/0/0/0 |
| Trait only: annie_front with Arcanist vs without | 61/3/0/0 | 62/2/0/0 |
| Formation only: Annie units in the annie formation vs the taric formation | 13/51/0/0 | 14/50/0/0 |
| Formation only: Taric units in the taric formation vs the annie formation | 1/63/0/0 | 3/61/0/0 |

Mirrored self-matches (blue/red): taric_front 35/29 and annie_front 31/33. Neither side reaches 48/64.

Reading: the pair result is decided by the units. Annie's shield and the disputed cone damage outweigh Taric under these values, so a supported claim can't be made from it. Arcanist adds a large edge on top. Each board's own formation is worse for it than the other board's formation, so the formation effect runs against the unit effect. None of this is a recommendation; picking a comp is left to Codex.

## Commands

```sh
python -m tft_set19.four_unit mechanics          # checkpoint-1 fixtures, side swap, checks
python -m tft_set19.four_unit comps              # boards, trait replay, 128-fight smoke run, annotated fight
python -m tft_set19.four_unit fight examples/four_unit/boards/taric_front.json \
    examples/four_unit/boards/annie_front.json --seed 940000 --profile flex-v1-experimental --comp --trace
python -m pytest -q tests/test_four_unit.py
```

Python API for other boards: `four_unit.comp_fight(blue_doc, red_doc, seed=…, profile_name=…, trace=False)`. It returns `outcome` (blue/red/draw/unresolved), `end_reason`, `duration`, the hashes and, on request, the trace. `four_unit.comp(doc, profile)` validates a board against the allowance and returns its spend, Belt holders, coordinates and active traits.

## Open assumptions to resolve before any claim

1. Movement speed and step timing. No bundled value exists.
2. Annie's cone damage (80/120/180 vs 325/375/525), the cone shape, and the semantics of Burn and Wound.
3. Every trait magnitude. The Arcanist +20 AP is a placeholder that shows the mechanism only.
4. Event ordering and target-tie rules beyond "nearest, then role".
5. The board allowance: level 4, a 17-gold ceiling, at most two 2★ units, one Belt.
