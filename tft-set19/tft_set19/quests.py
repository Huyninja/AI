"""End-to-end quest models. Milestone 1 supports exactly one: Tibbers.

Riot's unlock record for ``DA_Tibbers19`` reads "2-star Annie holding 1 item."
with ``requiresPostCombatUnlock`` and ``fieldInCombat`` both true. So:

* the condition is checked only after a combat (never during planning), and
* only units that were on the board for that combat count; a benched Annie
  leaves the quest pending.

Interpretation (declared assumption): "2-star" means star level >= 2 and
"holding 1 item" means at least one item.

Every other unlock is accepted as already-resolved scenario input
(``player.unlocked``, ``pending_guarantees`` or a phase's ``resolved_unlocks``).
"""

from __future__ import annotations

from typing import Callable, Hashable, Iterable

ANNIE = "DA_Annie19"
TIBBERS = "DA_Tibbers19"

# condition(units, annie_key) -> bool ; units are [champion, star, location, items]
QuestCondition = Callable[[Iterable[list], Hashable], bool]


def tibbers_condition(units: Iterable[list], annie: Hashable, field_in_combat: bool = True) -> bool:
    for champ, star, loc, items in units:
        if champ == annie and star >= 2 and items >= 1 and (loc == "board" or not field_in_combat):
            return True
    return False


SUPPORTED_QUESTS: dict[str, dict] = {
    TIBBERS: {
        "subject": ANNIE,
        "condition": tibbers_condition,
        "interpretation": "Annie at star >= 2 holding >= 1 item, fielded during a combat; fires after that combat.",
        "expect_post_combat": True,
        "expect_field_in_combat": True,
    },
}


def check_quest_data(ruleset) -> list[str]:
    """Confirm the snapshot flags still match the quest model (detects data drift)."""
    problems = []
    for cid, spec in SUPPORTED_QUESTS.items():
        champ = ruleset.champions.get(cid)
        if champ is None:
            continue  # not part of this ruleset (e.g. a synthetic test ruleset)
        if champ.unlock is None:
            problems.append(f"{cid} has no unlock record in the snapshot")
            continue
        if champ.unlock.requires_post_combat_unlock != spec["expect_post_combat"]:
            problems.append(f"{cid}: requiresPostCombatUnlock changed in the snapshot")
        if champ.unlock.field_in_combat != spec["expect_field_in_combat"]:
            problems.append(f"{cid}: fieldInCombat changed in the snapshot")
        if spec["subject"] not in ruleset.champions:
            problems.append(f"{cid}: quest subject {spec['subject']} missing from the snapshot")
    return problems
