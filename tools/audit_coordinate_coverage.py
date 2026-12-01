#!/usr/bin/env python3
"""Read-only frozen-scan range/first32 coverage and candidate-ground audit.

No object labels are inferred from predictions. User-marked partial body points
are checked separately from coarse diagnostic neighborhoods. CPU policy coverage
is a reference calculation, not GPU-feature readback or an accuracy metric.
"""
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np
from estimate_ouster_ground import estimate
from ouster_point_policy import bounded_indices

ROOT=Path(__file__).resolve().parents[1]

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def coverage(points, attributes, roi=None):
    lo=np.array(attributes['point_cloud_range'][:3],dtype=np.float32)
    hi=np.array(attributes['point_cloud_range'][3:],dtype=np.float32)
    if np.any(np.all(points[:,:3]==0,axis=1)):
        raise ValueError('CPU helper excludes zero XYZ; cannot use this reference on such inputs')
    selected,audit=bounded_indices(points[:,:3],lo,hi,attributes['voxel_size'][:2],attributes['max_voxels'],attributes['max_num_points_per_voxel'])
    inside=((points[:,:3]>=lo)&(points[:,:3]<hi)).all(axis=1)
    kept=np.zeros(len(points),dtype=bool);kept[selected]=True
    result={'input_points':len(points),'below_z_min':int((points[:,2]<lo[2]).sum()),'above_z_max':int((points[:,2]>=hi[2]).sum()),
        'in_model_range':int(inside.sum()),'first32_selected':len(selected),'policy_audit':audit}
    if roi is not None:
        center=np.array(roi[:2]);mask=(np.linalg.norm(points[:,:2]-center,axis=1)<=roi[2])&(points[:,2]>=-2.2)&(points[:,2]<=2.)
        local=points[mask];local_selected=points[mask&kept]
        result['diagnostic_neighborhood']={'center_xy':roi[:2],'radius_m':roi[2],'z_search_m':[-2.2,2.0],
            'points':int(mask.sum()),'range_rejected':int((mask&~inside).sum()),'selected':int((mask&kept).sum()),
            'range_eligible_lost_to_capacity':int((mask&inside&~kept).sum()),
            'z_1_50_99_percentiles':np.quantile(local[:,2],[.01,.5,.99]).tolist() if len(local) else [],
            'selected_z_1_50_99_percentiles':np.quantile(local_selected[:,2],[.01,.5,.99]).tolist() if len(local_selected) else [],
            'scope':'Coarse XY cylinder around user-marked point(s); includes background, not a segmented object or full GT box'}
    return result,kept


