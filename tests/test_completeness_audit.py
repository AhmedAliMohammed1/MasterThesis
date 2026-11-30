"""Count and payload contracts, including repeated source timestamps."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace
import unittest

PATH = Path(__file__).resolve().parents[1] / 'tools/audit_ouster_completeness.py'
spec = importlib.util.spec_from_file_location('audit_completeness', PATH)
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


class CompletenessChecks(unittest.TestCase):
    def test_repeated_headers_require_each_payload_occurrence(self):
        header = [3, 850034208, 'lidar']
        first = audit.identity([header, 'payload A'])
        second = audit.identity([header, 'payload B'])
        self.assertTrue(audit.discrepancy([first, second], [first, second])['ordered_equal'])
        missing = audit.discrepancy([first, second], [second])
        self.assertEqual(missing['missing'], 1)
        self.assertEqual(missing['unexpected_or_excess'], 0)
        self.assertFalse(missing['ordered_equal'])

    def test_equal_totals_cannot_hide_a_duplicate_and_a_missing_scan(self):
        result = audit.discrepancy(['A', 'B'], ['A', 'A'])
        self.assertEqual(result['missing'], 1)
        self.assertEqual(result['unexpected_or_excess'], 1)
        self.assertFalse(result['ordered_equal'])

    def test_reordering_is_distinct_from_loss(self):
        result = audit.discrepancy(['A', 'B'], ['B', 'A'])
        self.assertEqual(result['missing'], 0)
        self.assertEqual(result['unexpected_or_excess'], 0)
        self.assertFalse(result['ordered_equal'])

    def test_detection_signature_preserves_values_and_float_bits(self):
        class Message:
            def __init__(self):
                self.score = 0.5
                self.center = [0.0, 1.0]
            def get_fields_and_field_types(self):
                return {'score': 'double', 'center': 'sequence<double>'}
        msg = Message()
        first = audit.detection_signature(msg)
        class FloatArray:
            def tolist(self):
                return [0.0, 1.0]
        msg.center = FloatArray()  # ROS covariance fields can be NumPy arrays.
        self.assertEqual(first, audit.detection_signature(msg))
        msg.center = [0.0, 1.0]
        self.assertEqual(first, audit.detection_signature(msg))
        msg.score = .5001
        self.assertNotEqual(first, audit.detection_signature(msg))
        msg.score = .5
        msg.center[0] = -0.0
        self.assertNotEqual(first, audit.detection_signature(msg))

    def test_signature_detects_payload_bits_and_layout_changes(self):
        field = SimpleNamespace(name='x', offset=0, datatype=7, count=1)
        msg = SimpleNamespace(width=1, height=1, point_step=4, row_step=4,
                              is_bigendian=False, is_dense=False, fields=[field],
                              data=b'\x01\x00\xc0\x7f')  # A specific NaN payload.
        before = audit.cloud_signature(msg)
        msg.data = b'\x02\x00\xc0\x7f'
        self.assertNotEqual(before, audit.cloud_signature(msg))
        msg.data = b'\x01\x00\xc0\x7f'
        self.assertEqual(before, audit.cloud_signature(msg))
        field.offset = 1
        self.assertNotEqual(before, audit.cloud_signature(msg))


if __name__ == '__main__':
    unittest.main()
