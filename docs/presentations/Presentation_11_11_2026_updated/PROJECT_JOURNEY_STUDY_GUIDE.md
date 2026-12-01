# Presenter study guide: project beginning through 1 December 2026

This guide accompanies `main.tex`, which extends your supplied Beamer source. The style, early screenshots and early narrative are retained. The final older future-work slide is replaced with the later project story. The filename refers to your supplied presentation label; it does not establish that the pasted source was originally saved on11November. Current evidence cutoff:1December2026. Measured height results use+1.0m. The live setting is manually tuned to+1.05m without a new accuracy evaluation. No new model experiment was performed to create this presentation.

## Read this first

Four separate claims recur throughout the project:

- **Execution:** the application compiled and performed inference.
- **Delivery:** expected source scan occurrences reached the consumer, with matching payloads/order.
- **Repeatability:** the same input produced the same declared numerical outputs.
- **Accuracy:** predictions matched independently supplied object annotations under a declared policy.

Success on one claim does not prove the others. A confidence score is a model output, not a calibrated correctness probability. An accepted-box count counts events across frames, not unique physical people. An empty result can be correct or can miss a real object.

## How to prepare for the talk

1. Read the chronology below before memorizing slide text.
2. For each stage explain the observed symptom, competing explanations, actual edit, evidence and remaining limit.
3. Rehearse the short notes in the LaTeX `\note{...}` blocks. They are hidden in the audience PDF.
4. Use the evidence links when asked for exact settings. Keep historical metrics attached to their own model/backend/data.
5. Do not imply that this documentation build reran inference or deployed Docker.

## Starting architecture and migration, October2026

The original NVIDIA application targeted Ubuntu 20.04, ROS Foxy and TensorRT 8. The modernization targets Ubuntu 24.04, ROS Jazzy and TensorRT 10.16.1.11. This required changes around the model rather than retraining its weights. ROS message definitions and dependencies changed; TensorRT moved from positional binding assumptions to named tensor interfaces. Fixed paths and manual setup made the older application difficult to repeat on another machine.

The runtime now checks tensor names, directions, dtypes, linear device storage, shapes and profiles before accepting a plan. The four named tensors are points, num_points, output_boxes and num_boxes. Points have four features and capacity 204,800. The runtime reads the engine once, creates one execution context, allocates persistent buffers and binds their addresses. It clears padding, copies valid points/count, enqueues on its CUDA stream, reads and validates the output count, and copies only completed candidate rows. GPU execution failures latch a fault instead of silently reusing possibly corrupted state. These checks are software correctness measures, not model accuracy evidence.

The CPU core now owns validated rotated geometry/NMS so it can be tested independently. ROS libraries own point conversion and output messages. Docker prepares dependencies and the model separately from source compilation. This separation made it possible to diagnose whether a failure came from data, message transport, GPU execution, postprocessing or learned predictions.

## Milestone chronology and exact commits

Git dates indicate publication of a milestone, not necessarily every experimental run date.

| Commit | Date | Recorded milestone |
|---|---|---|
|8747cc7|2Oct2026|Runtime modernization, resource/tensor checks, Docker and documentation|
|dd687da|2Oct2026|RViz and reproducible KITTI bag/video preparation|
|29ef404|3Oct2026|Labeled KITTI diagnostics and TensorRT reference checks|
|ee6b36c|14Oct2026|LiDAR comparisons and project guides|
|8a87a73 /8fc05d2|23Oct2026|Confidence filtering, monitoring and deployed filtering checks|
|fbadd23|28Oct2026|Zenoh deployment and live Ouster troubleshooting record|
|41bb5d6 /5c969c8|7Nov2026|Saved-image startup and separate Ouster conversion layer|
|493bdf0 /15a82bc|8Nov2026|Cached deployment/replay/shutdown repairs and channel study|
|60bba74|24Nov2026|Model investigation and experimental candidate workflow|
|0ac1a68|27Nov2026|Latest-frame mode and stage timings|
|2f8d560|30Nov2026|Deterministic voxelization, reliable replay audits and pending CODa integration|

The repository does not contain a verified line-by-line diary of every historical terminal action. The source ledger below explains the documented component edits; raw logs/manifests remain under ignored `.recovery` folders and require separate backup.

## Slides1–7: understand the supplied opening

1. **Updating the LiDAR detector:** distinguish software migration from training. Name the old and new stack. Your goal is a repeatable, testable system, not an unqualified accuracy claim.
2. **What changed, and how it works:** CPU input handling, GPU network and CPU output handling form one pipeline. Later slides refine scheduling and voxelization. A TensorRT engine contains executable model/tactic information; loading it differs from training or building it.
3. **Testing with recorded scans:** the four counts refer to different physical recordings and historical checks. The screenshot's exact bag identity was not established, so it is only a saved RViz illustration.
4. **Too many detections:** separate clutter, low scores, saturated wrong predictions and labeled localization errors. A high score alone does not establish correctness.
5. **Confidence filter:** filtering occurs after decoder/NMS. A score exactly equal to the threshold is retained. Changing this gate does not retrain the network or repair box height.
6. **Filtering screenshot:** the actual captured KITTI scan had94post-NMS boxes,91removed and 3kept at 0.5. Different groups of threshold tests sampled different scans, so this is not a paired accuracy experiment.
7. **Live rejection:** remapping the topic solved an address problem, not a byte-schema problem. UINT16signal/UINT8reflectivity need numerical conversion to FLOAT32intensity. Sensor alignment and training feature semantics remain separate.


## Slide8: Converting Ouster input without moving the scene

**What to say:** Explain the difference between topic remapping and numerical conversion. Remapping changes the address of the message. The adapter changes the representation of one selected scalar field.

**Detailed explanation:** A PointCloud2 is a byte buffer plus a schema: field names, offsets, datatypes, point stride and row stride. The live Ouster layout has 48 bytes per point, while the detector expects four little-endian FLOAT32 scalars. Merely renaming a UINT8 reflectivity field to intensity would make the consumer read the wrong bytes. The adapter reads the actual scalar value, divides in double precision, casts to float32 and writes a new XYZI message. It preserves the sensor coordinates and header. The generic packer then validates dimensions, field bounds, endianness and capacity, packs finite points in source order and rejects malformed/oversized clouds. An empty valid scan can skip GPU inference. The adapter does not invent a world transform or calibrate the sensor. Some historical bags name signal intensity; the literal signal selector does not silently alias those fields. This is a declared representation conversion, with calibration still a separate research question.

