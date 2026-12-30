# PointPillars performance and accuracy review · 30 December 2026

**Decision.** Keep the requested +1.325 m Z offset and 0.5 confidence as startup defaults. Prioritize calibration and pedestrian detection before optimizing speed. On the Dur360 test sample the new settings found 3 of 60 labeled vehicles in 3D and missed all six pedestrian labels. The system processed all 180 sampled Ouster scans at the new settings. This is diagnostic evidence from a small sample. It cannot establish deployment accuracy.

## What changed

The native node, Docker YAML, entrypoint and standard launchers now agree. The previous shell defaults were 0 m and 0.4. The node and YAML already used 0.5 confidence. The earlier +1.05 m was manual tuning. The detector adds the offset to packed Z before voxelization and subtracts it from predicted box centers before publication. The source cloud stays unchanged. Confidence filters boxes after non-maximum suppression (NMS). The KITTI baseline launcher explicitly keeps its original zero offset and unfiltered confidence.

Use the updated launchers for the next start. Existing processes retain their settings. Direct Docker startup needs a rebuilt image to embed these changes. The test used the installed image with the new files and Release executable mounted read-only and a private copy of the cached engines. It verified both ROS parameter values. No deployed image or running service was replaced.

## Labeled results

Dur360BEV-Extended, 16 test frames, reflectivity divided by 255. Each row uses the same 60 in-region vehicle annotations. BEV measures horizontal overlap. A 3D match additionally requires vertical overlap. Both metrics use a vehicle intersection-over-union cutoff of 0.7 and independent one-to-one matching.

| Z shift (m) | Confidence | BEV matches | 3D matches | 3D false positives | 3D misses |
|---:|---:|---:|---:|---:|---:|
| 0 | 0.4 | 4 | 0 | 18 | 60 |
| 0 | 0.5 | 0 | 0 | 8 | 60 |
| 1.05 | 0.5 | 11 | 2 | 24 | 58 |
| 1.325 | 0.3 | 16 | 4 | 57 | 56 |
| 1.325 | 0.4 | 13 | 3 | 32 | 57 |
| **1.325** | **0.5** | **13** | **3** | **20** | **57** |
| 1.325 | 0.6 | 12 | 3 | 16 | 57 |

- **Vehicles.** New 3D precision was 3/23 (13.0%) and recall was 3/60 (5.0%). Relative to the old defaults, false positives increased by two. At fixed +1.325 m, raising confidence from 0.4 to 0.5 removed 12 false positives without losing a 3D match. Lowering it to 0.3 gained one match at the cost of 37 more false positives.
- **Vertical alignment.** For the 13 BEV matches at the new defaults, median absolute vertical center error was 0.243 m and median 3D IoU was 0.593. Ten predicted centers were above their labels. Size, heading and horizontal errors also affect IoU. A constant Z shift alone cannot be assumed to fix these errors.
- **Pedestrians.** At IoU 0.5 the new defaults gave zero 3D matches and two false positives for six Dur360 test labels. The 32-frame CODa pilot contained 37 pedestrian annotations and produced no pedestrian predictions at 0.5. At 0.2 it produced 17 false positives and no matches. Repeated observations of an individual count separately. No cyclist accuracy claim is possible here.
- **Alternative settings.** Signal divided by 65535 yielded two 3D vehicle matches and ten false positives at the new defaults. Reflectivity found one more vehicle but doubled false positives. A temporary diagnostic tested class-agnostic NMS cutoffs 0.01, 0.1 and 0.3 on 32 Dur360 and 32 CODa frames, twice each. At +1.325 m and 0.5, evaluated match and false-positive counts were identical. The 0.01 run reproduced the original outputs byte for byte. Production NMS remains unchanged.
- **Generalization.** The 16 Dur360 training frames gave 8/63 vehicle matches and 27 false positives at the new defaults. Training and test frames come from the same collection and may share drives. Do not select settings on these test results and then treat them as independent validation.

## Real Ouster replay

Native ROS 2 Jazzy Release build on an RTX 4060 Laptop GPU. The first 60 scans on /ouster1/points from each recording were republished with approximately 100 ms spacing on an isolated local domain. The adapter used reliable input, keep-all history and reflectivity/255. The detector used deterministic voxelization, no rotation and all_frames. Both runs returned 180/180 timestamp-matched arrays and 180 successful performance messages. Empty arrays count as responses. The outdoor recording used only its first sensor.

