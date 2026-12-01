# Coordinate and point-coverage audit — 1 December 2026

**1 December update:** [GPU pillar audit and optional frame rotation](GPU_PILLAR_AND_FRAME_ROTATION_20261201.md). Actual isolated GPU features match the reference; lower/foot point omission remains. `PP_INPUT_FRAME_ROTATION=yaw_180` enables a provisional horizontal half-turn, with boxes mapped back to the original cloud frame. Default: `none`; no Z shift or accepted accuracy gain.

Started 30 November; completed 1 December. This audit checks coordinate conventions and which recorded geometry survives the current preprocessing. It does not claim repaired detection accuracy. No live input transform, voxel policy, confidence threshold, model weight or source recording was changed.

## Findings

1. User-confirmed physical front/front-left landmarks have negative X and negative Y in the current recording. A 180° Z-axis rotation makes their qualitative directions consistent with NVIDIA forward/left axes. This supports a horizontal reversal, not a fully calibrated extrinsic matrix.
2. Without a Z shift, the model range rejects only about **0.196–0.319%** of finite points in the twelve audited scan occurrences. All five previously user-marked head/lower/foot point occurrences are inside it. The model minimum Z alone is not evidence that a blanket height shift will fix detection.
3. Current deterministic first32 selection retains the marked head points but omits all three marked lower/foot point occurrences. Around one marked person, all **3,911** coarse neighborhood points are in range but only **378** survive the capacity reference. This is a more specific input-geometry concern than the proposed −1.5 m shift. It is not yet a proven cause of detection failure.
4. A 180° XY trial with Z unchanged did **not** produce a qualifying nearby pedestrian in any of four user-marked scans. Correcting qualitative direction alone is therefore not an accepted detection repair.
5. No trustworthy mounting-height calibration was obtained from the near-ground click; neither 1.58 m nor the earlier automatic plane estimate is accepted as measured height.

## Landmark evidence and axes

