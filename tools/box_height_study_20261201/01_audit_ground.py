"""Dated offline study: run from project root; requires local frozen evidence.
See docs/BOX_HEIGHT_ALIGNMENT_STUDY_20261201.md. Never changes live topics.
"""
import sys,json,hashlib
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path.cwd()/'tools'))
from estimate_ouster_ground import estimate
root=Path('.recovery/verification/coordinate-coverage-20261130');out=[]
for bag,trial in [('raw01','rotation-180'),('ouster1','marked-rotation-180')]:
 path=root/trial;report=json.loads((path/'report.json').read_text())
 for frame in report['frames']:
  points=np.fromfile(path/'inputs'/(frame['variants']['baseline']['id']+'.bin'),dtype='<f4').reshape(-1,4)
  plane=estimate(points[:,:3]);row={'bag':bag,'source_index':frame['source_index'],'plane':plane,'variants':{}}
  for name,v in frame['variants'].items():
   boxes=np.fromfile(path/'outputs'/(v['id']+'-0.bin'),dtype='<f4').reshape(-1,9).copy()
   if v['rotation_z_degrees']==180:boxes[:,:2]*=-1;boxes[:,6]-=np.float32(np.pi)
   measurements=[]
   if plane['accepted']:
    n=np.array(plane['plane_normal_up']);d=plane['plane_d_m']
    for box in boxes:
     x,y,z,l,w,h,yaw,cls,score=map(float,box)
     if score<.3:continue
     # Adjacent lower-envelope points, not object points: annulus around footprint.
     dx=points[:,0]-x;dy=points[:,1]-y;c=np.cos(yaw);s=np.sin(yaw);u=dx*c+dy*s;v=-dx*s+dy*c
     annulus=(np.abs(u)<l/2+1.5)&(np.abs(v)<w/2+1.5)&~((np.abs(u)<l/2+.2)&(np.abs(v)<w/2+.2))
     residual=points[:,:3]@n+d;support=annulus&(np.abs(residual)<.08)
     ground=-(n[0]*x+n[1]*y+d)/n[2]
     measurements.append({'box':box.tolist(),'range':float(np.hypot(x,y)),'ground_at_center_z':float(ground),'bottom_minus_ground_m':z-h/2-ground,'ground_support_points':int(support.sum()),'local_ground_median_residual':float(np.median(residual[support])) if support.any() else None})
   row['variants'][name]=measurements
  out.append(row);print(bag,frame['source_index'],plane.get('vertical_height_above_plane_at_xy_origin_m'),plane.get('plane_tilt_from_xy_degrees'),{k:len(v) for k,v in row['variants'].items()},flush=True)
Path('.recovery/verification/box-height-20261201/initial-audit.json').write_text(json.dumps(out,indent=2)+'\n')
for variant in ['baseline','shifted']:
 for cls in [0,1,2]:
  rows=[b for f in out for b in f['variants'][variant] if int(b['box'][7])==cls and b['ground_support_points']>=30 and b['range']<=15]
  print(variant,cls,'supported boxes',len(rows),'gaps',[(round(b['range'],1),round(b['bottom_minus_ground_m'],3)) for b in rows])