**Evidence:** `docs/LIVE_OUSTER_ADAPTER.md`; `src/ouster_adapter.cpp`; `src/pointcloud_adapter.cpp`

## Slide9: Packaging the application and caching its engine

**What to say:** An image contains software and the ONNX. The engine is a GPU-specific execution plan in a persistent volume. Neither artifact is a newly trained model.

**Detailed explanation:** Docker separates source, dependency, model and compilation stages so a documentation edit need not reinstall the SDK. deploy.sh hashes runtime build inputs and can reuse a matching image. The entrypoint hashes the model and selected GPU/driver/build recipe, locks engine creation, writes a temporary plan and promotes it only after successful building. The pp-engines volume persists after disposable containers stop. PointPillar reads the plan, creates a TensorRT runtime, deserializes the engine, creates one execution context and binds named device buffers. Reusing an engine avoids repeated optimization. It does not prove that the weights suit Ouster data. The current deterministic implementation changes runtime plugin behavior while preserving the tested engine file; therefore source/backend identity must accompany the engine hash. Container startup/rebuild of the newest revision remains unverified here because privileged Docker access was unavailable.

**Evidence:** `Dockerfile`; `docker/entrypoint.sh`; `tools/deploy.sh`; `docker/README.md`

## Slide10: Learning to separate delivery from accuracy

**What to say:** Use the three questions: did it arrive, does it repeat, and is it correct? A high confidence score is not a calibrated probability of correctness.

**Detailed explanation:** Delivery checks compare input occurrences, headers, payloads and successful-frame counters. Repeatability checks freeze an input and compare repeated numerical outputs. Accuracy checks require independently supplied object labels, explicit coordinate conventions and a matcher. BEV overlap compares horizontal footprints, whereas 3D overlap includes vertical location and height. Precision counts true matches relative to predicted positives; recall counts true matches relative to annotated positives. Repeating one scan ten times tests stability, not ten independent scenes. An empty output can be correct in a negative scene or a failure to detect an actual person. In this project, counters and screenshots were useful diagnostics but did not replace labeled evaluation. Keep every measurement tied to its date, data selection, feature encoding, confidence gate and IoU policy.

**Evidence:** `docs/EVIDENCE_AND_TERMINOLOGY.md`; `docs/KITTI_ACCURACY_RESULTS.md`

## Slide11: Comparing intensity encodings on labeled data

**What to say:** Four BEV matches out of 60 is a footprint result under that evaluation, not an accepted3D detector. The original study used the original backend, before the new deterministic implementation.

**Detailed explanation:** Signal/65535 and reflectivity/255 were compared on the same declared geometry and labels. The total 1,120 includes repeated inputs and several cohorts, not 1,120 independent scenes. The labeled historical test subset contained60 in-region Vehicle annotations. Reflectivity/255 produced four Vehicle BEV matches per repetition while signal produced none, but neither established qualifying Vehicle3D matches. This justified keeping reflectivity/255 as a better-supported experimental baseline, not declaring it the true physical/training reflectance. Coordinates, point masks, confidence and class mapping matter as much as the scalar divisor. No universal output-z translation was accepted because a footprint can overlap while the box center/height is wrong. The evidence belongs to its frozen earlier implementation; do not describe it as a new accuracy test of the deterministic backend.

**Evidence:** `docs/OUSTER_CHANNEL_DECISION.md`; `config/ouster_channel_decision.json`

## Slide12: A divider sweep did not recover pedestrians

**What to say:** The sweep changed one scalar variable while preserving the prepared geometry. It rejects a simple divider-only explanation on those inputs, not every possible calibration method.

**Detailed explanation:** The frozen divisors were1,16,32,64,100,128,255,512 and 1024. The unchanged NVIDIA runtime evaluated32 historical Dur360 scans, three repetitions each, making864 measured inferences plus four excluded warmups. Clipped/100 was excluded because clipping changes a second variable. Selection used the historical development half and pedestrian3D F1 at confidence 0.4, with a vehicle-regression condition. The locked decision was NO_OPTIMUM_IDENTIFIED. Zero pedestrian3D matches persisted at 0.4 and 0.3. Some dividers removed nearly every prediction, but also missed every annotation. Thus a stability or cleanliness improvement is not an accuracy gain. Historical splits had already been inspected and cannot serve as new untouched acceptance data. The full values and metric definitions remain in the dated sweep report.

**Evidence:** `docs/REFLECTIVITY_DIVIDER_SWEEP_20261124.md`

## Slide13: Testing a different learned model

**What to say:** This was an offline development experiment with another checkpoint and adapter, not an installed replacement or accepted TensorRT export.

**Detailed explanation:** The candidate used a pinned zhulf0804/PointPillars checkpoint and a CPU adapter for voxelization and polygon NMS. The adapter converted bottom-z/clockwise output into centered-z/counterclockwise conventions and used four fixed rotations for360-degree coverage. Changing both learned weights and implementation prevents attributing the result to one isolated mechanism. On16 historical Ouster test frames at confidence 0.3, pedestrian counts were3TP/11 FP/3 FN versus baseline0TP/12.667 FP/6 FN. Vehicle false positives rose sharply. At0.5 two pedestrian predictions were both true in that small cohort, which does not establish general100percent precision. Upstream overlap and checkpoint training membership were not fully resolved. The candidate did not contain both visible landmarks in the exact person case. It remains a useful development comparison with export, seam handling and held-out evaluation gates still open.

**Evidence:** `docs/CANDIDATE_MODEL_COMPARISON_20261124.md`

## Slide14: Adding a labeled CODa pilot

**What to say:** CODa clouds are ego-motion-compensated stored data, not unchanged raw live capture. The32-frame montage is a diagnostic cohort, not a continuous sequence or official benchmark.

