# Scan completeness investigation and delivery fix — 27 November 2026

The initial isolated native replay was incomplete: the raw01 recording contained
2,783 scans but the adapter received 1,518 (1,265 missing, 45.45%). All received
scans converted and produced a detector result; adapter rejection, invalid-cloud
and inference-error counters were zero. The failure was upstream of adapter
conversion. This was a native test, not a measurement of the user's Docker run.
The exact packet/kernel/storage cause was not established by a packet trace.

## Change

Reliable delivery with keep-all history is now configured for recorded point-cloud replay, with bounded acknowledgement waits to drain pending data.
The source raw01 metadata offered best-effort, depth 5. The previous adapter used
`SensorDataQoS` (best-effort, depth 5). Best effort permits losses; requesting
reliable only at the adapter cannot match a best-effort publisher.

- `ouster_adapter` accepts read-only `input_reliability` (`best_effort` or
  `reliable`), `input_history` (`keep_last` or `keep_all`) and
  `input_queue_depth` (1..100). Native/live defaults remain best effort/keep-last
  depth 5, compatible with best-effort sensor drivers. Depth is ignored when
  history is keep-all; keep-all is subject to middleware resource limits.
- `tools/start_ouster.sh bag` requests reliable keep-all input (configured depth 10 is unused by keep-all) and forwards the
  configuration through `docker/ouster_stack.sh`. Environment overrides are
  `PP_OUSTER_INPUT_RELIABILITY`, `PP_OUSTER_INPUT_HISTORY` and
  `PP_OUSTER_INPUT_QUEUE_DEPTH` (input) and `PP_OUSTER_OUTPUT_HISTORY` (output).
- `tools/start_ouster_bag.sh` defaults to `PP_BAG_QOS=reliable`. It mounts
  `docker/bag_reliable_qos.yaml` read-only and passes
  `--qos-profile-overrides-path` to rosbag. The override uses reliable, volatile,
  keep-all history. Keys use original recorded names,
  before remapping: `/ouster1/points`, `/sensing/lidar/points`, `/point_cloud`.
  `PP_BAG_QOS=recorded` is an explicit opt-out for reproducing recorded QoS.
  For raw01, also start the adapter with
  `PP_OUSTER_INPUT_RELIABILITY=best_effort`; otherwise its reliable request
  cannot match the recorded best-effort publisher.
- Bag-mode adapter output uses reliable keep-all history as well. Read-only
  `output_history` / `PP_OUSTER_OUTPUT_HISTORY` controls this; native/live defaults
  remain keep-last depth 5. The final adapter has no per-scan blocking
  acknowledgement wait. That experiment stalled the tail and was removed.
- Reliable bag playback passes `--wait-for-all-acked 30000` (30 seconds in Jazzy milliseconds) before the player exits
  to drain the final publication. These waits concern DDS reception, not
  completion of inference in a subscriber callback.
- Adapter diagnostics expose input reliability, input history/depth and output history. Reliability changes
  require restarting the adapter. The standard ROS launch file exposes these
  parameters as well.

Reliable delivery can recover lost transport data and apply backpressure.
Keep-all history can consume additional memory when a consumer falls behind; it
is limited by middleware resources rather than the keep-last depth parameter. It
cannot guarantee every frame under arbitrary overload, bounded resources or a
failed process. Use `all_frames` for completeness evaluation and verify counts;
`latest` intentionally permits replacement of pending scans. Neither policy
changes the detector's accuracy on a particular processed input.

## Why reliability alone was insufficient

The first full reliable replay at rate 0.5 received and converted 2,782 scans,
with zero conversion rejection, but processed only 2,771. The cloud observer
received 2,773 matching payloads. The last source scan (index 2,782) was missing;
other gaps appeared between adapter conversion/publication and subscriber
observation. This identifies the affected path, not a proven packet-level cause. Reliability alone with a
small keep-last history was therefore not accepted as a complete fix. This run
is retained as `reliable-half-rate-final/report.json`, with status
`incomplete_or_failed`; its name does not imply a passed result. Subsequent trials tested acknowledgement waits and then keep-all history with
nonblocking publication. Actual remaining counts are checked rather than inferred from QoS.

