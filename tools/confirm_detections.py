#!/usr/bin/env python3
"""Optional ROS display filter. Publish only measured boxes from confirmed tracks."""
from dataclasses import dataclass

import numpy as np
from scipy.optimize import linear_sum_assignment
from scipy.spatial.transform import Rotation


@dataclass
class Track:
    uid: int
    label: str
    state: np.ndarray
    covariance: np.ndarray
    misses: int = 0
    confirmed: bool = False


class Tracker:
    """Constant velocity in XY. Confirm two hits in three scans, coast for three misses."""

    def __init__(self):
        self.tracks = []
        self.last = None
        self.serial = 0

    def reset(self):
        self.tracks.clear()
        self.last = None

    def update(self, frame, stamp_ns, observations):
        dt = 0.
        if self.last is not None:
            previous_frame, previous_stamp = self.last
            dt = (stamp_ns - previous_stamp) * 1e-9
            if frame != previous_frame or not 0 < dt <= .25:
                self.reset()
        self.last = frame, stamp_ns
        transition = np.eye(4)
        transition[0, 2] = transition[1, 3] = dt
        for track in self.tracks:
            track.state = transition @ track.state
            track.covariance = (transition @ track.covariance @ transition.T
                                + np.diag([.01, .01, .3, .3]))
        # Associate separately so a vehicle cannot take a pedestrian's ID.
        matched = {}
        for label in {item[0] for item in observations}:
            tracks = [t for t in self.tracks if t.label == label]
            indexes = [i for i, item in enumerate(observations) if item[0] == label]
            if not tracks:
                continue
            predicted = np.array([t.state[:2] for t in tracks])
            measured = np.array([observations[i][1] for i in indexes])
            cost = np.linalg.norm(predicted[:, None] - measured[None, :], axis=2)
            limit = 1.5 if label == '0' else .75
            for row, col in zip(*linear_sum_assignment(np.where(cost <= limit, cost, 1e6))):
                if cost[row, col] <= limit:
                    matched[indexes[col]] = tracks[row]
        for track in self.tracks:
            track.misses += 1
        confirmed = {}
        for i, (label, xy) in enumerate(observations):
            if i not in matched:
                self.serial += 1
                self.tracks.append(Track(self.serial, label, np.r_[xy, 0., 0.],
                                         np.diag([.1, .1, 25., 25.])))
                continue
            track = matched[i]
            p = track.covariance
            gain = np.linalg.solve(p[:2, :2] + np.eye(2)*.08, p[:2, :]).T
            track.state += gain @ (xy - track.state[:2])
            track.covariance = p - gain @ p[:2, :]
            track.misses = 0
            track.confirmed = True
            confirmed[i] = str(track.uid)
        self.tracks = [t for t in self.tracks if t.misses <= (3 if t.confirmed else 1)]
        return confirmed


def main():
    import rclpy
    from rclpy.time import Time
    from tf2_ros import Buffer, TransformException, TransformListener
    from vision_msgs.msg import Detection3DArray

    rclpy.init()
    node = rclpy.create_node('confirm_detections')
    fixed = node.declare_parameter('fixed_frame', '').value
    if fixed:
        buffer = Buffer()
        listener = TransformListener(buffer, node)
    else:
        node.get_logger().warning('Sensor-frame association only. Set fixed_frame for ego-motion compensation.')
    publisher = node.create_publisher(Detection3DArray, 'bbox/confirmed', 5)
    tracker = Tracker()

    def callback(msg):
        result = Detection3DArray(header=msg.header)
        stamp = Time.from_msg(msg.header.stamp)
        try:
            if fixed:
                tf = buffer.lookup_transform(fixed, msg.header.frame_id, stamp).transform
                q = tf.rotation
                rotation = Rotation.from_quat([q.x, q.y, q.z, q.w])
                translation = np.array([tf.translation.x, tf.translation.y])
            observations = []
            for detection in msg.detections:
                p = detection.bbox.center.position
                xy = np.array([p.x, p.y])
                if fixed:
                    xy = rotation.apply([p.x, p.y, p.z])[:2] + translation
                if not detection.results or not np.isfinite(xy).all():
                    raise ValueError('Missing hypothesis or invalid coordinates')
                observations.append((detection.results[0].hypothesis.class_id, xy))
            hits = tracker.update(msg.header.frame_id, stamp.nanoseconds, observations)
            for i, uid in hits.items():
                detection = msg.detections[i]
                detection.id = uid
                result.detections.append(detection)
        except (TransformException, ValueError) as error:
            tracker.reset()
            node.get_logger().warning(str(error), throttle_duration_sec=5.)
        publisher.publish(result)

    node.create_subscription(Detection3DArray, 'bbox', callback, 5)
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == '__main__':
    main()
