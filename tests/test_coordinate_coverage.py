"""Range clipping and source-order capacity controls for geometry diagnostics."""
from pathlib import Path
import sys
import unittest
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
try:
    from audit_coordinate_coverage import coverage, fit_reference_patch
except ImportError:
    coverage=None
@unittest.skipIf(coverage is None,'Requires sourced ROS Jazzy')
class CoverageControls(unittest.TestCase):
    attrs={'point_cloud_range':[-2,-2,-1.4,2,2,4.4],'voxel_size':[.2,.2,5.8],'max_voxels':10000,'max_num_points_per_voxel':32}
    def test_inclusive_lower_exclusive_upper_bounds(self):
        p=np.array([[.1,.1,-1.4,.5],[.1,.1,-1.5,.5],[.1,.1,4.4,.5],[2.,.1,0.,.5]],dtype=np.float32)
        r,k=coverage(p,self.attrs);self.assertEqual(r['in_model_range'],1);self.assertEqual(r['below_z_min'],1);self.assertEqual(r['above_z_max'],1);self.assertEqual(k.tolist(),[True,False,False,False])
    def test_range_eligible_lower_point_can_be_lost_to_first32(self):
        p=np.array([[.1,.1,1.,.5]]*32+[[.1,.1,-1.,.5]],dtype=np.float32)
        r,k=coverage(p,self.attrs,[.1,.1,.5]);self.assertEqual(r['in_model_range'],33);self.assertEqual(r['first32_selected'],32);self.assertFalse(k[-1]);self.assertEqual(r['diagnostic_neighborhood']['range_rejected'],0);self.assertEqual(r['diagnostic_neighborhood']['range_eligible_lost_to_capacity'],1)
    def test_plane_fit_does_not_claim_calibration(self):
        rng=np.random.default_rng(42);xy=rng.uniform(-.4,.4,(500,2))+[3,0]
        p=np.column_stack((xy,np.full(500,-1.5),np.ones(500)))
        fit=fit_reference_patch(p,np.array([3,0,-1.5]),.6)
        self.assertTrue(fit['numerical_fit_passes']);self.assertFalse(fit['calibration_accepted'])
        self.assertAlmostEqual(fit['plane_z_at_origin'],-1.5,places=6)

    def test_zero_xyz_refused_for_this_reference(self):
        with self.assertRaises(ValueError):coverage(np.array([[0,0,0,.5]],dtype=np.float32),self.attrs)
if __name__=='__main__':unittest.main()
