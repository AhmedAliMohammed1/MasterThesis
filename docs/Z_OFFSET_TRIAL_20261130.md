# Literal −1.5 m Z-offset trial — 30 November 2026

## Setup

The user requested `z_new = z_original - 1.5 m`. This was tested offline against unchanged frozen XYZI inputs using a read-only copy of the actual deployed engine, with the current native deterministic runtime diagnostic. No production transform or live threshold was changed. The native diagnostic shares the GPU briefly with playback; its timings are not a live FPS benchmark.

The sample comprises eight previously frozen evenly spaced raw01 scans plus three previously selected positive controls (indices 10, 16, 25). It is one recording, without new ground-truth labels; the positive controls are intentionally selected and do not form an unbiased accuracy test. Eleven scans × two variants × three repeats = **66 new inferences**. Every repeated output was bit-identical within its variant. The copied engine remained unchanged. Source XYZI hashes were checked against the existing recipes; baseline files retained their exact bytes, and shifted inputs retained X/Y/intensity bits.

## Measured effects

| Source scan | Baseline points in model range | Shifted points in model range | Boxes ≥0.4 baseline / shifted | Maximum score baseline / shifted |
|---|---:|---:|---:|---:|
| 0 | 123,031 | 59,667 | 0 / 1 | 0.361 / 0.596 |
| 397 | 123,223 | 59,627 | 0 / 1 | 0.396 / 0.551 |
| 794 | 123,125 | 59,573 | 0 / 1 | 0.334 / 0.573 |
| 1192 | 123,043 | 59,610 | 0 / 1 | 0.391 / 0.496 |
| 1589 | 123,347 | 59,615 | 1 / 1 | 0.494 / 0.569 |
| 1987 | 115,173 | 53,438 | 1 / 1 | 0.428 / 0.541 |
| 2384 | 123,317 | 59,521 | 1 / 1 | 0.466 / 0.517 |
| 2782 | 122,933 | 59,585 | 1 / 1 | 0.445 / 0.570 |
| 10 | 123,210 | 59,713 | 1 / 1 | 0.503 / 0.524 |
| 16 | 123,146 | 59,633 | 1 / 1 | 0.537 / 0.515 |
| 25 | 122,984 | 59,592 | 1 / 1 | 0.511 / 0.557 |

Across these scan occurrences, points inside the model range fell from **1,346,532 to 649,574**, a **51.76% net reduction**. The shift removes 696,966 previously in-range points and brings 8 previously out-of-range points into range. This is model-range clipping induced by the translation, not transport loss. The model accepts approximately `−1.4 ≤ Z < 4.4 m`; subtracting 1.5 m means original points below roughly +0.1 m no longer enter voxelization. A literal shift therefore removes much of the lower scene geometry.

At confidence 0.4, summed published-box counts changed from **7 to 11**; at 0.5, **3 to 10**. These totals count one result per scan, not all three repeated copies. The baseline qualifying boxes were Pedestrian predictions; all shifted qualifying boxes were Vehicle predictions at a different location. Higher score/count is not proof of better accuracy.

For scan 10, baseline predicts a Pedestrian at original-frame centre approximately `(-10.132, 0.592, 0.779)` with score 0.503. The shifted input predicts a Vehicle; mapping its box back into the original cloud frame gives centre approximately `(-7.578, 0.882, 2.172)` with score 0.524. Thus this is a change in class, position and included geometry, not simply correcting the old box height. The diagnostic projection illustrates the high vehicle box without treating either prediction as ground truth.

![Same scan, deployed engine, baseline versus literal negative Z shift](figures/2026-11-30/z-offset-comparison.png)

Figure: XZ projection of original scan 10, every fourth displayed point within the stated plot limits. Blue points are inside each variant’s model range; grey points are outside it. Both prediction sets are shown in the original cloud frame. Box centre Z from the translated-input result is mapped back using `z_original = z_shifted - offset`. Moving points but failing to map predictions back would give a misleading visual alignment. No ground-truth annotations are present.

## Vehicle height and transform direction

