import unittest
from atu_reference import period_update, deadline_class, frozen_offsets, fractional_reload


class ATUReferenceTests(unittest.TestCase):
    def test_signed_and_fractional_updates(self):
        self.assertEqual(period_update(None, 10), (2560, True))
        self.assertEqual(period_update(2560, 14), (2816, True))
        self.assertEqual(period_update(2816, 14), (3008, True))
        self.assertEqual(period_update(3008, 8), (2768, True))
        self.assertEqual(period_update(257, 1), (256, True))
        self.assertEqual(period_update(256, 0xFFFFFF), (1073741952, True))
        self.assertEqual(period_update(0xFFFFFF00, 1), (3221225344, True))

    def test_invalid_samples(self):
        for interval in (0, 0x1000000, 0xFFFFFFFF):
            self.assertEqual(period_update(None, interval), (None, False))
            self.assertEqual(period_update(3008, interval), (3008, False))

    def test_deadline_horizon(self):
        self.assertEqual(deadline_class(0xFFFFFFFF, 0), "future")
        self.assertEqual(deadline_class(0, 0xFFFFFFFF), "rejected")
        self.assertEqual(deadline_class(0, 0x7FFFFFFF), "future")
        self.assertEqual(deadline_class(0, 0x80000000), "rejected")
        self.assertEqual(deadline_class(7, 7), "immediate")

    def test_fractional_gaps(self):
        self.assertEqual(frozen_offsets(3008, 4), [11, 23, 35, 47])
        self.assertEqual(fractional_reload(3008, 192), (12, 128))
        self.assertEqual(frozen_offsets(65535 * 256 + 128, 2),
                         [65535, 131071])
        self.assertEqual(fractional_reload(65535 * 256 + 128, 128),
                         (65536, 0))


if __name__ == "__main__":
    unittest.main()