**Detailed explanation:** The pilot selected paired clouds/labels from two tiny-release sequences before inference. Source manifests preserve selected file hashes and timestamps. Each131,072-point stored XYZI cloud was replayed without reflectivity scaling; all 32 stored intensity columns were zero. Dividing zero by255 would not create a meaningful extra feature control. Full roll/pitch/yaw annotations were converted to quaternions rather than silently forced upright. Replay record times schedule sparse selections as a10Hz montage while message headers retain source times. Across the 32 frames,37 in-ROI pedestrian and 15 service-vehicle annotations supported a diagnostic comparison. The earlier baseline's96 measured repetitions yielded no pedestrian3D true positives at 0.4 or0.3. Lowering the gate increased false positives. Those measurements precede the deterministic change and do not establish its accuracy.

**Evidence:** `docs/CODA_INTEGRATION.md`; `tools/prepare_coda_bag.py`

## Slide15: CODa shows why a clean view is insufficient

**What to say:** Frame s0-f401, repeat0. Original source: UT Austin CODa, Zhang et al., CC BY-NC-SA4.0 and publisher Dataset Terms. This is the archived pre-fix pilot result, not a new screenshot of the deterministic backend.

**Detailed explanation:** Use the image to identify the distinction between label overlays and predictions. Green means publisher ground truth in this figure, not an inference confidence level. Its original frame was selected without reference to predictions. Do not infer metrics from screen pixels or treat display thinning/cropping as inference preprocessing. The companion provenance record describes the display transformation. The failure exists despite source-point support in the annotated boxes. The screenshot motivates model/input diagnosis, while the declared matcher supplies the actual quantitative conclusions. The original image is copied unchanged into this presentation project.

**Evidence:** `docs/CODA_INTEGRATION.md`; `docs/figures/2026-11-25/coda-pilot-first-frame.png`

## Slide16: Understanding the uneven playback

**What to say:** Topic hz estimates arrival rate over an observation window. It does not separately measure GPU time, frame age or permanently lost data.

**Detailed explanation:** The user initially queried /image, but the available ROS topics carried point clouds and boxes rather than camera images. Measurements showed roughly11–18Hz at different stages and occasional gaps up to about0.6 seconds. These separate measurement windows did not by themselves establish a fixed producer rate or a single bottleneck. A synchronous reliable depth700 callback can queue old messages. The performance topic therefore records queue wait, packing, GPU-pipeline wall time including transfers/synchronization, decode, NMS, publication and total processing. Recorded sensor epochs are not subtracted from the wall clock to invent latency. Inspect timing stages together with topic endpoints and counters. A confidence threshold usually changes publication count, not the cost of most neural-network inference.

**Evidence:** `src/pp_inference_node.cpp`; `include/pp_infer/latest_frame.hpp`; `commit0ac1a68`

## Slide17: Choosing completeness or responsiveness

**What to say:** Skipping a whole scan changes temporal coverage. It does not lower numerical quality inside a scan that actually runs. Driver and DDS queues still matter.

**Detailed explanation:** The latest path separates receipt and inference into mutually exclusive callback groups. A timer takes the most recent pending message, while only one inference callback owns TensorRT and its reusable buffers. The pending slot records replacement counts so intentional omissions are visible. All_frames retains sequential processing with reliable depth700 for completeness evaluations. Latest uses best-effort depth1 and one replaceable pending slot. Neither option guarantees every sensor frame under overload, and a one-slot application queue does not bound queues inside drivers, DDS or downstream viewers. Do not measure a completeness success with latest mode and then interpret replacements as unexplained transport loss. The processing mode and stage times appear in the performance diagnostics.

**Evidence:** `src/pp_inference_node.cpp`; `include/pp_infer/latest_frame.hpp`

## Slide18: Finding missing scans in recorded replay

**What to say:** This1,518 result came from a particular isolated native run, not a measurement of every user Docker session. The exact packet/kernel cause was not established.

**Detailed explanation:** The missing1,265 occurrences,45.45 percent of source scans, appeared upstream of adapter conversion in the initial audit. Reliable reception cannot be obtained by changing only a subscriber if the publisher offers best effort. The recorded raw01 metadata offered best-effort depth5. The adapter originally used the matching sensor-data policy, which permits loss. Two source headers repeat, so timestamps alone cannot uniquely identify all clouds. The corrected audit compares ordered header-plus-layout-plus-payload identities and multiset missing/excess counts. It also checks actual adapter received/converted totals, successful detector totals, failures, source fingerprints and child exits. This separates failure to observe a callback, unfinished draining and genuine content mismatches.

**Evidence:** `docs/SCAN_COMPLETENESS_FIX_20261127.md`

## Slide19: Fixing delivery through the recorded pipeline

**What to say:** Jazzy wait-for-all-acked uses milliseconds:30000 means30seconds. DDS acknowledgement does not mean that inference has completed.

**Detailed explanation:** The final profile configures both compatible publisher/subscriber reliability and keep-all histories at the raw and adapter-output stages. Live defaults remain best-effort/keep-last for driver compatibility. Keep-all can consume memory and is still subject to middleware resources; it is not an arbitrary-overload guarantee. Intermediate reliable/keep-last trials remained incomplete. An attempted per-frame wait serialized output and stalled the tail, so it was removed. An early player timeout value10 meant10milliseconds rather than 10 seconds; the corrected value is30000. Player exit code0 alone was insufficient because its log could still contain an ACK timeout. The final audit checks that log, actively drains until expected totals or a bounded deadline, and uses keep-all on its own observers so the test does not discard the data it is supposed to verify.

**Evidence:** `docker/bag_reliable_qos.yaml`; `tools/start_ouster_bag.sh`; `src/ouster_adapter_node.cpp`

## Slide20: Which points are retained before voxelization?

**What to say:** Non-finite removal was6.2545 percent of 364,773,376 slots. This is not a claim that every finite point enters a learned pillar or contributes equally to detection.

**Detailed explanation:** A source point slot can contain invalid numerical coordinates. The production converter preserved XYZ bits, dimensions, order and headers; intensity matched double-precision reflectivity/255 cast to float32. The packer removed nonfinite XYZI and retained between 97,130 and 123,876 points per scan, below204,800 capacity. This establishes conversion/packing behavior, not model-internal preservation. The model additionally applies its encoded spatial range, up to 10,000 pillars and 32 retained points per pillar. Saying no scans are missing is therefore different from saying every raw slot affects the neural network. New deterministic voxelization retains the same capacities, but consistently chooses which eligible points fill them.

**Evidence:** `docs/SCAN_COMPLETENESS_FIX_20261127.md`; `config/scan_completeness_verification_20261127.json`

