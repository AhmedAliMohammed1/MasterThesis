import importlib.util
from pathlib import Path
import sys
import unittest
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from investigate_detection_repeatability import voxel_controls, canonical_rows
from analyze_voxel_repeats import compare_voxels


class RepeatabilityTests(unittest.TestCase):
    def test_stable_first_points_and_first_pillars(self):
        attrs = {'point_cloud_range': [0, 0, -1, 4, 4, 1], 'voxel_size': [1, 1, 2],
                 'max_voxels': 2, 'max_num_points_per_voxel': 2}
        points = np.array([[2.1, 0, 0, 1], [1.1, 0, 0, 2], [2.2, 0, 0, 3],
                           [2.3, 0, 0, 4], [0.1, 0, 0, 5], [1.2, 0, 0, 6],
                           [4, 0, 0, 7], [-0.1, 0, 0, 8]], dtype='<f4')
        controls, stats = voxel_controls(points, attrs)
        np.testing.assert_array_equal(controls['capped'], points[[0, 1, 2, 5]])
        np.testing.assert_array_equal(controls['single'], points[[0, 1]])
        self.assertEqual(stats['pillars_above_capacity'], 1)
        self.assertEqual(stats['points_above_pillar_capacity'], 1)

    def test_canonical_keeps_duplicate_rows(self):
        rows = np.array([[1, 2], [3, 4], [1, 2]], dtype='<f4')
        self.assertEqual(canonical_rows(rows), canonical_rows(rows[::-1]))
        self.assertNotEqual(canonical_rows(rows), canonical_rows(rows[:2]))

    def test_voxel_comparison_ignores_only_order(self):
        first = np.zeros((32, 10), dtype='<f4')
        first[0, :4] = [1, 2, 3, .5]
        other = first[::-1].copy()
        key = (0, 0, 1, 2)
        self.assertEqual(compare_voxels({key: first}, {key: other})['pillars_with_any_feature_variation'], 0)
        other[31, 4] = .01
        comparison = compare_voxels({key: first}, {key: other})
        self.assertEqual(comparison['pillars_with_different_selected_xyzi'], 0)
        self.assertEqual(comparison['pillars_with_feature_variation_and_same_selected_xyzi'], 1)
        other[31, 0] = 1.1
        self.assertEqual(compare_voxels({key: first}, {key: other})['pillars_with_different_selected_xyzi'], 1)

    def test_coordinate_loss_cannot_pass(self):
        first = {(0, 0, 1, 2): np.zeros((32, 10), dtype='<f4')}
        comparison = compare_voxels(first, {})
        self.assertEqual(comparison['missing_coordinates'], 1)


if __name__ == '__main__':
    unittest.main()
