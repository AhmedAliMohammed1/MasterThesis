# Playback memory, cadence and input compatibility — 30 November 2026

## Playback diagnosis and correction

The active Docker pipeline used raw01, domain 99, rate 1, looping, reliable keep-all conversion and `all_frames` deterministic inference. RViz was connected during the later checks. The bag player grew from roughly 5 GiB to 9.24 GiB in the diagnostic session; system memory reached roughly 14/15 GiB and swap almost 4/4 GiB. `vmstat` showed active swap traffic. These observations show memory pressure, not a proven permanent allocation leak. Short-lived large-topic rate probes added load and were stopped.

The installed `rosbag2_py.PlayOptions().read_ahead_queue_size` returned **1,000**. Each recorded scan has 131,072 slots × 48 bytes = 6 MiB of point payload, before message overhead. Default prefetch can therefore retain about 6 GiB. The launcher now passes `--read-ahead-queue-size 20`, configurable with the positive integer `PP_BAG_READ_AHEAD`. This limits rosbag prefetch, not every allocation or DDS history. Source bags remain read-only.

With prefetch 20 and UDP-only playback, player memory fell to about 228–236 MiB and available system memory recovered to about 9.7 GiB. However, output still paused for 1–2.6 seconds and arrived in bursts. Simply changing the player's builtin transports to DEFAULT did not resolve this. The operating system UDP receive-buffer error counter increased by 2,796 in a 20-second observation. It is host-wide, so it cannot identify one endpoint or establish permanent scan loss.

