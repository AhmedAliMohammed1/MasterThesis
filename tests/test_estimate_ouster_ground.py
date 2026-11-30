"""Synthetic controls for approximate ground diagnostics, not calibration."""
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
try:
    import numpy as np
    from estimate_ouster_ground import estimate
except ImportError:
    estimate=None

@unittest.skipIf(estimate is None,'Requires sourced ROS Jazzy and numpy')
class GroundEstimateControls(unittest.TestCase):
    def test_known_tilted_ground_with_objects_and_extreme_outliers(self):
        rng=np.random.default_rng(42)
        xy=rng.uniform(-10,10,(12000,2))
        ground=np.column_stack((xy,-1.5-.05*xy[:,0]+.02*xy[:,1]+rng.normal(0,.004,len(xy))))
        objects=ground.copy();objects[:,2]+=rng.uniform(.2,1.3,len(objects))
        points=np.concatenate((ground,objects,[[2,2,-100],[3,3,float('nan')]]))
        result=estimate(points)
        self.assertTrue(result['accepted'],result)
        self.assertAlmostEqual(result['vertical_height_above_plane_at_xy_origin_m'],1.5,delta=.03)
        self.assertLess(result['median_inlier_residual_m'],.01)

    def test_insufficient_support_is_rejected(self):
        result=estimate(np.array([[2,2,-1],[3,3,-1]],dtype=float))
        self.assertFalse(result['accepted'])

if __name__=='__main__':unittest.main()
