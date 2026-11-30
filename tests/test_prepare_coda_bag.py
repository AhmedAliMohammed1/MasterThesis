"""CODa replay input identity, geometry preservation and rejection controls."""
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import struct
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'tools/prepare_coda_bag.py'
spec = importlib.util.spec_from_file_location('prepare_coda_bag', SCRIPT)
coda = importlib.util.module_from_spec(spec)
spec.loader.exec_module(coda)


class CodaPreparationTests(unittest.TestCase):
    def fixture(self, root):
        points = root / 'cloud.bin'
        points.write_bytes(struct.pack('<8f', 1, 2, 3, 100, 0, 0, 0, 0))
        labels = root / 'labels.json'
        labels.write_text(json.dumps({'3dbbox': [{'classId': 'Pedestrian', 'instanceId': 'Pedestrian:1',
            'cX': 1., 'cY': 2., 'cZ': 3., 'l': .5, 'w': .6, 'h': 1.7,
            'r': .1, 'p': .2, 'y': .3}]}))
        return {'frames': [{'sequence': 0, 'frame_id': 1, 'points': 'cloud.bin',
            'labels': 'labels.json', 'timestamp_ns': 1000000001,
            'points_sha256': coda.sha(points), 'labels_sha256': coda.sha(labels)}]}

    def test_preserves_zero_returns_and_stored_intensity(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            manifest = self.fixture(root)
            _, data, boxes = coda.validate(root, manifest)[0]
            self.assertEqual(data, (root / 'cloud.bin').read_bytes())
            self.assertEqual(struct.unpack('<8f', data)[3], 100.)
            self.assertEqual(boxes[0]['p'], .2)

    def test_rejects_modified_inputs_missing_hash_and_escape(self):
        for kind in ('changed', 'missing_hash', 'escape'):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                manifest = self.fixture(root)
                frame = manifest['frames'][0]
                if kind == 'changed': (root / 'cloud.bin').write_bytes(b'changed')
                if kind == 'missing_hash': frame.pop('points_sha256')
                if kind == 'escape': frame['points'] = '../outside.bin'
                with self.assertRaises(ValueError): coda.validate(root, manifest)

    def test_rejects_duplicate_frames_and_reversed_source_time(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            manifest = self.fixture(root)
            frame = dict(manifest['frames'][0])
            manifest['frames'].append(frame)
            with self.assertRaises(ValueError): coda.validate(root, manifest)
            frame['frame_id'] = 2
            frame['timestamp_ns'] -= 1
            with self.assertRaises(ValueError): coda.validate(root, manifest)

    def test_full_rotation_quaternion(self):
        q = coda.quaternion(.1, .2, .3)
        self.assertAlmostEqual(sum(v*v for v in q), 1.)
        self.assertNotEqual(q[:2], (0., 0.))
        self.assertEqual(coda.quaternion(0, 0, 0), (0., 0., 0., 1.))


if __name__ == '__main__': unittest.main()
