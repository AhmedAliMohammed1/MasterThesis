"""Controls for literal diagnostic translation, with no production changes."""
from pathlib import Path
import sys
import unittest
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
from try_z_offset import shift_points, transform_points, inverse_boxes
class ZOffsetTests(unittest.TestCase):
    def test_literal_negative_offset_and_other_features_preserved(self):
        p=np.array([[1.,-0.,-.96,.25],[2.,3.,1.,.75]],dtype='<f4');before=p.copy()
        out=shift_points(p,-1.5)
        np.testing.assert_array_equal(out[:,[0,1,3]].view('<u4'),p[:,[0,1,3]].view('<u4'))
        np.testing.assert_allclose(out[:,2],[-2.46,-.5],rtol=0,atol=1e-6)
        np.testing.assert_array_equal(p.view('<u4'),before.view('<u4'))
    def test_baseline_preserves_bits_and_does_not_alias(self):
        p=np.array([[-0.,1.,-0.,.5]],dtype='<f4');out=shift_points(p,0.)
        self.assertEqual(out.tobytes(),p.tobytes());out[0,0]=4;self.assertEqual(p[0,0],0)
    def test_half_turn_preserves_z_intensity_and_is_reversible(self):
        p=np.array([[1.,-2.,-.8,.25],[-0.,3.,1.,.75]],dtype='<f4')
        q=transform_points(p,0,True)
        np.testing.assert_array_equal(q[:,2:].view('<u4'),p[:,2:].view('<u4'))
        np.testing.assert_array_equal(transform_points(q,0,True).view('<u4'),p.view('<u4'))
        np.testing.assert_allclose(q[0,:2],[-1,2])
    def test_box_inverse_undoes_translation_and_heading(self):
        b=np.array([[1.,2.,.5,4.,2.,1.5,np.pi,0,.8]],dtype='<f4')
        q=inverse_boxes(b,-1.5,True)
        np.testing.assert_allclose(q[0,:3],[-1,-2,2.])
        self.assertAlmostEqual(q[0,6],0,places=6)
        np.testing.assert_array_equal(q[:,3:6],b[:,3:6])

    def test_invalid_inputs_rejected(self):
        for p,offset in [(np.ones((2,3)),1),(np.array([[1,2,np.nan,4]]),1),(np.ones((2,4)),np.inf),(np.full((2,4),np.finfo(np.float32).max),np.finfo(np.float32).max)]:
            with self.assertRaises(ValueError):shift_points(p,offset)
if __name__=='__main__':unittest.main()
