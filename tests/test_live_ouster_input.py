"""Controls for the read-only compatibility observer (requires ROS and numpy)."""
from copy import deepcopy
import json
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
try:
    from audit_live_ouster_input import compare
    from sensor_msgs.msg import PointCloud2, PointField
except ImportError:
    compare = None


@unittest.skipIf(compare is None, 'Requires sourced ROS Jazzy and numpy')
class LiveInputControls(unittest.TestCase):
    def setUp(self):
        self.contract = json.loads((Path(__file__).resolve().parents[1] / 'config/model_contract.json').read_text())
        self.raw = PointCloud2(height=1, width=3, point_step=16, row_step=48)
        self.raw.fields = [PointField(name=n, offset=i*4, datatype=7 if i<3 else 2, count=1)
                           for i, n in enumerate(('x', 'y', 'z', 'reflectivity'))]
        self.raw.data = b''.join(struct.pack('<fffB3x', *p) for p in
                                [(1., 2., 0., 255), (1.01, 2.01, 0., 128), (float('nan'), 0., 0., 0)])
        self.adapted = deepcopy(self.raw)
        self.adapted.fields[-1] = PointField(name='intensity', offset=12, datatype=7, count=1)
        self.adapted.data = b''.join(struct.pack('<ffff', *p) for p in
                                    [(1., 2., 0., 1.), (1.01, 2.01, 0., 128/255), (float('nan'), 0., 0., 0.)])

    def test_valid_conversion_with_nonfinite_slot(self):
        result = compare(self.raw, self.adapted, 255, self.contract)
        self.assertEqual(result['finite_xyzi'], 2)
        self.assertTrue(result['xyz_bits_preserved'])

    def test_changed_coordinates_are_rejected(self):
        self.adapted.data = bytes(48)
        with self.assertRaisesRegex(ValueError, 'XYZ bits'):
            compare(self.raw, self.adapted, 255, self.contract)

    def test_wrong_normalization_is_rejected(self):
        data = bytearray(self.adapted.data)
        struct.pack_into('<f', data, 12, 0.5)
        self.adapted.data = bytes(data)
        with self.assertRaisesRegex(ValueError, 'Intensity'):
            compare(self.raw, self.adapted, 255, self.contract)

    def test_wrong_output_stride_is_rejected(self):
        self.adapted.point_step = 32
        with self.assertRaisesRegex(ValueError, 'layout'):
            compare(self.raw, self.adapted, 255, self.contract)

    def test_header_change_is_rejected(self):
        self.adapted.header.frame_id = 'wrong'
        with self.assertRaisesRegex(ValueError, 'Header'):
            compare(self.raw, self.adapted, 255, self.contract)


if __name__ == '__main__':
    unittest.main()
