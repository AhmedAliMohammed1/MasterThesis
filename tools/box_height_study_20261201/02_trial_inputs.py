"""Dated offline study: run from project root; requires local frozen evidence.
See docs/BOX_HEIGHT_ALIGNMENT_STUDY_20261201.md. Never changes live topics.
"""
import json,sys,subprocess,hashlib
from pathlib import Path
import numpy as np
root=Path('.recovery/verification/coordinate-coverage-20261130');out=Path('.recovery/verification/box-height-20261201/input-trial');out.mkdir();(out/'inputs').mkdir();rows=[];jobs=[]
for bag,trial in [('raw01','rotation-180'),('ouster1','marked-rotation-180')]:
 src=root/trial;r=json.loads((src/'report.json').read_text())
 for frame in r['frames']:
  v=frame['variants']['shifted'];path=src/'inputs'/(v['id']+'.bin');assert hashlib.sha256(path.read_bytes()).hexdigest()==v['input_sha256'];points=np.fromfile(path,dtype='<f4').reshape(-1,4)
  for offset in [-.5,0.,.5,1.]:
   p=points.copy();p[:,2]+=np.float32(offset);i=f'{len(rows):06d}';f=out/'inputs'/(i+'.bin');f.write_bytes(p.tobytes());jobs.append(i+'\t'+str(f.resolve())+'\n');rows.append({'id':i,'bag':bag,'source_index':frame['source_index'],'offset':offset,'input_sha256':hashlib.sha256(f.read_bytes()).hexdigest(),'source_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'roi_points':int(((p[:,:3]>=np.array([-51.2,-51.2,-1.4],np.float32))&(p[:,:3]<np.array([51.2,51.2,4.4],np.float32))).all(axis=1).sum())})
(out/'jobs.tsv').write_text(''.join(jobs));(out/'jobs.json').write_text(json.dumps(rows,indent=2)+'\n')
cmd=['/tmp/pp-deterministic/runtime_repeat',str(Path('.recovery/verification/z-offset-trial-20261130/deployed.engine').resolve()),str((out/'jobs.tsv').resolve()),str((out/'outputs').resolve()),'2','deterministic'];print(cmd,flush=True)
with (out/'runtime.log').open('w') as log:subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,check=True)
