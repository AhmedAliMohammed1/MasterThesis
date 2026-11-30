#!/usr/bin/env python3
"""Find first nonempty >=0.5 raw01 cases, then freeze them for repeat tests.

Selection uses screening inference, so these are targeted diagnostics, not an
unbiased accuracy/repeatability estimate. No source or production changes.
"""
import argparse
import json
from pathlib import Path
import subprocess
import numpy as np
from investigate_detection_repeatability import sha, voxel_controls, write_json, read_rows


def main(args):
    import rosbag2_py
    from rclpy.serialization import deserialize_message
    from sensor_msgs.msg import PointCloud2
    from check_ouster_adapter_bags import Probe, channel, verify
    from audit_ouster_completeness import cloud_signature
    root = Path(__file__).resolve().parents[1]
    manifest = json.loads(args.manifest.read_text())
    if sha(args.bag) != manifest['identity']['bag_sha256'] or sha(args.build_dir / 'ouster_adapter_probe') != manifest['identity']['probe_sha256']:
        raise ValueError('Source/probe differs from frozen completeness audit')
    args.output.mkdir(parents=True, exist_ok=False)
    for name in ('screen-input', 'inputs', 'screen-raw', 'screen-nms'):
        (args.output / name).mkdir()
    attributes = json.loads((root / 'config/model_contract.json').read_text())['input']['voxel_plugin_attributes']
    recipe = {'bag_sha256': manifest['identity']['bag_sha256'], 'manifest_sha256': sha(args.manifest),
              'engine_sha256': sha(args.engine), 'probe_sha256': sha(args.build_dir / 'ouster_adapter_probe'),
              'tool_sha256': sha(Path(__file__)), 'repeats': 10,
              'selection': ('First three scans with any post-NMS score within threshold_margin of 0.5' if args.threshold_margin is not None else 'First three nonempty post-NMS scans at confidence >=0.5') + '; screened in recording order. Output-selected diagnostic, not representative sampling.',
              'threshold_margin': args.threshold_margin,
              'variants': ['original', 'capped', 'single'], 'attributes': attributes,
              'nms_iou_threshold': 0.01, 'top_n': 4096, 'confidence_threshold': 0.5, 'frames': [],
              'scope': 'Targeted nonempty numerical diagnostic; altered controls do not establish accuracy.'}
    reader = rosbag2_py.SequentialReader()
    reader.open(rosbag2_py.StorageOptions(uri=str(args.bag.resolve()), storage_id='mcap'), rosbag2_py.ConverterOptions('', ''))
    probe = Probe(args.build_dir / 'ouster_adapter_probe', 'reflectivity', 255.0)
    log = (args.output / 'screen-engine.log').open('w')
    child = subprocess.Popen([str(args.raw_probe.resolve()), str(args.engine.resolve()), '/dev/stdin', str((args.output / 'screen-raw').resolve()), '1'],
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log, text=True, bufsize=1)
    screen = []
    jobs = []
    index = 0
    try:
        while reader.has_next() and len(recipe['frames']) < 3:
            topic, payload, stamp = reader.read_next()
            if topic != manifest['identity']['source_topic']:
                continue
            original = deserialize_message(payload, PointCloud2)
            converted, valid = probe.convert(original)
            # Check every screened occurrence, not only selected positives.
            if cloud_signature(converted) != manifest['rows'][index]['signature']:
                raise ValueError('Source cloud differs from completeness inventory')
            points = np.column_stack([channel(converted, f).ravel() for f in ('x', 'y', 'z', 'intensity')])
            points = np.ascontiguousarray(points[np.isfinite(points).all(axis=1)], dtype='<f4')
            if len(points) != valid:
                raise ValueError('Finite pack differs from production packer')
            identifier = f'{index:06d}'
            path = (args.output / 'screen-input' / 'current.bin').resolve()
            path.write_bytes(points.tobytes())
            child.stdin.write(identifier + '\t' + str(path) + '\n'); child.stdin.flush()
            while True:
                line = child.stdout.readline()
                if not line:
                    raise RuntimeError('GPU screening process stopped unexpectedly')
                log.write(line); log.flush()
                if line.startswith(identifier + ' repeat='):
                    break
            # One new raw file per iteration; run current NMS on that file only.
            raw_path = args.output / 'screen-raw' / (identifier + '-0.bin')
            pending = args.output / 'screen-current'
            pending.mkdir(exist_ok=True)
            (pending / raw_path.name).write_bytes(raw_path.read_bytes())
            with (args.output / 'screen-nms.log').open('a') as out:
                subprocess.run([str(args.nms_probe.resolve()), str(pending.resolve()), str((args.output / 'screen-nms').resolve())], stdout=out, stderr=subprocess.STDOUT, check=True)
            (pending / raw_path.name).unlink()
            final = read_rows(args.output / 'screen-nms' / raw_path.name)
            high = final[final[:, 8] >= .5]
            screen.append({'source_index': index, 'raw_count': len(read_rows(raw_path)), 'nms_count': len(final), 'published_count': len(high),
                           'input_sha256': sha(path), 'raw_sha256': sha(raw_path)})
            selected = len(high) > 0 if args.threshold_margin is None else bool(np.any(np.abs(final[:, 8] - .5) <= args.threshold_margin))
            if selected:
                controls, occupancy = voxel_controls(points, attributes)
                frame = {'source_index': index, 'source_header': manifest['rows'][index]['header'], 'occupancy': occupancy, 'inputs': {}}
                for variant, cloud in {'original': points, **controls}.items():
                    job = f'{len(jobs):06d}'
                    dest = args.output / 'inputs' / (job + '.bin')
                    dest.write_bytes(cloud.tobytes())
                    frame['inputs'][variant] = {'id': job, 'sha256': sha(dest), 'points': len(cloud)}
                    jobs.append(job + '\t' + str(dest.resolve()) + '\n')
                recipe['frames'].append(frame)
                print(f'Frozen scan {index}: {len(high)} detections >=0.5, closest margin={float(np.min(np.abs(final[:,8]-.5))) if len(final) else None}', flush=True)
            index += 1
            if index % 100 == 0:
                print(f'Screened {index} scans', flush=True)
    finally:
        child.stdin.close()
        try:
            code = child.wait(timeout=20)
        except subprocess.TimeoutExpired:
            child.kill(); child.wait(); raise
        finally:
            child.stdout.close(); log.close(); probe.close()
        if code:
            raise RuntimeError(f'Screening GPU process exited {code}')
        write_json(args.output / 'screening.json', screen)
        write_json(args.output / 'recipe.json', recipe)
        (args.output / 'jobs.tsv').write_text(''.join(jobs))
    if not recipe['frames']:
        raise RuntimeError('No nonempty cases found; retained screening is not a positive-result repeat test')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('bag', 'manifest', 'build-dir', 'engine', 'raw-probe', 'nms-probe', 'output'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--threshold-margin', type=float)
    args = parser.parse_args()
    if args.threshold_margin is not None and not 0 < args.threshold_margin < .5:
        parser.error('--threshold-margin must be in (0,0.5)')
    main(args)
