#!/usr/bin/env bash
# Replay primary MCAPs, historical MOSEP bags or the prepared CODa pilot.
set -euo pipefail
project_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
source "$project_root/tools/docker_foreground.sh"
source "$project_root/tools/ouster_profile.sh"
case "${1:-}" in
  -h|--help)
    cat <<'EOF'
Usage: sudo bash tools/start_ouster_bag.sh [raw01|ouster1|outside|outside2|both|coda|dry|rain30|rain100]

Play a primary experiment MCAP unchanged, using a read-only Docker mount.
raw01 (default) and ouster1 are the primary recordings; MOSEP choices are historical.
outside and outside2 select outdoor LiDAR 1 and 2. Match PP_OUTDOOR_SENSOR on the detector.
both plays both outdoor topics from one MCAP on one timeline.
coda plays the prepared labeled XYZI pilot directly, with ground truth.
Starts only playback; start the adapter/detector and RViz separately.
Ctrl+C stops playback and removes its container. No download or build occurs.

Defaults:
  PP_IMAGE              pp-infer:jazzy-trt10 (same as start_ouster.sh bag)
  PP_OUSTER_CONTAINER   pointpillars-ouster-bag
  PP_ROSBAGS_DIR        <checkout>/../rosbags (primary recording root)
  PP_CODA_DIR           <checkout>/../CODa (prepared replay in replay/)
  POINT_CLOUD_TOPIC     /point_cloud (CODa direct XYZI output only)
  PP_OUSTER_FRESH_DIR   <checkout>/.recovery/rosbags/ouster_mosep_fresh_20261107/original
                       (historical MOSEP choices only)
  ROS_DOMAIN_ID         99
  RMW_IMPLEMENTATION    rmw_fastrtps_cpp
  OUSTER_POINT_CLOUD_TOPIC /ouster1/points (/ouster2/points for outside2)
  PP_BAG_QOS            reliable (or recorded to preserve recorded publisher QoS)
  PP_LARGE_CLOUD_SHM    1 for Fast DDS Ouster bags; 0 disables large-cloud SHM profile
  PP_BAG_READ_AHEAD     20 messages (bounds rosbag prefetch, not DDS histories)
  PP_BAG_RATE           0.5
  PP_BAG_LOOP           1 (set 0 to play once)
  PP_BAG_DELAY          3 seconds (0 starts without a delay)

Examples:
  sudo bash tools/start_ouster_bag.sh
  sudo bash tools/start_ouster_bag.sh ouster1
  sudo bash tools/start_ouster_bag.sh outside
  sudo bash tools/start_ouster_bag.sh outside2
  sudo bash tools/start_ouster_bag.sh both
  sudo bash tools/start_ouster_bag.sh coda
  sudo env PP_BAG_LOOP=0 PP_BAG_RATE=1 bash tools/start_ouster_bag.sh

Match the adapter's ROS domain, middleware and raw input topic. An existing
container is preserved; stop the intended old player before starting another.
EOF
    exit 0 ;;
