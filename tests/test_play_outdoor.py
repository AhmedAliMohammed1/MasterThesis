import os
from pathlib import Path
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'tools/play_outdoor.sh'


class OutdoorPlayback(unittest.TestCase):
    def test_sensor_selection_and_mount(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            bag = root / 'ouster_outside/fip_20261126_184112_0.mcap'
            bag.parent.mkdir()
            bag.touch()
            docker = root / 'docker'
            docker.write_text('#!/bin/bash\nprintf "%s\\n" "$@"\n')
            docker.chmod(0o755)
            env = dict(PATH=folder + ':' + os.environ['PATH'], PP_ROSBAGS_DIR=folder,
                       PP_IMAGE='test:local', PP_BAG_RATE='1')
            for sensor in ['1', '2']:
                result = subprocess.run(['bash', str(SCRIPT), sensor, '--loop'], env=env,
                                        text=True, capture_output=True, check=True, timeout=5)
                args = result.stdout.splitlines()
                self.assertEqual(args[args.index('--topics') + 1], '/ouster' + sensor + '/points')
                self.assertIn(f'type=bind,source={bag},target=/bag.mcap,readonly', args)
                self.assertIn('test:local', args)
                self.assertIn('--loop', args)
                self.assertEqual(args[args.index('--rate') + 1], '1')
            result = subprocess.run(['bash', str(SCRIPT), '3'], env=env, capture_output=True)
            self.assertEqual(result.returncode, 2)
            self.assertFalse(result.stdout)
