#!/usr/bin/env python3
"""Compare a literal Z translation / optional 180-degree XY rotation offline.

Uses the existing runtime_repeat diagnostic, never alters production or bags.
Recipes must contain pinned original input hashes. Counts/scores are diagnostics,
not accuracy; shifted boxes are also recorded back in the original cloud frame.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import numpy as np


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def shift_points(points, offset):
    if points.ndim != 2 or points.shape[1] != 4 or not np.isfinite(points).all() or not np.isfinite(offset):
        raise ValueError('Require finite Nx4 points and a finite offset')
    result = np.array(points, dtype='<f4', copy=True, order='C')
    if offset != 0:
        with np.errstate(over='ignore', invalid='ignore'):
            result[:, 2] += np.float32(offset)
    if not np.isfinite(result).all():
        raise ValueError('Shift exceeds finite float32 range')
    return result


def transform_points(points, offset, rotate_180=False):
    result=shift_points(points,offset)
    if rotate_180:
        result[:,:2]*=np.float32(-1)
    return result


def inverse_boxes(boxes, offset, rotate_180=False):
    result=boxes.copy()
    result[:,2]-=offset
    if rotate_180:
        result[:,:2]*=-1
        result[:,6]-=np.float32(np.pi)
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--recipe', type=Path, action='append', required=True)
    p.add_argument('--runtime', type=Path, required=True)
    p.add_argument('--engine', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--offset', type=float, default=-1.5)
    p.add_argument('--rotate-180', action='store_true', help='Also rotate XY 180 degrees in the trial variant; Z remains controlled by --offset')
    p.add_argument('--repeats', type=int, default=3)
    args = p.parse_args()
    if args.output.exists() or not np.isfinite(args.offset) or (args.offset == 0 and not args.rotate_180) or not 2 <= args.repeats <= 100:
        p.error('Use a new output directory, finite nonzero transform, and 2–100 repeats')
    args.output.mkdir(parents=True)
    inputs = args.output/'inputs'; inputs.mkdir()
    bounds = np.array(json.loads((Path(__file__).resolve().parents[1]/'config/model_contract.json').read_text())['input']['voxel_plugin_attributes']['point_cloud_range'], dtype=np.float32)
    rows = []; jobs = []; identities = []
    for recipe_path in args.recipe:
        recipe = json.loads(recipe_path.read_text())
        identities.append({'path': str(recipe_path.resolve()), 'sha256': sha(recipe_path), 'selection': recipe['selection']})
        for frame in recipe['frames']:
            original = frame['inputs']['original']
            source = recipe_path.parent/'inputs'/(original['id']+'.bin')
            if sha(source) != original['sha256']:
                raise ValueError('Frozen source hash mismatch')
            points = np.fromfile(source, dtype='<f4').reshape(-1,4)
            if len(points) != original['points']:
                raise ValueError('Frozen point count mismatch')
            row = {'source_index': frame['source_index'], 'source_sha256': sha(source), 'source_points': len(points), 'variants': {}}
            for name, offset in [('baseline',0.), ('shifted',args.offset)]:
                rotated = name == 'shifted' and args.rotate_180
                cloud = transform_points(points, offset, rotated)
                identifier = f'{len(jobs):06d}'; path = inputs/(identifier+'.bin'); path.write_bytes(cloud.tobytes())
                if name == 'baseline' and sha(path) != sha(source):
                    raise ValueError('Baseline bits changed')
                expected=points[:,[0,1,3]].copy()
                if rotated: expected[:,:2] *= np.float32(-1)
                if not np.array_equal(expected.view('<u4'),cloud[:,[0,1,3]].view('<u4')):
                    raise ValueError('Shift altered X/Y/intensity')
                inside = ((cloud[:,:3]>=bounds[:3]) & (cloud[:,:3]<bounds[3:])).all(axis=1)
                row['variants'][name] = {'id':identifier, 'offset_m':offset, 'rotation_z_degrees':180 if rotated else 0, 'input_sha256':sha(path),
                    'in_model_range_points':int(inside.sum()), 'below_model_z_points':int((cloud[:,2]<bounds[2]).sum())}
                jobs.append(identifier+'\t'+str(path.resolve())+'\n')
            rows.append(row)
    jobfile=args.output/'jobs.tsv';jobfile.write_text(''.join(jobs))
    result={'literal_transform':'Z translation plus optional exact 180-degree XY rotation; intensity unchanged', 'offset_m':args.offset, 'rotation_z_degrees':180 if args.rotate_180 else 0,
            'engine_sha256':sha(args.engine), 'runtime_sha256':sha(args.runtime), 'recipes':identities,
            'repeats':args.repeats,'frames':rows,'scope':'Unlabeled same-scan sensitivity trial; no accuracy or calibration acceptance; live pipeline unchanged'}
    command=[str(args.runtime.resolve()),str(args.engine.resolve()),str(jobfile.resolve()),str((args.output/'outputs').resolve()),str(args.repeats),'deterministic']
    result['command']=command
    with (args.output/'runtime.log').open('w') as stream:
        subprocess.run(command,stdout=stream,stderr=subprocess.STDOUT,check=True)
    for row in rows:
        for variant in row['variants'].values():
            files=[args.output/'outputs'/(variant['id']+'-'+str(i)+'.bin') for i in range(args.repeats)]
            if len({sha(f) for f in files}) != 1:
                raise ValueError('Repeated output differs')
            boxes=np.fromfile(files[0],dtype='<f4').reshape(-1,9)
            if not np.isfinite(boxes).all():
                raise ValueError('Nonfinite output')
            variant.update(repeats_identical=True, post_nms_count=len(boxes),
                count_ge_04=int((boxes[:,8]>=.4).sum()),count_ge_05=int((boxes[:,8]>=.5).sum()),
                maximum_score=float(boxes[:,8].max()) if len(boxes) else None)
            published=boxes[boxes[:,8]>=.4].copy()
            variant['boxes_ge_04_shifted_frame']=published.tolist()
            published=inverse_boxes(published,variant['offset_m'],variant['rotation_z_degrees']==180)
            variant['boxes_ge_04_original_frame']=published.tolist()
    result['engine_sha256_after']=sha(args.engine)
    if result['engine_sha256_after'] != result['engine_sha256']:
        raise ValueError('Engine changed')
    (args.output/'report.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
    print(json.dumps([{ 'scan':r['source_index'], **{n:{k:v[k] for k in ['in_model_range_points','count_ge_04','maximum_score']} for n,v in r['variants'].items()}} for r in rows],indent=2))


if __name__=='__main__':main()