A subsequent full-speed UDP trial with output waits but keep-last input and
an incorrect player wait value of `10` processed 2,476 scans (2,477 clouds were
observed). The missing observations were concentrated near the tail. The
player logged an acknowledgement timeout while still returning exit code 0.
Installed Jazzy CLI help showed that this option uses milliseconds, not seconds;
`10` was only 10 ms. The independent reviewer also missed that unit in its first
review; both reviews were corrected before acceptance. This failed run is
retained as `reliable-acked-full-rate/`. It is not passing evidence.

The final configuration combines keep-all history on player/adapter input and
nonblocking reliable keep-all adapter output, with a 30,000 ms player drain. The audit also checks
for the player's acknowledgement-timeout log, since exit code 0 alone does not
establish a clean drain. Combining these changes is a measured mitigation; the
individual contribution of each is not isolated by this experiment.

The first keep-all full-speed UDP trial returned exactly the first 2,657 source
occurrences at all observed stages and lacked the final 126. It used the older
fixed eight-second drain. Its report snapshot was taken before the adapter's
later acknowledgement timeout; source hashing stopped the audit subscriber from
spinning during that interval. The independent reviewer confirmed the prefix
and timeline. This supports, but does not alone prove, unfinished draining and
observer backpressure rather than permanent transport loss. That failed run is
retained as `reliable-keep-all-full-rate/`. The acceptance rerun keeps the auditor
active until all expected totals arrive, with a 60-second cap before hashing.

A 60-second completion-driven drain then still failed while the per-scan output
wait was enabled: adapter/processed counters were 2,683, and observed clouds,
boxes and diagnostics were 2,685/2,684/2,683. One acknowledgement timeout occurred.
Progress continued in roughly three-second steps, correlated with the installed
Fast DDS default heartbeat period. This is a supported pacing hypothesis, not a
packet-trace diagnosis. This run is retained as
`reliable-keep-all-drained-full-rate/`. Longer draining alone did not validate
the blocking-wait approach. The per-scan wait and its configuration/counters were
removed from final source; reliable keep-all queues and the bounded player exit
drain are retained.

The first nonblocking run then reached all 2,783 adapter and detector scans,
with all detection and diagnostic headers in order. Its audit cloud subscriber
still used keep-last depth 30 and observed only 2,711 clouds (72 missing). The
independent reviewer confirmed scattered gaps with the final tail present, not
an unfinished suffix. This failed strict audit is retained as
`reliable-nonblocking-full-rate/`. The auditor's cloud, box and diagnostic
subscriptions now use reliable keep-all history too. Exact payload, ordering,
missing/excess and node-count acceptance rules were retained.

## Point-preservation audit

All 2,783 raw01 scans were read from the original MCAP through the production C++
converter and detector packer. Every scan has 131,072 point slots, below the
204,800 input limit. The converter preserved dimensions, header, XYZ bits and
point order; intensity matched an independent double-precision reflectivity/255
conversion cast to float32.

| Measurement | Count |
| --- | ---: |
| Recorded scans | 2,783 |
| Recorded point slots | 364,773,376 |
| Finite points passed by the packer | 341,958,749 |
| Non-finite points intentionally removed | 22,814,627 (6.2545%) |
| Minimum / maximum packed points in one scan | 97,130 / 123,876 |

The recording has 2,781 unique headers and two additional occurrences with an
exactly repeated header. A header alone is therefore insufficient to identify a
scan. The original audit's two occurrence comparisons became ambiguous when
an earlier occurrence was lost; they are not evidence of coordinate corruption.
The corrected tool compares the complete sequence of header plus exact payload
signature, and also reports multiset missing/excess counts. It retains all
observed identities so an independent reviewer can recompute comparisons.
Detector output carries original headers rather than a cloud-payload hash. The
two repeated headers therefore limit unique payload-to-inference attribution;
ordered occurrence counts, adapter payload equality and node code inspection
are used together, rather than claiming a unique payload identifier in every
detection message.

