"""CPU checks for the optional three-factor plasticity rules (needs the MaleCNS files).

Run from the repo root:  python brain/tests/test_plasticity.py -v
The encoding/decoder tests in test_core.py still run without the dataset.
"""
import sys
import unittest
from pathlib import Path

import numpy as np
import torch

MALECNS = Path(__file__).resolve().parents[1] / "malecns"
sys.path.insert(0, str(MALECNS))
HAS_DATA = (MALECNS / "graph.parquet").exists() and (MALECNS / "neurons.parquet").exists()


@unittest.skipUnless(HAS_DATA, "MaleCNS parquet files are not present")
class PlasticityTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from brain import Brain
        cls.Brain = Brain
        cls.b = Brain(dt=2.0, device="cpu", gain=0.62, min_synapses=5, plasticity=True)
        cls.w0 = cls.b.plastic_weights()
        cls.bdn = Brain(dt=2.0, device="cpu", gain=0.62, min_synapses=5,
                        plasticity=True, plastic_target="mbon_dn")

    def setUp(self):
        b = self.b
        b.set_plastic_weights(self.w0)
        b.elig.zero_()
        b.plastic_updates = 0
        b.plastic_da_sum = 0.0
        bd = self.bdn
        bd.set_plastic_weights(bd.plastic_w0.cpu().numpy())
        bd.elig.zero_()
        bd.plastic_updates = 0
        bd.plastic_da_sum = 0.0

    def test_only_kc_to_mbon_edges_are_selected(self):
        b = self.b
        self.assertEqual(b.plastic_idx.numel(), 33496)
        cls = b.neur["class"].fillna("").to_numpy()
        self.assertTrue((cls[b.plastic_pre.cpu().numpy()] == "Kenyon_Cell").all())
        self.assertTrue((cls[b.plastic_post.cpu().numpy()] == "MBON").all())
        self.assertTrue((self.w0 > 0).all())

    def test_reward_is_eta_times_eligibility_and_zero_is_a_noop(self):
        b = self.b
        b.elig[:5] = 1.0
        expected = self.w0.copy()
        expected[:5] += b.eta
        b.reward(1.0)
        np.testing.assert_allclose(b.plastic_weights(), expected, rtol=0, atol=1e-5)
        # da == 0 counts the update but never reads eligibility into the weights
        b.reward(0.0)
        np.testing.assert_allclose(b.plastic_weights(), expected, rtol=0, atol=1e-6)
        self.assertEqual(b.plastic_updates, 2)
        self.assertEqual(b.plastic_da_sum, 1.0)

    def test_negative_da_depresses_only_the_traced_edges(self):
        b = self.b
        b.elig[100:110] = 0.5
        expected = self.w0.copy()
        expected[100:110] -= b.eta * 0.5
        b.reward(-1.0)
        np.testing.assert_allclose(b.plastic_weights(), expected, rtol=0, atol=1e-5)

    def test_snapshot_roundtrip_and_clamp(self):
        b = self.b
        b.elig[:3] = 1.0
        b.reward(1.0)
        snap = b.plastic_weights()
        self.assertFalse(np.array_equal(snap, self.w0))
        b.set_plastic_weights(self.w0)
        np.testing.assert_array_equal(b.plastic_weights(), self.w0)
        b.set_plastic_weights(snap)
        np.testing.assert_allclose(b.plastic_weights(), snap, rtol=0, atol=1e-6)
        b.set_plastic_weights(np.full_like(snap, 1e9))  # clamped to plastic_hi
        self.assertLessEqual(float(b.plastic_weights().max()), float(b.plastic_hi.max()))

    def test_reward_clamps_at_both_bounds(self):
        b = self.b
        b.elig[:4] = 1e9
        b.reward(1.0)
        np.testing.assert_allclose(b.plastic_weights()[:4],
                                   b.plastic_hi[:4].cpu().numpy(), rtol=0, atol=1e-5)
        b.elig[:4] = 1e9
        b.reward(-1.0)
        np.testing.assert_allclose(b.plastic_weights()[:4],
                                   b.plastic_lo[:4].cpu().numpy(), rtol=0, atol=1e-5)

    def test_spikes_leave_an_eligibility_trace_at_kc_pre_and_mbon_post(self):
        b = self.b
        self.assertEqual(float(b.elig.abs().sum()), 0.0)
        group = torch.as_tensor(b.alpn_l[:86], dtype=torch.long)
        b.step({group: 340.0}, 20)
        self.assertGreater(float(b.elig.max()), 0.0)
        self.assertGreater(int((b.elig > 0).sum()), 0)

    def test_mbon_to_dn_target_selects_151_signed_edges(self):
        b = self.bdn
        self.assertEqual(b.plastic_idx.numel(), 151)
        cls = b.neur["class"].fillna("").to_numpy()
        sup = b.neur["superclass"].fillna("").to_numpy()
        self.assertTrue((cls[b.plastic_pre.cpu().numpy()] == "MBON").all())
        self.assertTrue((sup[b.plastic_post.cpu().numpy()] == "descending_neuron").all())
        self.assertEqual(int((b.plastic_w0 > 0).sum()), 72)
        self.assertEqual(int((b.plastic_w0 < 0).sum()), 79)

    def test_mbon_to_dn_reward_strengthens_in_each_weight_sign(self):
        b = self.bdn
        pos = int((b.plastic_w0 > 0).nonzero()[0])
        neg = int((b.plastic_w0 < 0).nonzero()[0])
        b.elig[pos] = 1.0
        b.elig[neg] = 1.0
        w = b.plastic_weights()
        b.reward(1.0)
        w1 = b.plastic_weights()
        self.assertAlmostEqual(float(w1[pos] - w[pos]), b.eta, places=4)
        self.assertAlmostEqual(float(w1[neg] - w[neg]), -b.eta, places=4)
        b.set_plastic_weights(w)
        b.elig.zero_()
        b.elig[neg] = 1e9
        b.reward(-1.0)   # depression reaches the bound closest to zero, never flips sign
        self.assertAlmostEqual(float(b.plastic_weights()[neg]), float(b.plastic_hi[neg]))
        self.assertLess(float(b.plastic_hi[neg]), 0.0)


if __name__ == "__main__":
    unittest.main()
