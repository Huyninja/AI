"""Command line for generated 4-5 starts: build, validate, generate one, hash, coverage, demos and replays."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from . import starts as S


def _manifests(paths: list[str]) -> list[Path]:
    out: list[Path] = []
    for p in map(Path, paths):
        if p.is_dir():
            out += [p / f"{s}.json" for s in S.SPLITS if (p / f"{s}.json").exists()]
        else:
            out.append(p)
    if not out:
        raise S.StartError(f"no manifests found in {', '.join(paths)}")
    return out


def cmd_build(args) -> int:
    rep = S.build_corpus(args.out, args.corpus_seed, check_frozen=not args.no_frozen_check,
                         log=(lambda m: print(m)) if args.verbose else None)
    if args.write_frozen:
        alloc = json.loads((Path(args.out) / "allocation.json").read_text(encoding="utf-8"))
        S.FROZEN.parent.mkdir(parents=True, exist_ok=True)
        S.FROZEN.write_text(json.dumps(S.frozen_record(alloc["starts"]), indent=1) + "\n", encoding="utf-8")
        print(f"Frozen allocation written to {S.FROZEN}")
    print(f"Built {rep['counts']['development']} development and {rep['counts']['heldout']} held-out starts in "
          f"{args.out} ({rep['runtime_seconds']} s); rejected candidates: {rep['rejected_candidates']}")
    print(f"Manifests: {Path(args.out) / 'development.json'}, {Path(args.out) / 'heldout.json'}")
    frozen = "checked against starts/frozen_v1.json" if (not args.no_frozen_check and args.corpus_seed == S.CORPUS_SEED) else "not checked against the frozen record"
    print(f"State hashes {frozen}.")
    return 0


def cmd_validate(args) -> int:
    paths = _manifests(args.manifests)
    try:
        res = S.validate_manifests(paths, play_seeds=range(args.play_seeds))
    except S.StartError as exc:
        print(exc, file=sys.stderr)
        return 1
    print(f"OK: {res['starts']} starts, {res['distinct_states']} distinct game states, "
          f"{res['episodes_played']} full episodes played with copy accounting.")
    for split, fam in res["family_counts"].items():
        print(f"  {split}: " + ", ".join(f"{k} {v}" for k, v in sorted(fam.items())))
    return 0


def _settings(args) -> S.StartSettings:
    if args.settings:
        d = json.loads(Path(args.settings).read_text(encoding="utf-8"))
        return S.StartSettings.from_json(d.get("settings", d))
    missing = [k for k in ("situation", "carry", "economy", "pressure", "start_seed") if getattr(args, k) is None]
    if missing:
        raise S.StartError("give --settings FILE or all of --" + ", --".join(m.replace("_", "-") for m in missing))
    return S.StartSettings(args.situation, args.carry, args.economy, args.pressure, args.start_seed,
                           alternative=args.alternative, round_inputs=args.round_inputs, hp=args.hp, gold=args.gold,
                           level=args.level, xp=args.xp, bench_units=args.bench_units, contest_copies=args.contest_copies)


def cmd_generate(args) -> int:
    try:
        st = _settings(args)
        path, h = S.generate_to(st, Path(args.out), args.name)
    except S.StartError as exc:
        print(f"cannot generate this start: {exc}", file=sys.stderr)
        return 2
    (Path(args.out) / "fixtures" / f"{args.name}.settings.json").write_text(
        json.dumps({"generator": S.GENERATOR, "version": S.GENERATOR_VERSION, "settings": st.to_json()}, indent=1) + "\n",
        encoding="utf-8")
    doc = json.loads(path.read_text(encoding="utf-8"))
    o = doc["decision_opportunities"]
    print(f"{path}\nstate_hash {h}")
    c = doc["seats"][0]
    print(f"coach: {c['hp']} HP, {c['gold']} gold, level {c['level']} ({c['xp']} XP), {c['bench_free_slots']} free bench slots")
    print(f"  board: " + ", ".join(f"{u['champion']} {u['star']}*" for u in c["holdings"] if u["location"] == "board"))
    print(f"  bench: " + (", ".join(f"{u['champion']} {u['star']}*" + (f" x{u['count']}" if u.get('count', 1) > 1 else "")
                                    for u in c["holdings"] if u["location"] == "bench") or "-"))
    print(f"  shop:  {c['shop']}")
    print(f"spending plans: {o['spending_plans'] or '-'}; executable pivot: {o['executable_pivot']}")
    print(f"Play it: python -m tft_set19 lobby {path} --seed 0")
    return 0


def cmd_hash(args) -> int:
    for f in args.fixtures:
        print(f"{S.state_hash(f)}  {f}")
    return 0


def cmd_coverage(args) -> int:
    reports = []
    for mp in _manifests(args.manifests):
        t0 = time.time()
        rep = S.coverage(mp, range(args.seeds), args.plan)
        rep["runtime_seconds"] = round(time.time() - t0, 1)
        reports.append(rep)
        print(f"{rep['split']}: {rep['starts']} starts x {len(rep['gameplay_seeds'])} seeds, fixed coach plan '{args.plan}'")
        for k in ("fraction_with_executable_pivot", "fraction_with_two_distinct_spending_plans",
                  "fraction_with_two_distinct_legal_spending_actions", "fraction_with_two_distinct_spending_or_fielding_choices",
                  "fraction_of_runs_eliminated_before_5_1", "fraction_of_starts_eliminated_before_5_1_on_some_seed",
                  "fraction_of_runs_coach_alive_at_6_1", "fraction_of_runs_lobby_ended_before_6_1"):
            print(f"  {k.replace('_', ' ')}: {rep[k]:.1%}")
    if args.json:
        Path(args.json).write_text(json.dumps(reports, indent=1) + "\n", encoding="utf-8")
    return 0


def cmd_demos(args) -> int:
    from . import starts_demos as D
    out = D.write_demos(Path(args.out))
    for p in out:
        print(p)
    return 0


def cmd_replay(args) -> int:
    from . import starts_demos as D
    ok, text = D.replay_record(Path(args.record), check_restore=not args.no_restore_check, json_out=args.json)
    print(text)
    return 0 if ok else 1


def cmd_accept_build(args) -> int:
    from . import acceptance as A
    out = Path(args.out)
    rep = A.build(out, check_lock=not args.write_lock, log=(lambda m: print(m)) if args.verbose else None)
    if args.write_lock:
        A.LOCK.write_text((out / "lock.json").read_text(encoding="utf-8"), encoding="utf-8")
        print(f"Lock written to {A.LOCK}")
    res = S.validate_manifests([out / "heldout.json"], play_seeds=range(args.play_seeds))
    problems = A.check_against_v1(out / "heldout.json")
    if problems:
        print("\n".join(problems), file=sys.stderr)
        return 1
    print(f"Built {res['starts']} acceptance starts ({res['distinct_states']} distinct, none equal to a v1 start) in {out} "
          f"({rep['runtime_seconds']} s); rejected candidates: {rep['rejected_candidates']}")
    print(f"Manifest: {out / 'heldout.json'} (split heldout)")
    print(f"Families: {rep['family_counts']}")
    print(f"Carries: {rep['carry_counts']}; reserved-combination starts {rep['reserved_combination_starts']}, "
          f"shared-combination starts {rep['shared_combination_starts']}")
    print(f"Digest {rep['digest']} " + ("(written to the lock)" if args.write_lock else f"(matches {A.LOCK.name})"))
    return 0


def add_parser(sub) -> None:
    b = sub.add_parser("starts-build", help="generate the development and held-out start corpus into a folder")
    b.add_argument("--out", required=True, help="output folder (manifests, fixtures/, support/, allocation.json)")
    b.add_argument("--corpus-seed", type=int, default=S.CORPUS_SEED)
    b.add_argument("--no-frozen-check", action="store_true", help="do not compare with starts/frozen_v1.json")
    b.add_argument("--write-frozen", action="store_true", help=argparse_suppress())
    b.add_argument("--verbose", action="store_true")
    b.set_defaults(func=cmd_build)

    v = sub.add_parser("starts-validate", help="validate manifests (or a corpus folder) and every fixture they name")
    v.add_argument("manifests", nargs="+")
    v.add_argument("--play-seeds", type=int, default=0, help="also play each start to the cutoff on seeds 0..N-1")
    v.set_defaults(func=cmd_validate)

    g = sub.add_parser("starts-generate", help="generate one start from explicit settings and a start seed")
    g.add_argument("--settings", help="a settings JSON (as written next to a generated fixture)")
    g.add_argument("--situation", choices=S.SITUATIONS)
    g.add_argument("--carry", choices=tuple(S.CARRIES))
    g.add_argument("--economy", choices=tuple(S.ECONOMIES))
    g.add_argument("--pressure", choices=S.PRESSURES)
    g.add_argument("--start-seed", type=int)
    g.add_argument("--alternative", choices=tuple(S.CARRIES))
    g.add_argument("--round-inputs", choices=S.ROUND_INPUT_SCHEMES)
    for k in ("hp", "gold", "level", "xp", "bench-units", "contest-copies"):
        g.add_argument(f"--{k}", type=int)
    g.add_argument("--out", required=True, help="folder; the fixture goes to <out>/fixtures/<name>.json")
    g.add_argument("--name", default="start")
    g.set_defaults(func=cmd_generate)

    h = sub.add_parser("starts-hash", help="print the canonical state hash of lobby fixtures")
    h.add_argument("fixtures", nargs="+")
    h.set_defaults(func=cmd_hash)

    c = sub.add_parser("starts-coverage", help="decision coverage and early eliminations under a fixed coach plan")
    c.add_argument("manifests", nargs="+")
    c.add_argument("--seeds", type=int, default=8)
    c.add_argument("--plan", choices=S.COACH_PLAN_NAMES, default="hold")
    c.add_argument("--json")
    c.set_defaults(func=cmd_coverage)

    d = sub.add_parser("starts-demos", help="rewrite the two demonstration replays")
    d.add_argument("--out", default=str(S.EXAMPLES / "replays"))
    d.set_defaults(func=cmd_demos)

    a = sub.add_parser("starts-accept-build",
                       help="materialize the 48-start acceptance corpus and check it against starts/acceptance_v1.lock.json")
    a.add_argument("--out", default="corpus/acceptance-v1")
    a.add_argument("--play-seeds", type=int, default=0, help="also play each start to the cutoff on seeds 0..N-1")
    a.add_argument("--write-lock", action="store_true", help=argparse_suppress())
    a.add_argument("--verbose", action="store_true")
    a.set_defaults(func=cmd_accept_build)

    r = sub.add_parser("starts-replay", help="replay a demonstration record and check result, digest and restore")
    r.add_argument("record")
    r.add_argument("--no-restore-check", action="store_true")
    r.add_argument("--json", help="write the full lobby result")
    r.set_defaults(func=cmd_replay)


def argparse_suppress():
    import argparse
    return argparse.SUPPRESS
