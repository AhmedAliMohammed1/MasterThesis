# Deterministic voxelization fix — 29–30 November 2026

The detector now defaults to deterministic GPU voxelization and canonical
candidate ordering before NMS, addressing the same-input flicker reproduced in
[the investigation](DETECTION_REPEATABILITY_20261128.md). This is a repeatability
fix; improved object accuracy has not been established.

## What changed

- GPU keys `(cell, original point index)` are sorted with CUB. The first 32 points
  per cell are retained; cells are selected by their first original point index,
  up to the existing 10,000-pillar capacity. Unique keys make sort stability
  irrelevant. No floating-point atomics select points or accumulate means.
- Cell indices use separate correctly rounded float32 subtraction/division and
  explicit grid bounds. Each pillar's first thread sums XYZ in original-index
  order. Threads write the existing ten features: XYZI, mean-relative XYZ and
  pillar-center-relative XYZ. Padding and unused coordinates are zeroed.
- A runtime-local plugin implements the inspected TensorRT 10 version-one
  64-byte parameter ABI. NVIDIA's global creator remains untouched. A compatible
  cached engine can be reused: weights, tensors and the remaining layers stay
  unchanged. Unsupported layouts fail instead of silently falling back.
- New workspace requirements must fit the legacy plugin's four aligned buffers.
  Both workspace reporting and enqueue reject unsafe shapes before launches.
  This is important because an existing serialized plan may retain its original
  allocation. The tested model fits; a tiny-grid/large-input rejection fixture
  checks that incompatible plans do not touch their supplied pointers.
- Completed candidates are canonically ordered by class/geometry/score before
  the existing stable-score NMS. Signed-zero bits break numerical ties. This
  removes the atomic decoder append order as a source of tie variation.

The confidence threshold, model ROI, weights and point/pillar capacities are
unchanged. Input clouds and finite packing are unchanged. Crowded pillars now
retain a stable point subset instead of NVIDIA's thread-arrival subset, so
numerical predictions can differ from the original backend. Finite zero XYZ
points retain the original plugin behavior; no new zero-return filter was added.
The original backend remains available for explicit comparison.

## Use and deployment

The read-only ROS parameter is `voxelization_mode`, accepting `deterministic`
(default) or `nvidia`. Docker launchers validate and forward
`PP_VOXELIZATION_MODE`. The performance diagnostic includes the selected mode.

```bash
cd "/media/ae/New Volume/MasterThesis"
sudo env PP_BUILD_ONLY=1 bash tools/deploy.sh
# Stop the old detector/player, then restart in separate terminals:
sudo env PP_CONFIDENCE_THRESHOLD=0.5 PP_VOXELIZATION_MODE=deterministic PP_PROCESSING_MODE=all_frames \
  bash tools/start_ouster.sh bag
sudo env PP_BAG_RATE=1.0 PP_BAG_LOOP=0 PP_BAG_DELAY=0 \
  bash tools/start_ouster_bag.sh raw01
```

The example uses the validated confidence 0.5; launcher threshold defaults
were not changed. The image must be rebuilt for the new code; the tested compatible engine file
need not be rebuilt or modified. An engine hash alone no longer describes the
whole numerical implementation: record the backend and source/image fingerprint
as well. The original backend is selected with `PP_VOXELIZATION_MODE=nvidia`.

CMake compiles the new CUDA target only for runtime builds. Docker adds pinned
CUB/CCCL headers (`cuda-cccl-12-9=12.9.27-1`) in its build stage and explicitly
sets `CUDACXX=/usr/local/cuda-12.9/bin/nvcc`. SDK/model stages remain separate.
The standalone production A/B harness also compiles/records the new dependency;
its diagnostic image needs the headers and its compiler path is versioned.

Docker execution here is blocked: noninteractive sudo reported a password
requirement on 29 November and a no-new-privileges restriction on 30 November. Native tests do not
establish a successfully rebuilt/deployed Docker image. No host drivers or SDK
packages were installed by this change.

## Validation and reproduction

Final validation uses a fresh **Release** native build with installed ROS Jazzy,
CUDA 12.0, GCC 12 for CUDA, TensorRT 10.16.1 and RTX 4060 Laptop (SM89):

