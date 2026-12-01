# Floating-box diagnosis and input-height trial — 1 December 2026

**Current live setting: +1.05 m.** After the measured +1.0 m trial, the user
requested +1.1 m and then +1.05 m. ROS accepted both updates, and a subsequent
parameter query confirmed `Double value is: 1.05`. No new geometry, accuracy or
performance study was run at 1.05 m. All numerical experiment results below
remain measurements at +1.0 m. The dynamic override lasts until restart.
Use `PP_INPUT_Z_OFFSET_M=1.05` explicitly at startup to retain this setting.


## Finding and deployment boundary

The vertical displacement is real and predates the horizontal rotation. An
optional **+1.0 m packed-input Z translation**, followed by inverse translation
of predicted box centres, improves geometric alignment on selected scans. This
is an experimental input-reference adjustment, **not a measured sensor height,
a proven NVIDIA training-frame requirement, or an accepted accuracy solution**.
The original cloud remains unchanged. No road clamp or output-only grounding is
implemented. The height mismatch's ultimate cause (training distribution versus
unavailable upstream calibration) remains unresolved.

For example, an original point at Z=-0.9 enters inference at +0.1. A predicted
centre at +0.8 is published at -0.2. The model's prediction changes in response
to the input; this is not equivalent to subtracting one metre from old boxes.
NVIDIA's documented LiDAR-centred convention does not specify this +1 m shift.

The trial was enabled on the current raw01 replay with rotation `yaw_180`.
The live confidence threshold was read as **0.15** immediately before restart
and preserved; it was not reset to 0.4. The code/startup default height remains
**0.0**, including all other datasets. Low-threshold false predictions remain
visible and the trial does not make every displayed box a correct detection.

## Investigation and evidence

1. Reviewed engine-row decoding, ROS publication and existing numerical decoder
   controls. The runtime forwards model centre Z without an extra half-height.
   Prior tested Vehicle residual controls pass. This does not establish parity
   of every full-network residual or class, but no new publication-offset bug
   was found.
2. Fitted the existing lower-envelope RANSAC plane to 15 frozen scans: eleven
   raw01 scans and four marked ouster1 scans. Nearby plane estimates are roughly
   0.84–0.96 m below the origin and tilted about 5°. These are road-plane
   estimates, not measured mounting height; road slope and other surfaces can
   influence them. The third user click was not independently confirmed ground.
3. Measured each box bottom against the plane at its XY centre. Required at
   least 30 near-plane points in an annulus around the box and range at most
   15 m; publication gate for these diagnostics is 0.3. Plane fit uses nearby
   points, so these numbers do not establish distant-road accuracy.
4. Held rotation at 180° and tested input Z offsets -0.5, 0, +0.5 and +1.0 m.
   All 60 inputs were inferred twice: **120 inferences**, bit-identical repeats.
   Input translations precede voxel range filtering and can change selected
   points, class, score, XY and dimensions. No source bag was edited.

| Offset | Supported Vehicle boxes | Median bottom minus ground | Median absolute gap |
| --- | ---: | ---: | ---: |
| 0 m | 16 | +0.479 m | 0.479 m |
| +1 m | 21 | -0.002 m | 0.080 m |

These are **different detection sets**, not paired true objects. At -0.5 and
+0.5 m there were no supported Vehicle boxes at the chosen gate. No useful
vehicle gap can be inferred from those empty sets. Other classes also change.
The +1 m trial is selected for exploratory geometry; it is not validation of a
physical extrinsic or proof that ground zero is the training convention.

![Same original clouds, before and after the input-Z trial](figures/2026-12-01/input-z-alignment-comparison.png)

The figure is an XZ projection, |Y|<3 m, gate 0.3, showing changed predictions.
Depth is collapsed and no same-object association is established. Clouds are
identical in original coordinates; boxes have already been inverse-mapped.

## Labeled accuracy cross-check

Ran another **128 inferences**: 32 existing Dur360 frames × two offsets × two
repetitions, without imposing the raw01 mounting reversal on that dataset.
Both repeats match exactly. Used the previously frozen /255 prepared inputs and
publisher ground truth. These inputs already reflect the earlier preparation
and range policy; this is not fresh raw-recording or recording-disjoint
acceptance, and the 16 test frames have been inspected in prior studies.

At gate 0.3, on the 16 test frames:

| Metric | Baseline | Input Z +1 m |
| --- | ---: | ---: |
| Vehicle BEV matches / 60 | 7 | 17 |
| Vehicle BEV false positives | 32 | 45 |
| Vehicle 3D matches / 60 | 0 | 4 |
| Vehicle 3D false positives | 39 | 58 |
| Pedestrian 3D matches / 6 | 0 | 0 |
| Pedestrian false positives | 19 | 14 |

