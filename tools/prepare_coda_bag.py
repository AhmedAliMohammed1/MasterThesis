#!/usr/bin/env python3
"""Convert a verified CODa pilot manifest into a ROS 2 replay; preserve stored XYZI."""
import argparse
import hashlib
import json
import math
from pathlib import Path


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def confined(root, relative):
    path = (root / relative).resolve()
    if not path.is_relative_to(root.resolve()) or not path.is_file():
        raise ValueError(f'Missing or nonlocal input: {relative}')
    return path


def quaternion(roll, pitch, yaw):
    cr, sr = math.cos(roll / 2), math.sin(roll / 2)
    cp, sp = math.cos(pitch / 2), math.sin(pitch / 2)
    cy, sy = math.cos(yaw / 2), math.sin(yaw / 2)
    return (sr*cp*cy-cr*sp*sy, cr*sp*cy+sr*cp*sy,
            cr*cp*sy-sr*sp*cy, cr*cp*cy+sr*sp*sy)


def validate(root, manifest):
    import numpy as np
    frames = manifest['frames']
    if not frames:
        raise ValueError('Empty selection')
    seen, timestamps = set(), []
    checked = []
    for frame in frames:
        key = (str(frame['sequence']), str(frame['frame_id']))
        if key in seen:
            raise ValueError('Duplicate frame identity')
        seen.add(key)
        stamp = frame['timestamp_ns']
        if isinstance(stamp, bool) or not isinstance(stamp, int) or stamp <= 0:
            raise ValueError('Expected positive integer source timestamp_ns')
        timestamps.append(stamp)
        points = confined(root, frame['points'])
        labels = confined(root, frame['labels'])
        for name, path in [('points', points), ('labels', labels)]:
            expected = frame.get(name + '_sha256')
            if not expected or sha(path) != expected:
                raise ValueError(f'Hash mismatch or missing hash: {name} {key}')
        data = points.read_bytes()
        if not data or len(data) % 16 or len(data) // 16 > 204800:
            raise ValueError('Invalid XYZI size or model point capacity exceeded')
        rows = np.frombuffer(data, dtype='<f4').reshape(-1, 4)
        if not np.isfinite(rows).all():
            raise ValueError('Nonfinite XYZI: declare a separate preprocessing policy')
        boxes = json.loads(labels.read_text())['3dbbox']
        for box in boxes:
            values = [box[k] for k in ('cX', 'cY', 'cZ', 'l', 'w', 'h', 'r', 'p', 'y')]
            if not all(math.isfinite(v) for v in values) or min(values[3:6]) <= 0:
                raise ValueError('Invalid CODa annotation')
        checked.append((frame, data, boxes))
    if timestamps != sorted(set(timestamps)):
        raise ValueError('Frames must have strictly increasing source timestamps')
    return checked


def prepare(root, manifest_path, output):
    from rclpy.serialization import serialize_message
    from sensor_msgs.msg import PointCloud2, PointField
    from std_msgs.msg import Header
    from vision_msgs.msg import Detection3DArray, Detection3D, ObjectHypothesisWithPose
    import rosbag2_py
    root = root.resolve()
    manifest_bytes = manifest_path.read_bytes()
    checked = validate(root, json.loads(manifest_bytes))
    if output.exists() or output.with_name(output.name + '.pending').exists():
        raise ValueError('Output or pending directory exists; preserve it and choose a new output')
    pending = output.with_name(output.name + '.pending')
    writer = rosbag2_py.SequentialWriter()
    writer.open(rosbag2_py.StorageOptions(uri=str(pending), storage_id='sqlite3'),
                rosbag2_py.ConverterOptions('', ''))
    for number, topic, typename in [(1, '/point_cloud', 'sensor_msgs/msg/PointCloud2'),
                                    (2, '/coda/ground_truth', 'vision_msgs/msg/Detection3DArray')]:
        writer.create_topic(rosbag2_py.TopicMetadata(id=number, name=topic, type=typename,
                                                   serialization_format='cdr'))
    first_stamp = checked[0][0]["timestamp_ns"]
    for index, (frame, data, boxes) in enumerate(checked):
        record_stamp = first_stamp + index * 100000000
        stamp = frame['timestamp_ns']
        header = Header(frame_id='coda_os1')
        header.stamp.sec, header.stamp.nanosec = divmod(stamp, 1000000000)
        cloud = PointCloud2(header=header, height=128 if len(data) == 128*1024*16 else 1,
                            is_bigendian=False, point_step=16, is_dense=True)
        cloud.width = len(data) // (cloud.height * 16)
        cloud.row_step = cloud.width * 16
        cloud.fields = [PointField(name=name, offset=4*i, datatype=PointField.FLOAT32, count=1)
                        for i, name in enumerate(('x', 'y', 'z', 'intensity'))]
        cloud.data = data
        truth = Detection3DArray(header=header)
        for box in boxes:
            detection = Detection3D(header=header, id=str(box['instanceId']))
            position = detection.bbox.center.position
            position.x, position.y, position.z = (float(box[k]) for k in ('cX', 'cY', 'cZ'))
            size = detection.bbox.size
            size.x, size.y, size.z = (float(box[k]) for k in ('l', 'w', 'h'))
            q = detection.bbox.center.orientation
            q.x, q.y, q.z, q.w = quaternion(*(float(box[k]) for k in ('r', 'p', 'y')))
            hypothesis = ObjectHypothesisWithPose()
            hypothesis.hypothesis.class_id = str(box['classId'])
            hypothesis.hypothesis.score = 1.0
            detection.results.append(hypothesis)
            truth.detections.append(detection)
        writer.write('/point_cloud', serialize_message(cloud), record_stamp)
        writer.write('/coda/ground_truth', serialize_message(truth), record_stamp)
    del writer
    # Preserve conversion provenance alongside the derived bag, not inside original inputs.
    (pending / 'conversion.json').write_text(json.dumps({
        'manifest_sha256': hashlib.sha256(manifest_bytes).hexdigest(),
        'tool_sha256': sha(Path(__file__)), 'frames': len(checked),
        'policy': 'Stored float32 XYZI bytes unchanged; original source timestamps in message headers, sparse selected frames scheduled at derived 10Hz record times for preview; coda_os1 frame. No reflectivity alias, normalization, filtering or coordinate transform. Full annotation roll/pitch/yaw retained.',
        'preview_record_period_ns': 100000000,
        'ground_truth_topic': '/coda/ground_truth', 'selection': json.loads(manifest_bytes)
    }, indent=2) + '\n')
    pending.rename(output)
    print(f'Prepared {len(checked)} frames: {output}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-dir', type=Path, default=Path(__file__).resolve().parents[2] / 'CODa')
    parser.add_argument('--manifest', type=Path)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    prepare(args.data_dir, args.manifest or args.data_dir / 'manifest.json',
            args.output or args.data_dir / 'replay')


if __name__ == '__main__':
    main()
