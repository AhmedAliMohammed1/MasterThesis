# CODa local replay and model diagnosis

This page records the 24–25 November 2026 pilot using UT Austin's Campus Object Dataset. The source is the official [CODa tiny split](https://amrl.cs.utexas.edu/coda/download.html), with [publisher format and calibration documentation](https://github.com/ut-amrl/coda-devkit/blob/main/docs/DATA_REPORT.md). CODa is available under CC BY-NC-SA 4.0 and additional publisher Dataset Terms; code licensing is separate.

## Local data and conversion

The dataset lives beside `rosbags`, in `<checkout>/../CODa`, not in Git. Original selected archive members are preserved separately from the derived ROS 2 replay. The tiny release provides `3d_comp/os1` ego-motion-compensated float32 XYZI clouds; it must not be described as unchanged raw sensor capture. The recorded intensity channel is preserved as stored, without pretending it is reflectivity or applying the existing adapter's divisor.

`manifest.json` identifies each selected point file, 9DoF annotation file, original timestamp and SHA256. The preparation tool validates identities, point capacity, finite XYZI, annotations and increasing timestamps before opening a new output directory. It refuses existing/pending output directories.

```bash
# Optional on a fresh checkout: bounded download; existing manifest is verified/reused.
python3 tools/download_coda_pilot.py
# Recheck downloaded originals without network access:
python3 tools/download_coda_pilot.py --verify-only

# Host ROS Jazzy Python environment; conversion only, no inference:
source /opt/ros/jazzy/setup.bash
python3 tools/prepare_coda_bag.py
```

The derived bag is `../CODa/replay`. `/point_cloud` contains byte-identical stored XYZI and frame `coda_os1`. `/coda/ground_truth` contains publisher boxes with complete roll/pitch/yaw converted to quaternions. Class names and instance IDs remain publisher strings. Message headers retain source timestamps. Because the tiny selection is sparse and crosses sequences, bag record times explicitly schedule selected frames at 10 Hz for preview. Playback is therefore a montage, not the original continuous acquisition timeline. `PP_BAG_RATE=1` means 10 selected frames per second, `0.5` means five.

## Start the pilot

Stop existing project player/detector deliberately before using their default container names. Run these in three separate terminals from the checkout:

```bash
sudo bash tools/start_ouster.sh coda
```

```bash
sudo bash tools/start_ouster_bag.sh coda
```

```bash
bash tools/visualize.sh coda
```

All use Fast DDS/domain 99 by default. The `coda` detector path runs the existing saved model directly on `/point_cloud`; it does not invoke the reflectivity adapter. The player mounts the prepared bag read-only, publishes both cloud and truth, and does no download, conversion or build on startup. RViz selects `coda_os1`, point cloud, model predictions and ground truth. Boxes are separate displays; visual proximity is not an accuracy metric.

Set `PP_CODA_DIR` to override the dataset root, and `POINT_CLOUD_TOPIC` consistently for direct cloud routing. Domain/middleware overrides must match across all participants. The raw01/ouster1 and historical MOSEP routes retain their existing behavior. No image rebuild is needed for these host launchers or derived bag.

## Interpretation constraints

The current production model's fourth-feature training convention is unverified. Preserving CODa's stored intensity is a declared diagnostic baseline, not proof that it matches NVIDIA training. Do not normalize this field as reflectivity without verified acquisition semantics.

The project's older evaluator assumes upright yaw-only boxes. CODa supplies 9DoF boxes. Quantitative comparison must preserve full orientation or explicitly report a separate controlled approximation. Complete independent annotation on the user's own bags and actual sensor mounting alignment remain necessary for deployment acceptance. Dataset rig calibration cannot replace the user's rig calibration.

The official CODa model repository offers another model-testing route. Its ROS example uses ROS 1, and the inspected dataset configuration uses XYZ only; the pretrained models are not direct replacements for the current NVIDIA ONNX/TensorRT engine. A matched configuration/checkpoint must pass offline checks before any integration.

## Download inventory and preservation

The primary pilot contains 32 frames: the first 16 numeric archive members with paired clouds/labels in each of sequences 0 and 1, selected before inference and without inspecting annotation content. Ninety-four selected cloud/label/calibration/metadata/timestamp files were acquired from the official 9,108,343,009-byte ZIP by HTTP ranges. The complete 9.1 GB archive was not downloaded. The archive ETag is pinned to `"336189151"`; local ZIP headers, central-directory sizes and CRC32 were checked, and extracted file SHA256 values recorded. CRC32/ETag plus local hashes provide transport/version identity, not a separately published cryptographic archive checksum.

