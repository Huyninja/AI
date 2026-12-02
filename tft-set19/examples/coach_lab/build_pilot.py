"""Materialize four fixed engineering cases while the larger corpus is being built."""

import argparse
import json
import os
from pathlib import Path

from tft_set19.coach_lab import fingerprint
from tft_set19.lobby import load_lobby


def build(output):
    origin = Path(__file__).resolve().parents[2] / "lobbies"
    output.mkdir(parents=True, exist_ok=True)
    for split, fixture in (("development", "contested"), ("heldout", "uncontested")):
        source = origin / f"ahri_lobby_4-5_to_6-1_{fixture}.json"
        starts = []
        for family in ("ahri_pair", "visible_karthus"):
            doc = json.loads(source.read_text(encoding="utf-8"))
            for key in ("calendar", "settlement_rules", "base_scenario"):
                source_path = (origin / doc[key]).resolve()
                if source_path.anchor == output.resolve().anchor:
                    doc[key] = Path(os.path.relpath(source_path, output)).as_posix()
                else:
                    doc[key] = source_path.as_posix()
            if family == "visible_karthus":
                seat = doc["seats"][0]
                seat["holdings"].append({"champion": "DA_Karthus19", "location": "bench", "count": 1, "star": 2})
                seat["bench_free_slots"] -= 1
                seat["hp"], seat["gold"] = (38, 36) if split == "development" else (39, 42)
            label = f"pilot_{fixture}_{family}"
            doc["name"] = label
            path = output / f"{label}.json"
            path.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
            starts.append({"id": label, "family": family, "fixture": path.name,
                           "state_hash": fingerprint(load_lobby(path))})
        manifest = {"schema": "tft-coach-starts/v1", "split": split, "starts": starts}
        (output / f"{split}.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    build(parser.parse_args().output.resolve())
