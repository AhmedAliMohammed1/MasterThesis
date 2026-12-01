# GPU pillar audit and optional input frame rotation — 1 December 2026

**Later 1 December update:** [Input-height trial and floating-box investigation](BOX_HEIGHT_ALIGNMENT_STUDY_20261201.md). Optional `input_z_offset_m` defaults to 0.0. The measured +1.0 m trial improved ground alignment but increased vehicle false positives. The current live setting is **+1.05 m**, selected by manual tuning without a fresh accuracy evaluation. Calibration and accuracy remain unresolved.

## Purpose and result

The physical front and front-left landmarks marked by the user have negative X
and negative X/Y respectively in the recorded cloud. This supports a provisional
180° horizontal correction to the model's X-forward/Y-left convention. It does
not determine an exact mounting yaw, pitch, roll or height. A literal X/Y swap
would change handedness; it is not the transform implemented here.

The new optional `input_frame_rotation` ROS parameter accepts `none` (default)
and `yaw_180`. For the latter, each packed input point changes from
`(x,y,z,intensity)` to `(-x,-y,z,intensity)`. For example, the marked front point
`(-2.974,-0.309,-0.599)` becomes `(2.974,0.309,-0.599)` for inference.
There is no height correction. The original PointCloud2 is unchanged.

After inference/NMS, predicted box X/Y and yaw are mapped back to the original
cloud frame before publication. Thus RViz continues showing boxes against the
original cloud. A box moving above or below the cloud cannot be explained by
this horizontal transform alone: Z is unchanged in both directions.

## Implementation

- `include/pp_infer/frame_rotation.hpp`: packing and inverse box transform.
- `src/pp_inference_node.cpp`: validates the dynamic parameter and commits its
  atomic value only after an entire parameter transaction succeeds. Each frame
  snapshots the mode once, pairing its input transform and output inverse even
  if a parameter update arrives while GPU work is running.
- Performance diagnostics include the actual frame's `input_frame_rotation`.
- Launch/deploy scripts accept `PP_INPUT_FRAME_ROTATION=none|yaw_180` and reject
  unsupported values before Docker startup; the entrypoint validates before
  engine construction. Existing defaults preserve original geometry.
- The TensorRT engine, weights, voxel capacity/selection, score threshold,
  Z range, intensity scaling and original cloud publication are unchanged.

## Actual GPU feature audit

The diagnostic probe builds an isolated engine exposing the **production
runtime-local deterministic voxel plugin**. This is actual GPU feature output,
but is not a feature tap into the full running detector engine.

Twelve jobs cover six frozen scans (raw01 indices 0/1987 and ouster1 indices
1138/1286/1393/1403), each in baseline and 180° orientation, with two repetitions
per job. All ten features of every active pillar, including padded point slots,
match the float32 CPU reference bit-for-bit. Coordinates and pillar counts match;
repeated capture hashes are identical. The marked head points survive; the
marked lower/foot points do not, in both orientations. Rotating the horizontal
frame therefore does not repair the observed first-32 point omission.

The compact capture results and hashes are committed at
`config/gpu_pillar_features_20261201.json`. Large binary captures remain local
under `.recovery/verification/gpu-pillar-audit-20261201/`.

Reproduce the probe with `-DPP_BUILD_VOXEL_DIAGNOSTICS=ON` and the selected
TensorRT SDK, then run `voxel_repeatability_probe` with the jobs TSV, output
folder, repeat count and `deterministic` mode. Check captures with
`tools/check_gpu_pillar_features.py --jobs ... --directory ... --output ...`.
This checker currently expects the prior local coordinate-audit evidence to
resolve the marked points; it is not a self-contained dataset distribution.

## Verification and intermediate failures

- Native C++ frame tests cover default identity, half-turn, inverse boxes,
  preserved Z/intensity/dimensions/class/score, invalid values and malformed rows.
