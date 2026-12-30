#!/usr/bin/env bash
# Start the saved detector image with the live Ouster adapter in one container.
set -euo pipefail
project_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
source "$project_root/tools/docker_foreground.sh"
source "$project_root/tools/ouster_profile.sh"
case "${1:-}" in
  -h|--help)
    cat <<'EOF'
Usage: sudo bash tools/start_ouster.sh [bag|live] [1|2|both] [reflectivity|signal]
       sudo bash tools/start_ouster.sh coda
Numbered bag selections use the Nov 26 outdoor calibration. Live uses general settings.
Dual outputs: /ouster{1,2}/point_cloud, /ouster{1,2}/bbox and /ouster{1,2}/bbox/synced.
PP_SYNC_MS=10 sets dual pairing tolerance (integer 0..100).
PP_OUSTER1_TOPIC and PP_OUSTER2_TOPIC override dual inputs.
PP_OUSTER1_Z_M and PP_OUSTER2_Z_M override dual sensor heights.

Starts the Ouster adapter and detector together using the saved image. The Ouster
driver must already be running. Ctrl+C stops both; the engine cache is retained.
No build, image pull, package installation, or driver configuration is performed.
For the downloaded bag: start_ouster.sh bag, then start_ouster_bag.sh.
CODa: start_ouster.sh coda runs only the detector on stored XYZI (no adapter).
Bag mode shares the player's Fast DDS, domain 99 and /ouster1/points.
Primary recordings: start_ouster_bag.sh raw01 (default) or ouster1.

Defaults:
  OUSTER_POINT_CLOUD_TOPIC     /ouster1/points (raw sensor input)
  POINT_CLOUD_TOPIC            /point_cloud (adapted detector input)
  PP_OUSTER_INPUT_HISTORY     keep_last live; keep_all bag (subject to middleware resource limits)
  PP_OUSTER_OUTPUT_HISTORY    keep_last live; keep_all bag
  PP_OUSTER_INPUT_RELIABILITY  best_effort live; reliable bag
  PP_OUSTER_INPUT_QUEUE_DEPTH  5 live; 10 bag (1..100)
  PP_OUSTER_INTENSITY_SOURCE   reflectivity (overridden by positional choice)
  PP_OUSTER_INTENSITY_DIVISOR  255.0 for reflectivity, 65535.0 for signal
  PP_LARGE_CLOUD_SHM    1 for Fast DDS bag mode; 0 disables large-cloud SHM profile
  PP_OUSTER_INTENSITY_CLIP_MAX 0.0 (disabled); use 1.0 with divisor 100 for clipped reflectivity
  RMW_IMPLEMENTATION          rmw_zenoh_cpp (match your Ouster drivers)
  ROS_DOMAIN_ID               0
  PP_IMAGE                   pp-infer:jazzy-trt10 (must include ouster_adapter)
  PP_CONTAINER_NAME           pointpillars
  PP_ENGINE_VOLUME            pp-engines
  DETECTIONS_TOPIC            /bbox
  PP_OUTDOOR_SENSOR           1 or 2 for the Nov 26 outdoor rig only (off by default)
                              Enables leveling and [0.60,0.50,0.50] class gates.
  PP_CLASS_THRESHOLDS         Optional ROS double array [vehicle,pedestrian,cyclist]
  PP_CONFIDENCE_THRESHOLD     0.5
  PP_INPUT_Z_OFFSET_M  1.325 (default); experimental input Z shift, inverse mapped boxes
  PP_INPUT_FRAME_ROTATION none (default) or yaw_180; dynamically adjustable via ROS parameter
  PP_VOXELIZATION_MODE  deterministic (default) or nvidia for comparison
  PP_PROCESSING_MODE          all_frames (set latest for responsive live viewing)
  PP_GPU_INDEX                0
  PP_WORKSPACE_MIB            512

Examples:
  sudo bash tools/start_ouster.sh bag both
  sudo bash tools/start_ouster.sh live both
  sudo bash tools/start_ouster.sh
  sudo bash tools/start_ouster.sh signal
  sudo env OUSTER_POINT_CLOUD_TOPIC=/ouster2/points bash tools/start_ouster.sh
  sudo env RMW_IMPLEMENTATION=rmw_fastrtps_cpp bash tools/start_ouster.sh

This launcher explicitly converts the selected channel. It does not automatically
pass through an existing intensity field, fuse sensors, or choose the best feature.
The intensity divisor must be a positive decimal number; conversion is experimental.
EOF
    exit 0 ;;
esac
outdoor_z1=1.6012578146315946
outdoor_z2=1.5948856710268857
profile=live
selection=
case ${1:-} in
  live|bag)
    profile=$1; shift
    case ${1:-} in 1|2|both) selection=$1; shift ;; esac
    [[ ${1:-} != coda ]] || { echo "Use coda on its own." >&2; exit 2; }
    ;;
