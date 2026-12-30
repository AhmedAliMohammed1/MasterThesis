"""Pair two ordered detection streams by acquisition time without blocking inference."""
from collections import deque
import os


class Pairer:
    def __init__(self, tolerance_ns, depth=20):
        self.tolerance = tolerance_ns
        self.pending = [deque(maxlen=depth), deque(maxlen=depth)]
        self.last = [None, None]

    def add(self, side, stamp, message):
        if stamp <= 0 or self.last[side] == stamp:
            return None
        if self.last[side] is not None and stamp < self.last[side]:
            # A bag loop or clock reset must not pair with the previous pass.
            for queue in self.pending:
                queue.clear()
            self.last = [None, None]
        self.last[side] = stamp
        self.pending[side].append((stamp, message))
        left, right = self.pending
        while left and right:
            skew = right[0][0] - left[0][0]
            if abs(skew) <= self.tolerance:
                return left.popleft()[1], right.popleft()[1], skew
            (left if skew > 0 else right).popleft()
        return None


def main():
    import rclpy
    from std_msgs.msg import Int64
    from vision_msgs.msg import Detection3DArray

    rclpy.init()
    node = rclpy.create_node('ouster_sync')
    pairer = Pairer(int(os.environ.get('PP_SYNC_MS', '10')) * 1_000_000)
    topics = ['/ouster1/bbox', '/ouster2/bbox']
    outputs = [node.create_publisher(Detection3DArray, t + '/synced', 10) for t in topics]
    delta = node.create_publisher(Int64, '/ouster_sync/skew_ns', 10)

    def receive(side, msg):
        stamp = msg.header.stamp
        pair = pairer.add(side, stamp.sec * 1_000_000_000 + stamp.nanosec, msg)
        if pair:
            outputs[0].publish(pair[0])
            outputs[1].publish(pair[1])
            delta.publish(Int64(data=pair[2]))

    for side, topic in enumerate(topics):
        node.create_subscription(Detection3DArray, topic, lambda msg, i=side: receive(i, msg), 20)
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, rclpy.executors.ExternalShutdownException):
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == '__main__':
    main()