The final transport trial adds an explicit Fast DDS SHM transport with an 8 MiB maximum message size and a 64 MiB segment, while retaining builtin transports for discovery/fallback. Both containers already use host networking and host IPC. The adapter/detector and bag player mount the same read-only XML. Fast DDS documents these transport attributes in its [transport descriptor reference](https://fast-dds.docs.eprosima.com/en/main/fastdds/xml_configuration/transports.html). The initial output sample with that profile held about 20.02 Hz over 24 seconds, with a 61 ms maximum interval, instead of second-long pauses. This is measured output cadence, not a GPU benchmark.

Defaults apply to Fast DDS Ouster bag mode. Other middleware and live-driver defaults retain their existing behavior. `PP_LARGE_CLOUD_SHM=0` disables the profile for comparison or remote setups. The CODa direct-detector path is not changed by this transport default. No host sysctls, confidence thresholds, weights, feature encoding or point selection were changed. Reliable keep-all remains subject to middleware resources and cannot guarantee bounded memory under arbitrary overload.

The six-minute monitoring and complete-pass results are recorded in the accompanying JSON; see the final verification below. Raw intermediate logs and the temporary full-pass observer are preserved locally under `.recovery/verification/playback-memory-20261130/`.

## Input compatibility audit

The actual deployed ONNX SHA-256 is `2dcabddc3a365e9608a112d7bbbb7db769a6dddeeaa59aa03611a83113326da1`, matching `config/model_contract.json`. The deployed detector uses intensity_scale=1, confidence_threshold=0.4, deterministic voxelization and all_frames processing. The adapter uses reflectivity/255, clipping disabled, max_points=204800, and no XYZ transform.

`tools/audit_live_ouster_input.py` observes paired raw and adapted scans with bounded best-effort queues. It checks matching headers/dimensions, exact FLOAT32 XYZI layout, exact XYZ bits including non-finite bit patterns, and exact float32 reflectivity/255 values. It reports finite input counts, model-range exclusions, pillar occupancy and points-per-pillar saturation. It does not subscribe indefinitely or claim completeness from this sampled observer.

Ten paired scans passed before the transport change and ten further pairs passed afterward. In the latter sample, every cloud had 131,072 slots, 123,342–123,547 finite XYZI points, 303–359 finite points outside the model range, and 3,020–3,044 occupied pillars, below the 10,000-pillar bound. There were still crowded pillars above the model's 32-point limit; deterministic selection handles that configured capacity limit rather than retaining every point in each pillar. Non-finite slots are preserved by the converter and removed by the production packer. Out-of-range finite points are excluded by voxelization. These are explicit preprocessing exclusions, not transport losses.

The observed adapted intensity minimum was about 0.00392 and maximum 1.0, within the documented numerical range. The detector's scale of 1 confirms no second intensity division. Source inspection confirms the production packer emits finite `[x,y,z,intensity]` rows; inference clears unused input padding, copies valid rows, and copies their INT32 count. The current audit does not read GPU tensor memory or independently reconstruct all neural-network intermediate features.

An additional read-only source check compared XYZ Euclidean distance against the recorded range channel on ten scans (over 117,000 points per scan, with range >1,000 and XYZ distance >1). Median `XYZ_distance/raw_range` was approximately 0.000999924. Interpreting raw range as millimetres, median absolute radial disagreement was about 0.287 mm and the maximum about 1.21 mm. This strongly supports XYZ in metres and rejects a 1,000× unit mismatch for those samples. It does not determine axes, origin convention or mounting extrinsics. Ouster's [coordinate conversion documentation](https://docs.ouster.com/sensor-docs/firmware/3.2/coordinate-system) defines the raw range quantity in millimetres. The MCAP topic inventory contains only `/ouster1/points`, not a sensor-metadata topic.

## What remains unverified

Numerically compatible XYZI is **not proof of training-domain compatibility**. The exact model's original training calibration and sensor-domain match are still unavailable; the [existing model investigation](DETECTION_MODEL_INVESTIGATION.md) records the unresolved accuracy and height questions. A frame_id string does not certify physical orientation or mounting height. The primary raw01 directory has the MCAP and its archive, without a separate sensor calibration file discovered in this audit.

Ouster distinguishes lidar and sensor coordinate frames; their relationship can include a 180-degree Z rotation and a model-dependent origin offset. See the [manufacturer coordinate-system documentation](https://docs.ouster.com/sensor-docs/firmware/coordinate-system). Therefore no new rotation, z shift or normalization was applied based only on the name `ouster1_lidar`.

Before claiming physical compatibility, recover the original driver/sensor metadata and mounting extrinsics for this recording, confirm forward/left/up and origin against a known target, and obtain an authoritative preprocessing/calibration reference for this exact model or a model trained for the target sensor. The measured converted data passes its representation checks; accepted detection accuracy remains unestablished.

## Reproduction

No image rebuild is required for these launcher/XML changes: the profile is mounted at startup. Restart both containers to load it. After stopping the intended old containers, run in separate terminals:

```bash
sudo env PP_PROCESSING_MODE=all_frames bash tools/start_ouster.sh bag
sudo env PP_BAG_RATE=1 PP_BAG_READ_AHEAD=20 bash tools/start_ouster_bag.sh raw01
```

A bounded live audit can run in a ROS Jazzy Python environment with numpy and visibility of the active topics:

```bash
source /opt/ros/jazzy/setup.bash
ROS_DOMAIN_ID=99 RMW_IMPLEMENTATION=rmw_fastrtps_cpp \
  FASTDDS_BUILTIN_TRANSPORTS=UDPv4 \
  python3 tools/audit_live_ouster_input.py --samples 10 --output /tmp/live-input.json
```

The successful final audit ran inside the detector container. A first host attempt without matching transport discovered no matching pairs; this was an observer setup failure, not a demonstrated production failure. A subsequent UDP host sample also passed. Do not copy raw CLI subscribers into a performance benchmark without accounting for their load.

## Final complete-pass verification

A read-only observer was attached inside the running detector container before a new single-pass player started. It used reliable keep-all subscriptions, compared every adapted payload/header signature against the previously frozen source manifest, and compared the complete ordered detection-header sequence. After reaching the expected totals it continued draining for two seconds to detect excess messages. The player returned exit code 0 without an acknowledgement timeout in the observed output.

- Expected source scans: **2,783**.
- Observed adapted scans: **2,783**, every payload and header signature equal in order.
- Observed Detection3DArray messages: **2,783**, every header equal in order, including empty detections.
- Mean detection output rate across the recording: **20.02497 Hz**.
- Maximum detection output interval: **62.151 ms**.
- Observer elapsed time, including setup and final drain: **149.23 seconds**.

This confirms complete converted-cloud delivery and output occurrence for this Docker pass. It does not compare the confidence-0.4 box payloads to the earlier confidence-0.5 native test, inspect GPU input buffers, prove arbitrary-duration stability, or establish detection accuracy. Normal 1× looping playback was restored afterward with the new defaults. The original RViz process was left running; its visual rendering FPS was not instrumented. Host-wide UDP receive errors continued increasing, so the profile is not described as eliminating every UDP error.

Regression validation: **26 launcher/lifecycle tests, five input-audit controls and two ground-estimate controls passed**, with shell syntax, Python compilation and diff whitespace checks. The controls include rejection of changed XYZ, wrong normalization, changed headers and invalid output stride. The first run of the new launcher-profile test found a missing helper call in the detector launcher; that call was added and the entire relevant suite then passed.

## Rough ground-height estimate requested during the audit

The raw minimum Z is unsuitable: the first ten scans contain finite minima about 83–165 m below the origin. A plain largest-plane RANSAC fit on negative-Z nearby points was dominated by clutter and failed the support threshold on all ten scans, even after increasing trials from 160 to 5,000. Those failed intermediate results are retained.

`tools/estimate_ouster_ground.py` instead tests a lower-envelope candidate set: finite points 2–15 m horizontally away, Z between -3 and -0.2 m, then the lowest 15% in populated 1 m XY cells (at least ten points per cell). Seeded RANSAC fits a near-horizontal plane within 3 cm, followed by SVD refinement. The heuristic requires at least 500 inliers, ten XY cells, 20% candidate support and tilt no greater than 20 degrees. These thresholds assume an approximately upright sensor; they are not semantic ground labels.

On the first ten consecutive raw01 scans, this produced vertical origin-to-plane heights **0.955–0.966 m**, median **0.961 m**, and plane tilts **5.11–5.42 degrees**. Support covered 29–33 one-metre cells and 1,239–1,304 candidate points per scan. Nearby scans are correlated, so that tight spread is not a calibration confidence interval. The inlier fraction is measured against the lower-envelope candidates, not all source points.

Selection sensitivity matters: on the first scan, lower fractions 5%, 10%, 15%, 20%, 25% produced approximately 1.013, 0.980, 0.961, 0.815, 0.817 m. The final two failed the support threshold. Thus **roughly one metre is a tentative scene-derived height**, not a measured mounting height; systematic selection ambiguity can be around 20 cm. It could also be a platform rather than the intended ground. No z shift or tilt correction was applied. A known ground ROI, independent gravity reference, or physical measurement is still needed before treating this as calibration. This estimate cannot recover sensor forward direction or the model's training height.

Synthetic controls verify recovery of a known tilted 1.5 m ground plane with object clutter/extreme outliers, and rejection of insufficient support. A diagnostic XZ/YZ/histogram figure is saved with the local raw evidence; it is not an annotated ground-truth image.

During the longer continuous test both foreground pipeline sessions received termination signals and exited with status 143. The user confirmed they had not intentionally stopped them. The pipeline was restarted as detached Docker containers using the same verified settings; terminal-lifetime independence is the reason for this operational change. The termination is not reported as an OOM or a detector crash. The raw monitor includes gaps/restarts, so it must not be interpreted as one uninterrupted six-minute run.

Machine-readable results: [audit record](../config/playback_memory_input_audit_20261130.json). Diagnostic projection of the first raw01 scan (unlabeled, finite points within 15 m, every third point plotted):

![Raw01 XZ/YZ projections and Z distribution; not ground truth](figures/2026-11-30/raw01-ground-projections.png)

After the detached restart, a further 29-second output sample measured **20.024 Hz** with a **60 ms** maximum interval. Player memory was **282.7 MiB** and detector memory **467.6 MiB** in the accompanying snapshot. Earlier sustained output retained roughly 20 Hz with a largest measured **218 ms** interval across a loop transition before the session interruption; that interrupted run is not claimed as a completed 330-second test.

## Later recurrence: host viewer path

The [subsequent RViz delivery investigation](VIEWER_UDP_LAG_FIX_20261130.md) found the container memory correction still held after about 15 minutes, while the host point-cloud path lagged. Detector output cadence alone had not verified the existing RViz receiver. The follow-up fixes viewer socket buffering and records actual socket checks plus user visual confirmation.
