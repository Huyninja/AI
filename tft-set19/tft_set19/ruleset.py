"""Load and validate one versioned ruleset (Riot Data Dragon snapshot + numeric rules).

Champions are keyed by Riot ID. Shop tier, purchase price and unlock
requirements are stored as separate fields: the seven-gold champions use
tier-5 odds but cost 7, and the two Akalis share a display name but not an ID.

Every numeric rule carries its source and an evidence status:

* ``documented``               stated in the bundled 19.1 research / Riot notes
* ``historical_carry_forward`` from an earlier Riot table, not restated for 19.1
* ``assumption``               simulator convention, not verified for 19.1
* ``scenario_override``        replaced by a scenario's ``mechanics_overrides``
"""

from __future__ import annotations

import copy
import hashlib
import json
from dataclasses import dataclass, field
from fractions import Fraction
from pathlib import Path
from typing import Any

EVIDENCE_STATUSES = (
    "documented",
    "historical_carry_forward",
    "assumption",
    "scenario_override",
)
TIERS = (1, 2, 3, 4, 5)
DEFAULT_MANIFEST = Path(__file__).resolve().parent.parent / "rulesets" / "set19_patch19_1.json"


class RulesetError(ValueError):
    """The ruleset or its snapshot files failed validation."""


@dataclass(frozen=True)
class UnlockCondition:
    name: str
    description: str
    required_value: int


@dataclass(frozen=True)
class UnlockRequirement:
    required_player_level: int
    requires_post_combat_unlock: bool
    field_in_combat: bool
    conditions: tuple[UnlockCondition, ...]


@dataclass(frozen=True)
class Champion:
    id: str
    name: str
    shop_tier: int
    price: int
    unlock: UnlockRequirement | None

    @property
    def is_unlockable(self) -> bool:
        return self.unlock is not None


@dataclass(frozen=True)
class Rule:
    key: str
    value: Any
    status: str
    source: str
    note: str = ""


@dataclass
class Ruleset:
    name: str
    patch: str
    data_version: str
    champions: dict[str, Champion]
    shop_odds: dict[int, tuple[int, ...]]  # level -> percent for tiers 1..5
    rules: dict[str, Rule]
    snapshot_sha256: dict[str, str] = field(default_factory=dict)
    manifest_path: Path | None = None
    checks: list[str] = field(default_factory=list)

    # ---- rule access -------------------------------------------------
    def rule(self, key: str) -> Rule:
        try:
            return self.rules[key]
        except KeyError:
            raise RulesetError(f"rule {key!r} is not defined in ruleset {self.name}") from None

    def value(self, key: str) -> Any:
        return self.rule(key).value

    def has_rule(self, key: str) -> bool:
        return key in self.rules

    def bag_size_for_tier(self, tier: int) -> int:
        return int(self.value(f"bag_size.tier_{tier}"))

    def bag_size(self, champion_id: str) -> int:
        champ = self.champions[champion_id]
        # Unlockables have as many copies as a regular champion of their tier.
        return self.bag_size_for_tier(champ.shop_tier)

    def xp_to_next(self, level: int) -> int | None:
        key = f"xp_to_next_level.{level}"
        return int(self.rules[key].value) if key in self.rules else None

    @property
    def levels(self) -> tuple[int, ...]:
        return tuple(sorted(self.shop_odds))

    @property
    def max_level(self) -> int:
        return max(self.shop_odds)

    def natural_ids(self, tier: int | None = None) -> list[str]:
        return [
            c.id
            for c in self.champions.values()
            if not c.is_unlockable and (tier is None or c.shop_tier == tier)
        ]

    def unlockable_ids(self) -> list[str]:
        return [c.id for c in self.champions.values() if c.is_unlockable]

    # ---- overrides ---------------------------------------------------
    def with_overrides(self, overrides: dict[str, Any] | None, label: str = "scenario") -> "Ruleset":
        """Return a copy whose listed rules are replaced and marked ``scenario_override``."""
        if not overrides:
            return self
        new = copy.copy(self)
        new.rules = dict(self.rules)
        for key, raw in _flatten_overrides(overrides).items():
            if isinstance(raw, dict) and "value" in raw:
                value, note = raw["value"], raw.get("note", "")
            else:
                value, note = raw, ""
            old = self.rules.get(key)
            prev = f"replaces {old.value!r} ({old.status})" if old else "new rule"
            new.rules[key] = Rule(
                key=key,
                value=value,
                status="scenario_override",
                source=f"{label} mechanics_overrides",
                note="; ".join(x for x in (note, prev) if x),
            )
        _validate_rule_values(new)
        return new

    def overrides(self) -> list[Rule]:
        return [r for r in self.rules.values() if r.status == "scenario_override"]