NVIDIA documents a [LiDAR-centred frame with X forward, Y left, Z up](https://docs.nvidia.com/tao/tao-toolkit-archive/tao-40/text/point_cloud/pointpillars.html). Its [ROS deployment article](https://developer.nvidia.com/blog/detecting-objects-in-point-clouds-using-ros-2-and-tao-pointpillars/) also specifies this convention. The generic origin convention is known; original training mounting height/calibration for the exact deployable export remains unavailable in the reviewed sources.

A dedicated buffered `rviz/coordinate_check.rviz` displays the live raw01 adapted cloud, RGB XYZ axes and a Publish Point tool. It sends `geometry_msgs/PointStamped` to `/compatibility/landmark_click`. Actual publisher/subscriber discovery and three messages were verified. The clicks were received in frame `ouster1_lidar`:

| User-confirmed reference | X (m) | Y (m) | Z (m) |
|---|---:|---:|---:|
| Physical front | -2.973989 | -0.309382 | -0.598658 |
| Physical front-left | -2.693744 | -1.598343 | -1.168901 |
| Near-ground reference | -2.654788 | -1.616397 | -1.159279 |

The user confirmed the first point was physically in front and the second front-left, independent of RViz camera orientation. The third was clarified as a point nearest the ground at that location, **not an identified floor plane**. Original recorder role names are preserved in raw evidence; the interpretation here uses that clarification.

The trial transformation is `x_new=-x`, `y_new=-y`, `z_new=z`. It makes front X positive and front-left X/Y positive without altering vertical coordinates. The clicks do not establish an exact 180° yaw, pitch/roll, vehicle-centre origin, or equal mounting in both recordings. The hypothesis is supported for the active raw01 setup. The separate ouster1 trials test sensitivity under the same hypothesis, not verified extrinsics for that recording.

Publish Point timestamps are click times; the recorder did not capture the exact displayed source cloud. These are spatial landmark references, not synchronized source-frame annotations. Raw01 ground-patch comparisons use the same XY neighborhood in saved scans; movement and scene association remain limitations. The numeric units were supported by the preceding [range-channel comparison](PLAYBACK_MEMORY_AND_INPUT_AUDIT_20261130.md). A marked head and lower-body point in the same ouster1 frame have increasing Z toward the head, supporting approximate Z-up; that is not an independent gravity calibration.

## Range and pillar selection

`tools/audit_coordinate_coverage.py` checks eight evenly spaced frozen raw01 scans across its recording plus four ouster1 scans chosen around previous user-identified points. Their saved XYZI hashes were verified. All inputs are already finite production-packed points; raw non-finite-return exclusion is a separate earlier stage. There are no all-zero XYZ points in these inputs, checked because the CPU helper would otherwise differ from the production policy.

The CPU reference uses float32 spatial bins and the current first-encountered 10,000 pillars/first 32 original-index points per pillar policy. The deterministic GPU kernel sorts by `(cell, original index)` and uses this point selection; this audit is **not a fresh GPU intermediate-feature readback**. No audited scan exceeds 10,000 pillars. The 32-point limit is an architectural capacity, not itself a transport error or an implementation fault.

| Bag | Source scan | Finite packed points | In model range | Selected by first32 reference |
|---|---:|---:|---:|---:|
| raw01 | 0 | 123,407 | 123,031 | 37,671 |
| raw01 | 397 | 123,569 | 123,223 | 37,818 |
| raw01 | 794 | 123,471 | 123,125 | 37,425 |
| raw01 | 1192 | 123,380 | 123,043 | 37,837 |
| raw01 | 1589 | 123,671 | 123,347 | 37,273 |
| raw01 | 1987 | 115,541 | 115,173 | 35,847 |
| raw01 | 2384 | 123,654 | 123,317 | 36,628 |
| raw01 | 2782 | 123,268 | 122,933 | 37,668 |
| ouster1 | 1138 | 123,370 | 123,128 | 37,545 |
| ouster1 | 1286 | 123,407 | 123,151 | 36,174 |
| ouster1 | 1393 | 123,329 | 123,072 | 37,185 |
| ouster1 | 1403 | 123,369 | 123,125 | 36,890 |

Across these samples the reference keeps approximately **29.37–31.12%** of range-eligible points. Selection changes geometry, even though all finite packed points reached the input tensor. The selected point fraction is not model recall: redundant points, background and pillars contribute differently.

### Previously marked body-point occurrences

| ouster1 scan | User-marked point | Inside range? | Selected by first32 reference? |
|---|---|---|---|
| 1138 | feet_other_position | Yes | No |
| 1286 | head_original | Yes | Yes |
| 1393 | feet_other_position | Yes | No |
| 1403 | head_partial | Yes | Yes |
| 1403 | lower_partial | Yes | No |

The marked source points were matched exactly by float32 coordinate bits against the pinned source inputs. They are partial observations, not complete 3D ground-truth boxes. The two foot occurrences at indices 1138 and 1393 share the same XYZ but are different source occurrences.

For ouster1 scan 1403, a radius-0.5 m XY cylinder around the marked head/lower midpoint and Z search interval [−2.2,2.0] contains **3,911 points**, all in model range; **3,533** are omitted by the capacity reference and **378** selected. The neighborhood includes background. Its Z percentiles (1%, median, 99%) change from approximately `(−0.897, −0.131, 1.040)` to `(−0.381, 0.467, 1.098)` after selection, demonstrating an upward sample bias in this neighborhood. This does not independently establish a complete person segmentation or prove that balanced selection would improve accuracy.

![Landmark signs and geometry coverage](figures/2026-12-01/coordinate-and-coverage.png)

Figure: upper panels use a sampled projection of frozen raw01 scan 0 with manually identified live spatial landmarks (not a synchronized click-time cloud); the right panel illustrates the 180° hypothesis. Lower panels use ouster1 scan 1403 and its prior marked points. They are deliberately different recording references, labeled separately. Plotted thinning affects only the figure; audit counts use all pinned points.

## Ground candidates and rejection of a height calibration

The existing lower-envelope RANSAC method was run on twelve frames at lower fractions 5%, 15%, 25%: **36 candidate fits**. It assumes approximate Z-up and therefore cannot independently prove Z-up. Five-percent candidates gave roughly 1.005–1.016 m vertical origin-to-plane distance; 15-percent candidates ranged roughly 0.828–0.963 m. All 25-percent candidates failed the existing support rule. Consistency under one selection rule does not establish semantic ground.

The near-ground click was also tested as a local patch seed on eight raw01 scans, with 0.5/1.0/1.5 m XY radii and a ±0.2 m Z band, iterative SVD refinement and a 2.5 cm residual threshold. All **24** fits fail the combined tilt/seed-consistency check (tilt ≤20°, click-to-plane distance ≤3 cm), and the click is not confirmed floor anyway. Intermediate results that checked only tilt/count are retained but are not accepted as calibration. The final reproducible tool also checks seed consistency. Do not extrapolate these surfaces into a new mounting height or use the minimum Z, which contains extreme finite returns.

## Controlled 180° inference trials

The diagnostic reuses the same copied deployed engine as the earlier Z experiment (SHA-256 `97ece7c15dbccedaf95693950a5a772e37361d74dd9dd366655a0ec7efae8e14`) with the native deterministic runtime. For this trial, `--offset 0 --rotate-180` negates only X/Y. Z and intensity bits are preserved; baseline input files remain byte-identical. Predictions are mapped back by reversing XY and subtracting π from yaw. No box height correction is added.

Eleven raw01 scans (eight representative, three previously positive controls) and four user-marked ouster1 scans × two variants × three repeats produce **90 fresh inferences**. Every repeated output is byte-identical within its variant; every paired scan has the same in-range point count. These are selected unlabeled diagnostic inputs, not an accuracy acceptance dataset.

| Group | Boxes ≥0.4: baseline / rotated | Boxes ≥0.5: baseline / rotated |
|---|---:|---:|
| raw01, 11 scans | 7 / 12 | 3 / 0 |
| ouster1, 4 marked scans | 1 / 4 | 0 / 0 |

For the marked scans, no pedestrian prediction crosses 0.4 within 1 m XY of the marked partial-body/foot reference under either setting. In scan 1403, the best baseline pedestrian candidate within 1 m XY has score approximately 0.188; after rotation no post-NMS pedestrian candidate is within that distance. This is proximity to partial user observations, not recall, IoU or false-positive labeling. A full metric needs independently defined boxes and object identities. The trial does not demonstrate a detection repair and is not promoted to live preprocessing.

## Reproduction and follow-up

The geometry audit uses numpy and the local frozen inputs; ROS imports in the ground-reader tool are now deferred until its bag-reading CLI is used.

```bash
OPENBLAS_NUM_THREADS=1 python3 tools/audit_coordinate_coverage.py \
  --landmarks .recovery/verification/coordinate-coverage-20261130/landmarks.json \
  --output /tmp/new-coordinate-audit.json
```

A rotation comparison uses `tools/try_z_offset.py --offset 0 --rotate-180` with the recipe/runtime/engine/output arguments described in the [Z trial](Z_OFFSET_TRIAL_20261130.md). Use a new output directory. `tools/view_z_offset_trial.py` now labels both yaw rotation and Z translation correctly. The coordinate view can be reopened with:

```bash
RVIZ_CONFIG="$PWD/rviz/coordinate_check.rviz" bash tools/visualize.sh bag
```

For new clicks, run `tools/record_coordinate_landmarks.py --output /tmp/new-landmarks.json` in a matching sourced ROS environment. It records front, front-left and near-ground references, stops after three, and refuses to overwrite an existing file. Physical semantics still require user confirmation.

Next, obtain a known floor patch/metadata and precise car direction before accepting a production extrinsic. For detection quality, compare balanced point selection against the current deterministic first32 on these same marked body regions, then evaluate on independently labeled scenes. Existing older unlabeled policy experiments did not establish an accuracy gain, so the new target must be preserved body coverage and matched-label performance, not maximizing confidence.

Validation: four coordinate/range/plane controls, two ground controls and five transform controls passed (**11 tests**); Python compilation, data-consistency assertions and diff checks passed. Positive plane controls validate numerical fitting but explicitly do not claim physical calibration. Raw observations are local under `.recovery/verification/coordinate-coverage-20261130/`; the [machine-readable audit record](../config/coordinate_coverage_audit_20261201.json) preserves numerical results, provenance and limitations.

## RViz visualization of the rotation comparison

A separate saved-result comparison uses `rviz/frame_rotation_trial.rviz` and the existing publisher with `--topic-prefix /frame_rotation_trial`. It combines eleven raw01 and four marked ouster1 scans. The display is explicitly **Rz 180°, Z +0 m**, unlike the preceding −1.5 m Z experiment. All predictions are mapped back onto their original finite source cloud, with green baseline boxes, magenta rotated-input predictions and yellow partial user-marked body points where available. Labels show bag, source index, box counts and transform. Empty box sets are expected for some frames.

The fifteen snapshots cycle every six seconds, starting with ouster1 scan1403, raw01 scan10 and raw01 scan794 to illustrate different outcomes. This display ordering is chosen for explanation, not unbiased accuracy estimation. `frame_index=-1` is automatic cycling; indices 0–14 freeze individual frames. The selection control was tested on the real node: index2 showed raw01 scan794 with zero baseline and two trial boxes; invalid index999 was rejected; -1 resumed cycling. One trial publisher and one RViz subscriber were verified. RViz startup/subscription and OpenGL4.6 were observed. Cloud hashes were rechecked after merging the saved results. No fresh inference was performed for this visualization.

Freeze the first user-marked scan:

```bash
sudo docker exec pointpillars /entrypoint.sh ros2 param set /frame_rotation_trial_source frame_index 0
```

Show a frame with different published boxes:

```bash
sudo docker exec pointpillars /entrypoint.sh ros2 param set /frame_rotation_trial_source frame_index 2
```

Resume cycling:

```bash
sudo docker exec pointpillars /entrypoint.sh ros2 param set /frame_rotation_trial_source frame_index -1
```

The running publisher uses `/tmp/frame-rotation-view` inside the detector container. Its source saved-result bundle is `.recovery/verification/coordinate-coverage-20261130/rotation-view`; local frozen input files are required for reproduction. Start the publisher with `tools/view_z_offset_trial.py --report <bundle>/report.json --topic-prefix /frame_rotation_trial --period 6` in the matching ROS domain. Open RViz with:

```bash
RVIZ_CONFIG="$PWD/rviz/frame_rotation_trial.rviz" bash tools/visualize.sh bag
```

This view replaces the coordinate-click window for this session; the ordinary live viewer and detector/player remain separate. The [visualization verification record](../config/frame_rotation_rviz_20261201.json) records the fifteen-frame order, point-cloud identities and checks. The user-confirmed signs suggest a rotation hypothesis; the viewer is not labeled as an accepted model accuracy correction.
