# Detection repeatability investigation — 28–29 November 2026

Update, 30 November: the proposed backend is now implemented. See the [fix and verification report](DETERMINISTIC_VOXELIZATION_FIX_20261130.md). This document preserves the pre-fix investigation.

Identical scans produce different GPU candidates before CPU NMS. An isolated
network using the installed voxelizer reproduces changing point selection in
crowded pillars and small differences in mean-relative XYZ features when selected
XYZI values match. These are demonstrated sources of nondeterminism; this does
not establish that no other stage contributes or improve object accuracy.

The motivation was the preceding complete native raw01 replays: both processed
2,783 scans with identical ordered adapter payloads, but published 95 versus 93
boxes at confidence 0.5. Those delivery passes remain valid. This investigation
uses frozen scans to separate numerical changes from transport or skipped frames.

## Configuration and isolation

- Source: `../rosbags/raw01/ouster1_raw_01_0-001.mcap`, SHA-256
  `cce4279ec7255ea5ab6e3c125e68c28cfee7b7f99578d4cfe0298217fa7e1495`.
- Existing FP32 engine: `.recovery/engines/pointpillars-fp32.smoke.engine`, SHA-256
  `422de0884b89c665f4133ef86dab4f8d8eceb3d4c3d502a1861410d7f7a24f23`.
- Installed TensorRT 10.16.1 SDK, RTX 4060 Laptop. Native execution, no Docker
  deployment measurement and no ROS transport during repeated inference.
- Production C++ Ouster converter/packer probe verifies conversion/counts;
  each sampled converted payload matches the prior full-recording manifest.
  Finite FLOAT32 XYZI, reflectivity/255, retained point bits and original order.
- NMS IoU 0.01, pre-NMS top 4,096, confidence 0.5, three classes throughout.
- Eight indices selected evenly before seeing outputs:
  0, 397, 794, 1192, 1589, 1987, 2384, 2782.
- Each input runs ten consecutive times before the next variant/scan. No warmup
  exclusions or randomized ordering; repeated scans are not independent scenes.

The raw runner is the existing `docker/reference/runner.cpp`, compiled natively
against the installed SDK. It clears device point/output buffers and counts,
synchronizes, validates the output count and saves lossless FLOAT32 candidates.
It does not use ROS or the production PointPillar wrapper/profiler. The CPU NMS
runner links current `src/postprocess.cpp`. The extra diagnostic TensorRT network
exposes only installed `VoxelGeneratorPlugin` version 1, with attributes matching
`config/model_contract.json`. It is a separate engine, not an intermediate tensor
trace from the full production engine. No production engine was rebuilt.

## Controlled inputs

Three variants preserve XYZI bits for each retained point:

1. **Original:** production finite packing.
2. **Capped:** first 32 points in each of the first 10,000 CPU-assigned occupied
   pillars, retaining original global point order and applying the model ROI.
3. **Single:** first point per accepted CPU-assigned pillar. This intentionally
   sparse input removes multi-point selection/reduction effects; it is a
   diagnostic, not a recommended detection policy.

These controls change inputs, so a stability gain is not an accuracy or point
preservation gain. In these eight original scans, 559–602 pillars exceed 32
points, with 79,326–86,689 in-range points above that capacity. There are
2,892–3,035 occupied pillars, all below 10,000. Thus the observed per-pillar
selection variation does not require overflowing the total pillar count.

## Full-engine results

240 inferences: eight scans × three variants × ten repetitions. Exact byte-row
multisets ignore only output serialization order, retaining duplicate rows and
float bits. Both values and counts are checked.

| Variant | Scans with varying raw counts | Maximum raw count span | Scans with varying post-NMS counts | Maximum post-NMS count span | Scans with changed raw/post-NMS values |
| --- | ---: | ---: | ---: | ---: | ---: |
| Original | 8/8 | 15 | 8/8 | 5 | 8/8 |
| Capped | 0/8 | 0 | 0/8 | 0 | 8/8 |
| Single | 0/8 | 0 | 0/8 | 0 | 0/8 |

All eight scans had empty published outputs at confidence 0.5. Empty results
cannot establish useful high-score repeatability. Applying current CPU NMS twice
to each identical raw file produced identical bytes. This excludes fresh
randomness in NMS for a fixed candidate sequence; NMS may still amplify changes
in candidates or equal-score ordering supplied by the engine.

A separate targeted screen froze the first three nonempty scans at confidence
0.5: indices 10, 16, 25. Another 90 inferences used the same variants/repetitions.
Original raw/post-NMS counts varied in all three; capped counts were constant
but values varied. Published counts remained constant in these cases, while
published box values changed for all three original/capped inputs. Single-point
controls were stable. This output-selected sample is not an unbiased stability
or accuracy estimate. Original scan 10's repeated maximum scores spanned
0.503086984–0.503774226; scan 25 spanned 0.512224913–0.514144838.

The near-threshold screen selected the first three scans with any post-NMS score
within 0.001 of 0.5, including scores below the threshold: 915, 999, 1347.
The screen read indices 0–1347 in order. Another 90 repeated full-network
inferences produced this direct threshold-crossing result:

| Source scan | Original maximum score range | Original published counts over ten repeats | Capped maximum score range | Capped published counts |
| --- | --- | --- | --- | --- |
| 915 | 0.499261290–0.500950813 | 0,0,1,0,1,1,1,1,1,0 | 0.497710496–0.497710735 | all 0 |
| 999 | 0.499567509–0.500747561 | 1,1,0,1,1,1,1,1,1,1 | 0.498913974–0.498914212 | all 0 |
| 1347 | 0.499904871–0.500501692 | 1,1,1,1,0,1,0,1,1,0 | 0.499851316–0.499851614 | all 0 |

Original raw and post-NMS counts/values varied in all three. Capped raw and
post-NMS counts stayed constant while their values still varied. Published
capped/single outputs were empty; steadier empty outputs are not evidence of
better detection. Single-point raw/post-NMS values were stable. All 90 fixed-raw
NMS reruns matched exactly. These targeted results demonstrate that same-input
numerical variation can change published counts at the existing threshold;
they are not a measured frequency for the full recording or an attribution of
the specific two historical missing detections.

## Installed voxelizer results

240 plugin-network executions, 216 comparisons with each input's first repeat.
Coordinate-keyed pillars and exact point-row multisets exclude harmless
pillar/point serialization-order differences.

| Variant | Scans with changed selected XYZI | Maximum affected pillars per pair | Scans with feature changes despite identical selection | Coordinate-set differences |
| --- | ---: | ---: | ---: | ---: |
| Original | 8/8 | 579 | 8/8 | 0 |
| Capped | 3/8 | 3 | 8/8 | 0 |
| Single | 0/8 | 0 | 0/8 | 0 |