Primary manifest SHA256: `29237c93d5c3c808e5ad5206ca74ebe382c2194acd05f149a609f2e138035841`. Original source files are preserved under `../CODa/CODa_tiny`. Each cloud contains 131,072 finite XYZI rows. All 32 stored intensity columns are exactly zero, so dividing by 255 or replacing intensity with zero would reproduce identical inputs; those redundant controls were skipped. Zero XYZ returns remain in the replay and native diagnostic baseline.

A separate label-stratified supplement contains the only two paired frames among the inspected sequences 0/1 tiny members with a publisher pedestrian label other than Full/Unknown: sequence 1 frames 3388 and 3395. It is recorded separately in `manifest-visible.json`; it was selected from labels before predictions. It is a diagnostic positive cohort, not a random or independent acceptance set, and is not silently added to the default 32-frame replay.

## Current production-model results

The pinned production NVIDIA model/engine ran three repetitions of the 32 native clouds: **96 measured inferences plus two excluded warmups**, all successful. Geometry, point order/count, input feature bytes, ROI, decoder and NMS were unchanged. Sixteen frames exceed the internal 10,000-pillar count limit; all fit the outer 204,800-point capacity.

The evaluator preserves full 9DoF ground-truth cuboids. It uses the same center ROI for predictions and labels, x/y in [-50,50), z in [-1.4,4.4), class-aware confidence-ordered one-to-one matching, and 3D IoU ≥0.5 for Pedestrian and ≥0.7 for Vehicle. Service Vehicle maps explicitly to model Vehicle. Bike is not assumed to mean a ridden Cyclist. This policy is a diagnostic comparison, not the official CODa benchmark or its image/FOV filters.

There are 37 in-ROI pedestrian annotations and 15 in-ROI service-vehicle annotations across these frames; these are repeated frame annotations, not 52 distinct objects. Thirty-three pedestrian boxes are within 5 m. All 37 contain at least five cloud points. Although the publisher labels 32 of these people Full and five Unknown, some boxes contain thousands of points. The occlusion attribute alone is therefore not treated as proof of LiDAR invisibility. No mapped annotation was excluded by visibility or point support.

Counts are means per repetition over the same 32 frames:

| Confidence gate | Pedestrian 3D TP / FP / FN | Vehicle 3D TP / FP / FN |
| --- | --- | --- |
| 0.4 | 0 / 6.667 / 37 | 0 / 15.333 / 15 |
| 0.3 | 0 / 16.333 / 37 | 0 / 44 / 15 |

Pedestrian BEV also has zero matches. Vehicle BEV at 0.3 has one true positive per repeat, but this does not establish correct 3D localization. Looking across **all exported post-NMS pedestrian boxes**, including scores below these publication gates, yields no qualifying pedestrian 3D or BEV candidate: maximum 3D IoU is 0.2124 and BEV IoU 0.4514. This is an optimistic candidate-availability check pooling repeats, not precision/recall. It does not inspect candidates removed by the decoder or NMS.

![First frozen pilot frame: source cloud, publisher boxes and production predictions](figures/2026-11-25/coda-pilot-first-frame.png)

First frozen frame s0-f401, repeat 0, selected without reference to predictions. Green shows the two publisher pedestrian boxes; no pedestrian prediction passes 0.4 in this frame. Display-only thinning and cropping are recorded in the adjacent figure provenance JSON; inference inputs were not thinned or cropped. Source: UT Austin CODa, Zhang et al., under the publisher's CC BY-NC-SA 4.0 and Dataset Terms.

## Checks against alternative explanations