def _flatten_overrides(overrides: dict[str, Any]) -> dict[str, Any]:
    flat: dict[str, Any] = {}
    for key, val in overrides.items():
        if key == "xp_to_next_level" and isinstance(val, dict) and "value" not in val:
            for lvl, v in val.items():
                flat[f"xp_to_next_level.{int(lvl)}"] = v
        elif key == "bag_size" and isinstance(val, dict) and "value" not in val:
            for tier, v in val.items():
                t = str(tier).replace("tier_", "")
                flat[f"bag_size.tier_{int(t)}"] = v
        else:
            flat[key] = val
    return flat


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _parse_rule_value(key: str, value: Any) -> Any:
    if key == "pass_decay_floor":
        return Fraction(str(value))
    return value


def load_ruleset(manifest_path: str | Path | None = None, *, verify_hashes: bool = True) -> Ruleset:
    """Load the manifest, the three Riot snapshots it names, and validate everything."""
    path = Path(manifest_path) if manifest_path else DEFAULT_MANIFEST
    path = path.resolve()
    manifest = json.loads(path.read_text(encoding="utf-8"))
    data_dir = (path.parent / manifest["data_dir"]).resolve()

    files = manifest["files"]
    loaded: dict[str, Any] = {}
    hashes: dict[str, str] = {}
    for role in ("champions", "unlockables", "shop_odds"):
        spec = files[role]
        fpath = data_dir / spec["file"]
        if not fpath.exists():
            raise RulesetError(
                f"snapshot {fpath} is missing. Fetch {spec.get('url', spec['file'])} into {data_dir}."
            )
        digest = _sha256(fpath)
        hashes[spec["file"]] = digest
        if verify_hashes and spec.get("sha256") and digest != spec["sha256"]:
            raise RulesetError(
                f"snapshot {fpath.name} sha256 {digest} does not match the manifest {spec['sha256']}"
            )
        loaded[role] = json.loads(fpath.read_text(encoding="utf-8"))

    rs = build_ruleset(
        name=manifest["name"],
        patch=manifest["patch"],
        data_version=manifest["data_version"],
        champion_json=loaded["champions"],
        unlock_json=loaded["unlockables"],
        shop_json=loaded["shop_odds"],
        rules_json=manifest["rules"],
    )
    rs.snapshot_sha256 = hashes
    rs.manifest_path = path
    rs.checks = validate_ruleset(rs, manifest.get("expected", {}))
    return rs


def build_ruleset(
    *,
    name: str,
    patch: str,
    data_version: str,
    champion_json: dict,
    unlock_json: dict,
    shop_json: dict,
    rules_json: dict,
) -> Ruleset:
    for doc, kind in ((champion_json, "champion"), (unlock_json, "unlockable"), (shop_json, "shop odds")):
        ver = doc.get("version")
        if ver != data_version:
            raise RulesetError(f"{kind} snapshot reports version {ver!r}, expected {data_version!r}")

    unlocks: dict[str, UnlockRequirement] = {}
    for cid, rec in unlock_json["data"].items():
        unlocks[cid] = UnlockRequirement(
            required_player_level=int(rec["requiredPlayerLevel"]),
            requires_post_combat_unlock=bool(rec["requiresPostCombatUnlock"]),
            field_in_combat=bool(rec["fieldInCombat"]),
            conditions=tuple(
                UnlockCondition(c["name"], c["description"], int(c["requiredValue"]))
                for c in rec["conditions"]
            ),
        )

    champions: dict[str, Champion] = {}
    for key, rec in champion_json["data"].items():
        cid = rec["id"]
        if cid != key:
            raise RulesetError(f"champion key {key!r} does not match its id {cid!r}")
        if cid in champions:
            raise RulesetError(f"duplicate champion id {cid!r}")
        champions[cid] = Champion(
            id=cid,
            name=rec["name"],
            shop_tier=int(rec["tier"]),
            price=int(rec["cost"]),
            unlock=unlocks.get(cid),
        )
    unmatched = sorted(set(unlocks) - set(champions))
    if unmatched:
        raise RulesetError(f"unlock records without a matching champion id: {unmatched}")

    shop_odds: dict[int, tuple[int, ...]] = {}
    for row in shop_json["data"]["Shop"]:
        level = int(row["level"])
        if level in shop_odds:
            raise RulesetError(f"duplicate shop odds row for level {level}")
        by_tier = {int(x["cost"]): int(x["rate"]) for x in row["dropRatesByTier"]}
        if sorted(by_tier) != list(TIERS):
            raise RulesetError(f"level {level} odds do not cover tiers 1-5: {sorted(by_tier)}")
        shop_odds[level] = tuple(by_tier[t] for t in TIERS)

    rules: dict[str, Rule] = {}
    for key, spec in rules_json.items():
        rules[key] = Rule(
            key=key,
            value=_parse_rule_value(key, spec["value"]),
            status=spec["status"],
            source=spec.get("source", ""),
            note=spec.get("note", ""),
        )
    rs = Ruleset(
        name=name,
        patch=patch,
        data_version=data_version,
        champions=champions,
        shop_odds=shop_odds,
        rules=rules,
    )
    _validate_rule_values(rs)
    return rs


