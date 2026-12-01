#!/usr/bin/env python3
"""Exercise the actual ROS detector's frame toggle on an isolated domain.

Uses frozen baseline/half-turn outputs as reference; no live topics modified.
Includes invalid/atomic rejection and concurrent parameter/frame checks in latest
mode. Requires ROS, numpy and a native pp_infer executable with this feature.
"""
import argparse
import json
import math
import os
from pathlib import Path
import signal
import subprocess
import time
import numpy as np
import rclpy
from rcl_interfaces.msg import Parameter,ParameterValue,ParameterType
from rcl_interfaces.srv import SetParametersAtomically,GetParameters
from sensor_msgs.msg import PointCloud2,PointField
from vision_msgs.msg import Detection3DArray
from diagnostic_msgs.msg import DiagnosticArray
ROOT=Path(__file__).resolve().parents[1]

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--executable',type=Path,required=True);p.add_argument('--engine',type=Path,required=True);p.add_argument('--trial-root',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--height-trial',type=Path);args=p.parse_args()
    if args.output.exists():p.error('Choose a new output directory')
    args.output.mkdir(parents=True);name='rotation_verification';report=json.loads((args.trial_root/'report.json').read_text());frames=[next(f for f in report['frames'] if f['source_index']==i) for i in (0,10)]
    log=(args.output/'detector.log').open('w');cmd=[str(args.executable.resolve()),'--ros-args','--params-file',str(ROOT/'docker/node.yaml'),'-p','engine_path:='+str(args.engine.resolve()),'-p','processing_mode:=latest','-p','confidence_threshold:=0.4','-r','__node:='+name,'-r','/point_cloud:=/rotation_audit/input','-r','bbox:=/rotation_audit/output']
    rclpy.init()
    child=subprocess.Popen(cmd,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
    node=rclpy.create_node('rotation_audit_client');observed={};timings={};seq=0;checks=[]
    def key(m):return (m.header.stamp.sec,m.header.stamp.nanosec)
    s=node.create_subscription(Detection3DArray,'/rotation_audit/output',lambda m:observed.__setitem__(key(m),m),10)
    t=node.create_subscription(DiagnosticArray,'/'+name+'/performance',lambda m:timings.__setitem__(key(m),m),10)
    pub=node.create_publisher(PointCloud2,'/rotation_audit/input',10)
    set_client=node.create_client(SetParametersAtomically,'/'+name+'/set_parameters_atomically');get_client=node.create_client(GetParameters,'/'+name+'/get_parameters')
    def wait(future):
        deadline=time.monotonic()+15
        while not future.done() and time.monotonic()<deadline:
            if child.poll() is not None:raise RuntimeError('Detector exited; see log')
            rclpy.spin_once(node,timeout_sec=.01)
        if not future.done():raise RuntimeError('Parameter service timed out')
        return future.result()
    def set_params(**values):
        req=SetParametersAtomically.Request()
        for k,v in values.items():
            value=ParameterValue(type=ParameterType.PARAMETER_STRING,string_value=v) if isinstance(v,str) else ParameterValue(type=ParameterType.PARAMETER_DOUBLE,double_value=v)
            req.parameters.append(Parameter(name=k,value=value))
        return wait(set_client.call_async(req)).result
    def get_mode():
        req=GetParameters.Request(names=['input_frame_rotation']);return wait(get_client.call_async(req)).values[0].string_value
    def get_offset():
        return wait(get_client.call_async(GetParameters.Request(names=['input_z_offset_m']))).values[0].double_value
    def frame(f,mode=None,race=False,z_offset=0.0,set_requested=True):
        nonlocal seq
        if mode is not None and set_requested:assert set_params(input_frame_rotation=mode,input_z_offset_m=z_offset).successful
        seq+=1;points=np.fromfile(args.trial_root/'inputs'/(f['variants']['baseline']['id']+'.bin'),dtype='<f4').reshape(-1,4)
        m=PointCloud2(height=1,width=len(points),point_step=16,row_step=points.nbytes,is_dense=True);m.header.frame_id='audit_original';m.header.stamp.sec=100;m.header.stamp.nanosec=seq
        m.fields=[PointField(name=n,offset=i*4,datatype=7,count=1) for i,n in enumerate(('x','y','z','intensity'))];m.data=points.tobytes();pub.publish(m)
        if race:assert set_params(input_frame_rotation='none' if mode=='yaw_180' else 'yaw_180').successful
        deadline=time.monotonic()+10;tag=key(m)
        while (tag not in observed or tag not in timings) and time.monotonic()<deadline:rclpy.spin_once(node,timeout_sec=.01)
        assert tag in observed and tag in timings,'Missing frame or performance report'
        d=observed.pop(tag);perf=timings.pop(tag);values={v.key:v.value for st in perf.status for v in st.values};actual_mode=values['input_frame_rotation'];assert actual_mode in ('none','yaw_180')
        actual_offset=float(values['input_z_offset_m']);assert actual_offset==z_offset
        if not race:assert actual_mode==mode
        expected=f['variants']['baseline' if actual_mode=='none' else 'shifted']['boxes_ge_04_original_frame']
        if z_offset:
            assert actual_mode=='yaw_180' and args.height_trial
            trial=json.loads(args.height_trial.read_text());row=next(r for r in trial['frames'] if r['bag']=='raw01' and r['source_index']==f['source_index'] and r['offset']==z_offset)
            expected=[r for r in row['all_post_nms_boxes_original_frame'] if r[8]>=.4]
        assert d.header.frame_id=='audit_original';assert len(d.detections)==len(expected),(seq,actual_mode,len(d.detections),len(expected))
        for box,row in zip(d.detections,expected):
            c=box.bbox.center;size=box.bbox.size
            assert [c.position.x,c.position.y,c.position.z,size.x,size.y,size.z]==row[:6]
            assert box.results[0].hypothesis.class_id==str(int(row[7])) and box.results[0].hypothesis.score==row[8]
            assert abs(c.orientation.z-math.sin(row[6]/2))<1e-12 and abs(c.orientation.w-math.cos(row[6]/2))<1e-12
        checks.append({'frame':seq,'source_index':f['source_index'],'requested_mode':mode,'reported_mode':actual_mode,'raced_update':race,'input_z_offset_m':actual_offset,'matched_reference':True,'published_boxes':len(expected)})
    result={'passed':False,'command':cmd,'scope':'Isolated native ROS latest-mode integration, not Docker deployment or accuracy acceptance'}
    try:
        assert set_client.wait_for_service(timeout_sec=15) and get_client.wait_for_service(timeout_sec=5)
        deadline=time.monotonic()+5
        while not pub.get_subscription_count() and time.monotonic()<deadline:rclpy.spin_once(node,timeout_sec=.1)
        assert get_mode()=='none','Default must preserve original frame'
        for f in frames:
            for mode in ('none','yaw_180','none'):frame(f,mode)
        assert set_params(input_frame_rotation='yaw_180').successful
        assert not set_params(input_frame_rotation='swap_xy').successful and get_mode()=='yaw_180'
        assert not set_params(input_frame_rotation='none',processing_mode='all_frames').successful and get_mode()=='yaw_180'
        frame(frames[0],'yaw_180')
        for i in range(6):frame(frames[i%2],'none' if i%2==0 else 'yaw_180',race=True)
        if args.height_trial:
            for f in frames:
                frame(f,'yaw_180',z_offset=1.0)
                frame(f,'yaw_180',z_offset=0.0)
            assert not set_params(input_z_offset_m=6.0).successful
            assert not set_params(input_z_offset_m=float('nan')).successful
            assert not set_params(input_z_offset_m=1.0,processing_mode='all_frames').successful
            assert get_offset()==0.0
            frame(frames[0],'yaw_180',z_offset=0.0,set_requested=False)
            result['height_translation_and_rollback_passed']=True
        assert set_params(input_frame_rotation='none',input_z_offset_m=0.0).successful
        result.update(passed=True,checks=checks,invalid_value_rejected=True,failed_atomic_transaction_preserved_mode=True,default_none=True,race_output_snapshot_consistent=True)
    finally:
        os.killpg(child.pid,signal.SIGTERM)
        try:child.wait(timeout=8)
        except subprocess.TimeoutExpired:os.killpg(child.pid,signal.SIGKILL);child.wait()
        result['child_exit_code']=child.returncode;(args.output/'report.json').write_text(json.dumps(result,indent=2)+'\n');node.destroy_node();rclpy.shutdown();log.close()
    print(json.dumps(result,indent=2))
if __name__=='__main__':main()