- **ROS delivery:** a separate disposable GPU container replayed all 32 frames. Every original cloud byte payload arrived, every truth count/header matched, every inference status was OK, and prediction messages were received. The 27 boxes from that separate live replay are not substituted for the three-repeat offline accuracy measurements.
- **Publication confidence alone:** lowering the gate to 0.3 added false positives without pedestrian matches. No qualifying pedestrian candidate exists among the exported lower-score boxes either.
- **Output height correction alone:** over all 560 eligible same-class exported prediction/GT pairs, an independently verified geometric upper bound on 3D IoU after any vertical translation of the predicted box is 0.43146, below 0.5. The intersection volume cannot exceed the XY-overlap area times predicted height, or either box volume. Thus changing only decoded/display z cannot repair these exports. This does not constrain rerunning the network on differently aligned inputs or candidates discarded before export.
- **Pillar count alone:** 32 of the 37 pedestrian annotations occur on frames below the 10,000-pillar count limit and remain missed. This does not rule out the separate 32-points-per-pillar truncation effect.
- **Point-selection control:** a separate CPU policy selected finite nonzero model-ROI points, the first 10,000 encountered pillars and first 32 points in each. Another 96 measured inferences all succeeded but still had zero pedestrian or vehicle 3D/BEV matches at 0.4/0.3. Pedestrian false positives fell to 4 at 0.4, while vehicle false positives rose to 24. This joint preprocessing control changes several things and does not isolate one causal variable. It was not promoted to production.
- **Only Full/Unknown labels:** the two separate Light-occluded supplement frames have point-supported pedestrian annotations (27 and 32 points). Six measured inferences plus two warmups produced no pedestrian predictions at either gate. These distant examples are small diagnostic evidence, not a broad accuracy estimate.

These results confirm poor detection/localization on these inputs, beyond a topic-discovery or RViz problem. They do not identify a unique root cause. Input/training-domain mismatch, learned geometry/feature expectations and internal processing remain relevant. More score/divisor tuning is not a demonstrated repair. Repetitions sometimes change raw floating-point boxes even when metric counts agree, so deterministic inputs/steps must not be confused with proven bitwise TensorRT determinism.

## Independent verification and evidence

The verifier independently decompressed 64 primary point/label source members and compared bytes/CRC, read back all 64 bag messages, checked 989 annotation orientations against SciPy, and reproduced 768 baseline per-frame metric groups using a separate halfspace-intersection geometry implementation. It additionally reproduced 48 visible-supplement and 768 point-selection-control groups. The full Python regression suite passed 132 tests with one optional-dependency skip before the later standalone downloader was added; 22 relevant converter/launcher tests were independently rerun successfully. The added standalone downloader also passed four focused tests, verified all 94 cached files, and matched the live pinned archive index for all primary member sizes/CRCs. No current C++ runtime source was changed.

Local evidence is under `.recovery/verification/coda-integration-20261124/`: download plan/index/fragments/manifests, `production-experiment/`, `visible-production-experiment/`, `capacity-production-experiment/`, `candidate-availability.json`, `z-only-output-bound.json` and its independent audit, ROS replay log, independent audits/review, tests, and plotting/provenance scripts. These are ignored raw artifacts; this document and launch/conversion tools are the reviewable source changes. No production model, image or default intensity policy was replaced.

## CODa-trained comparison results

The official 128-beam multiclass checkpoint was downloaded to `../CODa/models/coda128_allclass_bestoracle.pth`: 162,609,251 bytes, SHA256 `fd3bd940d777ce1527eac4912232d718d56c5be60f4cdb324e782df647b7731b`. Validated HTTP ranges pinned its server version. This local digest is provenance, not a separate publisher-signed checksum. It is a PV-RCNN-family checkpoint, not PointPillars and not a replacement NVIDIA engine.

Its matching source/configuration uses XYZ and a documented input z shift of +0.8 m, reversed on predicted centers. This is part of that model's trained coordinate contract, not a fitted correction for the production model. All 365/365 model-state tensors loaded before inference. Five native CUDA modules compiled in an isolated local runtime; analytic checks passed for known 3D IoU, NMS, CPU/GPU point membership and farthest-point sampling. The nine source compatibility edits remove unused legacy THC headers/declarations; they do not deliberately change numerical operations. This does not certify parity with the original training runtime.

The official model's `docs/GETTING_STARTED.md` explicitly permits linking split-download `3d_comp` as `3d_raw`; the compensated pilot is therefore a documented supported input route. The exact checkpoint's training variant remains unverified. The converter's `3d_raw` pathname alone is not evidence of an input incompatibility.

The 32-frame pilot is development evidence: publisher tiny metadata lists 21 frames in training, six in testing and five in validation. The two Light-occluded supplemental frames are respectively training and testing members. These memberships do not certify the exact checkpoint's training history, and any gains cannot be advertised as fresh independent generalization. The original missed user-person input is a separate diagnostic with two landmarks, not a complete 3D annotation.

All **105 forward passes** completed: three repetitions of the primary 32 frames, two separate Light-occluded frames and the original user-person diagnostic. The independent evaluator verified source hashes and evaluated full 9DoF ground truth with the same ROI and matching thresholds as the production diagnostic. Candidate vehicle labels are explicitly grouped as Bus, Car, Delivery Truck, Pickup Truck, Service Vehicle and Utility Vehicle (with a generic Truck alias also accepted). Other classes are excluded from the two evaluated categories.

