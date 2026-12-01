#!/usr/bin/env python3
"""Publish saved Z-offset trial outputs on isolated RViz topics; no inference.

Both box sets and the finite source cloud use the original coordinate frame.
Green=baseline, magenta=translated-input prediction mapped back. Not ground truth.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import time
import numpy as np
import rclpy
from rclpy.qos import QoSProfile, ReliabilityPolicy
from geometry_msgs.msg import Point
from sensor_msgs.msg import PointCloud2, PointField
from visualization_msgs.msg import Marker, MarkerArray


def box_markers(rows, header, color, label):
    result=[]
    clear=Marker();clear.header=header;clear.action=Marker.DELETEALL;result.append(clear)
    for k,b in enumerate(rows):
        x,y,z,l,w,h,yaw,cls,score=map(float,b)
        corners=[];c,s=math.cos(yaw),math.sin(yaw)
        for i in range(8):
            dx=(1 if i&1 else -1)*l/2;dy=(1 if i&2 else -1)*w/2;dz=(1 if i&4 else -1)*h/2
            corners.append(Point(x=x+c*dx-s*dy,y=y+s*dx+c*dy,z=z+dz))
        m=Marker();m.header=header;m.ns=label;m.id=k*2;m.type=Marker.LINE_LIST;m.action=Marker.ADD
        m.pose.orientation.w=1.;m.scale.x=.035;m.color.r,m.color.g,m.color.b=color;m.color.a=1.
        m.points=[corners[j] for i in range(8) for bit in (1,2,4) if i<(i^bit) for j in (i,i^bit)]
        result.append(m)
        text=Marker();text.header=header;text.ns=label;text.id=k*2+1;text.type=Marker.TEXT_VIEW_FACING;text.action=Marker.ADD
        text.pose.orientation.w=1.;text.pose.position.x=x;text.pose.position.y=y;text.pose.position.z=z+h/2+.25
        text.scale.z=.23;text.color=m.color;text.text=f"{label}: {['Vehicle','Pedestrian','Cyclist'][int(cls)]} {score:.3f}";result.append(text)
    return MarkerArray(markers=result)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--report',type=Path,required=True);p.add_argument('--period',type=float,default=4)
    args=p.parse_args()
    if not math.isfinite(args.period) or args.period<=0:p.error('period must be positive')
    report=json.loads(args.report.read_text());frames=report['frames'];root=args.report.parent
    if not frames:raise ValueError('Empty trial')
    rclpy.init();node=rclpy.create_node('z_offset_trial_viewer_source');qos=QoSProfile(depth=1,reliability=ReliabilityPolicy.RELIABLE)
    pub=node.create_publisher(PointCloud2,'/z_offset_trial/cloud_original',qos)
    base=node.create_publisher(MarkerArray,'/z_offset_trial/baseline',qos)
    shifted=node.create_publisher(MarkerArray,'/z_offset_trial/shifted',qos)
    status=node.create_publisher(MarkerArray,'/z_offset_trial/status',qos)
    transform_label=f"Rz {report.get('rotation_z_degrees',0):g} deg; Z {report['offset_m']:+g} m"
    started=time.monotonic();cached_index=None;cloud=None
    def tick():
        nonlocal cached_index,cloud
        i=int((time.monotonic()-started)/args.period)%len(frames);frame=frames[i]
        if cached_index!=i:
            v=frame['variants']['baseline'];data=(root/'inputs'/(v['id']+'.bin')).read_bytes()
            if hashlib.sha256(data).hexdigest()!=v['input_sha256']:raise ValueError('Trial input hash mismatch')
            points=np.frombuffer(data,dtype='<f4').reshape(-1,4)
            if not np.isfinite(points).all():raise ValueError('Expected finite frozen input')
            cloud=PointCloud2(height=1,width=len(points),point_step=16,row_step=len(data),is_dense=True)
            cloud.fields=[PointField(name=n,offset=j*4,datatype=7,count=1) for j,n in enumerate(('x','y','z','intensity'))]
            cloud.data=data;cached_index=i
        cloud.header.frame_id='z_offset_trial_original';cloud.header.stamp=node.get_clock().now().to_msg();pub.publish(cloud)
        a,b=frame['variants']['baseline'],frame['variants']['shifted']
        base.publish(box_markers(a['boxes_ge_04_original_frame'],cloud.header,(.1,1.,.2),'BASELINE'))
        shifted.publish(box_markers(b['boxes_ge_04_original_frame'],cloud.header,(1.,.15,.85),transform_label))
        m=Marker();m.header=cloud.header;m.ns='trial_status';m.id=0;m.type=Marker.TEXT_VIEW_FACING;m.action=Marker.ADD
        m.pose.orientation.w=1.;m.pose.position.z=4.;m.scale.z=.3;m.color.r=m.color.g=m.color.b=m.color.a=1.
        m.text=f"SAVED TRIAL scan {frame['source_index']} ({i+1}/{len(frames)})\nGreen: baseline | Magenta: {transform_label}\nBoxes mapped back; score >= 0.4; not ground truth"
        status.publish(MarkerArray(markers=[m]))
    timer=node.create_timer(.5,tick)
    print('Saved trial only: /z_offset_trial/*; source cloud and boxes in original frame',flush=True)
    try:rclpy.spin(node)
    except KeyboardInterrupt:pass
    finally:node.destroy_node();rclpy.shutdown()


if __name__=='__main__':main()
