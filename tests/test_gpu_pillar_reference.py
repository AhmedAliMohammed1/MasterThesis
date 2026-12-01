import importlib.util
from pathlib import Path
import unittest
import numpy as np

spec = importlib.util.spec_from_file_location('checker', Path(__file__).resolve().parents[1] / 'tools/check_gpu_pillar_features.py')
checker = importlib.util.module_from_spec(spec)
spec.loader.exec_module(checker)

class PillarReferenceTest(unittest.TestCase):
    def test_hand_calculated_features_and_padding(self):
        attrs = dict(point_cloud_range=[-2,-2,-1,2,2,1], voxel_size=[1,1,2], max_voxels=2, max_num_points_per_voxel=3)
        points = np.array([[.25,.25,-.5,.5],[.75,.75,.5,1]], dtype=np.float32)
        features, coords, selected = checker.expected_features(points, attrs)
        np.testing.assert_array_equal(coords, [[0,0,2,2]])
        np.testing.assert_array_equal(selected, [0,1])
        np.testing.assert_array_equal(features, [[[.25,.25,-.5,.5,-.25,-.25,-.5,-.25,-.25,-.5], [.75,.75,.5,1,.25,.25,.5,.25,.25,.5], [0]*10]])

    def test_origin_is_valid_but_padding_is_excluded(self):
        attrs = dict(point_cloud_range=[-1,-1,-1,1,1,1], voxel_size=[1,1,2], max_voxels=2, max_num_points_per_voxel=3)
        points = np.array([[0,0,0,0]], dtype=np.float32)
        features, _, _, counts = checker.expected_features(points, attrs, return_counts=True)
        occupied = np.arange(3)[None,:] < counts[:,None]
        self.assertEqual(len(features[:,:,:3][occupied]), 1)
        np.testing.assert_array_equal(counts, [1])

    def test_first_points_capacity_and_upper_bound(self):
        attrs = dict(point_cloud_range=[0,0,0,2,2,2], voxel_size=[1,1,2], max_voxels=1, max_num_points_per_voxel=1)
        points = np.array([[.25,.25,.5,1],[.5,.5,.5,1],[1.5,1.5,.5,1],[2,0,0,1],[np.nan,0,0,1]], dtype=np.float32)
        _, coords, selected = checker.expected_features(points, attrs)
        np.testing.assert_array_equal(selected, [0])
        np.testing.assert_array_equal(coords, [[0,0,0,0]])

if __name__ == '__main__': unittest.main()