## Slide21: A second problem remained after complete delivery

**What to say:** The old runs saved input identities and output headers, not all per-scan candidates. We cannot retroactively identify exactly which two boxes caused that historical count difference.

**Detailed explanation:** Once delivery was complete, differences in aggregate output could no longer be dismissed as simply missing source frames. However, aggregate counters alone do not localize a numerical error. We froze representative exact inputs, repeated inference, saved lossless candidates and applied CPU NMS repeatedly to the same files. We also screened for nonempty and near-threshold cases in source order, recording that output-selected sampling bias. These direct tests bypass ROS delivery and isolate the model pipeline. The historical95-versus 93 difference motivated the experiment; the later fixed-input tests demonstrate a mechanism without claiming exact per-scan reconstruction of the earlier logs.

**Evidence:** `docs/DETECTION_REPEATABILITY_20261128.md`

## Slide22: The same scan could cross the confidence cutoff

**What to say:** These are selected borderline cases, so3/3 is not a population-wide flicker rate. Their outputs changed before publication filtering.

**Detailed explanation:** Consider two executions of the identical bytes:0.49926 fails an inclusive score>=0.5 gate, while0.50095 passes. Raising or lowering the gate may hide that example but does not remove numerical variation. The first three screened cases within0.001 of 0.5 were indices 915,999 and 1347. Ten original-input repeats made each switch between 0 and 1 accepted box. A separate independent model repeated90 inferences and reproduced those switches. Nonempty cases10,16,25 kept count 1 while their numerical box values changed, showing why constant counts are not enough. Empty representative outputs likewise cannot demonstrate useful high-confidence stability.

**Evidence:** `docs/DETECTION_REPEATABILITY_20261128.md`

## Slide23: Locating the variation before NMS

**What to say:** The isolated voxel network was a separate diagnostic engine using the installed plugin. It was not a trace of every intermediate tensor in the full model.

**Detailed explanation:** The experiment compared exact row multisets so differing serialization order alone could not masquerade as changed geometry. Original scans had559–602 pillars containing more than 32 points, with 79,326–86,689 in-range points above per-pillar capacity. In the isolated plugin, point selection changed across all eight original scans. Even when selected XYZI matched in capped-control comparisons, mean-relative XYZ columns differed by a few millionths, consistent with differently ordered floating additions. Canonically comparing coordinate-keyed pillars removed harmless pillar/point permutations. CPU capping reduced variation but did not fully eliminate it: a few boundary points mapped to different CPU/GPU cells and could create33-point GPU pillars. Both selection order and arithmetic order needed an explicit convention.

**Evidence:** `docs/DETECTION_REPEATABILITY_20261128.md`; `tools/analyze_voxel_repeats.py`

## Slide24: Making point selection and averages deterministic

**What to say:** This keeps the existing10,000-pillar/32-point capacities. The selected subset can differ from NVIDIA thread-arrival order, so accuracy still needs evaluation.

**Detailed explanation:** Each eligible point receives a64-bit key combining its cell and original index. Sorting unique keys fixes the first32 membership without depending on sort stability. Cell-head records then sort by earliest original point index, establishing deterministic pillar order and the first10,000 cells. Cell indexing uses separate round-to-nearest float32 subtraction/division, floor and explicit bounds. One thread accumulates each selected pillar's XYZ in original index order, then divides with fixed rounding. Threads write XYZI, cluster-relative XYZ and pillar-center-relative XYZ into the same ten-feature layout, clearing padding each call. There are no floating-point atomics in this selection/mean computation. Finite zero XYZ retains the old plugin behavior; the new GPU policy does not silently add the offline CPU helper's zero-return filter.

**Evidence:** `src/deterministic_voxel.cu`; `docs/DETERMINISTIC_VOXELIZATION_FIX_20261130.md`

## Slide25: Integrating the fix without changing learned weights

**What to say:** The mode is deterministic by default. nvidia remains available for comparison. An image rebuild is required, even when the compatible engine file can be reused.

**Detailed explanation:** The creator implements the inspected VoxelGeneratorPlugin version1,64-byte parameter ABI. It registers in the runtime-local registry and initialization requires exactly one compatible deserialization. Unsupported configurations cannot silently fall back to the original plugin. Because a cached plan may retain its original workspace allocation, required replacement workspace must fit the legacy four256-byte-aligned buffers. Workspace reporting and enqueue reject unsafe shapes before kernel launches. The creator outlives its runtime/engine. Network weights, other layers and the engine file remain unchanged for the tested plan. The decoder may append candidates atomically in another order, so deterministic mode canonicalizes completed valid boxes by class/geometry/score and signed-zero bits before the existing stable-score NMS. The original nvidia mode preserves its old ordering for comparisons.

**Evidence:** `src/deterministic_voxel.cpp`; `src/pointpillar.cpp`; `src/postprocess.cpp`

## Slide26: Checking the fix at several levels

**What to say:** The independent reviewer also repeated90 production inferences. GPU fixtures test boundaries, crowded pillars, padding and workspace rejection against a separate CPU reference.

**Detailed explanation:** Ten CTest executables,23 launcher tests, five deployment tests, five audit tests and four diagnostic tests form the 47-count regression group. Their internal cases and repeated scenes are not additional independent samples. GPU fixtures verify every feature bit, count, coordinate order and zero padding, repeating with poisoned workspace. They include empty, invalid, ROI/boundary, excess-pillar and random inputs, serialization rejection and unchanged global registration. A tiny-grid/large-input case must reject insufficient legacy workspace before touching fake pointers. The host's2022 sanitizer failed to instrument this driver. A checksum-verified CUDA 12.9 checker extracted under/tmp completed with zero memory errors, as did the independent reviewer's run. No host package installation was needed. CUDACXX and explicit versioned NVCC paths resolved Docker compiler-discovery ambiguity, but those30November checks preceded the rebuilt Docker integration on1December described in slides29–36.

**Evidence:** `config/deterministic_voxelization_verification_20261130.json`

## Slide27: Repeating the complete recording

**What to say:** Full-recording equality covers published Detection3DArray fields, including empty arrays. All-score post-NMS bit checks cover the sampled420plus90 repetitions.