- Three hand-calculated Python controls cover all ten reference features, padding,
  first-point/capacity selection, nonfinite exclusion, the upper range bound and valid origin points versus padding.
- Launcher tests: 16 Ouster and six deployment tests passed.
- All 11 native CTest checks passed after sourcing the ROS environment. An
  initial unsourced run could not load ROS shared libraries; that was a test
  environment failure, not a passing run.
- `tools/verify_frame_rotation_runtime.py` runs actual native ROS inference in an
  isolated domain, comparing 13 frames against the saved baseline/rotated full
  detector outputs. All match, including six concurrent parameter updates.
  Invalid `swap_xy` and a rejected atomic transaction leave the active mode intact.
- The first UDP-only integration attempt missed a frame/report. Rerunning with
  `docker/fastdds_large_cloud.xml` passed; the large-cloud transport profile is
  required for this local test. This is separate from semantic accuracy.
- The first GPU probe lacked the TensorRT builder-resource library search path;
  setting the selected SDK's `LD_LIBRARY_PATH` resolved it.
- The first Docker build tried compiling the offline probe from a deliberately
  minimal source context. Making that diagnostic target explicitly opt-in fixed
  the build configuration; it is not required in the production image.

The rebuilt Docker image also passed its 11 packaged tests and all 13 runtime
checks with client and detector inside the same container. A separate mixed
host-client/container-detector attempt discovered services but timed out on a
parameter response; it is recorded as a failed transport attempt, not a pass.
The container integration results are saved in
`config/frame_rotation_docker_runtime_20261201.json`.

## Controls and remaining work

After rebuilding the image and restarting the detector:

```bash
sudo docker exec pointpillars /entrypoint.sh ros2 param set /pointpillars input_frame_rotation yaw_180
sudo docker exec pointpillars /entrypoint.sh ros2 param set /pointpillars input_frame_rotation none
sudo docker exec pointpillars /entrypoint.sh ros2 param get /pointpillars input_frame_rotation
```

For startup: `sudo env PP_INPUT_FRAME_ROTATION=yaw_180 bash tools/start_ouster.sh bag`.
Use `none` to undo the trial. A wrapper-only transform reuses the existing engine;
the C++/entrypoint changes require rebuilding/restarting the image once.

This is a controllable coordinate trial, not accepted calibration or improved
accuracy. Prior full-detector comparisons changed box counts in both directions
and did not recover the marked pedestrian above 0.4. Next: measure mounting
orientation/height, and separately evaluate a capacity-selection alternative
against annotated frozen data before changing first-32 behavior.

## Live trial deployment

Rebuilt `pp-infer:jazzy-trt10` and restarted the detector and bag player with
`PP_INPUT_FRAME_ROTATION=yaw_180`. The existing engine volume was reused.
Both container IDs and exact launch arguments are retained in the local evidence
folder. Playback resumed from the beginning; the restart is an intentional
interruption, not uninterrupted data capture. The bag retains prefetch 20 and
the large-cloud transport settings; live mode remains `all_frames`.

A 12-second diagnostic observation received 240 successful reports at 20.04 Hz. Every report identified `yaw_180`; median processing was 10.13 ms (range 9.15–14.96 ms). This short sample does not establish long-duration smoothness or improved accuracy. See `config/frame_rotation_live_20261201.json`.

## Independent verification

A separate reviewer found no blocking correctness issue. They independently
passed the 16 Ouster, six deployment and two original reference checks, plus
the native rotation binary; verified all 12 capture inputs, 72 output hashes
and source hashes; and reviewed both 13-frame integration summaries. They
confirmed that implementation correctness does not establish calibration or
accuracy. Their two minor checker findings were fixed: empty job lists are
rejected, and landmark matching excludes padded slots using each pillar's
occupied-point count. The updated checker passed the same 12 capture jobs, and
a third reference test covers origin/padding handling. The reviewer did not
rerun full GPU inference or observe live RViz.