| Cohort | Pedestrian 3D TP / FP / FN | Vehicle 3D TP / FP / FN |
| --- | --- | --- |
| Primary 32 frames | 37 / 19 / 0 | 15 / 0 / 0 |
| Separate two Light-occluded frames | 0 / 2 / 2 | No vehicle ground truth or predictions |

Counts are per-repeat means and agree at both 0.4 and 0.3 gates. On the primary pilot this is pedestrian precision 66.07%, recall 100%, and 0.59375 false pedestrian detections/frame. The distant supplement still fails 3D matching; BEV matching varies between repeats, averaging 0.333 TP / 1.667 FP / 1.667 FN over its two frames. The original user-person scan produces **zero exported pedestrian predictions in all three repetitions**, so there is no pedestrian box containing both supplied landmarks.

These gates use the official model's sigmoid ROI **IoU-quality score**, not the production model's classification confidence. All 3,509 exported scores were independently checked against the saved IoU scores. Equal numeric gates are descriptive comparisons, not equally calibrated probabilities. No frame has bitwise-identical boxes/labels/scores across all three repeats; seven of 35 frames change exported box counts. Primary-pilot metric counts are stable, but this runtime is not proven numerically deterministic.

The candidate demonstrates a substantial improvement on the CODa development pilot. It does **not** solve the user's missed-person case or establish distant-pedestrian reliability. Architecture, training, features and voxelization change together, so this comparison does not uniquely identify the production model's failure. The candidate remains offline and is not selected by `start_ouster.sh coda`.

A separate label-free ground-alignment assessment used frozen-seed near-horizontal-plane fitting on finite XYZ in a 2–15 m annulus of the user-person scan. The strongest fitted plane had 4,799 points within 4 cm, 4.40% of annulus points, a 6.34° tilt and z intercept −0.614 m. It failed the diagnostic's declared minimum 5,000 points / 5% support / maximum 5° tilt gates; competing planes also had similar support. These engineering gates do not certify ground truth. The scan did not provide a sufficiently unambiguous plane for this automatic calibration attempt, so no inferred transform, blind height shift or additional aligned-input inference was applied. Evidence is `fit_person_ground.py` and `person-ground-plane.json`.

Candidate evidence includes `official-candidate/` (raw predictions, complete provenance and executed-source/operator hashes), `runtime_operator_smoke.py`, `runtime-operator-smoke.log`, `official-candidate-independent-report.json` and `official-candidate-independent-repeat-audit.json` beneath the local evidence directory above. The pinned source commit is `c9a12d740e55c8794da32d71e8cf30af8cefcff8`; checkpoint metadata names historical version `3578487`, so exact historical source parity is unverified.

## Steps toward a verified deployment

1. Preserve this pilot and the missed-person scan as regression inputs. Verify the cached manifest before replay; keep all future input transformations explicit and invert box coordinates back to the source frame.
2. Establish the user's sensor mounting transform from calibration or independently supported ground geometry. Do not infer foot position or ground height from the supplied lower-body landmark. Evaluate any alignment as a separate experiment before changing the replay or production path.
3. Add complete pedestrian cuboids and negative scenes from the user's bags, with a frozen development/acceptance split separated by recording or scene. Include near and distant people, partial visibility and empty scenes. Two landmarks alone cannot measure 3D precision or recall.
4. Compare the current engine and matched candidate on exactly those inputs. Report 3D precision/recall, false detections/frame, distance strata, localization errors, latency and repeated-run variation. Keep the two CODa supplement frames visible as failed regressions.
5. If the candidate still fails the target scenes, use those failures to guide model adaptation/fine-tuning with a separate acceptance set. Confidence tuning is not a substitute for producing correctly localized boxes. A CODa-trained PV-RCNN success is also not proof that the existing PointPillars architecture will improve without its own training and validation.
6. Only after a candidate improves the user-domain results, implement a separate ROS 2 runtime or a validated export with its exact preprocessing and class/score contract. Check offline-versus-deployed box parity and repeat the recorded ROS/GPU end-to-end checks before selecting it as the default.

The user has not selected absolute acceptance thresholds; the stated requirement is improvement over the current state. Keep absolute precision, recall, false-positive and operating-distance targets pending. Report measured relative gains and remaining failures instead of inventing a passing standard.