esac
sensor=${PP_OUTDOOR_SENSOR:-}
dual_args=()
if [[ $selection == both ]]; then
  if [[ -n $sensor || -n ${OUSTER_POINT_CLOUD_TOPIC:-} || -n ${POINT_CLOUD_TOPIC:-} || -n ${DETECTIONS_TOPIC:-} ]]; then
    echo 'Dual mode requires separate inputs. Unset single-sensor topic and outdoor overrides.' >&2; exit 2
  fi
  sync_ms=${PP_SYNC_MS:-10}
  [[ $sync_ms =~ ^(0|[1-9][0-9]?|100)$ ]] || { echo 'PP_SYNC_MS must be 0..100.' >&2; exit 2; }
  first=${PP_OUSTER1_TOPIC:-/ouster1/points}
  second=${PP_OUSTER2_TOPIC:-/ouster2/points}
  [[ $first != "$second" ]] || { echo 'Dual input topics must differ.' >&2; exit 2; }
  for input in "$first" "$second"; do
    [[ $input =~ ^/([a-zA-Z_][a-zA-Z0-9_]*)(/[a-zA-Z_][a-zA-Z0-9_]*)*$ && ! $input =~ ^/ouster[12]/(point_cloud|bbox)(/|$) ]] || {
      echo "Invalid dual input: $input" >&2; exit 2; }
  done
  if [[ $profile == bag ]]; then
    first_z=$outdoor_z1; second_z=$outdoor_z2
    if [[ -z ${PP_CONFIDENCE_THRESHOLD:-} ]]; then PP_CLASS_THRESHOLDS=${PP_CLASS_THRESHOLDS:-'[0.60,0.50,0.50]'}; fi
  else
    first_z=1.325; second_z=1.325
    PP_PROCESSING_MODE=${PP_PROCESSING_MODE:-latest}
  fi
  first_z=${PP_OUSTER1_Z_M:-${PP_INPUT_Z_OFFSET_M:-$first_z}}
  second_z=${PP_OUSTER2_Z_M:-${PP_INPUT_Z_OFFSET_M:-$second_z}}
  for z in "$first_z" "$second_z"; do
    [[ $z =~ ^-?([0-4]([.][0-9]+)?|5([.]0+)?|[.][0-9]+)$ ]] || { echo "Invalid dual height: $z" >&2; exit 2; }
  done
  dual_args=(-e "PP_DUAL=$profile" -e "PP_SYNC_MS=$sync_ms"
    -e "PP_OUSTER1_TOPIC=$first" -e "PP_OUSTER2_TOPIC=$second"
    -e "PP_OUSTER1_Z_M=$first_z" -e "PP_OUSTER2_Z_M=$second_z"
    --mount "type=bind,source=$project_root/docker/sync_detections.py,target=/sync_detections.py,readonly")
elif [[ -n $selection ]]; then
  [[ -z $sensor || $sensor == "$selection" ]] || { echo 'Conflicting sensor selections.' >&2; exit 2; }
  export OUSTER_POINT_CLOUD_TOPIC=${OUSTER_POINT_CLOUD_TOPIC:-/ouster$selection/points}
  if [[ $profile == bag ]]; then sensor=$selection; fi
fi
gates=${PP_CLASS_THRESHOLDS:-}
if [[ -n $sensor ]]; then
  case "$sensor" in
    1) height=$outdoor_z1 ;;
    2) height=$outdoor_z2 ;;
    *) echo 'PP_OUTDOOR_SENSOR must be 1 or 2.' >&2; exit 2 ;;
  esac
  export OUSTER_POINT_CLOUD_TOPIC=${OUSTER_POINT_CLOUD_TOPIC:-/ouster$sensor/points}
  PP_INPUT_Z_OFFSET_M=${PP_INPUT_Z_OFFSET_M:-$height}
  if [[ -z ${PP_CONFIDENCE_THRESHOLD:-} ]]; then gates=${gates:-'[0.60,0.50,0.50]'}; fi
fi
if [[ -n $gates && -n ${PP_CONFIDENCE_THRESHOLD:-} ]]; then
  echo 'Choose either class thresholds or a global confidence threshold.' >&2; exit 2
