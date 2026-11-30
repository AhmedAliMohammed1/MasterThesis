#pragma once
#include "pp_infer/deterministic_voxel.hpp"
#include <cuda_runtime_api.h>
namespace pp_infer {
std::size_t deterministic_voxel_workspace(int capacity, const VoxelConfig&) noexcept;
cudaError_t deterministic_voxel_enqueue(const float* points, const int* count,
    float* features, int* coords, int* pillars, void* workspace,
    int capacity, const VoxelConfig&, cudaStream_t) noexcept;
}