def _validate_rule_values(rs: Ruleset) -> None:
    for rule in rs.rules.values():
        if rule.status not in EVIDENCE_STATUSES:
            raise RulesetError(f"rule {rule.key} has unknown evidence status {rule.status!r}")
    for t in TIERS:
        v = rs.value(f"bag_size.tier_{t}")
        if not isinstance(v, int) or v <= 0:
            raise RulesetError(f"bag_size.tier_{t} must be a positive integer, got {v!r}")
    for key in ("shop_slots", "xp_purchase_amount"):
        v = rs.value(key)
        if not isinstance(v, int) or v <= 0:
            raise RulesetError(f"{key} must be a positive integer, got {v!r}")
    for key in ("refresh_cost", "xp_purchase_cost"):
        v = rs.value(key)
        if not isinstance(v, int) or v < 0:
            raise RulesetError(f"{key} must be a non-negative integer, got {v!r}")
    for key, rule in rs.rules.items():
        if key.startswith("xp_to_next_level."):
            if not isinstance(rule.value, int) or rule.value <= 0:
                raise RulesetError(f"{key} must be a positive integer, got {rule.value!r}")
    if rs.value("refresh_release_order") not in ("release_then_draw", "draw_then_release"):
        raise RulesetError("refresh_release_order must be release_then_draw or draw_then_release")
    if rs.value("guarantee_slot") != "rightmost":
        raise RulesetError("only guarantee_slot = 'rightmost' is supported")


def validate_ruleset(rs: Ruleset, expected: dict[str, Any]) -> list[str]:
    """Check the joined snapshot against the expectations in the manifest.

    Returns human-readable descriptions of the checks that passed; raises
    ``RulesetError`` listing every failure.
    """
    ok: list[str] = []
    errors: list[str] = []

    def check(cond: bool, good: str, bad: str) -> None:
        (ok if cond else errors).append(good if cond else bad)

    n_champ = len(rs.champions)
    want = expected.get("champion_count")
    if want is not None:
        check(n_champ == want, f"{n_champ} champion IDs", f"expected {want} champion IDs, found {n_champ}")

    unlock_ids = [c.id for c in rs.champions.values() if c.is_unlockable]
    want = expected.get("unlock_count")
    if want is not None:
        check(
            len(unlock_ids) == want,
            f"{len(unlock_ids)} unlock IDs, each matched to a champion ID",
            f"expected {want} matched unlock IDs, found {len(unlock_ids)}",
        )

    levels = sorted(rs.shop_odds)
    want = expected.get("shop_level_rows")
    if want is not None:
        check(
            len(levels) == want and levels == list(range(1, want + 1)),
            f"{len(levels)} distinct shop-odds level rows ({levels[0]}-{levels[-1]})",
            f"expected {want} distinct level rows 1..{want}, found {levels}",
        )
    bad_rows = [lvl for lvl, row in rs.shop_odds.items() if sum(row) != 100]
    check(not bad_rows, "every level row sums to 100%", f"level rows not summing to 100: {bad_rows}")

    seven = sorted(c.id for c in rs.champions.values() if c.price == 7)
    want = expected.get("seven_gold_tier5")
    if want is not None:
        tiers_ok = all(rs.champions[c].shop_tier == 5 for c in seven)
        check(
            seven == sorted(want) and tiers_ok,
            f"{len(seven)} seven-gold champions, all shop tier 5: "
            + ", ".join(rs.champions[c].name for c in seven),
            f"seven-gold champions {seven} (tiers {[rs.champions[c].shop_tier for c in seven]}) != {sorted(want)} in tier 5",
        )
        check(
            all(rs.bag_size(c) == 9 for c in seven),
            "seven-gold champions use the nine-copy legendary pool",
            "seven-gold champions do not use a nine-copy pool",
        )

    pool = expected.get("pool_by_price") or {}
    for price_s, spec in sorted(pool.items(), key=lambda kv: int(kv[0])):
        price = int(price_s)
        champs = [c for c in rs.champions.values() if c.price == price]
        nat = sum(1 for c in champs if not c.is_unlockable)
        unl = sum(1 for c in champs if c.is_unlockable)
        tiers = {c.shop_tier for c in champs}
        check(
            nat == spec["natural"] and unl == spec["unlockable"] and tiers <= {spec["tier"]},
            f"price {price}: tier {spec['tier']}, {nat} natural + {unl} unlockable",
            f"price {price}: expected tier {spec['tier']} {spec['natural']}+{spec['unlockable']}, "
            f"found tiers {sorted(tiers)} {nat}+{unl}",
        )

    names = {}
    for c in rs.champions.values():
        names.setdefault(c.name, []).append(c.id)
    dup = {n: ids for n, ids in names.items() if len(ids) > 1}
    if dup:
        ok.append("shared display names kept distinct by ID: " + "; ".join(f"{n}: {', '.join(sorted(i))}" for n, i in sorted(dup.items())))

    if errors:
        raise RulesetError("ruleset validation failed:\n  - " + "\n  - ".join(errors))
    return ok
