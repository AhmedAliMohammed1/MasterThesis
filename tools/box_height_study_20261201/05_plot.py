"""Dated offline study: run from project root; requires local frozen evidence.
See docs/BOX_HEIGHT_ALIGNMENT_STUDY_20261201.md. Never changes live topics.
"""
import json
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
root=Path('.recovery/verification/box-height-20261201/input-trial');r=json.loads((root/'report.json').read_text());fig,axs=plt.subplots(2,2,figsize=(12,8),sharex=True,sharey=True)
for i,(bag,index) in enumerate([('raw01',0),('ouster1',1403)]):
 for j,offset in enumerate([0,1.]):
  row=next(x for x in r['frames'] if x['bag']==bag and x['source_index']==index and x['offset']==offset);p=np.fromfile(root/'inputs'/(row['id']+'.bin'),dtype='<f4').reshape(-1,4).copy();p[:,:2]*=-1;p[:,2]-=offset;mask=(p[:,0]>-12)&(p[:,0]<1)&(np.abs(p[:,1])<3)&(p[:,2]>-2)&(p[:,2]<4);p=p[mask][::3];ax=axs[i,j];ax.scatter(p[:,0],p[:,2],s=.4,c='#555555',alpha=.3,rasterized=True)
  for b in row['all_post_nms_boxes_original_frame']:
   x,y,z,l,w,h,yaw,cls,score=b
   if score<.3 or abs(y)>3 or x < -12 or x>1:continue
   half=(abs(np.cos(yaw))*l+abs(np.sin(yaw))*w)/2;ax.add_patch(plt.Rectangle((x-half,z-h/2),2*half,h,fill=False,color=['#d97916','#287cc0','#aa8a00'][int(cls)],lw=1.5));ax.text(x,z+h/2+.06,f'{score:.2f}',fontsize=7)
  ax.set_title(f'{bag} scan {index}: input Z {offset:+.1f} m, inverse-mapped boxes');ax.set_xlim(-12,1);ax.set_ylim(-2,4);ax.grid(alpha=.15);ax.set_xlabel('Original cloud X (m)');ax.set_ylabel('Original cloud Z (m)')
fig.suptitle('Height-alignment sensitivity: same frozen clouds, changed predictions\nXZ projection; |Y| < 3 m; score ≥ 0.3. No ground-truth object association.',fontsize=12);fig.tight_layout(rect=(0,0,1,.92));dest=Path('docs/figures/2026-12-01');dest.mkdir(exist_ok=True,parents=True);fig.savefig(dest/'input-z-alignment-comparison.png',dpi=180)
