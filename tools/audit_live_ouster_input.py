#!/usr/bin/env python3
"""Bounded, read-only raw/XYZI comparison on an already running ROS domain.

Run with ROS Jazzy and numpy available. This checks transport representation,
not physical calibration or parity with unavailable original training data.
"""
import argparse
from collections import OrderedDict
import json
from pathlib import Path
import time

import numpy as np
import rclpy
from rclpy.qos import QoSProfile, ReliabilityPolicy, HistoryPolicy
from sensor_msgs.msg import PointCloud2

from check_ouster_adapter_bags import channel


def key(msg):
    return (msg.header.stamp.sec, msg.header.stamp.nanosec, msg.header.frame_id)


def compare(raw, adapted, divisor, contract):
    if key(raw) != key(adapted) or (raw.width, raw.height) != (adapted.width, adapted.height):
        raise ValueError('Header or dimensions changed')
    fields = [(f.name, f.offset, f.datatype, f.count) for f in adapted.fields]
    if (adapted.point_step != 16 or adapted.row_step != adapted.width * 16 or
            fields != [(n, i * 4, 7, 1) for i, n in enumerate(('x', 'y', 'z', 'intensity'))]):
        raise ValueError('Unexpected adapted XYZI layout')
    xyz = []
    for name in ('x', 'y', 'z'):
        a, b = channel(raw, name), channel(adapted, name)
        if not np.array_equal(a.view('<u4'), b.view('<u4')):
            raise ValueError('XYZ bits changed: ' + name)
        xyz.append(b.reshape(-1))
    expected = (channel(raw, 'reflectivity').astype(np.float64) / divisor).astype('<f4')
    intensity = channel(adapted, 'intensity')
    if not np.array_equal(expected.view('<u4'), intensity.view('<u4')):
        raise ValueError('Intensity is not reflectivity/divisor')
    points = np.column_stack((*xyz, intensity.reshape(-1)))
    finite = np.isfinite(points).all(axis=1)
    valid = points[finite]
    attrs = contract['input']['voxel_plugin_attributes']
    bounds = np.array(attrs['point_cloud_range'])
    inside = ((valid[:, :3] >= bounds[:3]) & (valid[:, :3] < bounds[3:])).all(axis=1)
    cells = np.floor((valid[inside, :2] - bounds[:2]) / np.array(attrs['voxel_size'][:2])).astype(np.int64)
    _, counts = np.unique(cells, axis=0, return_counts=True)
    coordinate_quantiles = np.quantile(valid[:, :3], [0, .01, .5, .99, 1], axis=0).tolist() if len(valid) else []
    return {'header': list(key(raw)), 'slots': len(points), 'finite_xyzi': int(finite.sum()),
            'outside_model_range': int((~inside).sum()),
            'xyz_quantiles_0_1_50_99_100_percent': coordinate_quantiles,
            'below_model_z': int((valid[:, 2] < bounds[2]).sum()),
            'above_model_z': int((valid[:, 2] >= bounds[5]).sum()), 'occupied_pillars': len(counts),
            'pillar_limit_exceeded': len(counts) > attrs['max_voxels'],
            'pillars_over_point_limit': int((counts > attrs['max_num_points_per_voxel']).sum()),
            'intensity_min': float(valid[:, 3].min()) if len(valid) else None,
            'intensity_max': float(valid[:, 3].max()) if len(valid) else None,
            'xyzi_capacity_ok': len(points) <= contract['input']['tensors'][0]['shape'][1],
            'intensity_in_documented_range': bool(((valid[:, 3] >= 0) & (valid[:, 3] <= 1)).all()),
            'xyz_bits_preserved': True, 'reflectivity_conversion_exact': True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--samples', type=int, default=10)
    parser.add_argument('--timeout', type=float, default=30)
    parser.add_argument('--divisor', type=float, default=255)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.samples < 1 or args.timeout <= 0 or not np.isfinite(args.divisor) or args.divisor <= 0:
        parser.error('samples, timeout and divisor must be positive')
    contract = json.loads((Path(__file__).resolve().parents[1] / 'config/model_contract.json').read_text())
    rclpy.init()
    node = rclpy.create_node('bounded_input_compatibility_audit')
    pending = [OrderedDict(), OrderedDict()]
    rows = []
    errors = []

    def receive(side, msg):
        if len(rows) >= args.samples:
            return
        k = key(msg)
        pending[side][k] = msg
        while len(pending[side]) > 3:
            pending[side].popitem(last=False)
        if k in pending[1 - side]:
            raw, adapted = pending[0].pop(k), pending[1].pop(k)
            try:
                rows.append(compare(raw, adapted, args.divisor, contract))
            except Exception as exc:
                errors.append(str(exc))

    qos = QoSProfile(depth=1, reliability=ReliabilityPolicy.BEST_EFFORT, history=HistoryPolicy.KEEP_LAST)
    subscriptions = [node.create_subscription(PointCloud2, topic, lambda m, s=side: receive(s, m), qos)
                     for side, topic in enumerate(('/ouster1/points', '/point_cloud'))]
    deadline = time.monotonic() + args.timeout
    while len(rows) < args.samples and not errors and time.monotonic() < deadline:
        rclpy.spin_once(node, timeout_sec=0.1)
    result = {'passed': len(rows) == args.samples and not errors and
              all(r['xyzi_capacity_ok'] and r['intensity_in_documented_range'] for r in rows), 'samples': rows, 'errors': errors,
              'scope': 'Live paired cloud conversion; bounded best-effort observer, not completeness audit',
              'unverified': ['physical units and axes', 'mounting height', 'training intensity calibration',
                             'original training-domain compatibility', 'internal tensor contents']}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=2))
    node.destroy_node()
    rclpy.shutdown()
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
