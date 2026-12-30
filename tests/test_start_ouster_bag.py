"""Primary and historical bag routing without starting real Docker containers."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'tools/start_ouster_bag.sh'


class FreshBagLauncherTests(unittest.TestCase):
    def launch(self, args=(), missing_bag=False, **settings):
        with tempfile.TemporaryDirectory(prefix='ouster bag ') as folder:
            root = Path(folder)
            data = root / 'original'
            for name, filename in (('raw01', 'ouster1_raw_01_0-001.mcap'),
                                   ('ouster1', 'ouster1_raw_02_0-001.mcap'),
                                   ('ouster_outside', 'fip_20261126_184112_0.mcap')):
                bag = data / name
                bag.mkdir(parents=True)
                if not missing_bag:
                    (bag / filename).write_bytes(b'original bytes')
            coda = data / 'replay'
            coda.mkdir()
            if not missing_bag:
                (coda / 'metadata.yaml').write_text('fixture')
                (coda / 'coda.db3').write_bytes(b'original bytes')
            for name in ('dry', '30mmh', '100mmh'):
                bag = data / ('digitrans_40kmh_' + name)
                bag.mkdir(parents=True)
                if not missing_bag:
                    (bag / 'metadata.yaml').write_text('fixture')
                    (bag / 'original.mcap').write_bytes(b'original bytes')
            docker = root / 'docker'
            capture = root / 'calls.jsonl'
            docker.write_text('''#!/usr/bin/env python3
import json,os,sys
args=sys.argv[1:]
with open(os.environ['BAG_TEST_CALLS'],'a') as output:output.write(json.dumps(args)+'\\n')
if args[:2]==['container','inspect']:sys.exit(0 if os.environ.get('BAG_TEST_EXISTING')=='1' else 1)
if args[:2]==['image','inspect']:sys.exit(1 if os.environ.get('BAG_TEST_NO_IMAGE')=='1' else 0)
if args[0] not in ('info','run'):sys.exit('Unexpected mutation')
''')
            docker.chmod(0o755)
            env = dict(os.environ)
            for key in ('PP_LARGE_CLOUD_SHM', 'PP_IMAGE', 'PP_OUSTER_CONTAINER', 'PP_BAG_RATE', 'PP_BAG_LOOP',
                        'PP_BAG_READ_AHEAD', 'PP_BAG_DELAY', 'PP_BAG_QOS', 'PP_ROSBAGS_DIR', 'PP_OUSTER_FRESH_DIR', 'ROS_DOMAIN_ID',
                        'RMW_IMPLEMENTATION', 'OUSTER_POINT_CLOUD_TOPIC', 'PP_CODA_DIR', 'POINT_CLOUD_TOPIC'):
                env.pop(key, None)
            env.update(PATH=str(root) + ':' + env['PATH'], BAG_TEST_CALLS=str(capture),
                       PP_OUSTER_FRESH_DIR=str(data), PP_ROSBAGS_DIR=str(data), PP_CODA_DIR=str(data), **settings)
            result = subprocess.run(['bash', str(SCRIPT), *args], env=env,
                                    text=True, capture_output=True, timeout=5)
            calls = [json.loads(line) for line in capture.read_text().splitlines()] if capture.exists() else []
            for path in data.rglob('*.mcap'):
                self.assertEqual(path.read_bytes(), b'original bytes')
            return result, calls

    def test_large_cloud_transport_profile(self):
        result, calls = self.launch(())
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('FASTRTPS_DEFAULT_PROFILES_FILE=/pp-fastdds.xml', calls[-1])
        self.assertTrue(any(v.endswith('target=/pp-fastdds.xml,readonly') for v in calls[-1]))
        result, calls = self.launch((), PP_LARGE_CLOUD_SHM='0')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn('FASTRTPS_DEFAULT_PROFILES_FILE=/pp-fastdds.xml', calls[-1])
        result, calls = self.launch((), PP_LARGE_CLOUD_SHM='invalid')
        self.assertEqual(result.returncode, 2)
        self.assertEqual(calls, [])

    def test_default_mounts_primary_raw01_readonly_without_metadata(self):
        result, calls = self.launch()
        self.assertEqual(result.returncode, 0, result.stderr)
        run = calls[-1]
        self.assertEqual(run[0], 'run')
        self.assertIn('--pull=never', run)
        self.assertIn('pp-infer:jazzy-trt10', run)
        self.assertIn('ROS_DOMAIN_ID=99', run)
        self.assertIn('RMW_IMPLEMENTATION=rmw_fastrtps_cpp', run)
        self.assertIn('--loop', run)
        self.assertNotIn('--remap', run)
        mount = next(v for v in run if 'target=/bag.mcap,readonly' in v)
        self.assertIn('/raw01/ouster1_raw_01_0-001.mcap,target=/bag.mcap,readonly', mount)
        self.assertIn('ouster bag ', mount)
        self.assertEqual(run[run.index('--topics') + 1], '/ouster1/points')
        self.assertEqual(run[run.index('--storage') + 1], 'mcap')
        self.assertIn('/bag.mcap', run)

    def test_read_ahead_is_bounded_and_configurable(self):
        for settings, expected in (({}, '20'), ({'PP_BAG_READ_AHEAD': '5'}, '5')):
            result, calls = self.launch(**settings)
            self.assertEqual(result.returncode, 0, result.stderr)
            run = calls[-1]
            self.assertEqual(run[run.index('--read-ahead-queue-size') + 1], expected)
        for value in ('0', '-1', '1.5', 'abc', '1000000'):
            result, calls = self.launch(PP_BAG_READ_AHEAD=value)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(calls, [])

    def test_reliable_publisher_override_and_recorded_opt_out(self):
        result, calls = self.launch()
        self.assertEqual(result.returncode, 0, result.stderr)
        run = calls[-1]
        self.assertIn('--qos-profile-overrides-path', run)
        self.assertIn('/bag-qos.yaml', run)
        self.assertEqual(run[run.index('--wait-for-all-acked') + 1], '30000')
        self.assertTrue(any(v.endswith('target=/bag-qos.yaml,readonly') for v in run))
        result, calls = self.launch(PP_BAG_QOS='recorded')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn('--qos-profile-overrides-path', calls[-1])
        result, calls = self.launch(PP_BAG_QOS='invalid')
        self.assertEqual(result.returncode, 2)
        self.assertEqual(calls, [])

    def test_zero_delay_is_omitted_and_positive_delay_is_preserved(self):
        for delay in ('0', '0.0', '00.000'):
            with self.subTest(delay=delay):
                result, calls = self.launch(PP_BAG_DELAY=delay, PP_BAG_LOOP='0', PP_BAG_RATE='1.0')
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertNotIn('--delay', calls[-1])
                self.assertNotIn('--loop', calls[-1])
                self.assertIn('--disable-keyboard-controls', calls[-1])
        for delay in ('3', '0.1'):
            with self.subTest(delay=delay):
                result, calls = self.launch(PP_BAG_DELAY=delay)
                self.assertEqual(result.returncode, 0, result.stderr)
                run = calls[-1]
                self.assertEqual(run[run.index('--delay') + 1], delay)

    def test_second_primary_and_topic_override(self):
        result, calls = self.launch(('ouster1',), OUSTER_POINT_CLOUD_TOPIC='/experiment/points')
        self.assertEqual(result.returncode, 0, result.stderr)
        run = calls[-1]
        self.assertIn('/ouster1/ouster1_raw_02_0-001.mcap,target=/bag.mcap,readonly',
                      next(v for v in run if ('target=/bag,' in v or 'target=/bag.mcap,' in v)))
        self.assertEqual(run[run.index('--topics') + 1], '/ouster1/points')
        self.assertIn('/ouster1/points:=/experiment/points', run)

    def test_outdoor_sensor_routes(self):
        for selection, topic in [('outside', '/ouster1/points'), ('outside2', '/ouster2/points')]:
            with self.subTest(selection=selection):
                result, calls = self.launch((selection,))
                self.assertEqual(result.returncode, 0, result.stderr)
                run = calls[-1]
                self.assertTrue(any(v.endswith('/ouster_outside/fip_20261126_184112_0.mcap,target=/bag.mcap,readonly')
                                    for v in run))
                self.assertEqual(run[run.index('--topics') + 1], topic)
                self.assertNotIn('--remap', run)
                self.assertIn('--loop', run)
                result, calls = self.launch((selection,), missing_bag=True)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(calls, [])

    def test_both_uses_one_player(self):
        result, calls = self.launch(('both',))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(sum(call[0] == 'run' for call in calls), 1)
        run = calls[-1]
        i = run.index('--topics')
        self.assertEqual(run[i+1:i+3], ['/ouster1/points', '/ouster2/points'])
        self.assertNotIn('--remap', run)
        result, calls = self.launch(('both',), OUSTER_POINT_CLOUD_TOPIC='/shared')
        self.assertEqual((result.returncode, calls), (2, []))

    def test_outdoor_custom_topic_and_rate(self):
        result, calls = self.launch(('outside2',), OUSTER_POINT_CLOUD_TOPIC='/experiment/points',
                                    PP_BAG_RATE='1', PP_BAG_LOOP='0', PP_IMAGE='test:local')
        self.assertEqual(result.returncode, 0, result.stderr)
        run = calls[-1]
        self.assertIn('/ouster2/points:=/experiment/points', run)
        self.assertEqual(run[run.index('--rate') + 1], '1')
        self.assertIn('test:local', run)
        self.assertNotIn('--loop', run)

    def test_historical_default_remaps_to_shared_adapter_topic(self):
        result, calls = self.launch(('dry',))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('/sensing/lidar/points:=/ouster1/points', calls[-1])
        self.assertNotIn('--storage', calls[-1])

    def test_other_recordings_and_custom_routing(self):
        for selection, suffix in [('rain30', '30mmh'), ('rain100', '100mmh')]:
            result, calls = self.launch((selection,), ROS_DOMAIN_ID='7', PP_BAG_LOOP='0',
                                        PP_BAG_RATE='1', PP_BAG_DELAY='0', PP_IMAGE='custom:image',
                                        OUSTER_POINT_CLOUD_TOPIC='/ouster1/points', RMW_IMPLEMENTATION='rmw_zenoh_cpp')
            self.assertEqual(result.returncode, 0, result.stderr)
            run = calls[-1]
            self.assertIn('/digitrans_40kmh_' + suffix + ',target=/bag,readonly', next(v for v in run if ('target=/bag,' in v or 'target=/bag.mcap,' in v)))
            self.assertNotIn('--loop', run)
            self.assertIn('ROS_DOMAIN_ID=7', run)
            self.assertIn('custom:image', run)
            self.assertIn('RMW_IMPLEMENTATION=rmw_zenoh_cpp', run)
            self.assertIn('/sensing/lidar/points:=/ouster1/points', run)

    def test_coda_preserves_xyzi_and_routes_directly_to_detector(self):
        result, calls = self.launch(('coda',))
        self.assertEqual(result.returncode, 0, result.stderr)
        run = calls[-1]
        self.assertIn('/replay,target=/bag,readonly', next(v for v in run if ('target=/bag,' in v or 'target=/bag.mcap,' in v)))
        self.assertEqual(run[run.index('--topics') + 1], '/point_cloud')
        self.assertNotIn('--remap', run)
        self.assertIn('no reflectivity adapter', result.stdout)
        result, calls = self.launch(('coda',), POINT_CLOUD_TOPIC='/coda/custom')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('/point_cloud:=/coda/custom', calls[-1])

    def test_existing_player_and_missing_image_are_preserved(self):
        for flag in ('BAG_TEST_EXISTING', 'BAG_TEST_NO_IMAGE'):
            result, calls = self.launch(**{flag: '1'})
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(any(call[0] in ('run', 'stop', 'rm', 'pull', 'build') for call in calls))

    def test_invalid_settings_and_missing_source_do_not_call_docker(self):
        for settings in ({'PP_BAG_RATE': '0'}, {'PP_BAG_LOOP': 'yes'}, {'PP_BAG_DELAY': '-1'},
                         {'ROS_DOMAIN_ID': '233'}, {'OUSTER_POINT_CLOUD_TOPIC': 'relative'}):
            result, calls = self.launch(**settings)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(calls, [])
        result, calls = self.launch(missing_bag=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(calls, [])
        result, calls = self.launch(('unknown',))
        self.assertEqual(result.returncode, 2)
        self.assertEqual(calls, [])
        result, calls = self.launch(('--help',), missing_bag=True)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(calls, [])


if __name__ == '__main__':
    unittest.main()
