#!/usr/bin/env python3
"""Record three user-selected RViz landmarks without altering any cloud.

Select Publish Point before each click in coordinate_check.rviz. Roles express
user intent, not automatically verified physical semantics. This records points,
not the exact underlying cloud frame: Publish Point timestamps are click times.
"""
import argparse
import json
import math
from pathlib import Path
import time

def main():
    import rclpy
    from geometry_msgs.msg import PointStamped
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--timeout',type=float,default=900)
    args=parser.parse_args()
    if args.output.exists() or not math.isfinite(args.timeout) or args.timeout<=0:
        parser.error('Choose a new output file and positive finite timeout')
    rclpy.init();node=rclpy.create_node('coordinate_landmark_recorder');rows=[]
    args.output.parent.mkdir(parents=True,exist_ok=True)
    def save():args.output.write_text(json.dumps({'complete':len(rows)==3,'clicks':rows,'scope':'Ordered manual landmark selections; exact click-time source scan not captured'},indent=2)+'\n')
    def receive(m):
        if len(rows)>=3:return
        xyz=[m.point.x,m.point.y,m.point.z]
        if not all(math.isfinite(x) for x in xyz):
            node.get_logger().warning('Ignoring nonfinite clicked point');return
        role=['front_landmark','front_left_landmark','near_ground_reference'][len(rows)]
        rows.append({'role':role,'frame':m.header.frame_id,'stamp':[m.header.stamp.sec,m.header.stamp.nanosec],'xyz':xyz,'received_unix_s':time.time()})
        save();print(json.dumps(rows[-1]),flush=True)
    subscription=node.create_subscription(PointStamped,'/compatibility/landmark_click',receive,10)
    deadline=time.monotonic()+args.timeout;save()
    try:
        while len(rows)<3 and time.monotonic()<deadline:rclpy.spin_once(node,timeout_sec=.1)
    finally:save();node.destroy_node();rclpy.shutdown()
    return 0 if len(rows)==3 else 1
if __name__=='__main__':raise SystemExit(main())
