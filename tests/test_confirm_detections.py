import unittest
from tools.confirm_detections import Tracker


class ConfirmationTest(unittest.TestCase):
    def setUp(self):
        self.tracker = Tracker()
        self.tick = 0

    def scan(self, *points):
        self.tick += 50000000
        return self.tracker.update('lidar', self.tick, [(c, [x, 0.]) for c, x in points])

    def test_confirmation_and_expiration(self):
        self.assertFalse(self.scan(('0', 2)))
        self.assertFalse(self.scan())
        uid = self.scan(('0', 2.2))[0]
        for _ in range(3):
            self.assertFalse(self.scan())
        self.assertEqual(self.scan(('0', 2.4))[0], uid)
        for _ in range(4):
            self.assertFalse(self.scan())
        self.assertFalse(self.scan(('0', 2.5)))

    def test_class_distance_and_one_to_one(self):
        self.scan(('1', 0))
        self.assertFalse(self.scan(('0', 0), ('1', 2)))
        self.assertEqual(len(self.scan(('0', 0), ('0', .1))), 1)

    def test_time_and_frame_reset(self):
        self.scan(('0', 0))
        self.assertTrue(self.scan(('0', 0)))
        self.tick = 0
        self.assertFalse(self.scan(('0', 0)))
        self.assertFalse(self.tracker.update('other', self.tick + 50000000, [('0', [0., 0.])]))
        self.tick += 500000000
        self.assertFalse(self.scan(('0', 0)))
