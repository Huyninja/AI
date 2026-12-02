"""Combat data: unit records and global rules, each value carrying its evidence status.

A value whose status is ``missing`` cannot be simulated. A caller may supply it as an
explicit assumption (``UNIT_ID.field=value``); every such value is reported as an
assumption in the output.
"""

from __future__ import annotations

import copy
import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_UNITS = ROOT / "combatdata" / "set19_units.json"
DEFAULT_RULES = ROOT / "combatdata" / "set19_rules.json"

STAT_FIELDS = ("hp", "ad", "attack_speed", "armor", "mr", "range", "mana_start", "mana_max")
ROLE_CATEGORIES = ("Tank", "Fighter", "Assassin", "Marksman", "Caster", "Specialist")


class CombatDataError(ValueError):
    """Unit or rule data is missing, contradictory or malformed."""


class MissingData(CombatDataError):
    """A unit needed by a fight has a value that no reachable source provides."""

    def __init__(self, missing: list[str]):
        self.missing = list(missing)
        super().__init__(
            "cannot simulate: missing data with no reachable source:\n  - " + "\n  - ".join(self.missing)
            + "\nSupply a value explicitly (e.g. --assume DA_Syndra19.ad=40) to run an assumption-labelled fight."
        )


@dataclass(frozen=True)
class UnitTemplate:
    id: str
    name: str
    cost: int
    traits: tuple[str, ...]
    role: str | None
    stats: dict[str, float | None]
    stat_status: dict[str, str]
    stat_alternatives: dict[str, tuple]
    ability_kind: str
    ability_params: dict[str, Any]
    ability_name: str
    assumed: tuple[str, ...] = ()

    @property
    def role_category(self) -> str | None:
        if not self.role:
            return None
        for cat in ROLE_CATEGORIES:
            if self.role.endswith(cat):
                return cat
        raise CombatDataError(f"{self.id}: unknown role {self.role!r}")

    def missing_fields(self) -> list[str]:
        out = [f"{self.id}.{k} ({self.name} {k}): no source" for k in STAT_FIELDS if self.stats.get(k) is None]
        if self.role is None:
            out.append(f"{self.id}.role ({self.name} role, which sets mana per attack): no source")
        return out


@dataclass
class CombatRules:
    star_hp: float
    star_ad: float
    crit_chance: float
    crit_damage: float
    mana_per_attack: dict[str, float]
    caster_regen: float
    damage_mana_roles: tuple[str, ...]
    damage_mana_pre: float
    damage_mana_post: float
    damage_mana_cap: float
    mana_lock: float
    cast_time: float
    first_attack: str  # "interval" | "immediate"
    time_limit: float
    timing_profile: str = "original"
    requiem_impact_after_spend: float | None = None
    statuses: dict[str, str] = field(default_factory=dict)
    overrides: dict[str, Any] = field(default_factory=dict)
    sha256: str = ""

    def with_timing_profile(self, name: str | None, path: str | Path | None = None) -> "CombatRules":
        """Apply a named timing profile from the rules file ('original' or 'live')."""
        name = name or "original"
        profiles = rules_document(path).get("timing_profiles", {})
        if name not in profiles or name == "default":
            raise CombatDataError(f"unknown timing profile {name!r}; available: "
                                  + ", ".join(k for k in profiles if k != "default"))
        new = copy.deepcopy(self)
        new.timing_profile = name
        new.requiem_impact_after_spend = profiles[name].get("requiem_impact_after_spend")
        return new

    def with_overrides(self, overrides: dict[str, Any] | None) -> "CombatRules":
        if not overrides:
            return self
        new = copy.deepcopy(self)
        for k, v in overrides.items():
            if not hasattr(new, k):
                raise CombatDataError(f"unknown rule override {k!r}")
            setattr(new, k, v)
            new.overrides[k] = v
        return new


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_rules(path: str | Path | None = None) -> CombatRules:
    p = Path(path) if path else DEFAULT_RULES
    doc = json.loads(p.read_text(encoding="utf-8"))
    r = doc["rules"]
    dm = r["mana_from_damage_taken"]["value"]
    first = r["first_attack_delay"]["value"]
    return CombatRules(
        star_hp=float(r["star_hp_multiplier"]["value"]),
        star_ad=float(r["star_ad_multiplier"]["value"]),
        crit_chance=float(r["crit_chance"]["value"]),
        crit_damage=float(r["crit_damage"]["value"]),
        mana_per_attack={k: float(v) for k, v in r["mana_per_attack"]["value"].items()},
        caster_regen=float(r["caster_mana_per_second"]["value"]),
        damage_mana_roles=tuple(dm["applies_to_roles"]),
        damage_mana_pre=float(dm["pre_mitigation"]),
        damage_mana_post=float(dm["post_mitigation"]),
        damage_mana_cap=float(dm["cap_per_instance"]),
        mana_lock=float(r["mana_lock_after_cast"]["value"]),
        cast_time=float(r["cast_time"]["value"]),
        first_attack="interval" if str(first).startswith("one attack interval") else "immediate",
        time_limit=float(r["combat_time_limit"]["value"]),
        statuses={k: v["status"] for k, v in r.items()},
        sha256=_sha(p),
    )


