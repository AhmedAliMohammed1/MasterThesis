# Outdoor leveling and confirmed detections

[Dual Ouster setup for live drivers and synchronized bag replay](DUAL_OUSTER.md)

These opt-in profiles are for the 26 November 2026 outdoor rig. The usual startup path still uses +1.325 m, no leveling and confidence 0.5. The model weights, voxelization and NMS are unchanged.

![Vehicle box before and after the outdoor profile](figures/2026-12-30/outdoor-before-after.png)

## Run one sensor

Build the updated local image once. Start one profile per detector. These examples use the existing bag domain (99) and default output topic. Run each block in a separate terminal from the project root.

```bash
sudo env PP_BUILD_ONLY=1 bash tools/deploy.sh
sudo env PP_OUTDOOR_SENSOR=1 bash tools/start_ouster.sh bag
```

```bash
sudo bash tools/start_ouster_bag.sh outside
```

Open RViz as your desktop user in another terminal.

```bash
bash tools/visualize.sh bag -f ouster1_lidar
```

For the second sensor, stop the first run and use these commands in separate terminals.

```bash
sudo env PP_OUTDOOR_SENSOR=2 bash tools/start_ouster.sh bag
sudo bash tools/start_ouster_bag.sh outside2
bash tools/visualize.sh bag -f ouster2_lidar
```

Both selections read the same outdoor MCAP through Docker with the adapter's Fast DDS profile. Playback loops at half speed by default. For one pass at real time, use `sudo env PP_BAG_LOOP=0 PP_BAG_RATE=1 bash tools/start_ouster_bag.sh outside` (or `outside2`). To return to the general settings, omit PP_OUTDOOR_SENSOR and any explicit overrides. Do not select these profiles for other mounts based on the topic name alone.

The immutable ROS parameter `ground_normal` is a unit vector in the source frame. Its shortest rotation to +Z is applied before the optional half-turn and Z shift. The detector inverts the shift and both rotations on box centers and orientations, including the hypothesis pose. The original sensor frame, cloud and timestamp remain intact. A mismatched `expected_input_frame` produces an invalid-cloud diagnostic and empty array. No TF frame is invented.

The Ouster launcher accepts a startup override such as `PP_CLASS_THRESHOLDS='[0.60,0.50,0.50]'` in vehicle, pedestrian, cyclist order. Use decimals. The ROS parameter `class_confidence_thresholds` is read-only. When it is nonempty, live changes to the global threshold are rejected. Set PP_CONFIDENCE_THRESHOLD alone to override the preset with a single adjustable threshold. The threshold monitor reports both. See /bbox/stats for the active per-class values.

## Optional confirmed stream

On a ROS Jazzy host with NumPy, SciPy, vision_msgs and tf2_ros, match the detector's domain and middleware. Use a single input stream per tracker.

```bash
source /opt/ros/jazzy/setup.bash
ROS_DOMAIN_ID=99 RMW_IMPLEMENTATION=rmw_fastrtps_cpp FASTDDS_BUILTIN_TRANSPORTS=UDPv4 python3 tools/confirm_detections.py
```

The helper leaves /bbox untouched. Select /bbox/confirmed in a Detection3DArray viewer for measured boxes with track IDs. It associates by class in XY with a constant-velocity Kalman filter. Two hits in three frames confirm a track. The tracker remembers tracks through three misses without publishing predicted-only boxes. Frame changes, timestamps going backward, repeated stamps and gaps over 250 ms restart association.

For a moving vehicle supply a time-aligned fixed frame, e.g. append `--ros-args -p fixed_frame:=odom` **only when that TF is available**. The outdoor recording itself has no such TF. Missing requested transforms clear the confirmed output. Without a fixed frame the helper uses sensor coordinates, so ego motion can break associations. This optional display filter can hide real short-lived objects. Use /bbox for raw evaluation.

## Measurements and limitations

The comparison uses the [outdoor experiment](PHASE1_20261230.md) with the vehicle gate raised from 0.50 to 0.60 in the leveled profile only. The detector received 78 recorded packed clouds per sensor per setting, indices 500–559 and every 50th index from 600 through 1450. For all 312 runs, published counts, classes, scores, dimensions, centers and rotation matrices matched the corresponding offline predictions within 0.001 absolute tolerance. Both profiles rejected a wrong frame. This tests the detector on adapted data, not full-rate DDS throughput.

On the 20 plane-evaluation scans per sensor, the median absolute gap from each eligible vehicle box bottom center to the fitted plane changed as follows. The compared sets differ. Eligibility requires 2–15 m horizontal distance and at least five cloud returns in the oriented box.

| Sensor | General | Outdoor |
|---|---:|---:|
| 1 | 13.6 cm (14 boxes) | 2.8 cm (30 boxes) |
| 2 | 22.1 cm (11 boxes) | 3.0 cm (36 boxes) |

Scan 1450 illustrates a better-aligned box. Some individual boxes got worse. On sensor 1 at scan 550 a nearby pair changed from an 8 cm absolute gap to 30 cm. The outdoor data has no object labels, so these results cannot quantify precision or recall.

Separately, on all 2,968 saved outdoor scans, the tracker used the leveled 0.60/0.50/0.50 detections and previously estimated per-sensor odometry. Measured vehicle hits fell from 6,607 to 6,270. Isolated vehicle hits fell from 332/6,599 to 171/6,264 (5.03% to 2.73%). An isolated hit has no same-class measured center within 1 m in either adjacent frame. These rates exclude the two endpoints per sensor. Only 136 of 249 pedestrian hits survived confirmation. Association continuity is not accuracy.

On 16 labeled Dur360 test scans with **that dataset's own fitted transform**, the general baseline matched 3 of 60 vehicles with 20 false positives. Leveling and a 0.60 vehicle gate matched 4 with 15 false positives (precision 13.0% to 21.1%, recall 5.0% to 6.7%). Training-split matches dropped from 8 to 6. None of the six test pedestrian annotations matched. These small exploratory results do not validate the outdoor mounting parameters or establish a general accuracy improvement.

## Complete 20 Hz ROS replay

The final native Release build also processed the raw outdoor recording through the Ouster adapter and inference node. I replayed the two topics sequentially at 20 Hz using separate localhost ROS domains and reliable input. Every input had a timestamp-matched detection array and successful performance diagnostic. Per-frame counts matched the offline reference after applying the profile thresholds.

| Stream | Responses | Total boxes | Median / p95 latency | Maximum |
|---|---:|---:|---:|---:|
| Ouster 1 | 1,484 / 1,484 | 3,226 | 15.54 / 17.82 ms | 76.03 ms |
| Ouster 2 | 1,484 / 1,484 | 3,950 | 15.37 / 18.14 ms | 68.24 ms |

Times run from raw ROS publication to detection callback on the RTX 4060 Laptop GPU system. File reads and visualization are excluded. Both maxima exceed the 50 ms scan interval. Completing both sequential runs does not guarantee simultaneous dual-sensor throughput or a hard real-time deadline.