Vehicle 3D precision is only 4/62=6.45%, recall 4/60=6.67%. At gate 0.4 Vehicle
3D matches are 0→3 and false positives 18→34; pedestrian matches remain zero.
Thus this is a useful diagnostic direction with substantial remaining error,
not a production accuracy acceptance. The marked ouster1 frame1403 person also
remains below 0.3: its nearest new pedestrian candidate scores approximately
0.256. There is no claim of recovering the missed person.

## Runtime implementation and controls

`input_z_offset_m` is a dynamic double parameter, default0.0, finite within
[-5,5] m. `PP_INPUT_Z_OFFSET_M` forwards it at startup. Integer environment
literals are normalized to decimal form before ROS parsing; invalid values are
rejected before engine construction. Input rotation and Z offset are committed
and snapshotted together under a mutex so a frame always uses one matching
input/inverse transform. Diagnostic reports include the actual frame's offset.

The image must be rebuilt once for the new C++ parameter. It was rebuilt and
the detector/player restarted for this trial, reusing the existing TensorRT
engine. Playback restarted; this is an intentional interruption. Large-cloud
transport, read-ahead20, deterministic voxelization and `all_frames` are retained.
The image's original model/engine and first-32 selection are unchanged.

```bash
# Current manually tuned trial; dynamic change, no rebuild needed now:
sudo docker exec pointpillars /entrypoint.sh ros2 param set /pointpillars input_z_offset_m 1.05
# Undo only the height trial:
sudo docker exec pointpillars /entrypoint.sh ros2 param set /pointpillars input_z_offset_m 0.0
# Inspect:
sudo docker exec pointpillars /entrypoint.sh ros2 param get /pointpillars input_z_offset_m
```

To reproduce startup, set both `PP_INPUT_FRAME_ROTATION=yaw_180` and
`PP_INPUT_Z_OFFSET_M=1.05` explicitly for the current manual setting. Use1.0 to reproduce the measured trial. Do not copy this trial to another recording
as a measured calibration. Pitch/roll remain uncorrected; rotation-only wrapper
boxes cannot represent arbitrary inverse roll/pitch without an extended pose.

## Verification, intermediate issues and reproducibility

- Native and rebuilt Docker packaged CTests: all11 passed.
- Native and rebuilt Docker ROS integration: all18 frames matched frozen
  references, covering baseline modes, height on/off, concurrent rotation
  updates, invalid offsets, and failed atomic update rollback without resetting
  the offset before the verification frame.
- Launcher tests: 17 Ouster and seven deployment checks passed, covering forwarding, numeric validation and integer normalization;
  the native core test checks +Z/input and -Z/output signs and preserved fields.
- Initial native integration failed because ROS logs pointed into a read-only
  home directory. Rerunning with a writable ROS_LOG_DIR passed; no inference
  result from the failed run was counted as a pass.
- The independent reviewer found integer ROS typing and a rollback-test gap;
  both were fixed. They independently recomputed all60 trial input hashes,
  120 repeat outputs, inverse transforms and gap summaries, and labeled counts.
  They correctly noted the different detection sets and poor final precision.

Dated scripts are preserved under `tools/box_height_study_20261201/`: run01,
02,03,04,05 from the repository root, with NumPy/Matplotlib, sourced ROS and the
selected SDK's LD_LIBRARY_PATH. They require the earlier local frozen recipes,
not distributed source recordings. Scripts02/04 require new output folders and
use the native `/tmp/pp-deterministic/runtime_repeat` executable. Archive the
existing study directory before reproducing; do not overwrite evidence.
The local evidence root is `.recovery/verification/box-height-20261201/`.
Committed compact measurements, input/output hashes and test provenance are in
`config/box_height_alignment_20261201.json`. Large binary clouds and engine
remain local. The checked image includes the final runtime source and tests;
subsequent study scripts/docs do not require another image build.

Next accuracy work: use independently labeled raw01 objects and measured
extrinsics to test this candidate and mounting tilt, then compare an adapted
model. Any acceptance must track XY, height, class, recall and false positives;
a visually grounded false box is still false.

## Live observation

After restart, a 12-second check received 241 successful reports at 20.02 Hz. All identify `yaw_180` and offset1.0; median processing 10.15 ms, range 9.02–15.33 ms. This is a short transport/inference check, not a visual or sustained stability acceptance. A later confidence query returned0.25, although the pre-restart reading and startup argument were0.15; the runtime allows other clients to change this parameter. No subsequent threshold reset was made by this study.

An isolated rebuilt-image entrypoint smoke test with `PP_INPUT_Z_OFFSET_M=1`
confirmed `Double value is: 1.0` on ROS domain119; that test container was stopped.

Final independent review confirmed both fixes, reran all24 launcher checks and
the native transform test, and reviewed both18-frame integration reports. No
blocking correctness issue remained. The Docker result's originally hard-coded
“native” scope label is corrected in the committed summary, retaining the
original label; original local evidence remains unchanged. This corrects
descriptive metadata only. Accuracy remains unaccepted.
