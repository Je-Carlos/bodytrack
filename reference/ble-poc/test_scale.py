import unittest
from scale_test import decode


def packet(flags, weight=16480, impedance=485, unit=2):
    return bytes([unit, flags]) + bytes(7) + impedance.to_bytes(2, 'little') + weight.to_bytes(2, 'little')


class DecodeTests(unittest.TestCase):
    def test_complete(self):
        self.assertEqual(decode(packet(0x22)), {
            'weight_kg': 82.4, 'stable': True, 'removed': False, 'impedance_ohm': 485})

    def test_weight_only(self):
        self.assertIsNone(decode(packet(0x20))['impedance_ohm'])

    def test_unstable(self):
        self.assertFalse(decode(packet(0))['stable'])

    def test_removed(self):
        self.assertTrue(decode(packet(0xa0))['removed'])

    def test_invalid_impedance(self):
        for value in (0, 3000, 65535):
            self.assertIsNone(decode(packet(0x22, impedance=value))['impedance_ohm'])

    def test_length(self):
        self.assertIsNone(decode(b'\x02'))

    def test_pounds(self):
        self.assertAlmostEqual(decode(packet(0x20, weight=18000, unit=3))['weight_kg'], 81.647)

    def test_unknown_unit(self):
        self.assertIsNone(decode(packet(0x20, unit=0))['weight_kg'])


if __name__ == '__main__':
    unittest.main()