In the capped control's same-selection comparisons, the independent model's
forensic check found feature differences only in columns 4/5/6 (mean-relative XYZ). Maximum absolute changes were about
3.98e-6, 2.86e-6 and 7.15e-7 respectively. Original XYZI and pillar-center offsets
were unchanged in those pairs. The inspected NVIDIA source uses floating
atomicAdd to accumulate means. The observation supports reduction-order effects;
it is not a packet-loss diagnosis. NVIDIA describes this arithmetic mechanism in
its [floating-point determinism discussion](https://developer.nvidia.com/blog/?p=113316).
The sampled installed-plugin behavior is established by execution rather than
assuming that inspected upstream source is identical to the packaged binary.

CPU capping is not a complete determinism fix. A few actual GPU cell assignments
differ from CPU float32 floor-based assignments near boundaries. For example,
scan 0 point x=-0.60000384, y=2.1779275 maps to CPU (252,266), GPU (253,266).
The independent reviewer reconstructed at least 33 input points in each capped
GPU pillar whose selected XYZI varied: three pillars in scan 0, one in 1192 and
one in 1589. CPU max-32 can therefore still overflow a neighboring GPU cell.
The union of ten outputs misses one capped input point in scan 1589; the observed
33 points already prove overflow, but no complete mapping is claimed there.
The precise compiler/instruction cause of boundary differences was not isolated.
Scan 2384 also has a coordinate disagreement, without overloading its neighbor.

Single-point control stability applies only to these observations. It does not
justify discarding most points in production. The existing bounded offline
policy in `DETECTION_TEST_RESULTS.md` is separate and also removes zero XYZ
returns, unlike this narrower cap control.

## Next implementation step

A deterministic voxelizer should be developed as an explicit experimental
backend before deployment:

- Specify one float32 ROI/cell-index convention, including boundary behavior.
- Select pillars and up to 32 points by a stable original-index rule.
- Accumulate means in a fixed arithmetic order and retain the ten-feature,
  coordinate and count contracts.
- Validate known small fixtures, crowded/boundary cases and full-network repeats.
- Compare labeled detection quality and measured latency before changing the
  deployed default. Consistent wrong boxes do not establish accuracy.

A replacement requires plugin integration and a compatible rebuilt engine.
Changing confidence thresholds, skipping scans, moving NMS to the GPU, or using
the one-point control is not supported as a solution by these experiments.
Production thresholds, engine, launcher defaults and source recordings were not
changed by this investigation. The original 95-vs-93 replay pair did not retain
per-scan candidate values, so exact attribution of those two count differences
remains unavailable; fixed-input tests establish mechanisms separately.

## Reproduction

Use the current project mount and a new output directory. The manifest requires
its matching existing production converter probe. If rebuilding it after reboot,
use the native build instructions in `SCAN_COMPLETENESS_FIX_20261127.md`; a changed
probe hash requires a fresh completeness manifest, not editing an old fingerprint.

```bash
source /opt/ros/jazzy/setup.bash
sdk="$PWD/.recovery/sdk/tensorrt-10.16.1/usr"
export LD_LIBRARY_PATH="$sdk/lib/x86_64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
mkdir -p /tmp/pp-repeatability

g++ -std=c++17 -O2 -Wno-deprecated-declarations \
  -I"$sdk/include/x86_64-linux-gnu" docker/reference/runner.cpp \
  -L"$sdk/lib/x86_64-linux-gnu" -Wl,-rpath,"$sdk/lib/x86_64-linux-gnu" \
  -lnvinfer -lnvinfer_plugin -lcudart -o /tmp/pp-repeatability/raw-probe
g++ -std=c++17 -O2 -DPP_CURRENT_NMS -Iinclude \
  docker/reference/nms_driver.cpp src/postprocess.cpp -o /tmp/pp-repeatability/nms-probe
g++ -std=c++17 -O2 -Wno-deprecated-declarations \
  -I"$sdk/include/x86_64-linux-gnu" tools/voxel_repeatability_probe.cpp \
  -L"$sdk/lib/x86_64-linux-gnu" -Wl,-rpath,"$sdk/lib/x86_64-linux-gnu" \
  -lnvinfer -lnvinfer_plugin -lcudart -o /tmp/pp-repeatability/voxel-probe

experiment=.recovery/verification/repeatability-reproduction-new
engine=.recovery/engines/pointpillars-fp32.smoke.engine
/usr/bin/python3 tools/investigate_detection_repeatability.py prepare \
  --bag '../rosbags/raw01/ouster1_raw_01_0-001.mcap' \
  --manifest .recovery/verification/completeness-fix-20261127/source-manifest.json \
  --build-dir /tmp/pp-completeness --engine "$engine" --output "$experiment"
/tmp/pp-repeatability/raw-probe "$engine" "$experiment/jobs.tsv" "$experiment/raw" 10
/tmp/pp-repeatability/nms-probe "$experiment/raw" "$experiment/nms"
/tmp/pp-repeatability/nms-probe "$experiment/raw" "$experiment/nms-again"
/usr/bin/python3 tools/investigate_detection_repeatability.py analyze --output "$experiment"
/tmp/pp-repeatability/voxel-probe "$experiment/jobs.tsv" "$experiment/voxel" 10
/usr/bin/python3 tools/analyze_voxel_repeats.py --output "$experiment"
/usr/bin/python3 -m unittest discover -s tests -p test_detection_repeatability.py
```

For output-selected cases, replace preparation with
`tools/find_detection_repeatability_cases.py`, passing the same bag, manifest,
build directory and engine plus `--raw-probe /tmp/pp-repeatability/raw-probe`,
`--nms-probe /tmp/pp-repeatability/nms-probe` and a fresh `--output` directory.
It freezes the first three nonempty outputs. `--threshold-margin 0.001` instead
selects the first three near-threshold scans, including scores below 0.5.

## Verification and evidence

Ignored artifacts are under `.recovery/verification/repeatability-20261128/`:
`recipe.json`, `inputs/`, `raw/`, `nms/`, `nms-again/`, `report.json`, `voxel/`,
`voxel-report.json`, targeted `threshold-cases/` and `borderline-cases/`, logs and
independent review/forensics. Independent recomputation uses sorted byte rows
without importing the production comparison helper. The tracked machine-readable results and source/SDK/rebuilt-binary fingerprints
are in [`config/detection_repeatability_20261128.json`](../config/detection_repeatability_20261128.json).

A separate model, **gpt-6-astra**, independently reviewed the diagnostic source,
reran all four new unit tests, recomputed all original 240 full-network
observations and 216 voxel comparisons using sorted byte rows, and checked the
nonempty/near-threshold selections against saved screening outputs. It also
ran current CPU NMS itself on all 240 initial frozen raw outputs; all matched
bit for bit. Its boundary forensics established the capped-control caveat above.

After the parent experiments finished, the model ran its own separate 90-GPU
inference experiment on the nine near-threshold variant inputs. All three
original scans again crossed confidence 0.5, independently reproducing the
count flicker. Its score ranges were 0.499283135–0.500853240 (915),
0.499933183–0.500820220 (999) and 0.499925017–0.500487149 (1347).
Capped counts were stable but numerical outputs varied; all capped/single
published outputs were empty. Evidence: `independent-borderline/independent-report.json`.
The final independent review (`independent-review.json`) passed with explicit
scope limits and no remaining actionable code or documentary findings. It
verified all 420 parent full-network observations, 216 voxel comparisons, source
and rebuilt-binary/SDK fingerprints, and every recorded output artifact hash.

Parent work comprises 420 repeated full-network inferences and 240 isolated
voxel-network executions. The independent run adds 90 full-network inferences.
These counts exclude the 26 + 1,348 screening inferences, do not combine them
with prior labeled studies, and do not represent independent scenes.

Four new unit tests passed: stable capacity/ROI selection, duplicate rows,
separating changed selected XYZI from feature variation, and coordinate loss.
An initial voxel build could not locate its dynamically loaded SDK resource
library. That failed log/directory are retained; setting LD_LIBRARY_PATH fixed
setup and all 240 plugin executions completed. On 29 November the project drives
had to be remounted and lost temporary probes rebuilt. Original frozen evidence
was retained; the near-threshold repeats ran after resumption. The original
temporary probe executables were not fingerprinted before they were lost.
`runtime-20261129.json` fingerprints rebuilt probes used for the resumed
near-threshold inference; those hashes are not retroactive proof of the earlier
executables. Earlier studies
remain separate; these are new same-engine raw01/installed-plugin diagnostics.