**Detailed explanation:** The final Release/workspace-guard replay used isolated ROS domain118 and reliable keep-all recorded transport at rate1.0. The independent model replayed the same source in fresh processes on domain119 after the parent stopped. Both preserved the source hash, received/converted/processed2,783 scans, matched exact ordered cloud identities and headers, logged no acknowledgement timeout and shut down cleanly. The independent reviewer compared whole observation arrays, not just aggregate counts. Published payloads also matched the earlier unoptimized complete run. The signature is1f2fa2501f30b229480bcf10b6c1733c3365e2967a903ddb6f2905150dd50f08. Three passes repeat one scene recording; they do not establish three independent accuracy datasets. Confidence 0.5 was explicit for verification, while launcher defaults were left unchanged.

**Evidence:** `docs/DETERMINISTIC_VOXELIZATION_FIX_20261130.md`; `config/deterministic_voxelization_verification_20261130.json`

## Slide28: Timing improved in the measured native sample

**What to say:** These90inferences/backend include all repeats, with no warmup exclusions. Native CUDA 12.0 and Docker CUDA 12.9 are different validation environments.

**Detailed explanation:** The matched native Release sample used the same nine prepared borderline variant inputs and ten repeats per backend. Deterministic GPU median/p95 was6.937/7.372ms; NVIDIA7.911/8.369ms. Decode median was0.0098 versus 0.0035ms and NMS0.116 versus 0.124ms. GPU stage includes input transfers and synchronization, not sensor acquisition or complete end-to-end age. Load and clocks were not locked, and variants intentionally differ in point counts. These numbers indicate observed cost in this experiment, not a controlled universal speedup or a Docker benchmark. The code targets CUDA 12.9 inside Docker, whereas final native validation used installed CUDA 12.0 with GCC 12. Accuracy and real-time deadline guarantees require separate deployed testing.

**Evidence:** `config/deterministic_voxelization_verification_20261130.json`

## Slides29–35: delivery, coordinates and the height trial

### Slide29: Separating RViz freezes from detector speed

**What to say:** We found more than one cause of uneven playback. Fixing inference scheduling did not prove that the host viewer received every large cloud promptly.

**Detailed explanation:** The source cloud and converted XYZI cloud have different payload sizes. The converted 131,072-point cloud alone is 2 MiB. The bag memory repair reduced prefetch to20 and used a large-cloud shared-memory profile between containers. When freezes recurred, bag memory stayed near283MiB and detections still arrived at about20Hz. A separate host subscriber saw about16Hz and long gaps. A UDP viewer profile requesting4MiB buffers improved that delivery path. These are subscriber/transport measurements and user observations, not a renderer FPS benchmark or proof of permanent stability. Preserve the distinction when answering why the issue returned.

**Evidence:** `docs/PLAYBACK_MEMORY_AND_INPUT_AUDIT_20261130.md`, `docs/VIEWER_UDP_LAG_FIX_20261130.md`.

### Slide30: Aligning the horizontal coordinate convention

**What to say:** NVIDIA defines LiDAR-centred X-forward/Y-left/Z-up. The physical landmarks supported a provisional180-degree turn in our recording.

**Detailed explanation:** A point(-3,-1,-0.6) enters the half-turn trial at(3,1,-0.6). Negating both horizontal axes is a proper rotation. Swapping them literally would reverse handedness. The model sees transformed packed rows, while the original published cloud stays unchanged. After inference, the wrapper maps box positions and yaw back to the original frame. This explains why RViz does not show the point cloud itself rotating. The user recalls a downward sensor tilt, but exact yaw/pitch/roll and metadata remain unavailable. A sign check is weaker than a measured extrinsic. The origin is the LiDAR reference, not automatically the car centre or ground.

**Evidence:** `docs/NVIDIA_COMPATIBILITY_CHECKLIST_20261201.md`, `docs/GPU_PILLAR_AND_FRAME_ROTATION_20261201.md`.

### Slide31: Checking which points reach the GPU features

**What to say:** Repeatability and information coverage are different. The stable first32 points can still omit important lower-body points.

**Detailed explanation:** Six scans in two orientations with two repeats generated24actual GPU captures. An isolated diagnostic engine exposes the same production deterministic voxel plugin. All ten feature channels, coordinates, counts and padding match the float32 CPU reference exactly. Head marks survive while marked lower/foot points do not. This confirms a specific selection outcome, not the cause of every missed detection. It does not expose every full-network intermediate tensor. Changing sampling requires its own accuracy study.

**Evidence:** `config/gpu_pillar_features_20261201.json`.

### Slide32: Testing the vertical input reference

**What to say:** Horizontal rotation cannot directly fix Z. We tested the vertical input reference separately.

**Detailed explanation:** The application uses the model's decoded centre Z. Earlier numerical controls passed the tested Vehicle anchor arithmetic. Nearby lower-envelope plane estimates suggested a surface roughly0.84–0.96m below the origin with about5degrees tilt, but these estimates do not establish true mounting height or gravity. We tested offsets-0.5,0,+0.5,+1.0m on15frozen scans with two repeats each. For+1m, input Z increases by1 and predicted centre Z decreases by1 on the way back. This changes network predictions and range/voxel membership. It is not the same as lowering already computed boxes. NVIDIA does not document this trial value as a required offset.

**Evidence:** `docs/BOX_HEIGHT_ALIGNMENT_STUDY_20261201.md`, `config/box_height_alignment_20261201.json`.

### Slide33: Height alignment improves with an accuracy tradeoff

**What to say:** The geometric result is useful, but false positives prevent calling the detection problem solved.

**Detailed explanation:** Supported vehicle median absolute ground gap changes0.479→0.080m. The baseline has16supported boxes and the trial21, so this is not a paired comparison of the same true objects. Nearby ground support and range limits restrict its scope. The labeled cross-check uses32previously frozen Dur360 frames, canonical dataset axes and two repeats per offset, adding128inferences. At gate0.3 on16test frames, Vehicle3D matches rise0→4/60 but false positives rise39→58. Precision is4/62=6.45%, recall4/60=6.67%. Pedestrian matches remain0/6. These test frames were already inspected in earlier studies, so there is no fresh recording-disjoint acceptance. The marked person remains below0.3, with a nearby trial candidate around0.256.

**Evidence:** `config/box_height_alignment_20261201.json`.

### Slide34: The original cloud stays fixed during the trial

