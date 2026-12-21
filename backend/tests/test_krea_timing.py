import unittest

from core.krea_timing import count_characters, estimate_tokens, sampling_multiplier


class KreaSureTest(unittest.TestCase):
    def test_character_estimate(self):
        self.assertEqual(count_characters("abç"), (3, 1))
        self.assertEqual(estimate_tokens(0), 0)
        self.assertGreater(estimate_tokens(1000), estimate_tokens(500))
        self.assertGreater(estimate_tokens(100, 100), estimate_tokens(100))

    def test_estimate_curve_is_heuristic_and_monotonic(self):
        self.assertEqual(sampling_multiplier(128), 1)
        self.assertAlmostEqual(sampling_multiplier(2695), 5.4)
        self.assertGreater(sampling_multiplier(512), sampling_multiplier(256))


if __name__ == "__main__":
    unittest.main()
