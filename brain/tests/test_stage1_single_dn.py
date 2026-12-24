"""Fast numpy checks for the Stage 1.7 per-DN scan."""
import sys
import unittest
from pathlib import Path

import numpy as np

MALECNS = Path(__file__).resolve().parents[1] / "malecns"
sys.path.insert(0, str(MALECNS))
from stage1_single_dn import (  # noqa: E402
    bh_qvalues, one_sample_t, per_dn_delta, scan,
)


class Stage1SingleDNTest(unittest.TestCase):
    def test_per_dn_delta_uses_post_minus_pre_probe_means(self):
        rows = []
        for mode, pre, post in [
            ("paired", [[1, 2], [3, 4]], [[5, 2], [5, 4]]),
            ("cs_only", [[1, 2], [3, 4]], [[1, 2], [3, 4]]),
            ("unpaired", [[1, 2], [3, 4]], [[1, 2], [3, 4]]),
        ]:
            rows.append({"mode": mode, "seed": 0, "pre_dn_vec": pre,
                         "post_dn_vec": post})
        delta = per_dn_delta(rows)
        np.testing.assert_allclose(delta["paired"][0], [3.0, 0.0])
        np.testing.assert_allclose(delta["cs_only"][0], [0.0, 0.0])

    def test_one_sample_t_and_bh_are_ordered(self):
        diff = np.array([[1.0, 2.0], [2.0, 2.0], [3.0, 2.0]])
        t, mean, se = one_sample_t(diff)
        np.testing.assert_allclose(mean, [2.0, 2.0])
        self.assertAlmostEqual(t[0], 2.0 / (1.0 / np.sqrt(3)))
        self.assertEqual(t[1], 0.0)  # zero variance -> 0 rather than nan
        q = bh_qvalues(np.array([.01, .04, .03, .2]))
        self.assertTrue(np.all((q >= 0) & (q <= 1)))
        self.assertLessEqual(q[0], q[2])

    def test_scan_finds_a_planted_unit_and_reports_shape(self):
        rng = np.random.default_rng(0)
        a = rng.normal(0.0, 0.1, (30, 12))
        b = rng.normal(0.0, 0.1, (30, 12))
        a[:, 5] += 1.0
        res = scan(a, b, n_perm=50, rng=np.random.default_rng(1))
        self.assertEqual(res["argmax_dn"], 5)
        self.assertEqual(len(res["top"]), 10)
        self.assertEqual(res["n_perm"], 50)
        self.assertGreaterEqual(res["max_t_perm_p"], 1 / 51)
        self.assertLessEqual(res["max_t_perm_p"], 1.0)


if __name__ == "__main__":
    unittest.main()
