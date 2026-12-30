"""Dual timestamp policy and RViz routing without a GPU or ROS installation."""
import importlib.util
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('sync_detections', ROOT / 'docker/sync_detections.py')
sync = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sync)


class DualTests(unittest.TestCase):
    def test_pair_once_in_either_order(self):
        p = sync.Pairer(10)
        self.assertIsNone(p.add(1, 100, 'right'))
        self.assertEqual(p.add(0, 110, 'left'), ('left', 'right', -10))
        self.assertIsNone(p.add(0, 110, 'duplicate'))
        self.assertIsNone(p.add(1, 110, 'next'))
        self.assertIsNone(p.add(0, 0, 'invalid'))

    def test_drop_stale_and_recover_after_gap(self):
        p = sync.Pairer(2, depth=2)
        for stamp in range(1, 100):
            p.add(0, stamp, stamp)
        self.assertEqual(len(p.pending[0]), 2)
        self.assertIsNone(p.add(1, 102, 'right'))
        self.assertEqual(p.add(0, 103, 'left'), ('left', 'right', -1))

    def test_loop_clears_previous_pass(self):
        p = sync.Pairer(2)
        p.add(0, 50, 'old')
        p.add(0, 10, 'new')
        self.assertEqual(p.add(1, 11, 'other'), ('new', 'other', 1))
        self.assertIsNone(p.add(1, 50, 'late'))

    def test_viewer_routes(self):
        with tempfile.TemporaryDirectory() as tmp:
            script = """
                set -eu
                source tools/dual_viewer.sh
                rviz2() { cp "$2" "$RESULT/$4"; while [[ ! -f $RESULT/second || ! -f $RESULT/ouster1_lidar ]]; do sleep .02; done; }
                pp_dual_viewer rviz/ouster.rviz
            """
            env = dict(os.environ, RESULT=tmp, PP_OUSTER1_FRAME='ouster1_lidar', PP_OUSTER2_FRAME='second')
            subprocess.run(['bash', '-c', script], cwd=ROOT, env=env, check=True, timeout=5)
            for n, frame in enumerate(['ouster1_lidar', 'second'], 1):
                config = (Path(tmp) / frame).read_text()
                for topic in ['point_cloud', 'bbox', 'bbox/count']:
                    self.assertIn(f'Value: /ouster{n}/{topic}\n', config)