```bash
source /opt/ros/jazzy/setup.bash
cmake -S . -B /tmp/pp-deterministic -DCMAKE_BUILD_TYPE=Release \
  -DPP_BUILD_RUNTIME=ON -DBUILD_TESTING=ON \
  -DTENSORRT_ROOT="$PWD/.recovery/sdk/tensorrt-10.16.1/usr" \
  -DPython3_EXECUTABLE=/usr/bin/python3 \
  -DCMAKE_CUDA_HOST_COMPILER=/usr/bin/g++-12 -DCMAKE_CUDA_ARCHITECTURES=89
cmake --build /tmp/pp-deterministic -j4
ctest --test-dir /tmp/pp-deterministic --output-on-failure
/tmp/pp-deterministic/test_deterministic_voxel
# The host's 2022 checker failed to instrument this driver. This run used the
# checksum-verified CUDA 12.9 checker extracted under /tmp, without installation:
/tmp/pp-cuda-sanitizer/usr/local/cuda-12.9/bin/compute-sanitizer \
  --tool memcheck --error-exitcode 99 /tmp/pp-deterministic/test_deterministic_voxel
```

GPU fixtures explicitly run outside ordinary CTest because Docker build steps
may not expose a GPU. An independent CPU calculation checks all output feature
bits, pillar order/count and zero padding, ten times with poisoned workspace.
Fixtures include crowded/excess pillars, empty inputs, invalid/ROI points,
exact/near boundaries including the observed real boundary counterexample,
random points, serialization rejection and unchanged global registration.
CPU tests permute equal-score overlapping boxes and preserve legacy NMS API tie
semantics outside deterministic mode.

The production `runtime_repeat` probe calls `PointPillar::infer`, as used by ROS.
Frozen recipes from the investigation cover 14 scans × three variants × ten
repetitions: 420 inferences. Initial tests on 29 November produced bit-identical
ordered post-NMS rows for every repeated input. Original positive scans
10/16/25 retained one published detection each on every repetition. Previously
flickering scans 915/999/1347 became consistently below confidence 0.5. Stable
empty outputs are not an accuracy gain.

For an existing frozen recipe, regenerate a new jobs TSV with current absolute
paths, leaving old recipes/jobs untouched if the drive mount changed. Then:

```bash
/tmp/pp-deterministic/runtime_repeat \
  .recovery/engines/pointpillars-fp32.smoke.engine NEW_JOBS.tsv NEW_OUTPUT 10 deterministic
/usr/bin/python3 tools/check_deterministic_runtime.py \
  --recipe FROZEN_RECIPE.json --directory NEW_OUTPUT --expect-stable
```

The original pre-Release native borderline comparison (90 inferences/backend,
all repeats included) had GPU-stage medians 8.075 ms NVIDIA and 7.126 ms
fixed; p95 9.687/8.622 ms. Canonicalization increased the measured host decode
stage from 0.007 to 0.184 ms. Clocks/load were uncontrolled and host compilation
was unoptimized: these are diagnostic observations, not a Docker speedup claim.
Final Release borderline measurements (90 inferences per backend) were GPU
median/p95 6.937/7.372 ms deterministic versus 7.911/8.369 ms NVIDIA. Host decode
median was 0.0098 versus 0.0035 ms; NMS median 0.116 versus 0.124 ms. Clocks/load
were still uncontrolled, so these do not establish a general performance gain.
All 420 Release deterministic outputs matched their earlier unoptimized outputs
byte for byte; the independent model also reproduced 90 of those outputs exactly.
Both parent and verifier CUDA 12.9 memchecks reported zero errors.

The temporary checker was extracted from NVIDIA's signed-APT-referenced package
`cuda-sanitizer-12-9_12.9.79-1_amd64.deb`, SHA-256
`3b2fdf2c3caf82cddc4c4c0f93b3877a5671de04ab7778f9e7d517e497a05218`.
The host checker's failed library-path/driver attempts are retained as such;
they are not memory-test passes. No host package installation was performed.

With that APT source configured, the isolated checker can be reproduced without
installation (run in a temporary directory):

```bash
apt-get download cuda-sanitizer-12-9=12.9.79-1
printf '%s\n' '3b2fdf2c3caf82cddc4c4c0f93b3877a5671de04ab7778f9e7d517e497a05218  cuda-sanitizer-12-9_12.9.79-1_amd64.deb' | sha256sum --check
dpkg-deb -x cuda-sanitizer-12-9_12.9.79-1_amd64.deb /tmp/pp-cuda-sanitizer
```