This checks point delivery through conversion/packing. It does not claim that
all source points contribute to the model: model ROI, internal pillar selection,
per-pillar limits and learned feature behavior require a separate audit.

## Reproduction

Build natively with the installed ROS/CUDA and TensorRT 10 SDK. Substitute the
actual local SDK path; the SDK is not downloaded by these commands.

```bash
source /opt/ros/jazzy/setup.bash
cmake -S . -B /tmp/pp-completeness -DPP_BUILD_RUNTIME=ON \
  -DBUILD_TESTING=ON -DPython3_EXECUTABLE=/usr/bin/python3 \
  -DTENSORRT_ROOT="$PWD/.recovery/sdk/tensorrt-10.16.1/usr"
cmake --build /tmp/pp-completeness -j4
ctest --test-dir /tmp/pp-completeness --output-on-failure
python3 -m unittest discover -s tests -p 'test_start_ouster*.py'
python3 -m unittest discover -s tests -p 'test_completeness_audit.py'
```

Use an unused domain; the tool defaults to 118 and rejects 0 and 99. It starts
its own native adapter, detector and single-pass bag player on `/audit/*`, then
cleans up those child process groups. It does not attach to the live Docker
pipeline. Keep RViz closed and avoid competing experiments during measurements.

```bash
FASTDDS_BUILTIN_TRANSPORTS=UDPv4 /usr/bin/python3 tools/audit_ouster_completeness.py \
  --bag '../rosbags/raw01/ouster1_raw_01_0-001.mcap' \
  --build-dir /tmp/pp-completeness \
  --engine .recovery/engines/pointpillars-fp32.smoke.engine \
  --manifest .recovery/verification/completeness-fix-20261127/source-manifest.json \
  --output .recovery/verification/completeness-fix-20261127/reproduction-new-run \
  --input-reliability reliable --input-queue-depth 10 --rate 1.0 --drain-seconds 60
```

An output directory must be new. The source manifest can be reused only when
source bag, converter/packer source, probe binary, source topic and conversion
recipe hashes match. The source bag is hashed before inventory/reuse and after
replay; the tool never opens it for writing. Full source scanning and signature
verification add audit workload beyond ordinary playback.

A passing report requires ordered exact cloud signatures and ordered detection
and diagnostic headers to match all source occurrences; matching final adapter
received/converted counts and detector processed totals; zero rejected/failed
scans; `all_frames` mode; configured reliability and keep-all input/output histories in adapter diagnostics, and no logged player acknowledgement timeout; a clean player
exit, clean node shutdown and unchanged source hash. A mismatch causes a
nonzero exit. The final tool defaults to waiting up to 30 seconds after player exit for
expected counts, retaining drain snapshots. The acceptance runs explicitly set
`--drain-seconds 60` to allow up to 60 seconds. Failure to reach totals is incomplete evidence,
not by itself proof of permanent packet loss; continuing backlog must be distinguished
from dropped samples. Earlier failed trials used a fixed eight-second observation
drain and are preserved with that limitation. Empty detections still count as successfully processed scans.

## Deployment

The fixed adapter must be built into the image; a saved old image does not gain
new parameter behavior merely by restarting. Run from the current project root:

```bash
sudo env PP_BUILD_ONLY=1 bash tools/deploy.sh
# Stop the old player and adapter/detector with Ctrl+C in their terminals.
# Terminal 1: sequential processing for a completeness run.
sudo env PP_PROCESSING_MODE=all_frames bash tools/start_ouster.sh bag
# Terminal 2: full-rate, single-pass playback.
sudo env PP_BAG_RATE=1.0 PP_BAG_LOOP=0 PP_BAG_DELAY=0 \
  bash tools/start_ouster_bag.sh raw01
```

The defaults now request/publish reliable raw clouds. Inspect actual endpoints
with `ros2 topic info /ouster1/points --verbose`, adapter reception via
`/ouster_adapter/stats`, and processing via `/bbox/stats`. Match source occurrence
counts for a complete pass. Use `latest` when the objective is responsiveness,
with the separate understanding that it can skip pending scans.

