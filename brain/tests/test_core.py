"""CPU-only checks for the shared encoding/decoder pieces (no dataset, no GPU).

Run from the repo root:  python brain/tests/test_core.py -v
"""
import sys
import unittest
from pathlib import Path

import numpy as np
import torch

MALECNS = Path(__file__).resolve().parents[1] / "malecns"
sys.path.insert(0, str(MALECNS))

import encoding  # noqa: E402
from decoder import Decoder, features_from_history, load_decoder, window_features  # noqa: E402


class EncodingTest(unittest.TestCase):
    def channels(self, t, hit=0.0, kind="tap", dur=0.0):
        return dict(encoding.drive_channels(t, hit, kind, dur))

    def test_tap_ramp_ends_at_hit(self):
        self.assertAlmostEqual(self.channels(-320.0)[0], 0.0)
        self.assertAlmostEqual(self.channels(-160.0)[0], 170.0)
        self.assertAlmostEqual(self.channels(0.0)[0], 340.0)
        self.assertEqual(self.channels(1.0), {})
        self.assertEqual(self.channels(-320.1), {})

    def test_unknown_kind_is_treated_like_tap(self):
        self.assertEqual(self.channels(-100.0, kind="boss"), {0: self.channels(-100.0)[0]})

    def test_hold_keeps_hold_channel_and_release_is_early(self):
        # sustained hold until dur-100, then the release channel for 64 ms
        at_mid = self.channels(200.0, kind="hold", dur=500.0)
        self.assertEqual(at_mid, {1: 340.0})
        at_release = self.channels(400.0, kind="hold", dur=500.0)
        self.assertIn(3, at_release)
        self.assertNotIn(1, self.channels(401.0, kind="hold", dur=500.0))
        self.assertIn(3, self.channels(463.9, kind="hold", dur=500.0))
        self.assertNotIn(3, self.channels(464.0, kind="hold", dur=500.0))
        self.assertEqual(self.channels(500.0, kind="hold", dur=500.0), {})

    def test_rapid_is_50ms_pulses_of_20ms(self):
        self.assertIn(2, self.channels(1.0, kind="rapid", dur=400.0))
        self.assertIn(2, self.channels(19.9, kind="rapid", dur=400.0))
        self.assertNotIn(2, self.channels(20.0, kind="rapid", dur=400.0))
        self.assertNotIn(2, self.channels(49.9, kind="rapid", dur=400.0))
        self.assertIn(2, self.channels(50.0, kind="rapid", dur=400.0))
        self.assertNotIn(2, self.channels(400.1, kind="rapid", dur=400.0))


class FeaturesTest(unittest.TestCase):
    def test_online_history_matches_window_features(self):
        rng = np.random.default_rng(3)
        pcs = rng.standard_normal((20, 5)).astype(np.float32)
        W, D = 6, 3
        X = window_features(pcs, W, D)
        for i in (5, 6, 12, 19):   # full history; the first W-1 frames are a boundary case
            hist = [pcs[i - k] for k in range(min(W, i + 1))]
            got = features_from_history(hist, W, D)
            np.testing.assert_allclose(got, X[i], rtol=1e-6)

    def test_history_is_causal(self):
        pcs = np.zeros((8, 2), dtype=np.float32)
        X = window_features(pcs, 4, 2)
        changed = pcs.copy()
        changed[-1] = 1.0
        X2 = window_features(changed, 4, 2)
        self.assertTrue(np.array_equal(X[:-1], X2[:-1]))   # earlier rows unchanged
        self.assertFalse(np.array_equal(X[-1], X2[-1]))


class DecoderTest(unittest.TestCase):
    def test_artifact_loads_and_forward_shape(self):
        model, art = load_decoder(MALECNS / "decoder_model.pt",
                                  MALECNS / "decoder_artifacts.npz", "cpu")
        din = int(art["pca_components"].shape[0]) * (int(art["W"]) + int(art["D"]))
        self.assertEqual(art["pca_components"].shape[0], 128)
        self.assertEqual(model.net[0].in_features, din)
        with torch.no_grad():
            out = model(torch.zeros(1, din))
        self.assertEqual(tuple(out.shape), (1, 3))
        self.assertEqual(model.training, False)

    def test_randdecoder_shape_matches(self):
        model = Decoder(3072)
        self.assertEqual(model.net[-1].out_features, 3)


if __name__ == "__main__":
    unittest.main()
