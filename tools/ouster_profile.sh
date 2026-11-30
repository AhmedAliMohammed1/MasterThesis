#!/usr/bin/env bash
# Shared defaults; preserve explicit overrides in either launcher.
pp_ouster_profile() {
  case "$1" in
    bag)
      export ROS_DOMAIN_ID=${ROS_DOMAIN_ID:-99}
      export RMW_IMPLEMENTATION=${RMW_IMPLEMENTATION:-rmw_fastrtps_cpp}
      export OUSTER_POINT_CLOUD_TOPIC=${OUSTER_POINT_CLOUD_TOPIC:-/ouster1/points}
      ;;
    live)
      export ROS_DOMAIN_ID=${ROS_DOMAIN_ID:-0}
      export RMW_IMPLEMENTATION=${RMW_IMPLEMENTATION:-rmw_zenoh_cpp}
      export OUSTER_POINT_CLOUD_TOPIC=${OUSTER_POINT_CLOUD_TOPIC:-/ouster1/points}
      ;;
    *) echo 'Ouster profile must be bag or live.' >&2; return 2 ;;
  esac
  export PP_IMAGE=${PP_IMAGE:-pp-infer:jazzy-trt10}
}

# Large recorded clouds need a segment bigger than a whole raw scan. Keep the
# profile optional for remote/legacy systems and other middleware.
pp_ouster_transport_args() {
  local default_enabled=$1 transport_file
  transport_args=()
  [[ ${RMW_IMPLEMENTATION:-} == rmw_fastrtps_cpp ]] || default_enabled=0
  local enabled=${PP_LARGE_CLOUD_SHM:-$default_enabled}
  [[ $enabled == 0 || $enabled == 1 ]] || { echo 'PP_LARGE_CLOUD_SHM must be 0 or 1.' >&2; return 2; }
  if [[ $enabled == 1 ]]; then
    [[ ${RMW_IMPLEMENTATION:-} == rmw_fastrtps_cpp ]] || { echo 'PP_LARGE_CLOUD_SHM requires rmw_fastrtps_cpp.' >&2; return 2; }
    transport_file="$project_root/docker/fastdds_large_cloud.xml"
    [[ -f $transport_file && $transport_file != *,* ]] || { echo 'Missing or invalid large-cloud transport profile' >&2; return 1; }
    transport_args=(--mount "type=bind,source=$transport_file,target=/pp-fastdds.xml,readonly"
      -e FASTRTPS_DEFAULT_PROFILES_FILE=/pp-fastdds.xml)
  fi
}
