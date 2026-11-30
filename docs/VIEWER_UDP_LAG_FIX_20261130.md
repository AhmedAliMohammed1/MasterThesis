# RViz point-cloud delivery correction — 30 November 2026

## Why the earlier correction was incomplete

The earlier [playback memory fix](PLAYBACK_MEMORY_AND_INPUT_AUDIT_20261130.md) verified a full 2,783-scan Docker replay and detector output cadence. It corrected excessive bag prefetch and container-to-container large-cloud transport. It did **not** establish uninterrupted rendering or cloud delivery to the existing host RViz process. Describing the whole freezing problem as resolved was broader than that evidence supported.

When point-cloud freezing returned about 15 minutes after the detached restart, the bag player still used only 283.4 MiB, the detector about 517.8 MiB, and the host had about 9.5 GiB available. `vmstat` showed no active swapping in the sampled intervals; previously allocated swap alone was not a new memory-pressure diagnosis. GPU inference diagnostics showed about 9.73 ms total processing in one sample. `/bbox` still received about 20.016 Hz with a 62 ms maximum interval. Therefore this recurrence did not reproduce the earlier growing-memory condition or demonstrate slow inference.

The user identified the symptom as the point cloud freezing/jumping, rather than only boxes or the entire GUI becoming unresponsive. A host point-cloud subscriber using the viewer's original UDP-only transport measured approximately 15.8–16.6 Hz, with intervals up to 259 ms. This observer is not the RViz renderer: its rate establishes a host delivery problem, not an exact rendering-FPS measurement.

## Remaining transport bottleneck

The adapted XYZI payload is 131,072 × 16 bytes = **2 MiB per scan**, about 40 MiB/s at 20 Hz. Host Linux default receive/send socket buffer settings were 212,992 bytes, while the maximum permitted per-socket request was 4,194,304 bytes. Fragmented UDP traffic can overflow small receive queues; reliable delivery can introduce retransmission delay. Increasing host-wide kernel limits was not necessary for this experiment.

The new `docker/fastdds_viewer_udp.xml` defines a UDPv4 transport requesting **4 MiB receive and send buffers**. It disables builtin transports for that participant, using the explicit UDP transport. This is separate from the root containers' large-cloud SHM profile: the viewer keeps UDP to avoid shared-memory ownership conflicts between root-owned containers and desktop users. The [Fast DDS transport reference](https://fast-dds.docs.eprosima.com/en/main/fastdds/xml_configuration/transports.html) documents these per-socket fields.

`tools/visualize.sh bag` now configures this profile through `tools/viewer_transport.sh` when using Fast DDS. It preserves explicit FASTRTPS/FASTDDS profile paths, provides `PP_VIEWER_UDP_BUFFER=0` to opt out, and leaves other viewer profiles/middleware defaults alone. It does not change sysctls, input data, point counts, intensity values, model inference, reliable delivery, or the container configuration. No Docker image rebuild is required. Existing RViz processes must restart to load new transport settings.

## Actual checks

- First buffered host point-cloud sample: approximately **20.022 Hz**, maximum interval **61 ms**, versus the original roughly 16 Hz path.
- Longer buffered sample: **2,374 messages in the final rate window**, approximately **19.997 Hz**, maximum interval **217 ms**, including a recording-loop transition. This was a bounded 120-second command; ROS discovery/startup means the measured message window is shorter than 120 seconds.
- A new actual RViz instance was launched as the desktop user, using the corrected profile. ROS discovery confirmed its `/rviz_buffered` node; logs confirmed subscription to `/point_cloud` and OpenGL 4.6 initialization.
- `ss -u -a -n -m -p` showed the replacement viewer's receiving sockets had **rb8388608** (Linux's doubled accounting for the 4 MiB request). Their per-socket drop fields were **d0** at the captured checkpoints. Send-only sockets retain their unused default receive buffer. This is actual socket inspection, not merely the requested XML value.
- The user explicitly confirmed the new window was smooth. Host-wide UDP error counters are not claimed to be zero: other participants, including the older viewer, can retain their old buffers.
- Five viewer-transport routing/configuration tests, shell syntax and `git diff --check` passed.

The running viewer is a transient user systemd service named `pp-ouster-buffered-viewer`, so it survives diagnostic terminal cleanup. The old root-owned RViz instance was not forcibly terminated. The user can close that older window; only the newly opened viewer loads this correction. A normal future launch is:

```bash
bash tools/visualize.sh bag
```

This measured correction and user confirmation support the viewer-path diagnosis. They do not prove hours-long rendering stability or eliminate the short gap when the recording loops.

## Visual settings and data quality

The new viewer initially loaded the saved 65 m camera view with 2-pixel points. The user reported the view looked worse despite smooth motion. The camera was moved to 28 m distance, pitch 0.45, focus X=0, with 3-pixel points and a 1600×900 window. An attempted flat-colour view was rejected because it removed the desired colours; **the final configuration restores the original Intensity transformer, intensity channel, rainbow setting and automatic bounds**. The closer camera and point-size changes remain.

These are display settings only. No point thinning, voxel size change, input filtering or reduced-precision conversion was introduced. The old window may contain unsaved camera/style changes that are not in the saved file. The result should not be described as a model-accuracy improvement or a calibrated colour/intensity change.

Machine-readable observations and raw cadence/socket snapshots: [viewer verification record](../config/viewer_udp_lag_verification_20261130.json). Local diagnostic logs remain under `.recovery/verification/viewer-lag-20261130/`.