esac
[[ $# -le 1 ]] || { echo 'Expected one recording choice at most; use --help.' >&2; exit 2; }
selection=${1:-raw01}
source_topic=/ouster1/points
filename=
storage_args=()
case "$selection" in
  raw01|ouster1|outside|outside2|both)
    data_root=${PP_ROSBAGS_DIR:-"$(dirname -- "$project_root")/rosbags"}
    bag="$data_root/$selection"
    case "$selection" in
      raw01) filename=ouster1_raw_01_0-001.mcap ;;
      ouster1) filename=ouster1_raw_02_0-001.mcap ;;
      outside|outside2|both)
        bag="$data_root/ouster_outside"
        filename=fip_20261126_184112_0.mcap
        if [[ $selection == outside2 ]]; then source_topic=/ouster2/points; fi
        if [[ $selection == both && -n ${OUSTER_POINT_CLOUD_TOPIC:-} ]]; then
          echo 'Unset OUSTER_POINT_CLOUD_TOPIC for both.' >&2; exit 2
        fi
        export OUSTER_POINT_CLOUD_TOPIC=${OUSTER_POINT_CLOUD_TOPIC:-$source_topic}
        ;;
    esac
    [[ -f "$bag/$filename" ]] || { echo "Missing primary MCAP: $bag/$filename" >&2; exit 1; }
    storage_args=(--storage mcap)
    ;;
  coda)
    data_root=${PP_CODA_DIR:-"$(dirname -- "$project_root")/CODa"}
    bag="$data_root/replay"
    [[ -f "$bag/metadata.yaml" ]] || {
      echo "Missing prepared CODa replay: $bag/metadata.yaml. See docs/CODA_INTEGRATION.md." >&2; exit 1;
    }
    source_topic=/point_cloud
    ;;
  dry|rain30|rain100)
    case "$selection" in
      dry) sequence=digitrans_40kmh_dry ;;
      rain30) sequence=digitrans_40kmh_30mmh ;;
      rain100) sequence=digitrans_40kmh_100mmh ;;
    esac
    data_root=${PP_OUSTER_FRESH_DIR:-"$project_root/.recovery/rosbags/ouster_mosep_fresh_20261107/original"}
    bag="$data_root/$sequence"
    [[ -f "$bag/metadata.yaml" ]] || { echo "Missing original bag: $bag/metadata.yaml" >&2; exit 1; }
    shopt -s nullglob
    files=("$bag"/*.mcap)
    [[ ${#files[@]} -gt 0 ]] || { echo "No MCAP source file in $bag" >&2; exit 1; }
    source_topic=/sensing/lidar/points
    ;;
  *) echo 'Choose raw01, ouster1, outside, outside2, both, coda, dry, rain30 or rain100; use --help.' >&2; exit 2 ;;
esac
pp_ouster_profile bag
bag=$(cd -- "$bag" && pwd)
[[ $bag != *,* ]] || { echo 'The bag path must not contain commas (Docker mount syntax).' >&2; exit 2; }
bag_qos=${PP_BAG_QOS:-reliable}
[[ $bag_qos == reliable || $bag_qos == recorded ]] || { echo 'PP_BAG_QOS must be reliable or recorded' >&2; exit 2; }
qos_args=()
qos_mount=()
if [[ $bag_qos == reliable ]]; then
  qos_file="$project_root/docker/bag_reliable_qos.yaml"
  [[ -f $qos_file && $qos_file != *,* ]] || { echo 'Missing or invalid path to docker/bag_reliable_qos.yaml' >&2; exit 1; }
  qos_mount=(--mount "type=bind,source=$qos_file,target=/bag-qos.yaml,readonly")
  qos_args=(--qos-profile-overrides-path /bag-qos.yaml --wait-for-all-acked 30000)
fi
read_ahead=${PP_BAG_READ_AHEAD:-20}
[[ $read_ahead =~ ^[1-9][0-9]{0,5}$ ]] || { echo 'PP_BAG_READ_AHEAD must be an integer from 1 to 999999.' >&2; exit 2; }
rate=${PP_BAG_RATE:-0.5}
delay=${PP_BAG_DELAY:-3}
loop=${PP_BAG_LOOP:-1}
domain=${ROS_DOMAIN_ID:-99}
topic=${OUSTER_POINT_CLOUD_TOPIC:-/ouster1/points}
if [[ $selection == coda ]]; then
  topic=${POINT_CLOUD_TOPIC:-/point_cloud}
  echo "CODa publishes stored XYZI directly; use start_ouster.sh coda (no reflectivity adapter)."
fi
[[ $rate =~ ^[0-9]+([.][0-9]+)?$ && ${rate//[.0]/} != '' ]] || {
  echo 'PP_BAG_RATE must be a positive decimal number.' >&2; exit 2;
}
[[ $delay =~ ^[0-9]+([.][0-9]+)?$ ]] || { echo 'PP_BAG_DELAY must be nonnegative.' >&2; exit 2; }
[[ $loop == 0 || $loop == 1 ]] || { echo 'PP_BAG_LOOP must be 0 or 1.' >&2; exit 2; }
[[ $domain =~ ^[0-9]{1,3}$ && $((10#$domain)) -le 232 ]] || { echo 'ROS_DOMAIN_ID must be 0..232.' >&2; exit 2; }
[[ $topic =~ ^/([a-zA-Z_][a-zA-Z0-9_]*)(/[a-zA-Z_][a-zA-Z0-9_]*)*$ ]] || {
  echo 'OUSTER_POINT_CLOUD_TOPIC must be an absolute ROS topic.' >&2; exit 2;
}
pp_ouster_transport_args "$([[ $selection == coda ]] && echo 0 || echo 1)"
image=$PP_IMAGE
container=${PP_OUSTER_CONTAINER:-pointpillars-ouster-bag}
command -v docker >/dev/null || { echo 'Docker is required.' >&2; exit 1; }
docker info >/dev/null
if docker container inspect "$container" >/dev/null 2>&1; then
  echo "Container '$container' already exists. Playback was not restarted. Stop the intended player first." >&2
  exit 1
fi
if ! docker image inspect "$image" >/dev/null 2>&1; then
  echo "Missing local image '$image'. Set PP_IMAGE to your saved ROS inference image." >&2
  exit 1
fi
# ROS accepts only positive values for --delay; omit it for zero.
delay_args=()
[[ -z ${delay//[.0]/} ]] || delay_args=(--delay "$delay")
loop_args=()
[[ $loop == 0 ]] || loop_args=(--loop)
remap_args=()
[[ $topic == "$source_topic" ]] || remap_args=(--remap "$source_topic:=$topic")
play_topics=("$source_topic")
if [[ $selection == both ]]; then
  play_topics+=(/ouster2/points)
  topic="${play_topics[*]}"
fi
[[ $selection != coda ]] || play_topics+=(/coda/ground_truth)
bag_uri=/bag
if [[ -n $filename ]]; then
  bag="$bag/$filename"
  bag_uri=/bag.mcap
fi
printf 'Ouster playback bag: %s\nOutput: %s; domain: %s; rate: %s; loop: %s. Ctrl+C stops playback.\n' \
  "$bag" "$topic" "$domain" "$rate" "$loop"
pp_run_container "${transport_args[@]}" --pull=never --rm --init --name "$container" \
  --label "pp_infer.demo=ouster-$selection" --network host --ipc host \
  -e "ROS_DOMAIN_ID=$domain" \
  -e "RMW_IMPLEMENTATION=${RMW_IMPLEMENTATION:-rmw_fastrtps_cpp}" \
  -e "FASTDDS_BUILTIN_TRANSPORTS=${FASTDDS_BUILTIN_TRANSPORTS:-DEFAULT}" \
  "${qos_mount[@]}" \
  --mount "type=bind,source=$bag,target=$bag_uri,readonly" \
  "$image" ros2 bag play "$bag_uri" "${storage_args[@]}" --topics "${play_topics[@]}" \
  --read-ahead-queue-size "$read_ahead" --rate "$rate" "${loop_args[@]}" "${delay_args[@]}" --disable-keyboard-controls \
  "${qos_args[@]}" "${remap_args[@]}"
