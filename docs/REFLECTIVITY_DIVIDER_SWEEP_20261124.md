# Reflectivity divider sweep — 24 November 2026

**No optimal pedestrian divider was identified. Keep 255 as the experimental baseline; it is not a proven accurate calibration.**

Nine unclipped divisors were frozen before inference: 1, 16, 32, 64, 100, 128, 255, 512 and 1024. The unchanged production NVIDIA model and NMS ran on 32 historically examined Dur360 scans, three repeats per variant: 864 measured inferences and four excluded warmups. All succeeded. XYZ, point order/count and preprocessing were identical across dividers. Raw reflectivity was divided in double precision then cast to float32, matching the adapter. Clipped /100 was excluded because clipping changes a second variable.

Selection used the historical train16 only, with the deployed confidence gate 0.4 and pedestrian 3D F1 as the primary objective, requiring positive true positives and no vehicle F1 regression. The locked result was `NO_OPTIMUM_IDENTIFIED` before historical test16 execution. All nine values had zero pedestrian 3D true positives on both splits at gates 0.4 and 0.3; At the primary 0.4 gate, all also had zero vehicle 3D true positives. At 0.3, development /255 had one vehicle 3D true positive per repeat; historical validation still had none.

## Historical validation at confidence 0.4

Counts below are means per repeat across the same 16 frames, not independent new scenes. Six pedestrian and 60 vehicle boxes lie in the declared evaluation ROI. Pedestrian 3D IoU threshold is 0.5; vehicle BEV/3D threshold is 0.7.

| Divider | Pedestrian 3D TP | Pedestrian 3D FP | Vehicle BEV TP | Vehicle BEV FP |
| --- | ---: | ---: | ---: | ---: |
| 1 | 0 | 4.000 | 0 | 311.000 |
| 16 | 0 | 0.000 | 0 | 2.667 |
| 32 | 0 | 0.000 | 0 | 12.667 |
| 64 | 0 | 0.000 | 0 | 17.000 |
| 100 | 0 | 5.000 | 2 | 14.333 |
| 128 | 0 | 3.667 | 2 | 15.333 |
| 255 | 0 | 3.000 | 4 | 11.667 |
| 512 | 0 | 3.000 | 0 | 11.000 |
| 1024 | 0 | 0.000 | 0 | 7.000 |

A divider that suppresses pedestrian output still misses all six annotated boxes. It is not a successful detector. /255 has the best vehicle BEV result on this validation grid, but BEV overlap does not establish correct height or pedestrian detection. No production setting was changed.

## Verification and limits

The reused independent agent checked all 288 prepared variants against original raw reflectivity, identical geometry, labels, hashes and job inventories. Development metrics were independently recomputed directly from raw predictions. The separate final audit records validation recomputation and current-source equivalence. Evaluator regression suite: 15 tests passed.

This is a finite sensitivity sweep, not proof of a global mathematical optimum. Historical train/test frames are disjoint indices within one collection, already examined in earlier work; they are not fresh recording-disjoint acceptance. The primary raw01/ouster1 recordings still lack complete independent 3D labels. Dur360 preprocessing uses the existing model-ROI/nonzero mask to fit engine capacity; it is not unchanged full-cloud deployment. Twenty of 32 scans exceed the internal pillar count limit. Three repeats measure variability, not more annotated scenes. Runtime contention with the user’s live pipeline means these runs are not latency benchmarks.

The result rejects divider tuning alone as a demonstrated fix on these inputs. Verified sensor alignment/feature calibration and an adapted model still need separate evaluation.

## Reproduction evidence

Local raw evidence is preserved under `.recovery/verification/reflectivity-divider-20261124/` (ignored by Git): `protocol.json`, `prepare.py`, job manifests, input hashes, raw outputs, development/validation observations and gate reports, `locked-selection.json`, runtime identity, and independent audits. Protocol SHA256: `08baefba47be842bb9679ae557afb703053746885491a4fcc88b232f539dc831`. The report is a summary; raw artifacts must accompany an independent reproduction.
