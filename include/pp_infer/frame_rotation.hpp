#pragma once
#include "postprocess.h"
#include <stdexcept>
#include <cmath>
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
inline void validate_input_z_offset(double value) {
  if (!std::isfinite(value) || std::abs(value) > 5.0)
    throw std::invalid_argument("input_z_offset_m must be finite and within [-5,5] metres");
}
// Optional half-turn and explicit experimental Z translation of packed input.
// The caller owns packed storage; original PointCloud2 data remains unchanged.
inline void rotate_input_xyzi(std::vector<float>& points, InputFrameRotation mode, float z_offset = 0.F) {
  validate_input_z_offset(z_offset);
  if (points.size() % 4) throw std::invalid_argument("Require packed XYZI rows");
  if (mode == InputFrameRotation::none && z_offset == 0.F) return;
  for (std::size_t i = 0; i < points.size(); i += 4) {
    if (mode == InputFrameRotation::yaw_180) { points[i] = -points[i]; points[i+1] = -points[i+1]; }
    if (z_offset != 0.F) points[i+2] += z_offset;
  }
}
// Output stays in the original cloud frame. Use the same per-frame snapshot as
// input packing even when a parameter update occurs during GPU execution.
// The independent Z translation is also inverted; this is not box grounding.
inline void undo_input_rotation(std::vector<Bndbox>& boxes, InputFrameRotation mode, float z_offset = 0.F) {
  validate_input_z_offset(z_offset);
  if (mode == InputFrameRotation::none && z_offset == 0.F) return;
  constexpr float pi = 3.14159265358979323846F;
  for (auto& box : boxes) {
    if (mode == InputFrameRotation::yaw_180) { box.x = -box.x; box.y = -box.y; box.rt -= pi; }
    if (z_offset != 0.F) box.z -= z_offset;
  }
}
}  // namespace pp_infer
