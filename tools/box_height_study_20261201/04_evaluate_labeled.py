"""Dated offline study: run from project root; requires local frozen evidence.
See docs/BOX_HEIGHT_ALIGNMENT_STUDY_20261201.md. Never changes live topics.
"""
import sys,json,hashlib,subprocess
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path.cwd()/'tools'));from ouster_gt_evaluation import evaluate
src=Path('.recovery/verification/ouster-multi-agent-20261121/neural-trials');out=Path('.recovery/verification/box-height-20261201/labeled-trial');out.mkdir();(out/'inputs').mkdir();rows=[];jobs=[]
for f in json.loads((src/'recipe.json').read_text())['frames']:
 if f['bag']!='dur360':continue
 v=f['inputs']['baseline_255'];path=src/v['path'];assert hashlib.sha256(path.read_bytes()).hexdigest()==v['sha256'];points=np.fromfile(path,dtype='<f4').reshape(-1,4)
 for offset in [0.,1.]:
  p=points.copy();p[:,2]+=np.float32(offset);i=f'{len(rows):06d}';dest=out/'inputs'/(i+'.bin');dest.write_bytes(p.tobytes());jobs.append(i+'\t'+str(dest.resolve())+'\n');rows.append({'id':i,'frame_id':f['id'],'split':f['split'],'variant':'baseline' if offset==0 else 'input_z_plus1','offset':offset,'ground_truth':f['ground_truth'],'input_sha256':hashlib.sha256(dest.read_bytes()).hexdigest()})
(out/'jobs.tsv').write_text(''.join(jobs));(out/'jobs.json').write_text(json.dumps(rows,indent=2)+'\n')
cmd=['/tmp/pp-deterministic/runtime_repeat',str(Path('.recovery/verification/z-offset-trial-20261130/deployed.engine').resolve()),str((out/'jobs.tsv').resolve()),str((out/'outputs').resolve()),'2','deterministic']
with (out/'runtime.log').open('w') as log:subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,check=True)
records=[]
for j in rows:
 a=out/'outputs'/(j['id']+'-0.bin');b=out/'outputs'/(j['id']+'-1.bin');assert a.read_bytes()==b.read_bytes();p=np.fromfile(a,dtype='<f4').reshape(-1,9).copy();p[:,2]-=np.float32(j['offset']);records.append({**j,'repeat':0,'status':'ok','rows':p.tolist()})
(out/'observations.json').write_text(json.dumps(records,indent=2)+'\n')
for t in [.3,.4]:
 r=evaluate(records,t);(out/f'accuracy-{t}.json').write_text(json.dumps(r,indent=2)+'\n');print(t,json.dumps(r['runs']),flush=True)