def fit_reference_patch(points, seed, radius):
    xyz=points[:,:3].astype(np.float64)
    local=xyz[(np.linalg.norm(xyz[:,:2]-seed[:2],axis=1)<radius)&(np.abs(xyz[:,2]-seed[2])<.2)]
    result={'radius_m':radius,'points':len(local),'calibration_accepted':False}
    q=local.copy()
    if len(q)<20:
        return {**result,'numerical_fit_passes':False,'reason':'Insufficient points'}
    for _ in range(5):
        center=q.mean(0);_,singular,v=np.linalg.svd(q-center,full_matrices=False)
        n=v[-1];n=n if n[2]>0 else -n;d=-n@center
        residual=np.abs(local@n+d);q=local[residual<.025]
        if len(q)<20:
            return {**result,'numerical_fit_passes':False,'reason':'Insufficient refinement inliers'}
    if abs(n[2])<1e-8:
        return {**result,'numerical_fit_passes':False,'reason':'Near-vertical plane'}
    seed_distance=float(abs(seed@n+d))
    return {**result,'inliers':len(q),'normal_up':n.tolist(),'d_m':float(d),
        'plane_z_at_origin':float(-d/n[2]),'plane_z_at_clicked_xy':float(-(n[:2]@seed[:2]+d)/n[2]),
        'plane_tilt_degrees':float(np.rad2deg(np.arccos(n[2]))),'seed_distance_m':seed_distance,
        'median_residual_m':float(np.median(np.abs(q@n+d))),
        'numerical_fit_passes':bool(n[2]>np.cos(np.deg2rad(20)) and seed_distance<=.03),
        'scope':'Local spatial association with a near-ground click, not verified floor or exact source-frame association'}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);p.add_argument('--landmarks',type=Path);args=p.parse_args()
    if args.output.exists():p.error('Choose a new report path')
    attrs=json.loads((ROOT/'config/model_contract.json').read_text())['input']['voxel_plugin_attributes']
    recipe_path=ROOT/'.recovery/verification/repeatability-20261128/recipe.json';recipe=json.loads(recipe_path.read_text())
    manual=ROOT/'.recovery/verification/user-person-exact-scan-20261121';pins=json.loads((manual/'sha256.json').read_text());matches=json.loads((manual/'matches.json').read_text())
    inputs=[]
    for f in recipe['frames']:
        v=f['inputs']['original'];path=recipe_path.parent/'inputs'/(v['id']+'.bin')
        if sha(path)!=v['sha256']:raise ValueError('Frozen raw01 input mismatch')
        inputs.append(('raw01',f['source_index'],path,None,[]))
    for index in (1138,1286,1393,1403):
        path=manual/f'frame-{index}-255.bin'
        if sha(path)!=pins[path.name]:raise ValueError('Frozen ouster1 input mismatch')
        marked=[]
        for name,rows in matches['matches'].items():
            for row in rows:
                if row['frame_index']==index:
                    marked.extend({'name':name,'xyz':xyz} for xyz in row['actual_xyz'])
        center=np.array([m['xyz'][:2] for m in marked]).mean(axis=0).tolist() if marked else None
        inputs.append(('ouster1',index,path,center+[.5] if center else None,marked))
    clicks=json.loads(args.landmarks.read_text()) if args.landmarks else []
    if isinstance(clicks,dict):clicks=clicks['clicks']
    if clicks and (len(clicks)<3 or any(c['frame']!='ouster1_lidar' for c in clicks[:3])):
        raise ValueError('Require three landmark clicks in ouster1_lidar')
    results=[]
    for bag,index,path,roi,marked in inputs:
        points=np.fromfile(path,dtype='<f4').reshape(-1,4)
        if not np.isfinite(points).all():raise ValueError('Expected production-packed finite XYZI')
        c,kept=coverage(points,attrs,roi)
        ground=[{'lower_fraction':q,**estimate(points[:,:3],lower_fraction=q)} for q in (.05,.15,.25)]
        observations=[]
        for mark in marked:
            xyz=np.array(mark['xyz'],dtype=np.float32)
            ids=np.flatnonzero(np.all(points[:,:3].view('<u4')==xyz.view('<u4'),axis=1))
            if not len(ids):raise ValueError('User-marked exact point absent from pinned input')
            lo=np.array(attrs['point_cloud_range'][:3]);hi=np.array(attrs['point_cloud_range'][3:])
            observations.append({**mark,'packed_indices':ids.tolist(),'inside_model_range':bool(((xyz>=lo)&(xyz<hi)).all()),'retained_by_first32_reference':bool(kept[ids].any())})
        patches=[fit_reference_patch(points,np.array(clicks[2]['xyz']),rad) for rad in (.5,1.,1.5)] if clicks and bag=='raw01' else []
        results.append({'clicked_reference_patch_fits':patches,'bag':bag,'source_index':index,'input_sha256':sha(path),'coverage':c,'candidate_planes':ground,'user_marked_points':observations})
        print(bag,index,'range',c['in_model_range'],'selected',c['first32_selected'],'marked',observations,flush=True)
    result={'landmarks':clicks,'attributes':attrs,'frames':results,'scope':'New CPU geometry measurements on pinned finite source inputs; no new model inference or production changes',
        'axes_status':{'origin':'LiDAR centre is the NVIDIA convention; actual recording origin not externally calibrated','x_forward':'requires physical landmark confirmation','y_left':'requires physical landmark confirmation','z_up':'Partial user-marked head/lower point supports positive Z upward; ground fitting itself assumes approximate Z-up'},
        'limits':['Candidate planes are not independently labeled ground','Four ouster1 frames are selected around earlier user-marked points, not uniform whole-recording samples','First32 CPU reference follows current deterministic policy but is not fresh GPU readback','Neighborhood counts include background and are not object recall']}
    args.output.parent.mkdir(parents=True,exist_ok=True);args.output.write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')

if __name__=='__main__':main()