| Recording | Old → new total boxes | Old median / p95 (ms) | New median / p95 (ms) |
|---|---:|---:|---:|
| raw01 | 19 → 117 | 15.68 / 20.93 | 15.75 / 21.88 |
| ouster1 | 16 → 132 | 16.88 / 19.82 | 16.39 / 19.29 |
| ouster_outside | 180 → 98 | 17.46 / 22.86 | 16.56 / 18.69 |
| Pooled | 215 → 347 | 16.78 / 21.36 | 16.19 / 19.70 |

Latency runs from raw cloud publication to the Python detection callback, excluding file reads, sensor acquisition, RViz and networked operation. Timings include startup frames. The new configuration ran first. One short run per setting cannot demonstrate a speedup or maximum throughput. Box counts vary sharply by scene and cannot establish correctness. The separate 48-frame unlabeled MOSEP sample also increased from 35 to 105 boxes with reflectivity.

Median detector processing was 9.92 ms with the new defaults. GPU pipeline time was 8.27 ms, packing 1.16 ms and CPU NMS 0.26 ms. Each is a separate median. The GPU pipeline includes transfers and synchronization. Detector p95 was 11.20 ms. The remaining end-to-end time includes adapter work, serialization, transport and callback scheduling.

## Recommended next experiments

1. **Verify the physical frame and create a local reference set.** The existing ground estimator accepted the first ten scans of each recording. Median apparent plane heights were 0.961, 0.963 and 1.592 m respectively, with tilt about 5.2°, 5.3° and 5.7°. The first two had only about 21% inlier support among lower-envelope candidates, close to the 20% acceptance limit. Check the estimated surfaces in RViz against measured mounting height, pitch, roll, sensor transforms and the model training convention. A platform or slope can mislead this estimate. Do not equate plane height with the model offset. Label representative local clips across distance, occlusion and empty scenes, separating recordings for tuning and final testing.
2. **Trace pedestrian misses before changing thresholds.** For each labeled person count returns before and after the Z crop and pillar limits. Inspect pre-NMS class scores, intensity distributions and box centers. Check the class mapping and annotation frame. If well-supported pedestrians still have no viable candidates, compare a model trained on similar sensor geometry or fine-tune with matched labels and a held-out recording.
3. **Tune precision on validation data.** Compare per-class thresholds, signal and reflectivity using the same labeled frames. Include range-specific recall and false positives per frame. A vehicle gate of 0.6 merits a validation trial. Keep 0.5 as requested. The NMS sweep gives little reason to change suppression first.
4. **Measure sustained load before rewriting code.** Run full recordings at recorded timing with RViz on and off. Track p95/p99 latency, missing timestamps, pending-frame replacements, GPU utilization, temperature and memory. Compare latest mode for live responsiveness against all_frames for evaluation. If needed, profile adapter copies and GPU stages, then compare FP16 with FP32 on identical labeled inputs. Require unchanged repeatability and an agreed accuracy tolerance before switching.

## Evidence and limits

[Full measurement table](../config/performance_accuracy_20261230.json) covers three offsets and five confidence gates. Class 0 is vehicle and 1 is pedestrian. All-box totals include all classes before the evaluation region filter and repeat across class rows. Null metrics denote unlabeled data.

The offline probe used the local FP32 smoke engine (SHA256 `422de0884b89c665f4133ef86dab4f8d8eceb3d4c3d502a1861410d7f7a24f23`). Input hashes were checked against the existing Dur360 v2 and MOSEP v1 production recipes and CODa manifest. For each of 576 shuffled inputs (seed 123), runtime_repeat ran three deterministic inferences. All 576 triplets were byte-identical. Confidence was applied offline after inverse Z mapping using the project class_metrics evaluator. The fixed region uses X and Y in [−50, 50) m and Z in [−1.4, 4.4) m. Dur360 inputs were already cropped to the original model region and stripped of zero returns, so shifting cannot recover previously removed points. CODa uses stored compensated XYZI, pedestrian labels only and yaw-only box approximations. The smoke engine and Docker cache were not established to be identical.

Release CTest passed 11/11. System Python passed 183 tests with the optional PyTorch module skipped. Its 10 tests passed separately in the existing candidate-model environment. GPU voxel checks and repeated synthetic inference passed. No full-duration playback, live sensor test, visual RViz inspection, official benchmark or training run was performed.