**What to say:** The same cloud is shown on both sides. The predicted boxes change when the input reference changes.

**Detailed explanation:** The figure compares raw01scan0 and ouster1scan1403 at offsets0 and+1m. Boxes are already transformed back. XZ projection collapses Y, and the plot limits points/boxes to a neighbourhood aroundY=0. Apparent overlap in this projection is insufficient to identify a true object. The image is evidence of sensitivity and geometry, not an accepted detection image. It has not been rerun at1.05m.

**Evidence:** `docs/figures/2026-12-01/input-z-alignment-comparison.png`.

### Slide35: The live input Z shift is now+1.05m

**What to say:** We manually tuned the live value after the measured experiment. The current setting is1.05m, while the quantitative results belong to1.0m.

**Detailed explanation:** The user requested1.1then1.05m. ROS accepted both updates and a query confirmed1.05. Example at the current setting: original Z=-0.9 becomes+0.15 at model input. A predicted centre+0.8 becomes-0.25 when published. No new accuracy, geometry or sustained performance result has been established at1.05m. The code default remains0.0, and a dynamic ROS override does not persist across restart. Use `PP_INPUT_Z_OFFSET_M=1.05` explicitly at startup. Existing detached startup evidence retains the original1.0trial argument. The runtime snapshots height and rotation together under a mutex and commits only after a successful parameter transaction. Native and rebuilt Docker18frame integrations and11packaged tests passed at the tested values. A separate reviewer caught integer ROS typing and a rollback-test gap, both corrected. A12second live1.0sample produced241successful reports at20.02Hz, median10.15ms. Do not assign those figures to1.05m.

**Evidence:** `docs/BOX_HEIGHT_ALIGNMENT_STUDY_20261201.md`, `config/box_height_alignment_20261201.json`.


## Slide36: What is verified, and what remains open

**What to say:** Docker has now been rebuilt and restarted. Integration checks passed, but the latest manual1.05m setting still needs a new accuracy evaluation.

**Detailed explanation:** A Git push publishes source; it does not replace a running container. Rebuild the image, deliberately stop the old player/detector and restart with the selected backend and processing mode. The tested compatible cached engine can be reused, but the source/image/backend fingerprint must accompany its hash. Compare model and input coordinate frames, ground alignment and intensity semantics next. Freeze representative recording-disjoint labels before selecting thresholds or retraining. The exact person case, vehicle false positives and 3D placement remain unresolved. V2X messaging requires a declared frame, timestamp/age policy, supported class mapping and receiver contract; it has not been implemented by the voxelization fix. Sustained latency, system-level race/memory behavior and cross-hardware numerical behavior also remain unaccepted.

**Evidence:** `docs/CURRENT_STATUS_AND_RESULTS.md`; `docs/DETERMINISTIC_VOXELIZATION_FIX_20261130.md`

## Slide37: How I would explain the contribution

**What to say:** Close with the research distinction: operational correctness is a necessary foundation for valid accuracy experiments. Avoid saying that91boxevents mean91correct or unique objects.

**Detailed explanation:** A defensible closing statement connects engineering changes to evidence rather than claiming an accepted autonomous-perception system. Migration made the program run on the newer stack. Validation made malformed inputs and outputs observable. Adapter conversion resolved a concrete schema mismatch. Confidence filtering clarified the display without pretending to repair geometry. Scheduling and reliable replay addressed different temporal goals. Deterministic voxelization removed a demonstrated source of same-input variability, enabling fairer future calibration and model comparisons. Remaining uncertainty is part of the result: the trained model has not passed accepted3D accuracy criteria on the target environment, the newest image has not been deployed in this test session, and more independent annotations are needed. Explain both the solved mechanism and the limit of each validation.

**Evidence:** `IMPLEMENTATION_ARCHITECTURE.md`; `docs/CURRENT_STATUS_AND_RESULTS.md`

## Component-by-component edit ledger

The table covers the documented changes responsible for the current pipeline. Historical changes are grouped by component, not presented as an invented exhaustive terminal log.

