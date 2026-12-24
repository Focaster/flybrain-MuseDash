"""Fast numpy checks for the Stage 1.5 readout classifier (no dataset needed)."""
import sys
import unittest
from pathlib import Path

import numpy as np

MALECNS = Path(__file__).resolve().parents[1] / "malecns"
sys.path.insert(0, str(MALECNS))
from stage1_readout import (  # noqa: E402
    DN_METRICS, METRICS, evaluate_row, nearest_centroid_loocv, pair_out_accuracy,
    permutation_null,
)


class Stage1ReadoutTest(unittest.TestCase):
    def test_separated_vectors_are_classified(self):
        rng = np.random.default_rng(0)
        pre = rng.normal(0.0, 0.2, (5, 97))
        post = rng.normal(0.0, 0.2, (5, 97))
        post[:, 0] += 2.0
        X = np.vstack([pre, post])
        y = np.array([0] * 5 + [1] * 5)
        self.assertEqual(nearest_centroid_loocv(X, y), 1.0)
        self.assertEqual(pair_out_accuracy(pre, post), 1.0)

    def test_evaluate_row_returns_accuracy_in_unit_interval(self):
        rng = np.random.default_rng(1)
        row = {
            "mode": "paired", "seed": 0,
            "pre_mbon_vec": rng.poisson(14, (5, 97)).tolist(),
            "post_mbon_vec": rng.poisson(14, (5, 97)).tolist(),
        }
        out = evaluate_row(row)
        for key in ("acc_mbon", "acc_rate", "acc_pattern", "acc_mbon_pairout"):
            self.assertGreaterEqual(out[key], 0.0)
            self.assertLessEqual(out[key], 1.0)

    def test_wrong_vector_shape_is_rejected(self):
        with self.assertRaises(ValueError):
            evaluate_row({"mode": "paired", "seed": 0,
                          "pre_mbon_vec": [[0] * 97], "post_mbon_vec": [[0] * 97]})

    def test_permutation_null_returns_a_p_value_per_metric_and_mode(self):
        rng = np.random.default_rng(2)
        rows = [{"mode": m, "seed": s,
                 "pre_mbon_vec": rng.poisson(14, (5, 97)).tolist(),
                 "post_mbon_vec": rng.poisson(14, (5, 97)).tolist()}
                for m in ("paired", "cs_only", "unpaired") for s in range(2)]
        out = permutation_null(rows, n_perm=5)
        for m in ("paired", "cs_only", "unpaired"):
            self.assertEqual(set(out[m]), set(METRICS))
            for k in METRICS:
                self.assertGreaterEqual(out[m][k]["perm_p"], 0.0)
                self.assertLessEqual(out[m][k]["perm_p"], 1.0)

    def test_dn_vectors_use_the_same_metrics_and_null(self):
        rng = np.random.default_rng(3)
        pre = rng.poisson(1.0, (5, 1314))
        post = rng.poisson(1.0, (5, 1314))
        post[:, :20] += 4
        row = {"mode": "paired", "seed": 0,
               "pre_dn_vec": pre.tolist(), "post_dn_vec": post.tolist()}
        out = evaluate_row(row, "dn")
        self.assertEqual(set(out), {"mode", "seed", *DN_METRICS})
        self.assertEqual(out["acc_dn_pairout"], 1.0)
        rows = [{"mode": m, "seed": 0,
                 "pre_dn_vec": rng.poisson(1.0, (5, 1314)).tolist(),
                 "post_dn_vec": rng.poisson(1.0, (5, 1314)).tolist()}
                for m in ("paired", "cs_only", "unpaired")]
        null = permutation_null(rows, n_perm=2, vector="dn")
        self.assertEqual(set(null["paired"]), set(DN_METRICS))
        with self.assertRaises(ValueError):
            evaluate_row({"mode": "paired", "seed": 0,
                          "pre_dn_vec": [[0] * 97], "post_dn_vec": [[0] * 97]}, "dn")


if __name__ == "__main__":
    unittest.main()
