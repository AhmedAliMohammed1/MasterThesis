#!/usr/bin/env python3
"""Check real GPU voxel-plugin captures against a float32 first32 reference.

The capture engine exposes the production deterministic plugin in isolation;
this is not a tap into a running full detector engine. No inference weights or
input selection settings are changed by this checker.
"""
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def expected_features(points,attrs,return_counts=False):
    lo=np.array(attrs['point_cloud_range'][:3],dtype=np.float32);hi=np.array(attrs['point_cloud_range'][3:],dtype=np.float32);size=np.array(attrs['voxel_size'],dtype=np.float32)
    gx,gy=np.rint((hi[:2]-lo[:2])/size[:2]).astype(int)
    inside=np.isfinite(points).all(axis=1)&((points[:,:3]>=lo)&(points[:,:3]<hi)).all(axis=1)
    groups={}
    for i in np.flatnonzero(inside):
        x,y=np.floor((points[i,:2]-lo[:2])/size[:2]).astype(int)
        if not (0<=x<gx and 0<=y<gy):continue
        key=(int(y),int(x))
        if key not in groups:
            if len(groups)>=attrs['max_voxels']:continue
            groups[key]=[]
        if len(groups[key])<attrs['max_num_points_per_voxel']:groups[key].append(int(i))
    features=np.zeros((len(groups),attrs['max_num_points_per_voxel'],10),dtype=np.float32);coords=np.zeros((len(groups),4),dtype=np.int32);selected=[]
    for k,((iy,ix),ids) in enumerate(groups.items()):
        p=points[ids];n=len(p);selected.extend(ids);coords[k]=[0,0,iy,ix]
        total=np.zeros(3,dtype=np.float32)
        for row in p:total=np.add(total,row[:3],dtype=np.float32)
        means=np.divide(total,np.float32(n),dtype=np.float32)
        center=np.empty(3,dtype=np.float32)
        for a,index in enumerate((ix,iy)):
            center[a]=np.add(np.add(np.multiply(size[a],np.float32(.5),dtype=np.float32),np.multiply(np.float32(index),size[a],dtype=np.float32),dtype=np.float32),lo[a],dtype=np.float32)
        center[2]=np.add(np.multiply(size[2],np.float32(.5),dtype=np.float32),lo[2],dtype=np.float32)
        features[k,:n,:4]=p;features[k,:n,4:7]=np.subtract(p[:,:3],means,dtype=np.float32);features[k,:n,7:10]=np.subtract(p[:,:3],center,dtype=np.float32)
    result=(features,coords,np.array(selected,dtype=np.int64))
    return (*result,np.array([len(ids) for ids in groups.values()],dtype=np.int32)) if return_counts else result

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--jobs',type=Path,required=True);p.add_argument('--directory',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--repeats',type=int,default=2);args=p.parse_args()
    if args.output.exists() or args.repeats<2:p.error('New output path and at least two repeats required')
    attrs=json.loads((ROOT/'config/model_contract.json').read_text())['input']['voxel_plugin_attributes'];jobs=json.loads(args.jobs.read_text());prior=json.loads((ROOT/'.recovery/verification/coordinate-coverage-20261130/report-final.json').read_text());marks={(f['bag'],f['source_index']):f['user_marked_points'] for f in prior['frames']};rows=[]
    if not isinstance(jobs,list) or not jobs:p.error("Require a nonempty jobs list")
    for job in jobs:
        path=Path(job['input']);assert sha(path)==job['input_sha256'];points=np.fromfile(path,dtype='<f4').reshape(-1,4);features,coords,selected,counts_per_pillar=expected_features(points,attrs,return_counts=True)
        counts=[];hashes={};feature_mismatches=[];coordinate_equal=[]
        for repeat in range(args.repeats):
            files={name:args.directory/(job['id']+'-'+str(repeat)+'-'+name+'.bin') for name in ['features','coords','pillar_count']}
            count=np.fromfile(files['pillar_count'],dtype='<i4');assert count.shape==(1,);counts.append(int(count[0]));assert counts[-1]==len(features)
            actual=np.fromfile(files['features'],dtype='<f4').reshape(features.shape);actual_coords=np.fromfile(files['coords'],dtype='<i4').reshape(coords.shape)
            feature_mismatches.append(int((actual.view('<u4')!=features.view('<u4')).sum()));coordinate_equal.append(bool(np.array_equal(coords,actual_coords)))
            for name,file in files.items():hashes[f'{repeat}-{name}']=sha(file)
        stable=all(len({hashes[f'{rep}-{name}'] for rep in range(args.repeats)})==1 for name in ['features','coords','pillar_count'])
        observations=[];occupied=np.arange(actual.shape[1])[None,:]<counts_per_pillar[:,None];flat=actual[:,:,:3][occupied]
        for mark in marks.get((job['bag'],job['source_index']),[]):
            xyz=np.array(mark['xyz'],dtype=np.float32)
            if job['rotation_z_degrees']==180:xyz[:2]*=-1
            retained=bool(np.all(flat.view('<u4')==xyz.view('<u4'),axis=1).any())
            observations.append({'name':mark['name'],'original_xyz':mark['xyz'],'transformed_xyz':xyz.tolist(),'present_in_actual_gpu_features':retained})
        row={**job,'pillars':len(features),'selected_points':len(selected),'feature_bit_mismatches_per_repeat':feature_mismatches,'coordinate_arrays_equal_per_repeat':coordinate_equal,'repeat_outputs_identical':stable,'captured_sha256':hashes,'marked_points':observations}
        row['passed']=stable and not any(feature_mismatches) and all(coordinate_equal);rows.append(row);print(job['bag'],job['source_index'],job['variant'],'pass',row['passed'],'marked',observations,flush=True)
    result={'passed':all(x['passed'] for x in rows),'scope':'Actual GPU output from isolated diagnostic engine using production runtime-local deterministic voxel plugin and its contract. Not live full-engine capture or accuracy evaluation.','features_checked':'All ten features for every active pillar including padded point slots; exact float32 bits','repeats':args.repeats,'jobs':rows,'source_sha256':{str(p):sha(p) for p in [ROOT/'src/deterministic_voxel.cpp',ROOT/'src/deterministic_voxel.cu',ROOT/'tools/voxel_repeatability_probe.cpp',ROOT/'tools/check_gpu_pillar_features.py']}}
    args.output.parent.mkdir(parents=True,exist_ok=True);args.output.write_text(json.dumps(result,indent=2,allow_nan=False)+'\n');return 0 if result['passed'] else 1
if __name__=='__main__':raise SystemExit(main())