| Files | Edit and reason |
|---|---|
| src/pointpillar.cpp; include/pp_infer/pointpillar.h | Checked named-tensor engine loading, persistent context/buffers and count-first transfers. New constructor mode installs the runtime-local deterministic creator before deserialization, requires exactly one replacement, and canonicalizes candidates only in deterministic mode. The nvidia mode retains the original behavior for comparison. |
| src/pointcloud_adapter.cpp; include/pp_infer/ros_adapter.hpp | Validate cloud schema/strides/endianness/capacity and pack finite XYZI in source order. These layers do not perform calibrated coordinate correction. Existing processing parameters validate configuration. |
| src/ouster_adapter.cpp; src/ouster_adapter_node.cpp | Convert a declared selected scalar channel into float32 intensity while preserving source XYZ/header/order. Added read-only raw reliability, input/output history and depth parameters plus diagnostics. Bag mode can use reliable keep-all while live defaults stay compatible with best-effort drivers. |
| src/deterministic_voxel.cu; src/deterministic_voxel_kernels.hpp | Generate cell/index keys, sort first points, establish stable cell order and compute fixed-order means/ten features. Workspace regions are256-byte aligned. Original point values are copied, padding is reset, and explicit ROI/grid checks prevent invalid indexing. |
| src/deterministic_voxel.cpp; include/pp_infer/deterministic_voxel.hpp | Validate the 64-byte version-one ABI, manage a runtime-local creator with safe ownership, reject unsupported shapes/configuration and guard replacement workspace against the original cached-plan budget before launches. No global creator deregistration. |
| src/postprocess.cpp; include/pp_infer/postprocess.h | Validated rotated BEV geometry/NMS, class-agnostic default suppression and stable-score policy. Added canonical candidate ordering with signed-zero tie handling for deterministic mode. NMS geometry/IoU and confidence policy were not retuned as an accuracy fix. |
| src/detection_output.cpp | Owns dynamic confidence filtering, valid empty outputs, failure-clear arrays, matching headers, counts and diagnostic markers. Failure frames are not successful empty detections. Generic displayed class labels are not a replacement for the verified model class contract. |
| src/pp_inference_node.cpp; include/pp_infer/latest_frame.hpp | All_frames preserves sequential reliable processing. Latest separates receipt and inference with one replaceable pending slot and one GPU owner. Performance diagnostics expose queue/pack/GPU/decode/NMS/publish times, replacement counts and selected voxelization mode. |
| CMakeLists.txt; Dockerfile; .dockerignore | Separated CPU/ROS/runtime build paths and tests, then added the CUDA voxel library and its runtime linkage. Build context includes new sources. Docker build stage adds pinned CCCL and explicit CUDACXX; CPU-only builds avoid requiring CUDA. Native CUDA 12.0 uses GCC 12; image CUDA 12.9 is a distinct toolchain. |
| docker/entrypoint.sh; docker/node.yaml | Prepare/reuse a locked target-GPU engine, configure ROS, validate deterministic/nvidia backend selection and pass it to the node. YAML confidence 0.5 and shell-wrapper confidence 0.4 remain distinct unchanged defaults. Explicitly set0.5 to reproduce final audits. |
| tools/deploy.sh; tools/start.sh; tools/start_ouster.sh | Local source/runtime-input fingerprint builds or reuses the image. Existing container identities are preserved. Start wrappers validate/forward backend and processing mode; Ouster profiles coordinate domain, middleware, topics and adapter conversion. CODa route bypasses the adapter. |
| tools/start_ouster_bag.sh; docker/bag_reliable_qos.yaml; docker/ouster_stack.sh | Read-only original bag mounts; source-name QoS override before remapping; reliable keep-all bag publishers; final30000ms ACK drain; omit invalid zero-delay argument. Supervisor owns both process groups and stops the other child on exit. Per-frame blocking ACK waits were removed. |
| tools/audit_ouster_completeness.py; tests/test_completeness_audit.py | Fresh or fingerprint-validated source inventory; exact ordered cloud/layout signatures; duplicate-header occurrence handling; independent counts/failures/clean exits; active bounded draining; backend diagnostics; semantic published-message signatures preserving float bits, including NumPy covariance fields. |
| tools/investigate_detection_repeatability.py; tools/find_detection_repeatability_cases.py; tools/analyze_voxel_repeats.py; tools/voxel_repeatability_probe.cpp | Freeze representative and explicitly output-selected cases, original/capped/single controls, lossless candidates and installed-plugin outputs. Compare exact row multisets and coordinate-keyed features without treating row order as changed geometry. Controls are diagnostics, not accepted production input policies. |
| tests/runtime/repeatability_probe.cpp; tools/check_deterministic_runtime.py; tests/runtime/test_deterministic_voxel.cpp; tests/core/test_postprocess.cpp | Call actual production infer, save all post-NMS rows/timings and require bit-identical repeats. GPU fixtures compare all features to independent CPU arithmetic with poisoned workspace, check boundaries/overflow/ABI/global registry and reject unsafe workspace. CPU permutations check canonical NMS ties. |
| tools/run_ouster_ab.py; docker/reference/Dockerfile.trt10 | The existing direct production harness now links the CUDA source dependency and records deterministic mode. Versioned nvcc/include paths and CCCL prevent relying on host-specific PATH/symlink assumptions. Its pinned environment targets SM89. |
| tools/download_coda_pilot.py; tools/prepare_coda_bag.py; tests/test_download_coda_pilot.py; tests/test_prepare_coda_bag.py | Bounded pilot acquisition and offline verification, source hashes and conversion into a new replay directory. Preserve stored XYZI and full-orientation truth, and explicitly separate source timestamps from montage playback scheduling. |
| tools/visualize.sh; rviz/coda.rviz; rviz/coda_class_colors.yaml | Choose the correct frame/topic/domain displays for primary Ouster or CODa. Display ground truth and predictions separately. Visualization settings do not supply a missing coordinate calibration or establish object accuracy. |
| config/*verification*.json; docs/*FIX*.md and dated investigation reports | Track compact source/build/runtime identities, measured counts, scope and commands while keeping large raw evidence local. Distinguish current status from historical experiments. Source publication does not back up all ignored artifacts or update a running image. |

## Failed intermediate approaches and what they taught us

| Attempt or symptom | Observation | Resulting decision |
|---|---|---|
| Querying /image | No image publisher in the listed graph | Inspect actual point-cloud and bbox topics first |
| Topic remap only | Source bytes still lacked FLOAT32 intensity | Add explicit numerical adapter |
| Confidence alone | Fewer displayed boxes but wrong geometry remained | Evaluate against3D labels |
| Signal/divider changes | No accepted general pedestrian3D fix | Keep declared baseline and investigate calibration/model |
| Output-z adjustment | Footprint/shape failures remained; CODa upper bound ruled out z-only repair for exported cases | Do not install a universal display shift |
| Alternative learned checkpoint | Recovered development matches but increased false positives and missed exact person | Keep experimental, require held-out validation/export |
| Reliable subscriber only | Recorded best-effort offer incompatible | Override publisher QoS too |
| Reliable keep-last queues | Incomplete downstream observations | Use measured keep-all recorded profile |
| Per-scan ACK waiting | Tail stalled despite active draining | Remove blocking waits, retain bounded player exit drain |
| Player wait10 | Jazzy unit was milliseconds | Use30000 for30seconds and inspect logs |
| Audit observer keep-last | Observer itself lost72cloud messages while detector completed | Correct test history, do not relax exact checks |
| CPU cap32 | Near-boundary assignments could still overload a GPU cell; means still varied | Define GPU arithmetic/selection together |
| Single point per pillar | Stable but sparse and often empty | Diagnostic only, never promote as accuracy fix |
| Cached-plan workspace assumptions | Replacement can need more scratch for other shapes | Fail closed before launches |
| Bare nvcc path | Docker versioned layout did not guarantee PATH discovery | Set CUDACXX and versioned diagnostic path |
| Semantic signature omitted NumPy | Verifier failed on ROS covariance fields | Support tolist conversion and add regression |
| Old sanitizer | Could not instrument current driver | Extract checksum-verified CUDA 12.9 checker, retain failed logs |

## Common questions and answers for your presentation

**Did you train a new model?** No. The production modernization and deterministic fix retain the pretrained NVIDIA weights. Another learned checkpoint was an offline comparison, not the deployed default.

**Why not just lower confidence?** A gate decides which existing predictions are published. It cannot manufacture correct position/height. Lower gates added false positives in labeled diagnostics.

**Why can95and93boxes differ with the same scans?** Complete delivery removed missing-frame explanations for that particular comparison. Fixed-input tests subsequently demonstrated point-selection/mean variation that can cross a threshold. The historical two-box difference cannot be attributed per scan because the old output values were not saved.

**Does deterministic mean accurate?** No. It makes a fair repeated experiment possible. A consistently wrong box is still wrong. The borderline cases now consistently stay below0.5, while selected positive cases retain detections.

**Were points lost?** All source scan occurrences reached the verified final pipeline. Nonfinite raw slots are intentionally removed in packing. The model still limits ROI, pillars and points per pillar; deterministic selection changes which eligible points fill a crowded pillar.

**Why two processing modes?** Completeness and freshness are different operational goals. All_frames processes sequentially; latest intentionally replaces pending scans. Report the mode and replacements when discussing smoothness or losses.

**Why does the engine not need retraining/rebuilding for this fix?** A runtime-local plugin preserves the tested serialized/tensor contract and weights. Compatible cached plans can be reused after image/runtime rebuild. Unsupported contracts/workspace budgets fail closed. An engine hash alone does not identify runtime plugin behavior.

**What exactly matched over the entire recording?** Cloud identities, detection/diagnostic headers and all published Detection3DArray fields, including empty arrays. Suppressed low-score candidate bits were checked in the 420 sample repetitions and 90 independent repetitions, not saved for every full-recording scan.

**How independent was verification?** A separate model reviewed the code, reran tests/GPU fixtures/memory checking, produced its own90sample inferences and replayed all 2,783 scans in a fresh ROS domain/process set. It independently recomputed saved identities and payload comparisons. This is engineering verification, not new independent scene data.

**Is the newest Docker deployment verified?** The1December image was rebuilt, its11packaged tests passed, and both native/Docker18frame integration reports passed. A12second live1.0m sample measured about20Hz. These checks do not prove sustained rendering, accuracy or the later1.05m setting.

**What remains?** Verify frame/gravity/ground/intensity conventions, independently annotate primary scenes, evaluate recording-disjoint accuracy, compare/fine-tune suitable models, validate export parity and deployed latency. V2X needs its own message/frame/age contract and integration work.

## Presenting measurements responsibly

The final raw01 audit processed2,783 scans per pass and published91boxes atconfidence0.5, filtering89,696post-NMS boxes. These are repeated detection events, not 91unique correct objects. The source contains364,773,376 point slots;341,958,749finite points passed packing. Preserve this distinction when explaining data delivery.

The final nativeRelease matched sample measured median GPU stage6.937ms deterministic versus 7.911ms NVIDIA, with p957.372/8.369ms. Decode including canonicalization was0.0098versus0.0035ms and NMS0.116versus0.124ms. All repeats were included and clocks/load were uncontrolled. Do not call this an accepted Docker speedup, end-to-end latency deadline or guaranteed performance on another GPU.

The47regression checks comprise10CTest executables,23 launcher,5 deployment,5 audit and 4 diagnostic Python checks. GPU fixtures/memchecks are additional checks, not independent accuracy scenes. The independent90repetitions matched the 420 parent deterministic observations for overlapping inputs; both memory checks reported zero errors.

## Rebuild and demonstration rehearsal

Run from the actual current checkout root. Do not start two players on the same input/domain.

```bash
cd "/media/ae/New Volume/MasterThesis"
sudo env PP_BUILD_ONLY=1 bash tools/deploy.sh
# After deliberately stopping old containers, terminal1:
sudo env PP_CONFIDENCE_THRESHOLD=0.5 PP_VOXELIZATION_MODE=deterministic PP_PROCESSING_MODE=all_frames bash tools/start_ouster.sh bag
# Terminal2:
sudo env PP_BAG_RATE=1.0 PP_BAG_LOOP=0 PP_BAG_DELAY=0 bash tools/start_ouster_bag.sh raw01
# Terminal3, desktop user:
bash tools/visualize.sh bag
```

The commands are the required deployment workflow, not evidence that this session executed them. If you demonstrate latest mode instead, explain intentional replacement. Query the actual confidence/mode and check diagnostics rather than assuming saved settings. For comparison use PP_VOXELIZATION_MODE=nvidia, explicitly restart, and do not mix the results with the deterministic validation.

## Image provenance and packaging

The original three supplied screenshots are preserved. The first two have unverified exact bag identity and are illustrations only. The filtering capture is the dated23October KITTI front-drive example with 94/91/3counts at 0.5. The CODa image is original s0-f401repeat0, a historical pre-fix diagnostic with publisher boxes, under UT Austin CODa CC BY-NC-SA4.0 and additional publisher terms. Point display thinning/cropping did not alter inference inputs. No generated screenshot substitutes for measured evidence.

## Evidence map

- Architecture: `IMPLEMENTATION_ARCHITECTURE.md`.
- Early development: `docs/ENGINEERING_JOURNEY.md`, `docs/PROJECT_HISTORY_AND_DECISION_RECORD.md`.
- Accuracy/reference: `docs/KITTI_ACCURACY_RESULTS.md`, `docs/MODEL_REFERENCE_COMPARISON.md`, `docs/OUSTER_CHANNEL_DECISION.md`.
- Intermediate experiments: `docs/REFLECTIVITY_DIVIDER_SWEEP_20261124.md`, `docs/CANDIDATE_MODEL_COMPARISON_20261124.md`, `docs/CODA_INTEGRATION.md`.
- Delivery: `docs/SCAN_COMPLETENESS_FIX_20261127.md`.
- Numerical diagnosis: `docs/DETECTION_REPEATABILITY_20261128.md`.
- Implemented fix: `docs/DETERMINISTIC_VOXELIZATION_FIX_20261130.md` and `config/deterministic_voxelization_verification_20261130.json`.
- Raw verification: `.recovery/verification/` locally. Ignored large evidence is not backed up by a Git push.

## What this presentation edit changed

The supplied preamble/style is preserved. Original slides1–7 remain the historical opening, with one outdated worker statement in hidden notes corrected. The old final future-work slide is replaced by the documented developments through1December. Original external images are copied beside main.tex for portable compilation. Added slides carry source locators and hidden presenter notes. This companion guide supplies the details deliberately omitted from audience slides. Original pasted source is retained separately as original_supplied.tex. No application source, model, engine or experiment data was changed for this authoring task.
