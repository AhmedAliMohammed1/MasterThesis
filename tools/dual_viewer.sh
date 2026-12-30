# Keep each cloud and its boxes in their own sensor frame until calibrated TF exists.
pp_dual_viewer() (
  local config=$1 dir n frame_var pid status=0
  shift
  dir=$(mktemp -d)
  pids=()
  cleanup() {
    trap - EXIT INT TERM
    for pid in "${pids[@]}"; do kill -TERM "$pid" 2>/dev/null || true; done
    wait || true
    rm -f -- "$dir/1.rviz" "$dir/2.rviz"
    rmdir "$dir"
  }
  trap cleanup EXIT
  trap 'exit 130' INT
  trap 'exit 143' TERM
  for n in 1 2; do
    frame_var=PP_OUSTER${n}_FRAME
    sed -e "s|Value: /point_cloud$|Value: /ouster$n/point_cloud|" \
        -e "s|Value: /bbox|Value: /ouster$n/bbox|" \
        -e "s|^  X: .*|  X: $((60 + (n-1)*680))|" \
        -e 's/^  Width: .*/  Width: 680/' "$config" >"$dir/$n.rviz"
    rviz2 -d "$dir/$n.rviz" -f "${!frame_var:-ouster${n}_lidar}" "$@" &
    pids+=("$!")
  done
  wait -n "${pids[@]}" || status=$?
  exit "$status"
)