Docker build/run requires the user's sudo password on this host; this session
cannot enter it. Native evidence therefore does not establish a deployed Docker
fix. No accuracy improvement, general full-speed guarantee, live-sensor completeness
or elimination of the previously observed 16.4-second pause is inferred from
these native replay measurements.

## Verification evidence

The final parent run, `complete-observer-full-rate/report.json`, passed at rate
1.0 on isolated ROS domain 118 with UDPv4. Player elapsed time was 142.791 seconds
for the 138.928-second recording, including startup/drain overhead. All adapter,
detector and player processes exited cleanly with code 0; the player logged no
acknowledgement timeout and the source bag hash was unchanged.

| Final parent replay measurement | Result |
| --- | ---: |
| Source scans / adapter received / converted | 2,783 / 2,783 / 2,783 |
| Detector processed scans | 2,783 |
| Exact cloud payload and header sequence | 2,783 matched, in order |
| Detection / diagnostic header sequence | 2,783 / 2,783 matched, in order |
| Missing / unexpected or excess observations | 0 / 0 at each observed stream |
| Adapter rejected / invalid input / inference errors | 0 / 0 / 0 |

A separate model, `gpt-6-astra`, independently reviewed the code and reran 30
Python regression checks. It recomputed both final runs using a separate helper
that imports no production audit code, then ran its own full recording replay
on isolated domain 119 (`independent-full-rate/`). That second run also passed:
all 2,783 scans at each stage, exact ordered cloud payload/layout/header matches,
ordered detection/diagnostic headers, zero missing/excess messages or processing
errors, clean child exits and no player acknowledgement timeout. Its player
elapsed time was 142.115 seconds. Source bag, engine and binary fingerprints
matched the parent run; all 15 reviewed source/audit/launcher/test file hashes
were unchanged during its replay.

The aggregate detection totals differed between passing runs despite the same
ordered adapter payloads and engine/binaries: parent published 95 detections and
filtered 91,239; independent published 93 and filtered 91,132. The cause was not
investigated here. Scan completeness is established by these tests; numerical
inference reproducibility and detection accuracy are not established.

The final model review is `independent-review.json`, status
`passed_with_explicit_scope_limits`, with no remaining actionable code findings.
Its independent comparison helper is `independent_recompute.py`; both reside in
the evidence directory. The reviewer also checked the failed trials rather than
reclassifying them as successes. Both passing measurements establish this
recording's complete delivery through the tested native pipeline; the limitations
above still apply.

Regression validation passed: 10 C++/ROS CTests, 22 launcher unit tests, four
audit unit tests and four deployment tests (40 checks). An extra CTest invocation
without sourcing ROS failed to load ROS shared libraries; this environment-only
failure is retained as `checks/ctest-without-ros-environment.txt`. Sourcing
`/opt/ros/jazzy/setup.bash` and rerunning passed all ten CTests in
`checks/ctest-accepted.txt`. These cover QoS
compatibility, immutable/invalid parameters, launch forwarding, publisher
configuration and exact occurrence matching with duplicate headers, payload
substitution and reordering.

The tracked machine-readable summary and source/binary SHA-256 fingerprints
are in [`config/scan_completeness_verification_20261127.json`](../config/scan_completeness_verification_20261127.json).

The ignored raw artifacts remain under
`.recovery/verification/completeness-fix-20261127/`; the original failing audit is
preserved under `.recovery/verification/completeness-20261127/`. The preliminary
reliable-subscription run was deliberately interrupted after source inventory
when the recorded publisher's best-effort QoS was discovered; it is not used as
pass/fail evidence for the final configuration.

The publisher override format follows the upstream
[rosbag2 QoS override documentation](https://github.com/ros2/rosbag2#overriding-qos-profiles).
ROS's [Jazzy QoS compatibility documentation](https://repo.test.ros2.org/en/jazzy/Concepts/Intermediate/About-Quality-of-Service-Settings.html)
explains why a reliable request requires a compatible reliable offer.
