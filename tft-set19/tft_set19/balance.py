"""Dated balance versions of patch 19.1 (``combatdata/set19_balance.json``): a balance-only overlay on unit data.

``19.1-launch`` is the launch snapshot every published replay before this file used; it changes nothing, so a launch
run is byte-identical to one made before balance versions existed. ``19.1-2026-12-02`` applies Riot's December 2
mid-patch balance lines that touch modelled content (Ahri's fox-fire damage 28/42 -> 27/40; the 3-star 400 keeps its
launch provenance). A version only replaces listed ability or stat values: timing, movement, targeting and rules are
untouched, so a launch-vs-December comparison isolates balance.

``apply(units, version)`` returns new templates (the input is never mutated) after checking that every replaced value
still equals the launch value the change was written against, so an overlay can never silently stack on edited data.
``identity(version)`` names the version and hashes its entry; entry points print it and put it in cache keys.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
PATH = ROOT / "combatdata" / "set19_balance.json"
LAUNCH = "19.1-launch"


class BalanceError(ValueError):
    """An unknown balance version, or a change whose launch value no longer matches the data."""


def document() -> dict[str, Any]:
    return json.loads(PATH.read_text(encoding="utf-8"))


def versions() -> tuple[str, ...]:
    return tuple(document()["versions"])


def _entry(version: str) -> dict[str, Any]:
    vs = document()["versions"]
    if version not in vs:
        raise BalanceError(f"unknown balance version {version!r}; available: {', '.join(vs)}")
    return vs[version]


def identity(version: str = LAUNCH) -> dict[str, Any]:
    """The version, its effective date and a hash of its entry (changes and sources): two runs with equal identities
    used the same balance overlay."""
    e = _entry(version)
    canon = json.dumps(e, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return {"balance": version, "effective": e["effective"], "balance_sha256": hashlib.sha256(canon).hexdigest()}


def stamp(version: str = LAUNCH) -> dict[str, Any]:
    """The identity fields an output carries: none for the launch snapshot (so a launch output stays byte-identical
    to one written before balance versions existed; a missing ``balance`` field means ``19.1-launch``), the full
    identity for any dated version."""
    _entry(version)
    return {} if version == LAUNCH else identity(version)


def changes(version: str) -> dict[str, dict[str, Any]]:
    return _entry(version)["changes"]


def apply(units: dict[str, Any], version: str = LAUNCH) -> dict[str, Any]:
    """Unit templates under ``version``. Only ``ability.params.<name>`` and ``stats.<name>`` paths are supported; a
    change for a unit absent from ``units`` is skipped (that run does not field it)."""
    ch = changes(version)
    if not ch:
        return units
    out = dict(units)
    for uid, fields in ch.items():
        if uid not in out:
            continue
        t = out[uid]
        params, stats = dict(t.ability_params), dict(t.stats)
        for path, c in fields.items():
            target, name = ((params, path[len("ability.params."):]) if path.startswith("ability.params.") else
                            (stats, path[len("stats."):]) if path.startswith("stats.") else (None, path))
            if target is None or name not in target:
                raise BalanceError(f"{version}: {uid} {path} is not a parameter the engine reads")
            if target[name] != c["was"]:
                raise BalanceError(f"{version}: {uid} {path} is {target[name]!r}, but the change was written "
                                   f"against {c['was']!r}")
            target[name] = list(c["value"]) if isinstance(c["value"], list) else c["value"]
        out[uid] = dataclasses.replace(t, ability_params=params, stats=stats)
    return out


def describe(version: str = LAUNCH) -> str:
    """One line for reports: the version, its date and each change."""
    e, i = _entry(version), identity(version)
    parts = [f"{uid} {path} {c['was']} -> {c['value']}" for uid, f in e["changes"].items() for path, c in f.items()]
    return (f"balance {version} (effective {e['effective']}, sha256 {i['balance_sha256'][:12]})"
            + (": " + "; ".join(parts) if parts else ": launch values"))
