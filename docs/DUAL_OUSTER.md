# Two Ouster sensors with PointPillars

Use one detector launcher and one ROS domain. Each sensor gets its own adapter, TensorRT process, ROS namespace and RViz window. A timestamp matcher publishes paired detection arrays alongside the independent outputs. It preserves each sensor's coordinate frame. Combining the views requires measured sensor-to-vehicle transforms and a separate fusion step.

## Outdoor recording

From the checkout root, run each line in a separate terminal. Stop any previous single-sensor detector and player first. The launchers preserve existing containers.

```bash
sudo bash tools/start_ouster.sh bag both
sudo bash tools/start_ouster_bag.sh both
bash tools/visualize.sh bag both
```

The player reads both point topics from the same read-only November 26 MCAP in `../rosbags/ouster_outside`. Playback loops at 0.5×. For one pass at recording speed replace the second command with

```bash
sudo env PP_BAG_RATE=1 PP_BAG_LOOP=0 bash tools/start_ouster_bag.sh both
```

Bag mode uses Fast DDS, domain 99, reliable input and all-frame processing. The numbered and dual bag profiles select the [outdoor leveling and class thresholds](OUTDOOR_PROFILES.md). Use plain `start_ouster.sh bag` for raw01 and ouster1. The outdoor calibration is specific to that rig.

## Live drivers

Start both drivers and their Zenoh router first. The default live ROS domain is 0. Confirm both drivers publish PointCloud2 with the chosen intensity channel, matching clocks and distinct topics. The host RViz installation needs the same ROS middleware as the drivers.

```bash
sudo bash tools/start_ouster.sh live both
bash tools/visualize.sh live both
```

For Fast DDS drivers on domain 7, for example, use the following two commands instead. Match the actual driver domain. No bag player runs in live operation.

```bash
sudo env ROS_DOMAIN_ID=7 RMW_IMPLEMENTATION=rmw_fastrtps_cpp PP_LARGE_CLOUD_SHM=1 bash tools/start_ouster.sh live both
ROS_DOMAIN_ID=7 RMW_IMPLEMENTATION=rmw_fastrtps_cpp PP_VIEWER_UDP_BUFFER=1 bash tools/visualize.sh live both
```

With live dual input, each detector processes the latest available cloud to bound backlog. It can skip scans under load. The default Z offset is +1.325 m for each sensor, with no leveling and a global 0.5 confidence threshold. Verify mounting and clock configuration before deployment. An input Z offset alone cannot compensate for roll, pitch or the spatial separation between sensors.

| Dual setting | Default | Purpose |
| --- | --- | --- |
| `PP_OUSTER1_TOPIC`, `PP_OUSTER2_TOPIC` | `/ouster1/points`, `/ouster2/points` | Driver inputs to the detector. Keep defaults with the supplied player. |
| `PP_OUSTER1_Z_M`, `PP_OUSTER2_Z_M` | Profile heights | Per-sensor offset in metres, overriding the shared `PP_INPUT_Z_OFFSET_M` |
| `PP_OUSTER1_FRAME`, `PP_OUSTER2_FRAME` | `ouster1_lidar`, `ouster2_lidar` | RViz fixed frames. Set these on the viewer to match actual headers. |
| `PP_SYNC_MS` | 10 | Maximum absolute difference between acquisition timestamps, integer 0–100 ms |

Pass detector settings after `sudo env`. Unset single-sensor topic overrides and `PP_OUTDOOR_SENSOR` for dual mode. The shared `PP_PROCESSING_MODE`, intensity source, thresholds and GPU settings still apply. The image must support outdoor profiles for outdoor playback. The launcher mounts the supervisor and Python matcher read-only from this checkout.

## Outputs and timing

For N equal to 1 or 2, inspect these topics in the same ROS domain.

| Topic | Contents |
| --- | --- |
| `/ousterN/point_cloud` | Adapted XYZI cloud |
| `/ousterN/bbox` | Independent Detection3DArray, including empty arrays |
| `/ousterN/bbox/synced` | One original array for each accepted pair |
| `/ousterN/bbox/stats`, `/ousterN/bbox/count` | Per-sensor diagnostics and RViz count |
| `/ousterN/pointpillars/performance` | Detector timing |
| `/ouster_sync/skew_ns` | Signed sensor 2 minus sensor 1 timestamp in nanoseconds for each pair |

```bash
sudo docker exec pointpillars /entrypoint.sh ros2 topic echo --once /ouster_sync/skew_ns std_msgs/msg/Int64
sudo docker exec pointpillars /entrypoint.sh ros2 topic hz /ouster1/bbox
sudo docker exec pointpillars /entrypoint.sh ros2 topic hz /ouster2/bbox/synced
sudo docker exec pointpillars /entrypoint.sh ros2 param get /ouster2/pointpillars input_z_offset_m
```

The matcher uses ordered, positive ROS header stamps. It holds up to 20 arrays per input, pairs the oldest two within tolerance once, and discards the older unmatched array otherwise. It ignores consecutive duplicate stamps and clears pending data on backward time jumps. Choose a tolerance below half the scan period where possible. Header matching requires a shared time base. It cannot discipline hardware clocks or align the rotational phase of the LiDARs.

If a stream stops, paired output pauses. The other sensor's independent output remains available. RViz displays those independent outputs. A process failure stops the supervised stack, so monitor the container and inspect its logs. Close either viewer to close the pair. Stop each foreground launcher with Ctrl+C.

## Single-sensor alternatives

| Source | Detector arguments | Player selection | Viewer arguments |
| --- | --- | --- | --- |
| Outdoor 1 | `bag 1` | `outside` | `bag 1` |
| Outdoor 2 | `bag 2` | `outside2` | `bag 2` |
| Live 1 | `live 1` | None | `live 1` |
| Live 2 | `live 2` | None | `live 2` |

Single mode retains `/point_cloud` and `/bbox`. Select the viewer mode that matches the detector. The original no-argument live workflow, explicit outdoor environment variable, CODa and historical recording choices remain available.

## Verification on the development laptop

A complete 1× replay of the outdoor MCAP produced 1,484 unique arrays per sensor and 1,484 matched pairs. The observer checked that all paired timestamps matched the originals and each signed skew matched the two timestamps. Median absolute skew was 0.0864 ms and maximum absolute skew was 0.323584 ms. These numbers measure acquisition-time alignment in the recording. They do not measure inference latency or object accuracy.

Recorded clouds also exercised the live Fast DDS profile and a separate isolated Zenoh router test. LiDAR 2 continued publishing independently when only its topic was replayed. Production acceptance still requires physical drivers, verified timestamps, mounting measurements and sustained workload tests.

The host viewer prefers the installed Jazzy middleware. For Zenoh install `ros-jazzy-rmw-zenoh-cpp` on the desktop if needed. This development checkout also has a local fallback under `.recovery/rviz/zenoh` from its matching detector image. That ignored dependency is machine-specific.
