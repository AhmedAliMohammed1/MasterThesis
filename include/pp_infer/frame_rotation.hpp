#pragma once
#include "postprocess.h"
#include <stdexcept>
#include <string>
#include <vector>

namespace pp_infer {
enum class InputFrameRotation { none, yaw_180 };
inline InputFrameRotation parse_input_frame_rotation(const std::string& value) {
  if (value == "none") return InputFrameRotation::none;
  if (value == "yaw_180") return InputFrameRotation::yaw_180;
  throw std::invalid_argument("input_frame_rotation must be none or yaw_180");
}
inline const char* input_frame_rotation_name(InputFrameRotation value) {
  return value == InputFrameRotation::yaw_180 ? "yaw_180" : "none";
}
// Exact half-turn about the LiDAR origin, not an XY swap or a Z translation.
// The caller owns packed storage; original PointCloud2 data remains unchanged.
inline void rotate_input_xyzi(std::vector<float>& points, InputFrameRotation mode) {
  if (points.size() % 4) throw std::invalid_argument("Require packed XYZI rows");
  if (mode == InputFrameRotation::none) return;
  for (std::size_t i = 0; i < points.size(); i += 4) {
    points[i] = -points[i]; points[i+1] = -points[i+1];
  }
}
// Output stays in the original cloud frame. Use the same per-frame snapshot as
// input packing even when a parameter update occurs during GPU execution.
inline void undo_input_rotation(std::vector<Bndbox>& boxes, InputFrameRotation mode) {
  if (mode == InputFrameRotation::none) return;
  constexpr float pi = 3.14159265358979323846F;
  for (auto& box : boxes) {
    box.x = -box.x; box.y = -box.y; box.rt -= pi;
  }
}
}  // namespace pp_infer
