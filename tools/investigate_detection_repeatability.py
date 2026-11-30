#!/usr/bin/env python3
"""Freeze raw01 XYZI controls and compare lossless repeated GPU/NMS observations.

Diagnostic inputs only: capped/single-point controls intentionally change inputs.
No production settings, source bags, thresholds or weights are changed.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + '\n')


def voxel_controls(points, attributes):
    """Stable first-N points in first-M occupied XY pillars; preserve XYZI bits."""
    lo = np.asarray(attributes['point_cloud_range'][:3], dtype=np.float32)
    hi = np.asarray(attributes['point_cloud_range'][3:], dtype=np.float32)
    size = np.asarray(attributes['voxel_size'][:2], dtype=np.float32)
    inside = np.all((points[:, :3] >= lo) & (points[:, :3] < hi), axis=1)
    valid = np.flatnonzero(inside)
    xy = np.floor((points[valid, :2] - lo[:2]) / size).astype(np.int64)
    keys = xy[:, 1] * int(round(float((hi[0] - lo[0]) / size[0]))) + xy[:, 0]
    _, first, inverse, counts = np.unique(keys, return_index=True, return_inverse=True, return_counts=True)
    accepted = np.argsort(first)[:attributes['max_voxels']]
    rank = np.empty(len(valid), dtype=np.int64)
    order = np.argsort(inverse, kind='stable')
    starts = np.repeat(np.cumsum(np.r_[0, counts[:-1]]), counts)
    rank[order] = np.arange(len(order)) - starts
    allowed = np.isin(inverse, accepted)
    capped = points[valid[allowed & (rank < attributes['max_num_points_per_voxel'])]]
    single = points[valid[allowed & (rank == 0)]]
    return {'capped': capped, 'single': single}, {
        'points': len(points), 'in_range_points': len(valid), 'occupied_pillars': len(counts),
        'pillars_over_point_capacity': int((counts > attributes['max_num_points_per_voxel']).sum()),
        'points_above_pillar_capacity': int(np.maximum(counts - attributes['max_num_points_per_voxel'], 0).sum()),
        'pillars_above_capacity': max(0, len(counts) - attributes['max_voxels']),
        'capped_points': len(capped), 'single_points': len(single)}


def prepare(args):
    import rosbag2_py
    from rclpy.serialization import deserialize_message
    from sensor_msgs.msg import PointCloud2
    from check_ouster_adapter_bags import Probe, channel, verify
    from audit_ouster_completeness import cloud_signature

    manifest = json.loads(args.manifest.read_text())
    if sha(args.bag) != manifest['identity']['bag_sha256']:
        raise ValueError('Source bag changed')
    if sha(args.build_dir / 'ouster_adapter_probe') != manifest['identity']['probe_sha256']:
        raise ValueError('Production converter probe changed')
    attributes = json.loads((ROOT / 'config/model_contract.json').read_text())['input']['voxel_plugin_attributes']
    rows = manifest['rows']
    selected = set(np.linspace(0, len(rows) - 1, args.frames, dtype=int).tolist())
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / 'inputs').mkdir()
    recipe = {'bag_sha256': manifest['identity']['bag_sha256'], 'manifest_sha256': sha(args.manifest),
              'engine_sha256': sha(args.engine), 'probe_sha256': sha(args.build_dir / 'ouster_adapter_probe'),
              'tool_sha256': sha(Path(__file__)), 'repeats': args.repeats,
              'selection': 'Evenly spaced source scan indices including first/last; no selection by output',
              'variants': ['original', 'capped', 'single'], 'attributes': attributes,
              'nms_iou_threshold': 0.01, 'top_n': 4096, 'confidence_threshold': 0.5, 'frames': [],
              'scope': 'Unlabeled numerical diagnostic; altered controls do not establish accuracy.'}
    reader = rosbag2_py.SequentialReader()
    reader.open(rosbag2_py.StorageOptions(uri=str(args.bag.resolve()), storage_id='mcap'), rosbag2_py.ConverterOptions('', ''))
    probe = Probe(args.build_dir / 'ouster_adapter_probe', 'reflectivity', 255.0)
    jobs = []
    index = 0
    try:
        while reader.has_next():
            topic, payload, stamp = reader.read_next()
            if topic != manifest['identity']['source_topic']:
                continue
            if index in selected:
                original = deserialize_message(payload, PointCloud2)
                converted, valid = probe.convert(original)
                verify(original, converted, valid, 'reflectivity', 255.0)
                if cloud_signature(converted) != rows[index]['signature']:
                    raise ValueError('Source occurrence differs from frozen completeness manifest')
                points = np.column_stack([channel(converted, field).ravel() for field in ('x', 'y', 'z', 'intensity')])
                points = np.ascontiguousarray(points[np.isfinite(points).all(axis=1)], dtype='<f4')
                if len(points) != valid:
                    raise ValueError('Finite pack differs from production packer')
                controls, occupancy = voxel_controls(points, attributes)
                frame = {'source_index': index, 'source_header': rows[index]['header'], 'occupancy': occupancy, 'inputs': {}}
                for variant, cloud in {'original': points, **controls}.items():
                    identifier = f'{len(jobs):06d}'
                    path = args.output / 'inputs' / (identifier + '.bin')
                    path.write_bytes(cloud.tobytes())
                    frame['inputs'][variant] = {'id': identifier, 'sha256': sha(path), 'points': len(cloud)}
                    jobs.append(identifier + '\t' + str(path.resolve()) + '\n')
                recipe['frames'].append(frame)
                print(f'Frozen source scan {index}: {occupancy}', flush=True)
            index += 1
    finally:
        probe.close()
    if index != len(rows) or len(recipe['frames']) != args.frames:
        raise ValueError('Incomplete source scan inventory')
    (args.output / 'jobs.tsv').write_text(''.join(jobs))
    write_json(args.output / 'recipe.json', recipe)


def canonical_rows(rows):
    # Ignore only serialization order. Keep duplicate rows, signed zero and all bits.
    return Counter(row.tobytes() for row in np.ascontiguousarray(rows, dtype='<f4'))


def read_rows(path):
    rows = np.fromfile(path, dtype='<f4')
    if len(rows) % 9:
        raise ValueError('Malformed output row size')
    rows = rows.reshape(-1, 9)
    if not np.isfinite(rows).all() or np.any(rows[:, 3:6] <= 0) or not np.isin(rows[:, 7], [0, 1, 2]).all():
        raise ValueError('Invalid output contract')
    return rows


def analyze(args):
    recipe = json.loads((args.output / 'recipe.json').read_text())
    result = {'recipe_sha256': sha(args.output / 'recipe.json'), 'frames': [], 'variants': {}, 'artifacts': {}}
    for frame in recipe['frames']:
        for variant, item in frame['inputs'].items():
            if sha(args.output / 'inputs' / (item['id'] + '.bin')) != item['sha256']:
                raise ValueError('Frozen diagnostic input changed')
            measurements = []
            baselines = {}
            for repeat in range(recipe['repeats']):
                name = item['id'] + '-' + str(repeat) + '.bin'
                raw = read_rows(args.output / 'raw' / name)
                final = read_rows(args.output / 'nms' / name)
                filtered = final[final[:, 8] >= recipe['confidence_threshold']]
                measurement = {'repeat': repeat}
                for stage, rows in [('raw', raw), ('nms', final), ('published', filtered)]:
                    key = canonical_rows(rows)
                    if repeat == 0:
                        baselines[stage] = key
                    measurement[stage] = {'count': len(rows), 'same_unordered_bits_as_first': key == baselines[stage]}
                measurements.append(measurement)
                for directory in ('raw', 'nms', 'nms-again'):
                    path = args.output / directory / name
                    result['artifacts'][str(path.relative_to(args.output))] = sha(path)
                if (args.output / 'nms' / name).read_bytes() != (args.output / 'nms-again' / name).read_bytes():
                    raise ValueError('NMS changed for identical frozen raw input')
            result['frames'].append({'source_index': frame['source_index'], 'variant': variant,
                                     'measurements': measurements})
    for variant in recipe['variants']:
        selected = [f for f in result['frames'] if f['variant'] == variant]
        result['variants'][variant] = {stage: {
            'frames_with_count_variation': sum(len(set(m[stage]['count'] for m in f['measurements'])) > 1 for f in selected),
            'frames_with_bit_variation_ignoring_order': sum(any(not m[stage]['same_unordered_bits_as_first'] for m in f['measurements']) for f in selected),
            'max_count_span': max(max(m[stage]['count'] for m in f['measurements']) - min(m[stage]['count'] for m in f['measurements']) for f in selected)
        } for stage in ('raw', 'nms', 'published')}
    result['identical_raw_nms_rerun_equal'] = True
    write_json(args.output / 'report.json', result)
    print(json.dumps(result['variants'], indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['prepare', 'analyze'])
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--bag', type=Path)
    parser.add_argument('--manifest', type=Path)
    parser.add_argument('--build-dir', type=Path)
    parser.add_argument('--engine', type=Path)
    parser.add_argument('--frames', type=int, default=8)
    parser.add_argument('--repeats', type=int, default=10)
    args = parser.parse_args()
    if not 2 <= args.frames <= 32 or not 2 <= args.repeats <= 20:
        parser.error('frames must be 2..32 and repeats 2..20')
    if args.action == 'prepare' and any(getattr(args, k) is None for k in ('bag', 'manifest', 'build_dir', 'engine')):
        parser.error('prepare requires --bag --manifest --build-dir --engine')
    (prepare if args.action == 'prepare' else analyze)(args)


if __name__ == '__main__':
    main()
