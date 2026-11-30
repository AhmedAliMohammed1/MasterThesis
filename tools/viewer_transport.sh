#!/usr/bin/env bash
# Source from the desktop viewer; no Docker, ROS or sysctl mutations.
pp_configure_viewer_transport() {
  local viewer_udp_default viewer_udp_buffer
  # Large XYZI clouds exceed the default Linux UDP receive buffer. Keep host
  # users on UDP to avoid root/container SHM ownership conflicts, but enlarge
  # per-socket buffers; never change host-wide sysctls here.
  viewer_udp_default=0
  if [[ ${viewer_profile:-} == bag && ${RMW_IMPLEMENTATION:-} == rmw_fastrtps_cpp ]]; then
    viewer_udp_default=1
  fi
  viewer_udp_buffer=${PP_VIEWER_UDP_BUFFER:-$viewer_udp_default}
  [[ $viewer_udp_buffer == 0 || $viewer_udp_buffer == 1 ]] || { echo 'PP_VIEWER_UDP_BUFFER must be 0 or 1.' >&2; return 2; }
  if [[ $viewer_udp_buffer == 1 && -z ${FASTRTPS_DEFAULT_PROFILES_FILE:-} && -z ${FASTDDS_DEFAULT_PROFILES_FILE:-} ]]; then
    export FASTRTPS_DEFAULT_PROFILES_FILE="$project_dir/docker/fastdds_viewer_udp.xml"
    [[ -f $FASTRTPS_DEFAULT_PROFILES_FILE ]] || { echo 'Missing buffered viewer transport profile.' >&2; return 1; }
  fi
}
