"""Player holdings: placing a bought copy on the bench and combining three of a kind.

A unit is a mutable list ``[champion, star, location, items]`` where
``champion`` is any hashable key (Riot ID or engine index). A star-``s``
unit stands for ``3 ** (s - 1)`` underlying copies.
"""

from __future__ import annotations

from typing import Hashable

Unit = list  # [champion, star, location, items]


def copies_of(units: list[Unit], champion: Hashable) -> int:
    return sum(3 ** (u[1] - 1) for u in units if u[0] == champion)


def can_place(units: list[Unit], bench_free: int, champion: Hashable, combine_free: bool) -> bool:
    """Whether a newly bought one-star copy fits: it combines at once, or a bench slot is free."""
    if combine_free:
        ones = 0
        for u in units:
            if u[0] == champion and u[1] == 1:
                ones += 1
                if ones >= 2:
                    return True
    return bench_free >= 1


def _merge(units: list[Unit], group: list[Unit], champion: Hashable, star: int, bench_free: int) -> int:
    for u in group:
        units.remove(u)
    freed = sum(1 for u in group if u[2] == "bench")
    loc = "board" if any(u[2] == "board" for u in group) else "bench"
    bench_free += freed
    if loc == "bench":
        bench_free -= 1
    units.append([champion, star, loc, sum(u[3] for u in group)])
    return bench_free


def add_copy(units: list[Unit], bench_free: int, champion: Hashable) -> int:
    """Add one bought one-star copy; combine to two/three star when possible. Returns new bench_free.

    The caller must check :func:`can_place` first.
    """
    ones = [u for u in units if u[0] == champion and u[1] == 1]
    if len(ones) >= 2:
        new = [champion, 1, "bench", 0]
        bench_free -= 1  # the bought copy lands, then three one-stars merge
        units.append(new)
        bench_free = _merge(units, [ones[0], ones[1], new], champion, 2, bench_free)
        twos = [u for u in units if u[0] == champion and u[1] == 2]
        if len(twos) >= 3:
            bench_free = _merge(units, twos[:3], champion, 3, bench_free)
        return bench_free
    units.append([champion, 1, "bench", 0])
    return bench_free - 1
