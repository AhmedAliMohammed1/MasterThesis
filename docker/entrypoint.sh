#!/usr/bin/env bash
set -euo pipefail
# ROS-generated setup scripts expect some variables to be unset.
set +u
source /opt/ros/jazzy/setup.bash
source /workspace/install/setup.bash
set -u
if [[ ${1:-} != run ]]; then exec "$@"; fi
shift
mode=${PP_PROCESSING_MODE:-all_frames}
[[ $mode == latest || $mode == all_frames ]] || { echo 'PP_PROCESSING_MODE must be latest or all_frames' >&2; exit 2; }
voxel_mode=${PP_VOXELIZATION_MODE:-deterministic}
[[ $voxel_mode == deterministic || $voxel_mode == nvidia ]] || { echo 'PP_VOXELIZATION_MODE must be deterministic or nvidia' >&2; exit 2; }
default_z=1.325
case "${PP_OUTDOOR_SENSOR:-}" in
  '') ;;
  1) default_z=1.6012578146315946; normal='[0.10239126311556163,-0.007637242368427667,0.9947148846612308]' ;;
  2) default_z=1.5948856710268857; normal='[0.26847801496377655,0.006800146382276771,0.9632618094216596]' ;;
  *) echo 'Invalid outdoor sensor.' >&2; exit 2 ;;
esac
z_offset=${PP_INPUT_Z_OFFSET_M:-$default_z}
[[ $z_offset =~ ^-?([0-4]([.][0-9]+)?|5([.]0+)?|[.][0-9]+)$ ]] || { echo "PP_INPUT_Z_OFFSET_M must be numeric within [-5,5] metres" >&2; exit 2; }
[[ $z_offset == *.* ]] || z_offset="$z_offset.0"
rotation=${PP_INPUT_FRAME_ROTATION:-none}
[[ $rotation == none || $rotation == yaw_180 ]] || { echo "PP_INPUT_FRAME_ROTATION must be none or yaw_180" >&2; exit 2; }
mkdir -p /var/lib/pp_infer
model=/opt/models/pointpillars.onnx
model_hash=$(sha256sum "$model" | cut -d' ' -f1)
# Remap the chosen visible GPU to CUDA device 0 for every process.
export CUDA_VISIBLE_DEVICES="${PP_GPU_INDEX:-${CUDA_VISIBLE_DEVICES:-0}}"
gpu_identity=$(/workspace/install/pp_infer/lib/pp_infer/pp_device_info)
printf '%s\n' "$gpu_identity"
# The installed NVIDIA driver version is host-wide; do not assume NVML GPU 0
# corresponds to CUDA's selected visible device.
driver_identity=$(nvidia-smi --query-gpu=driver_version --format=csv,noheader | sort -u)
workspace_mib="${PP_WORKSPACE_MIB:-512}"
[[ "$workspace_mib" =~ ^[1-9][0-9]*$ ]] || { echo "PP_WORKSPACE_MIB must be a positive integer" >&2; exit 2; }
recipe="TensorRT-10.16.1.11-fp32-noTF32-batch1-workspace=$workspace_mib"
cache_key=$(printf '%s\n' "$model_hash" "$gpu_identity" "$driver_identity" "$recipe" | sha256sum | cut -d' ' -f1)
engine="/var/lib/pp_infer/$cache_key.engine"
# Serializes engine creation when containers share the same cache volume.
exec 9>"$engine.lock"
flock 9
if [[ ! -s "$engine" ]]; then
  pending="$engine.pending.$$"
  builder_pid=''
  cleanup_builder() {
    if [[ -n $builder_pid ]]; then
      kill -TERM "$builder_pid" 2>/dev/null || true
      wait "$builder_pid" 2>/dev/null || true
    fi
    rm -f -- "$pending"
  }
  trap cleanup_builder EXIT
  trap 'exit 130' INT
  trap 'exit 143' TERM
  trtexec --onnx="$model" --minShapes=points:1x204800x4,num_points:1 \
    --optShapes=points:1x204800x4,num_points:1 --maxShapes=points:1x204800x4,num_points:1 \
    --saveEngine="$pending" --device=0 --memPoolSize="workspace:$workspace_mib" --noTF32 --skipInference &
  builder_pid=$!
  wait "$builder_pid"
  builder_pid=''
  mv "$pending" "$engine"
  trap - EXIT INT TERM
fi
flock -u 9
exec 9>&-
threshold_args=()
if [[ -n ${PP_OUTDOOR_SENSOR:-} ]]; then
  threshold_args+=(-p "ground_normal:=$normal" -p "expected_input_frame:=ouster${PP_OUTDOOR_SENSOR}_lidar")
fi
if [[ -n ${PP_CLASS_THRESHOLDS:-} ]]; then
  threshold_args+=(-p "class_confidence_thresholds:=$PP_CLASS_THRESHOLDS")
elif [[ -n ${PP_CONFIDENCE_THRESHOLD:-} ]]; then
  threshold_args+=(-p "confidence_threshold:=$PP_CONFIDENCE_THRESHOLD")
fi
exec /workspace/install/pp_infer/lib/pp_infer/pp_infer --ros-args --params-file /opt/pp_infer/node.yaml \
  -p "input_z_offset_m:=$z_offset" -p "input_frame_rotation:=$rotation" -p "processing_mode:=$mode" -p "voxelization_mode:=$voxel_mode" -p "engine_path:=$engine" -r "__node:=pointpillars" \
  "${threshold_args[@]}" \
  -r "/point_cloud:=${POINT_CLOUD_TOPIC:-/point_cloud}" -r "bbox:=${DETECTIONS_TOPIC:-/bbox}" "$@"