The initial description was a BMW sedan. Manufacturer examples are [3 Series sedan: 1.440 m](https://www.press.bmwgroup.com/global/article/attachment/T0442333EN/620072) and [5 Series sedan: 1.515 m](https://www.press.bmwgroup.com/global/article/attachment/T0443474EN/629035). These are examples, not a population average. The user then clarified that the sensor is **outside, above the windshield**, and the car **might be an X1**, with exact model/year still pending. The sedan figures must not be used as the current vehicle identification.

BMW lists **1.642 m overall height** for the [X1 specification valid from November 2022](https://www.press.bmwgroup.com/global/article/attachment/T0426898EN/594045). If that exact generation applied and the sensor optical centre were 10 cm above its roof, the rough height would be **1.742 m**. The year, suspension/load and actual mounting offset are unverified. Neither 1.742 m nor the earlier scene-derived roughly 0.96 m plane height is accepted mounting calibration. Their disagreement is a reason to identify the actual ground/frame, not to choose one by convenience.

A physical sensor height is not itself an input translation. Under upright axes and a ground-referenced common scene, conversion between a source sensor at height `h_source` and a target sensor-origin convention at `h_target` gives `z_target = z_source + h_source - h_target`. Converting sensor-centred points to a ground origin instead adds the source height. Both source and target origins must be known.

For the earlier tentative ground estimate of Z≈−0.96 m, the literal −1.5 m trial moves that plane to approximately **−2.46 m**. If the distinct goal were merely to place that plane at −1.5 m, the arithmetic offset would be approximately −0.54 m, conditional on that plane actually being ground. No such target is established for the exact model and no extra offset was applied.

## Decision and reproduction

The requested trial was completed. It is **not promoted to the live pipeline**: it discards more than half of the previously in-range points and changes detection identity/geometry without demonstrating accuracy. Keep the current zero-offset baseline while obtaining the exact vehicle/mounting information and a known ground patch. This is an input-sensitivity result, not a claim that every possible calibrated transform is ineffective.

`tools/try_z_offset.py` reproduces the comparison from frozen input recipes, an engine and the existing `runtime_repeat` diagnostic. It requires a new output directory, preserves source files and records shifted/original-frame boxes. The diagnostic executable is built from `tests/runtime/repeatability_probe.cpp`. Machine-readable measurements and provenance: [trial record](../config/z_offset_trial_20261130.json). Raw inputs/output files and console logs remain in `.recovery/verification/z-offset-trial-20261130/`.

Validation: three translation controls passed (literal sign and unchanged non-Z features; exact zero-offset baseline without aliasing; invalid/nonfinite/overflow rejection), plus Python compilation, documentation links/fences and diff whitespace checks.

## RViz comparison

`tools/view_z_offset_trial.py` publishes the saved finite source cloud and both recorded box sets on `/z_offset_trial/*`, without invoking inference or modifying production topics. Both sets of boxes use the original coordinate frame. Baseline boxes are green; translated-input boxes mapped back are magenta. A label shows the source scan index and makes clear that these are saved diagnostic predictions, not ground truth. The eleven saved frames cycle every four seconds; some frames have no baseline box above 0.4.

A dedicated `rviz/z_offset_trial.rviz` has separate switchable marker displays and the original intensity-coloured cloud. The running comparison uses domain 99 and the buffered host viewer transport. Actual ROS topic discovery, status-marker receipt and RViz startup/subscription logs were checked. Python compilation passed. The existing live detector and player continue unchanged.

To reproduce using a ROS Jazzy Python environment with numpy, start this publisher in one terminal (the local frozen trial inputs must exist):

```bash
source /opt/ros/jazzy/setup.bash
ROS_DOMAIN_ID=99 RMW_IMPLEMENTATION=rmw_fastrtps_cpp \
  FASTDDS_BUILTIN_TRANSPORTS=UDPv4 \
  FASTRTPS_DEFAULT_PROFILES_FILE="$PWD/docker/fastdds_viewer_udp.xml" \
  python3 tools/view_z_offset_trial.py \
    --report .recovery/verification/z-offset-trial-20261130/comparison/report.json
```

Then open the comparison in another desktop terminal:

```bash
RVIZ_CONFIG="$PWD/rviz/z_offset_trial.rviz" bash tools/visualize.sh bag
```

The current session instead starts the publisher inside the existing detector container and opens the viewer as user service `pp-z-offset-comparison`; this avoids adding Python dependencies to the host. Temporary publisher/input copies are under `/tmp/z-offset-view` in that container. Closing the comparison window does not alter live inference.