def rules_document(path: str | Path | None = None) -> dict[str, Any]:
    return json.loads((Path(path) if path else DEFAULT_RULES).read_text(encoding="utf-8"))


def load_trait_breakpoints(path: str | Path | None = None) -> dict[str, dict[str, Any]]:
    doc = json.loads((Path(path) if path else DEFAULT_UNITS).read_text(encoding="utf-8"))
    return doc.get("traits", {}).get("first_breakpoint", {})


def load_units(path: str | Path | None = None) -> dict[str, UnitTemplate]:
    p = Path(path) if path else DEFAULT_UNITS
    doc = json.loads(p.read_text(encoding="utf-8"))
    out: dict[str, UnitTemplate] = {}
    for uid, rec in doc["units"].items():
        stats = {k: rec["stats"][k]["value"] for k in STAT_FIELDS}
        status = {k: rec["stats"][k]["status"] for k in STAT_FIELDS}
        alts = {k: tuple(rec["stats"][k].get("alternatives", ())) for k in STAT_FIELDS}
        out[uid] = UnitTemplate(
            id=uid,
            name=rec["name"],
            cost=int(rec["cost"]),
            traits=tuple(rec["traits"]["value"]),
            role=rec["role"]["value"],
            stats=stats,
            stat_status=status,
            stat_alternatives=alts,
            ability_kind=rec["ability"]["kind"],
            ability_params=rec["ability"]["params"],
            ability_name=rec["ability"]["name"],
        )
    return out


def apply_unit_assumptions(
    units: dict[str, UnitTemplate], assumptions: dict[str, Any] | None
) -> dict[str, UnitTemplate]:
    """Replace unit fields from ``{"UNIT_ID.field": value}``; each replaced field is marked assumed."""
    if not assumptions:
        return units
    out = dict(units)
    for key, value in assumptions.items():
        if "." not in key:
            raise CombatDataError(f"assumption {key!r} must look like UNIT_ID.field")
        uid, fld = key.split(".", 1)
        if uid not in out:
            raise CombatDataError(f"assumption {key!r}: unknown unit {uid!r}")
        u = out[uid]
        if fld == "role":
            out[uid] = UnitTemplate(**{**u.__dict__, "role": str(value), "assumed": u.assumed + (f"{key}={value}",)})
            continue
        if fld not in STAT_FIELDS:
            raise CombatDataError(f"assumption {key!r}: unknown field {fld!r} (one of {', '.join(STAT_FIELDS)}, role)")
        stats = dict(u.stats)
        stats[fld] = float(value)
        st = dict(u.stat_status)
        st[fld] = "assumption"
        out[uid] = UnitTemplate(**{**u.__dict__, "stats": stats, "stat_status": st,
                                   "assumed": u.assumed + (f"{key}={value}",)})
    return out


def parse_assumptions(items: list[str] | None) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for it in items or []:
        if "=" not in it:
            raise CombatDataError(f"--assume expects UNIT_ID.field=value, got {it!r}")
        k, v = it.split("=", 1)
        k = k.strip()
        v = v.strip()
        try:
            out[k] = float(v)
        except ValueError:
            out[k] = v
    return out
