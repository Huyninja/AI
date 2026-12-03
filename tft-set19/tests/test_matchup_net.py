import copy
import importlib.util
import json
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tft_set19 import matchup_net as net


def matrix(split, start):
    def tally(values):
        return dict(zip(net.OUTCOMES, values))

    return {
        "schema": "tft-matchup-matrix/v1", "profile": {"rules": "synthetic"}, "split": split,
        "seed_start": start, "seeds": 10,
        "archive": [
            {"id": k, "carry": k, "holder": k, "features": [i, 1, int(i == 2)]}
            for i, k in enumerate(("A", "B", "C"))
        ],
        "pairs": [
            {"a": a, "b": b, "ab": tally(ab), "ba": tally(ba)}
            for a, b, ab, ba in [
                ("A", "B", (8, 1, 1, 0), (2, 6, 2, 0)),
                ("A", "C", (9, 0, 1, 0), (1, 6, 3, 0)),
                ("B", "C", (7, 2, 1, 0), (4, 5, 1, 0)),
            ]
        ],
    }


def write(path, value):
    path.write_text(json.dumps(value), encoding="utf-8")
    return path


class MatrixTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=Path.cwd())
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_ordering_counts_and_scope(self):
        doc = matrix("train", 100)
        f = self.root / "data.json"
        original = net._read(write(f, doc), "train")
        doc["archive"].reverse()
        doc["pairs"].reverse()
        for p in doc["pairs"]:
            p["a"], p["b"], p["ab"], p["ba"] = p["b"], p["a"], p["ba"], p["ab"]
        reordered = net._read(write(f, doc), "train")
        self.assertEqual(original.archive, reordered.archive)
        self.assertEqual(original.rows, reordered.rows)
        self.assertEqual(original.summary["archive_sha256"], reordered.summary["archive_sha256"])
        self.assertNotEqual(original.summary["sha256"], reordered.summary["sha256"])
        for split in ("certification", "test"):
            doc["split"] = split
            with self.assertRaisesRegex(ValueError, "cannot consume"):
                net._read(write(f, doc), "validation")
        doc["split"] = "train"
        conditions = [
            (lambda d: d["pairs"].pop(), "round robin"),
            (lambda d: d["pairs"].append(d["pairs"][0]), "duplicate"),
            (lambda d: d["pairs"][0]["ab"].update(draw=99), "sum to seeds"),
            (lambda d: d["pairs"][0]["ab"].update(unresolved=-1), "nonnegative"),
            (lambda d: d["archive"][0]["features"].append(1), "equal-width"),
        ]
        for mutate, message in conditions:
            with self.subTest(message=message):
                changed = copy.deepcopy(doc)
                mutate(changed)
                with self.assertRaisesRegex(ValueError, message):
                    net._read(write(f, changed), "train")

    def test_rank_converts_red_wins_and_preserves_draws(self):
        d = matrix("test", 100)
        m = net._read(write(self.root / "test.json", d), "test")
        probs = [[n / 10 for n in r[:3]] for r in m.rows]
        ranked = net._ranking(["A", "B", "C"], probs)
        self.assertEqual(ranked["top_candidates"], ["A"])
        top = ranked["standings"][0]
        self.assertEqual(top["weakest_matchups"], ["B"])
        self.assertAlmostEqual(top["opponent_win_rates"]["B"], 0.7)
        self.assertAlmostEqual(top["opponent_win_rates"]["C"], 0.75)
        tied = net._ranking(["A", "B", "C"], [[0.25, 0.25, 0.5]] * 6)
        self.assertEqual(tied["top_candidates"], ["A", "B", "C"])
        self.assertEqual(tied["standings"][0]["weakest_matchups"], ["B", "C"])

    def test_baselines_and_unresolved_weighting(self):
        rows = [[2, 0, 0, 8], [0, 0, 1, 9], [0, 0, 0, 10]]
        baseline = net._baselines(rows)
        prior = [2.5/4.5, 0.5/4.5, 1.5/4.5]
        self.assertEqual(baseline["prior"], prior)
        self.assertEqual(baseline["lookup"][2], prior)
        self.assertAlmostEqual(baseline["lookup"][0][0], (2 + 3*prior[0])/5)
        result = net._metrics(rows, [prior]*3)
        self.assertAlmostEqual(result["cross_entropy"], -(2*math.log(prior[0]) + math.log(prior[2]))/3)
        self.assertEqual(net._metrics([rows[2]], [prior])["cross_entropy"], None)

    def test_import_and_help_without_torch(self):
        for cmd in (["-c", "import sys; from tft_set19 import matchup_net; assert 'torch' not in sys.modules"],
                    ["-m", "tft_set19.matchup_net", "train", "--help"]):
            subprocess.run([sys.executable, "-B", "-S", *cmd], check=True, capture_output=True)

    @unittest.skipUnless(importlib.util.find_spec("torch"), "optional PyTorch unavailable")
    def test_validation_selects_early_checkpoint_against_training_trend(self):
        training = matrix("train", 10)
        validation = matrix("validation", 20)
        for doc, label in [(training, "blue"), (validation, "red")]:
            for pair in doc["pairs"]:
                for direction in ("ab", "ba"):
                    pair[direction] = {k: 10 * int(k == label) for k in net.OUTCOMES}
        fit = net.train(write(self.root / "tr.json", training), write(self.root / "va.json", validation),
                        self.root / "model", device="cpu", epochs=10, hidden=8)
        first, last = fit["epoch_cross_entropy"][0], fit["epoch_cross_entropy"][-1]
        self.assertEqual(fit["selected_epoch"], 1)
        self.assertLess(last["train"], first["train"])
        self.assertGreater(last["validation"], first["validation"])
        self.assertAlmostEqual(fit["validation_metrics"]["model"]["cross_entropy"], first["validation"], places=5)

    @unittest.skipUnless(importlib.util.find_spec("torch"), "optional PyTorch unavailable")
    def test_frozen_cpu_checkpoint_and_holdout(self):
        tr = write(self.root / "train.json", matrix("train", 10))
        va = write(self.root / "val.json", matrix("validation", 20))
        te = write(self.root / "test.json", matrix("certification", 30))
        model = self.root / "frozen"
        options = {"device": "cpu", "epochs": 50, "hidden": 8, "seed": 9}
        fit = net.train(tr, va, model, **options)
        selected = min(fit["epoch_cross_entropy"], key=lambda step: step["validation"])
        self.assertEqual(fit["selected_epoch"], selected["epoch"])
        self.assertLess(selected["train"], fit["initial_cross_entropy"]["train"])
        self.assertEqual(fit["config"]["normalization"]["scale"][1], 1)
        self.assertGreater(fit["parameter_change"]["changed_scalars"], 0)
        other = net.train(tr, va, self.root / "replica", **options)
        self.assertEqual(fit["model_sha256"], other["model_sha256"])
        result = net.score(model, te, self.root / "score.json", device="cpu")
        self.assertEqual(result["direct"]["top_candidates"], ["A"])
        self.assertEqual(result["predicted"], fit["predicted"])
        self.assertTrue(result["agreement"]["same_top_set"])
        self.assertEqual(result["metrics"], fit["validation_metrics"])
        self.assertEqual(net._digest((model / "model.json").read_bytes()), fit["model_sha256"])
        self.assertEqual(set(result["splits"]), {"train", "validation", "test"})
        self.assertEqual(result["splits"]["test"]["sha256"], net._digest(te.read_bytes()))

        unknown = matrix("test", 30)
        unknown["pairs"][0]["ab"] = dict(zip(net.OUTCOMES, [0, 0, 0, 10]))
        report = net.score(model, write(te, unknown), self.root / "unknown.json", device="cpu")
        self.assertEqual(report["splits"]["test"]["unresolved"], 10)
        self.assertEqual(report["splits"]["test"]["directions_without_resolved_fights"], 1)
        self.assertFalse(report["ranking_complete_coverage"])
        self.assertIsNone(report["direct"])
        self.assertIsNone(report["agreement"])
        self.assertEqual(report["predicted"], fit["predicted"])
        for field, change, issue in [
            ("seed_start", 18, "seed ranges overlap"), ("seed_start", 29, "seed ranges overlap"),
            ("profile", {"rules": "different"}, "profile_sha256"),
        ]:
            with self.subTest(issue=issue), self.assertRaisesRegex(ValueError, issue):
                net.score(model, write(te, unknown | {field: change}), self.root / "bad.json", device="cpu")
        unknown["archive"][0]["features"][0] += 1
        with self.assertRaisesRegex(ValueError, "archive_sha256"):
            net.score(model, write(te, unknown), self.root / "bad.json", device="cpu")


if __name__ == "__main__":
    unittest.main()