fi
if [[ ${1:-} == coda ]]; then
  [[ -z $sensor && -z $gates ]] || { echo 'Ouster settings cannot be used with CODa.' >&2; exit 2; }
  shift
  [[ $# -eq 0 ]] || { echo "CODa takes no channel argument; stored intensity is preserved." >&2; exit 2; }
  pp_ouster_profile bag
  exec bash "$project_root/tools/start.sh"
fi
pp_ouster_profile "$profile"
if [[ $profile == bag ]]; then default_reliability=reliable; default_depth=10; default_history=keep_all
else default_reliability=best_effort; default_depth=5; default_history=keep_last; fi
input_history=${PP_OUSTER_INPUT_HISTORY:-$default_history}
[[ $input_history == keep_all || $input_history == keep_last ]] || { echo 'PP_OUSTER_INPUT_HISTORY must be keep_all or keep_last' >&2; exit 2; }
output_history=${PP_OUSTER_OUTPUT_HISTORY:-$default_history}
[[ $output_history == keep_all || $output_history == keep_last ]] || { echo 'PP_OUSTER_OUTPUT_HISTORY must be keep_all or keep_last' >&2; exit 2; }
reliability=${PP_OUSTER_INPUT_RELIABILITY:-$default_reliability}
input_depth=${PP_OUSTER_INPUT_QUEUE_DEPTH:-$default_depth}
[[ $reliability == reliable || $reliability == best_effort ]] || { echo 'PP_OUSTER_INPUT_RELIABILITY must be reliable or best_effort' >&2; exit 2; }
[[ $input_depth =~ ^[1-9][0-9]?$|^100$ ]] || { echo 'PP_OUSTER_INPUT_QUEUE_DEPTH must be 1..100' >&2; exit 2; }
[[ $# -le 1 ]] || { echo 'Use --help; expected at most one source choice.' >&2; exit 2; }
source_channel=${1:-${PP_OUSTER_INTENSITY_SOURCE:-reflectivity}}
case "$source_channel" in
  reflectivity) default_divisor=255.0 ;;
  signal) default_divisor=65535.0 ;;
  *) echo 'Choose reflectivity or signal; use --help.' >&2; exit 2 ;;
esac
divisor=${PP_OUSTER_INTENSITY_DIVISOR:-$default_divisor}
[[ $divisor =~ ^[0-9]+([.][0-9]+)?$ && ${divisor//[.0]/} != '' ]] || {
  echo 'PP_OUSTER_INTENSITY_DIVISOR must be a positive decimal number.' >&2; exit 2;
}
[[ $divisor == *.* ]] || divisor+=.0
clip_max=${PP_OUSTER_INTENSITY_CLIP_MAX:-0.0}
[[ $clip_max =~ ^[0-9]+([.][0-9]+)?$ ]] || {
  echo 'PP_OUSTER_INTENSITY_CLIP_MAX must be nonnegative (0 disables clipping).' >&2; exit 2;
}
[[ $clip_max == *.* ]] || clip_max+=.0
raw_topic=${OUSTER_POINT_CLOUD_TOPIC:-/ouster1/points}
adapted_topic=${POINT_CLOUD_TOPIC:-/point_cloud}
for topic in "$raw_topic" "$adapted_topic" "${DETECTIONS_TOPIC:-/bbox}"; do
  [[ $topic =~ ^/([a-zA-Z_][a-zA-Z0-9_]*)(/[a-zA-Z_][a-zA-Z0-9_]*)*$ ]] || {
    echo "Invalid absolute ROS topic: $topic" >&2; exit 2;
  }
done
[[ $raw_topic != "$adapted_topic" ]] || { echo 'Raw and adapted topics must differ.' >&2; exit 2; }
domain=${ROS_DOMAIN_ID:-0}
[[ $domain =~ ^[0-9]{1,3}$ && $((10#$domain)) -le 232 ]] || {
  echo 'ROS_DOMAIN_ID must be 0..232.' >&2; exit 2;
}
z_offset=${PP_INPUT_Z_OFFSET_M:-1.325}
[[ $z_offset =~ ^-?([0-4]([.][0-9]+)?|5([.]0+)?|[.][0-9]+)$ ]] || { echo "PP_INPUT_Z_OFFSET_M must be numeric within [-5,5] metres" >&2; exit 2; }
[[ $z_offset == *.* ]] || z_offset="$z_offset.0"
rotation=${PP_INPUT_FRAME_ROTATION:-none}
[[ $rotation == none || $rotation == yaw_180 ]] || { echo "PP_INPUT_FRAME_ROTATION must be none or yaw_180" >&2; exit 2; }
voxel_mode=${PP_VOXELIZATION_MODE:-deterministic}
[[ $voxel_mode == deterministic || $voxel_mode == nvidia ]] || { echo "PP_VOXELIZATION_MODE must be deterministic or nvidia" >&2; exit 2; }
mode=${PP_PROCESSING_MODE:-all_frames}
[[ $mode == latest || $mode == all_frames ]] || { echo 'PP_PROCESSING_MODE must be latest or all_frames' >&2; exit 2; }
pp_ouster_transport_args "$([[ $profile == bag ]] && echo 1 || echo 0)"
image=${PP_IMAGE:-pp-infer:jazzy-trt10}
container=${PP_CONTAINER_NAME:-pointpillars}
volume=${PP_ENGINE_VOLUME:-pp-engines}
supervisor="$project_root/docker/ouster_stack.sh"
[[ -f $supervisor && $supervisor != *,* ]] || {
  echo 'The checkout must contain docker/ouster_stack.sh and its path must not contain commas.' >&2; exit 2;
}
command -v docker >/dev/null || { echo 'Install Docker and NVIDIA Container Toolkit first.' >&2; exit 1; }
docker info >/dev/null
if docker container inspect "$container" >/dev/null 2>&1; then
  echo "Container '$container' already exists. Stop/remove the intended instance or set PP_CONTAINER_NAME." >&2
  exit 1
fi
if ! docker image inspect "$image" >/dev/null 2>&1; then
  echo "Local image '$image' is missing. Build the updated image first with tools/deploy.sh." >&2
  exit 1
fi
if ! docker run --pull=never --rm --network none --entrypoint /usr/bin/test "$image" \
    -x /workspace/install/pp_infer/lib/pp_infer/ouster_adapter; then
  echo "Image '$image' lacks the Ouster adapter, or its preflight container failed." >&2
  echo 'Rebuild the current checkout with tools/deploy.sh (PP_BUILD_ONLY=1 builds without starting).' >&2
  exit 1
fi
if [[ -n $sensor || -n $gates || ( $profile == bag && $selection == both ) ]]; then
  docker run --pull=never --rm --network none --entrypoint /usr/bin/grep "$image" \
    -q class_confidence_thresholds /entrypoint.sh || {
      echo 'Rebuild the detector image before using leveling or class thresholds.' >&2; exit 1;
    }
  if [[ $selection != both ]]; then echo "Outdoor sensor: ${sensor:-off}, Z offset: $z_offset, class gates: ${gates:-global}"; fi
fi
if [[ $selection == both ]]; then
  echo "Dual inputs: $first and $second. Z offsets: $first_z and $second_z. Detection pairing tolerance: $sync_ms ms."
else
  printf 'Ouster pipeline: %s -> [%s / %s] -> %s -> %s\n' \
    "$raw_topic" "$source_channel" "$divisor" "$adapted_topic" "${DETECTIONS_TOPIC:-/bbox}"
fi
printf 'Intensity cap: %s (0 disables clipping).\n' "$clip_max"
echo 'Starting adapter and detector. Ctrl+C stops both. The Ouster driver must already be running.'
printf 'Profile: %s; domain: %s; middleware: %s\n' "$profile" "$domain" "$RMW_IMPLEMENTATION"
if [[ $profile == live ]]; then
  echo 'For the downloaded ROS bag use: sudo bash tools/start_ouster.sh bag'
fi
pp_run_container "${transport_args[@]}" "${dual_args[@]}" --pull=never --rm --init --stop-timeout 10 --name "$container" \
  --gpus all --network host --ipc host \
  --mount "type=bind,source=$supervisor,target=/ouster-stack.sh,readonly" \
  -e "ROS_DOMAIN_ID=$domain" \
  -e "RMW_IMPLEMENTATION=${RMW_IMPLEMENTATION:-rmw_zenoh_cpp}" \
  -e "OUSTER_POINT_CLOUD_TOPIC=$raw_topic" \
  -e "POINT_CLOUD_TOPIC=$adapted_topic" \
  -e "PP_OUSTER_INPUT_HISTORY=$input_history" \
  -e "PP_OUSTER_OUTPUT_HISTORY=$output_history" \
  -e "PP_OUSTER_INPUT_RELIABILITY=$reliability" \
  -e "PP_OUSTER_INPUT_QUEUE_DEPTH=$input_depth" \
  -e "PP_OUSTER_INTENSITY_SOURCE=$source_channel" \
  -e "PP_OUSTER_INTENSITY_DIVISOR=$divisor" \
  -e "PP_OUSTER_INTENSITY_CLIP_MAX=$clip_max" \
  -e "DETECTIONS_TOPIC=${DETECTIONS_TOPIC:-/bbox}" \
  -e "PP_OUTDOOR_SENSOR=$sensor" \
  -e "PP_CLASS_THRESHOLDS=$gates" \
  -e "PP_INPUT_Z_OFFSET_M=$z_offset" \
  -e "PP_INPUT_FRAME_ROTATION=$rotation" \
  -e "PP_VOXELIZATION_MODE=${PP_VOXELIZATION_MODE:-deterministic}" \
  -e "PP_CONFIDENCE_THRESHOLD=${PP_CONFIDENCE_THRESHOLD:-0.5}" \
  -e "PP_PROCESSING_MODE=$mode" \
  -e "PP_GPU_INDEX=${PP_GPU_INDEX:-0}" \
  -e "PP_WORKSPACE_MIB=${PP_WORKSPACE_MIB:-512}" \
  -v "$volume:/var/lib/pp_infer" "$image" bash /ouster-stack.sh
