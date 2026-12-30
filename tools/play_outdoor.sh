#!/usr/bin/env bash
# Replay only the selected outdoor sensor with the detector's Fast DDS profile.
set -euo pipefail
project_root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
source "$project_root/tools/ouster_profile.sh"
source "$project_root/tools/docker_foreground.sh"
case "${1:-}" in
  1|2) sensor=$1; shift ;;
  *) echo "Usage: bash tools/play_outdoor.sh 1|2 [ros2 bag play options]" >&2; exit 2 ;;
esac
export OUSTER_POINT_CLOUD_TOPIC=${OUSTER_POINT_CLOUD_TOPIC:-/ouster$sensor/points}
pp_ouster_profile bag
pp_ouster_transport_args 1
bag="${PP_ROSBAGS_DIR:-$(dirname -- "$project_root")/rosbags}/ouster_outside/fip_20261126_184112_0.mcap"
[[ -f $bag && $bag != *,* ]] || { echo "Missing or invalid outdoor MCAP path: $bag" >&2; exit 1; }
source_topic=/ouster$sensor/points
remap=()
if [[ $source_topic != "$OUSTER_POINT_CLOUD_TOPIC" ]]; then
  remap=(--remap "$source_topic:=$OUSTER_POINT_CLOUD_TOPIC")
fi
pp_run_container "${transport_args[@]}" --pull=never --rm --init --network host --ipc host \
  -e "ROS_DOMAIN_ID=$ROS_DOMAIN_ID" -e "RMW_IMPLEMENTATION=$RMW_IMPLEMENTATION" \
  --mount "type=bind,source=$bag,target=/bag.mcap,readonly" \
  --mount "type=bind,source=$project_root/docker/bag_reliable_qos.yaml,target=/qos.yaml,readonly" \
  "$PP_IMAGE" ros2 bag play -i /bag.mcap mcap --topics "$source_topic" \
  --read-ahead-queue-size 20 --rate "${PP_BAG_RATE:-0.5}" --delay 2 \
  --qos-profile-overrides-path /qos.yaml --disable-keyboard-controls "${remap[@]}" "$@"
