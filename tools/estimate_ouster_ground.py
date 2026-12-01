#!/usr/bin/env python3
"""Read-only approximate nearby ground plane, assuming sensor Z is roughly up.

This is a diagnostic estimate, not mounting calibration or permission to shift
model inputs. RANSAC can select a road/platform/roof; inspect support and scene.
Requires sourced ROS Jazzy, rosbag2_py MCAP support and numpy.
"""
import argparse
import json
from pathlib import Path
import numpy as np


def estimate(xyz, seed=30, lower_fraction=.15):
    finite = np.isfinite(xyz).all(axis=1)
    radius = np.linalg.norm(xyz[:, :2], axis=1)
    selected = finite & (radius >= 2) & (radius <= 15) & (xyz[:, 2] >= -3) & (xyz[:, 2] <= -.2)
    points = xyz[selected].astype(np.float64)
    if len(points) < 100:
        return {'accepted': False, 'reason': 'Too few points in assumed ground search region'}
    original_search_points = len(points)
    cells = np.floor(points[:, :2]).astype(np.int64)
    _, ids, counts = np.unique(cells, axis=0, return_inverse=True, return_counts=True)
    lower = np.zeros(len(points), dtype=bool)
    for cell_id, count in enumerate(counts):
        if count < 10:
            continue
        in_cell = ids == cell_id
        cutoff = np.quantile(points[in_cell, 2], lower_fraction)
        lower |= in_cell & (points[:, 2] <= cutoff)
    points = points[lower]
    if len(points) < 100:
        return {'accepted': False, 'reason': 'Too few lower-envelope candidates'}
    rng = np.random.default_rng(seed)
    sample = points[rng.choice(len(points), min(5000, len(points)), replace=False)]
    best = None
    for _ in range(5000):
        a, b, c = sample[rng.choice(len(sample), 3, replace=False)]
        n = np.cross(b-a, c-a)
        length = np.linalg.norm(n)
        if length < 1e-8:
            continue
        n /= length
        if n[2] < 0:
            n = -n
        if n[2] < np.cos(np.deg2rad(20)):
            continue
        d = -n @ a
        if d <= 0:
            continue
        mask = np.abs(sample @ n + d) < .03
        score = int(mask.sum())
        if best is None or score > best[0]:
            best = (score, n, d)
    if best is None:
        return {'accepted': False, 'reason': 'No near-horizontal plane below origin'}
    _, n, d = best
    for _ in range(3):
        inliers = points[np.abs(points @ n + d) < .03]
        if len(inliers) < 3:
            return {'accepted': False, 'reason': 'Insufficient refinement inliers'}
        center = inliers.mean(axis=0)
        _, _, vh = np.linalg.svd(inliers-center, full_matrices=False)
        n = vh[-1]
        if n[2] < 0:
            n = -n
        d = -n @ center
    residual = np.abs(points @ n + d)
    inliers = points[residual < .03]
    coverage = len(np.unique(np.floor(inliers[:, :2]), axis=0))
    fraction = len(inliers)/len(points)
    accepted = bool(n[2] >= np.cos(np.deg2rad(20)) and d > 0 and len(inliers) >= 500 and coverage >= 10 and fraction >= .2)
    return {'accepted': accepted, 'search_points': original_search_points, 'lower_envelope_candidates': len(points), 'lower_envelope_fraction': lower_fraction, 'inliers': len(inliers),
            'inlier_fraction': fraction, 'occupied_1m_xy_cells': coverage,
            'plane_normal_up': n.tolist(), 'plane_d_m': float(d),
            'perpendicular_origin_to_plane_m': float(abs(d)),
            'vertical_height_above_plane_at_xy_origin_m': float(d/n[2]),
            'plane_tilt_from_xy_degrees': float(np.rad2deg(np.arccos(np.clip(n[2],-1,1)))),
            'median_inlier_residual_m': float(np.median(residual[residual < .03])),
            'finite_min_z_m': float(xyz[finite, 2].min())}


def main():
    import rosbag2_py
    from rclpy.serialization import deserialize_message
    from sensor_msgs.msg import PointCloud2
    from check_ouster_adapter_bags import channel
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('bag', type=Path)
    p.add_argument('--samples', type=int, default=10)
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args()
    if args.samples < 1:
        p.error('samples must be positive')
    reader = rosbag2_py.SequentialReader()
    reader.open(rosbag2_py.StorageOptions(uri=str(args.bag), storage_id='mcap'), rosbag2_py.ConverterOptions('',''))
    rows = []
    while reader.has_next() and len(rows) < args.samples:
        topic, payload, record_ns = reader.read_next()
        if topic != '/ouster1/points':
            continue
        msg = deserialize_message(payload, PointCloud2)
        xyz = np.column_stack([channel(msg, n).ravel() for n in ('x','y','z')])
        rows.append({'record_ns': record_ns, **estimate(xyz)})
    result = {'samples': rows, 'assumptions': ['XYZ metres, Z approximately up', 'Nearby ground 2–15m away, -3 <= Z <= -0.2m', 'Bottom 15% in populated 1m XY cells, at least 10 points per cell', 'Plane inliers within 3cm, tilt <=20 degrees'],
              'limits': ['Heuristic support acceptance is not semantic ground validation', 'Nearby planes can be platforms or roofs', 'No forward/yaw or training-frame calibration', 'No input transformation applied']}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