Ten C++/ROS CTests, 23 launcher tests, five deployment tests, five audit tests
and four diagnostic tests passed during implementation/review. The full-recording
verifier now hashes every detection's semantic fields and exact float bits,
excluding arbitrary CDR padding, and requires the expected backend diagnostic.

For a new complete replay, use an unused domain and fresh output/manifest paths:

```bash
FASTDDS_BUILTIN_TRANSPORTS=UDPv4 /usr/bin/python3 tools/audit_ouster_completeness.py \
  --bag '../rosbags/raw01/ouster1_raw_01_0-001.mcap' \
  --build-dir /tmp/pp-deterministic \
  --engine .recovery/engines/pointpillars-fp32.smoke.engine \
  --manifest .recovery/verification/deterministic-new-source-manifest.json \
  --output .recovery/verification/deterministic-new-pass1 \
  --voxelization-mode deterministic --rate 1.0 --drain-seconds 60 --domain 120
```

Repeat with a new output directory and domain 121, reusing that manifest only if
its source/probe fingerprints still match. Compare both `observed.json` files'
`detection_payloads` lists as well as their complete cloud/header sequences;
counts alone cannot establish equal predictions.

## Evidence and limits

The initial 29 November full-recording run passed all 2,783 scans, with no gaps,
rejections or inference errors, 91 published boxes at confidence 0.5 and 89,696
filtered boxes. Its ordered detection-payload signature was
`1f2fa2501f30b229480bcf10b6c1733c3365e2967a903ddb6f2905150dd50f08`.
The final Release/workspace-guard parent replay also passed all 2,783 scans at
rate 1.0, with exact ordered cloud payloads and detection/diagnostic headers,
zero gaps, no processing failures, no player acknowledgement timeout and clean
child exits. Its elapsed player/startup/drain time was 142.045 seconds for the
138.928-second recording. Published/filtered totals remained 91/89,696; its
ordered published detection-payload signature exactly matched the earlier pass.
The source bag hash was unchanged. These signatures cover every published
Detection3DArray field, including empty arrays, not suppressed low-score
candidate bits. All-score post-NMS bitwise equality is established on the
420 repeated sample inferences and the verifier's 90 additional repetitions.

**Independent verification passed.** A separate model, `gpt-6-astra`, reviewed
the code, reran the 47 CPU/ROS/Python checks and GPU fixtures, ran its own CUDA
memory check (zero errors) and 90 production-wrapper repetitions, and replayed
the whole recording in isolated ROS domain 119 after the parent run stopped.
It independently recomputed every saved sequence and artifact comparison.

| Complete recording pass | Scans processed | Published / filtered boxes | Failures / missing messages |
| --- | ---: | ---: | ---: |
| 29 November initial native build | 2,783 | 91 / 89,696 | 0 / 0 |
| Final Release + workspace guard, domain 118 | 2,783 | 91 / 89,696 | 0 / 0 |
| Independent final Release, domain 119 | 2,783 | 91 / 89,696 | 0 / 0 |

All three saved observation sequences match exactly: cloud identities,
detection/diagnostic headers and ordered published detection-payload signatures.
The independent pass exited cleanly, logged no acknowledgement timeout and
preserved the bag hash. This repeats one recording; it is not three independent
accuracy datasets.

The review, `independent-review.json`, has status
`passed_with_explicit_scope_limits`, no remaining actionable findings, source/
binary/SDK/engine fingerprints and independently recomputed results. It checked
the ABI field order, workspace formula and resolved Docker compiler paths.
The Docker image itself was not rebuilt or run in this environment.

The tracked [verification record](../config/deterministic_voxelization_verification_20261130.json)
contains source/binary fingerprints, per-input counts/scores, timing summaries
and replay measurements. The independent model's review also identified and
checked the workspace guard and explicit Docker compiler-path fixes.

Artifacts are preserved in `.recovery/verification/deterministic-voxel-20261129/`
and the final `.recovery/verification/deterministic-voxel-20261130/`. Failed build
setup attempts and the first verifier failure are retained. The verifier initially
did not handle ROS NumPy covariance fields; it was corrected and regression-tested
before the passing run. Reboots removed temporary builds, and the project drive
was remounted from `New Volume1` to `New Volume`; frozen evidence was not rewritten.

These tests cover repeatability on the tested hardware/runtime/data. They do not
establish precision/recall, 3D accuracy, performance on other GPUs, or bitwise
identity across SDK/driver changes. Sensor/model input calibration and labeled
accuracy remain the next detection-quality tasks.
