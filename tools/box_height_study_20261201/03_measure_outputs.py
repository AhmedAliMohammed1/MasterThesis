"""Dated offline study: run from project root; requires local frozen evidence.
See docs/BOX_HEIGHT_ALIGNMENT_STUDY_20261201.md. Never changes live topics.
"""
import json,hashlib
from pathlib import Path
import numpy as np
out=Path('.recovery/verification/box-height-20261201/input-trial');jobs=json.loads((out/'jobs.json').read_text());planes={(f['bag'],f['source_index']):f for f in json.loads(Path('.recovery/verification/box-height-20261201/initial-audit.json').read_text())};results=[]
for j in jobs:
 paths=[out/'outputs'/(j['id']+'-'+str(i)+'.bin') for i in range(2)];assert paths[0].read_bytes()==paths[1].read_bytes();boxes=np.fromfile(paths[0],dtype='<f4').reshape(-1,9).copy();boxes[:,:2]*=-1;boxes[:,2]-=np.float32(j['offset']);boxes[:,6]-=np.float32(np.pi)
 p=np.fromfile(out/'inputs'/(j['id']+'.bin'),dtype='<f4').reshape(-1,4).copy();p[:,:2]*=-1;p[:,2]-=np.float32(j['offset']);plane=planes[(j['bag'],j['source_index'])]['plane'];n=np.array(plane['plane_normal_up']);d=plane['plane_d_m'];ms=[]
 for b in boxes:
  x,y,z,l,w,h,yaw,cls,score=map(float,b)
  if score<.3:continue
  dx=p[:,0]-x;dy=p[:,1]-y;c=np.cos(yaw);s=np.sin(yaw);u=dx*c+dy*s;v=-dx*s+dy*c;ann=(np.abs(u)<l/2+1.5)&(np.abs(v)<w/2+1.5)&~((np.abs(u)<l/2+.2)&(np.abs(v)<w/2+.2));support=ann&(np.abs(p[:,:3]@n+d)<.08);ground=-(n[0]*x+n[1]*y+d)/n[2]
  ms.append({'box':b.tolist(),'range':float(np.hypot(x,y)),'ground_support_points':int(support.sum()),'bottom_minus_ground_m':z-h/2-ground})
 results.append({**j,'boxes':ms,'all_post_nms_boxes_original_frame':boxes.tolist(),'repeats_identical':True})
summary=[]
for offset in [-.5,0,.5,1.]:
 for cls in [0,1,2]:
  rows=[b for j in results if j['offset']==offset for b in j['boxes'] if int(b['box'][7])==cls and b['ground_support_points']>=30 and b['range']<=15]
  gaps=[b['bottom_minus_ground_m'] for b in rows];row={'offset':offset,'class':cls,'supported_box_count':len(rows),'median_bottom_gap_m':float(np.median(gaps)) if gaps else None,'median_absolute_gap_m':float(np.median(np.abs(gaps))) if gaps else None,'gaps':gaps};summary.append(row);print(row)
x={'scope':'Unlabeled same-scene sensitivity; changing boxes/false positives prevents accuracy claims or ground-gap-only model selection','repeats':2,'frames':results,'summary':summary};(out/'report.json').write_text(json.dumps(x,indent=2)+'\n')
