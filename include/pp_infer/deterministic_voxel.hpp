#pragma once
#include <cstddef>
#include <cstdint>
#include <memory>

namespace nvinfer1 { class IRuntime; }
namespace pp_infer {
// TensorRT 10 VoxelGeneratorPlugin v1's 64-byte serialization contract.
// Supported: batch one, FLOAT32 XYZI, 32 points/pillar, ten output features.
struct VoxelConfig {
  std::int32_t max_voxels, max_points, features;
  float xmin, xmax, ymin, ymax, zmin, zmax, sx, sy, sz;
  std::int32_t point_features, gx, gy, gz;
};
static_assert(sizeof(VoxelConfig) == 64, "Unexpected voxel serialization layout");
bool valid_voxel_config(const VoxelConfig&) noexcept;
// Own this until its runtime and engines have been destroyed. Registration is
// runtime-local; NVIDIA's global plugin registry and engine bytes stay intact.
class DeterministicVoxelRegistration {
 public:
  explicit DeterministicVoxelRegistration(nvinfer1::IRuntime&);
  ~DeterministicVoxelRegistration();
  DeterministicVoxelRegistration(const DeterministicVoxelRegistration&) = delete;
  std::size_t deserializations() const noexcept;
 private:
  struct Impl;
  std::unique_ptr<Impl> impl_;
};
}  // namespace pp_infer
