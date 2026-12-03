"""Editable boards and hex geometry.

A board file lists one side's units in that side's own coordinates: ``row`` 1 is
the front row and 4 the back row; ``col`` 1-7 runs from that side's left. The arena
is 8 rows by 7 columns with odd global rows offset half a hex to the right. Blue
occupies global rows 0-3 (front row 3); red is rotated 180 degrees onto rows 4-7
(front row 4), so the two front rows touch.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

ROWS_PER_SIDE = 4
COLS = 7


class BoardError(ValueError):
    pass


@dataclass(frozen=True)
class Placement:
    champion: str
    star: int
    row: int
    col: int
    slot: str
    bonus_hp: float = 0.0  # flat HP from an equipped item (lobby item profile); 0 = no item effect

    def with_star(self, star: int) -> "Placement":
        return Placement(self.champion, star, self.row, self.col, self.slot, self.bonus_hp)

    def with_champion(self, champion: str) -> "Placement":
        return Placement(champion, self.star, self.row, self.col, self.slot, self.bonus_hp)


@dataclass
class Board:
    name: str
    units: list[Placement]
    path: str | None = None
    sha256: str = ""
    notes: list[str] = field(default_factory=list)

    def slot(self, name: str) -> Placement:
        for u in self.units:
            if u.slot == name:
                return u
        raise BoardError(f"board {self.name!r} has no slot {name!r}")

    def replace_slot(self, name: str, placement: Placement) -> "Board":
        units = [placement if u.slot == name else u for u in self.units]
        return Board(self.name, units, self.path, self.sha256, list(self.notes))

    def describe(self) -> str:
        return ", ".join(f"{u.champion} {u.star}* @r{u.row}c{u.col}" for u in self.units)


def to_global(team: str, row: int, col: int) -> tuple[int, int]:
    if team == "blue":
        return (ROWS_PER_SIDE - row, col - 1)
    if team == "red":
        return (ROWS_PER_SIDE - 1 + row, COLS - col)
    raise BoardError(f"team must be blue or red, got {team!r}")


def _cube(pos: tuple[int, int]) -> tuple[int, int, int]:
    r, c = pos
    x = c - (r - (r & 1)) // 2
    z = r
    return (x, -x - z, z)


def hex_distance(a: tuple[int, int], b: tuple[int, int]) -> int:
    ax, ay, az = _cube(a)
    bx, by, bz = _cube(b)
    return max(abs(ax - bx), abs(ay - by), abs(az - bz))


def board_from_dict(doc: dict, *, path: str | None = None, sha256: str = "") -> Board:
    units = []
    problems = []
    seen = set()
    for i, u in enumerate(doc.get("units", [])):
        where = f"units[{i}]"
        champ = u.get("champion")
        star = u.get("star", 1)
        row, col = u.get("row"), u.get("col")
        if not isinstance(champ, str):
            problems.append(f"{where}: champion must be a Riot champion ID")
            continue
        if star not in (1, 2, 3):
            problems.append(f"{where}: star must be 1, 2 or 3")
        if not isinstance(row, int) or not 1 <= row <= ROWS_PER_SIDE:
            problems.append(f"{where}: row must be 1 (front) to {ROWS_PER_SIDE} (back)")
        if not isinstance(col, int) or not 1 <= col <= COLS:
            problems.append(f"{where}: col must be 1 to {COLS}")
        if (row, col) in seen:
            problems.append(f"{where}: two units on row {row} col {col}")
        seen.add((row, col))
        units.append(Placement(champ, int(star) if star in (1, 2, 3) else 1, row, col, u.get("slot", champ)))
    slots = [u.slot for u in units]
    if len(slots) != len(set(slots)):
        problems.append("slot names must be unique (default slot = champion ID; set 'slot' for duplicates)")
    if not units:
        problems.append("board has no units")
    if problems:
        raise BoardError(f"board {doc.get('name', path)!r} is invalid:\n  - " + "\n  - ".join(problems))
    return Board(doc.get("name", Path(path).stem if path else "board"), units, path, sha256, list(doc.get("notes", [])))


def load_board(path: str | Path) -> Board:
    p = Path(path)
    raw = p.read_bytes()
    return board_from_dict(json.loads(raw.decode("utf-8")), path=str(p), sha256=hashlib.sha256(raw).hexdigest())
