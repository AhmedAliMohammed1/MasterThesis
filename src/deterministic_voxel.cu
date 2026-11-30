#include "deterministic_voxel_kernels.hpp"
#include <cub/device/device_radix_sort.cuh>
#include <cstdint>
#include <limits>

namespace pp_infer {
namespace {
using Key = unsigned long long;
constexpr Key invalid = ~Key{0};
constexpr std::size_t alignment = 256;
std::size_t aligned(std::size_t n) { return (n + alignment - 1) & ~(alignment - 1); }
struct Workspace {
  Key *points_in, *points_sorted, *cells_in, *cells_sorted;
  int* starts;
  void* temporary;
  std::size_t sort_bytes{}, bytes{};
  Workspace(void* base, int capacity, int cells) {
    std::size_t a{}, b{};
    cub::DeviceRadixSort::SortKeys(nullptr, a, static_cast<Key*>(nullptr), static_cast<Key*>(nullptr), capacity);
    cub::DeviceRadixSort::SortKeys(nullptr, b, static_cast<Key*>(nullptr), static_cast<Key*>(nullptr), cells);
    sort_bytes = a > b ? a : b;
    std::size_t offset = 0;
    auto take = [&](std::size_t n) -> void* {
      void* result = base ? static_cast<char*>(base) + offset : nullptr;
      offset += aligned(n); return result;
    };
    points_in = static_cast<Key*>(take(std::size_t(capacity) * sizeof(Key)));
    points_sorted = static_cast<Key*>(take(std::size_t(capacity) * sizeof(Key)));
    cells_in = static_cast<Key*>(take(std::size_t(cells) * sizeof(Key)));
    cells_sorted = static_cast<Key*>(take(std::size_t(cells) * sizeof(Key)));
    starts = static_cast<int*>(take(std::size_t(cells) * sizeof(int)));
    temporary = take(sort_bytes); bytes = offset;
  }
};
__global__ void point_keys(const float* points, const int* count, Key* keys,
                           int capacity, VoxelConfig c) {
  const int i = int(blockIdx.x * blockDim.x + threadIdx.x);
  if (i >= capacity) return;
  keys[i] = invalid;
  if (*count < 0 || *count > capacity || i >= *count) return;
  const float x = points[i*4], y = points[i*4+1], z = points[i*4+2], w = points[i*4+3];
  if (!isfinite(x) || !isfinite(y) || !isfinite(z) || !isfinite(w) ||
      x < c.xmin || x >= c.xmax || y < c.ymin || y >= c.ymax || z < c.zmin || z >= c.zmax) return;
  // Explicit correctly-rounded float32 operations: no reciprocal or FMA rewrite.
  const int ix = int(floorf(__fdiv_rn(__fsub_rn(x, c.xmin), c.sx)));
  const int iy = int(floorf(__fdiv_rn(__fsub_rn(y, c.ymin), c.sy)));
  if (ix < 0 || ix >= c.gx || iy < 0 || iy >= c.gy) return;
  keys[i] = (Key(iy * c.gx + ix) << 32) | unsigned(i);
}
__global__ void cell_heads(const Key* sorted, Key* cells, int* starts, int capacity) {
  const int i = int(blockIdx.x * blockDim.x + threadIdx.x);
  if (i >= capacity || sorted[i] == invalid) return;
  const unsigned cell = unsigned(sorted[i] >> 32);
  if (i && unsigned(sorted[i-1] >> 32) == cell) return;
  // One writer per cell. Sorting by (cell, original index) selects first points.
  starts[cell] = i;
  cells[cell] = (Key(unsigned(sorted[i])) << 32) | cell;
}
__global__ void count_cells(const Key* cells, int n, int limit, int* count) {
  int lo = 0, hi = n;
  while (lo < hi) { int mid = lo + (hi-lo)/2; if (cells[mid] == invalid) hi = mid; else lo = mid+1; }
  *count = lo < limit ? lo : limit;
}
__global__ void voxel_features(const float* points, const Key* sorted_points,
    const Key* sorted_cells, const int* starts, const int* pillar_count,
    float* features, int* coords, int capacity, VoxelConfig c) {
  const int pillar = int(blockIdx.x);
  if (pillar >= *pillar_count) return;
  const unsigned cell = unsigned(sorted_cells[pillar]);
  const int start = starts[cell];
  __shared__ float means[3];
  __shared__ int selected;
  if (threadIdx.x == 0) {
    int n = 0; float sx = 0, sy = 0, sz = 0;
    while (n < c.max_points && start+n < capacity && sorted_points[start+n] != invalid &&
           unsigned(sorted_points[start+n] >> 32) == cell) {
      const unsigned i = unsigned(sorted_points[start+n]);
      sx = __fadd_rn(sx, points[i*4]); sy = __fadd_rn(sy, points[i*4+1]); sz = __fadd_rn(sz, points[i*4+2]); ++n;
    }
    selected = n;
    means[0] = __fdiv_rn(sx, float(n)); means[1] = __fdiv_rn(sy, float(n)); means[2] = __fdiv_rn(sz, float(n));
    coords[pillar*4] = 0; coords[pillar*4+1] = 0;
    coords[pillar*4+2] = int(cell)/c.gx; coords[pillar*4+3] = int(cell)%c.gx;
  }
  __syncthreads();
  const int lane = int(threadIdx.x);
  if (lane >= selected) return;
  const unsigned i = unsigned(sorted_points[start+lane]);
  float* f = features + (std::size_t(pillar)*c.max_points+lane)*c.features;
  for (int k = 0; k < 4; ++k) f[k] = points[i*4+k];
  f[4] = __fsub_rn(f[0], means[0]); f[5] = __fsub_rn(f[1], means[1]); f[6] = __fsub_rn(f[2], means[2]);
  const float cx = __fadd_rn(__fadd_rn(__fmul_rn(c.sx, 0.5F), __fmul_rn(float(int(cell)%c.gx), c.sx)), c.xmin);
  const float cy = __fadd_rn(__fadd_rn(__fmul_rn(c.sy, 0.5F), __fmul_rn(float(int(cell)/c.gx), c.sy)), c.ymin);
  const float cz = __fadd_rn(__fmul_rn(c.sz, 0.5F), c.zmin);
  f[7] = __fsub_rn(f[0], cx); f[8] = __fsub_rn(f[1], cy); f[9] = __fsub_rn(f[2], cz);
}
} // namespace
std::size_t deterministic_voxel_workspace(int capacity, const VoxelConfig& c) noexcept {
  if (capacity <= 0 || capacity > (1<<20) || !valid_voxel_config(c)) return 0;
  return Workspace(nullptr, capacity, c.gx*c.gy).bytes;
}
cudaError_t deterministic_voxel_enqueue(const float* points, const int* count,
    float* features, int* coords, int* pillars, void* workspace,
    int capacity, const VoxelConfig& c, cudaStream_t stream) noexcept {
  const int cells = c.gx*c.gy;
  Workspace w(workspace, capacity, cells);
  cudaError_t error;
#define PP_CUDA_STEP(call) do { error = (call); if (error != cudaSuccess) return error; } while (false)
  PP_CUDA_STEP(cudaMemsetAsync(features, 0, std::size_t(c.max_voxels)*c.max_points*c.features*sizeof(float), stream));
  PP_CUDA_STEP(cudaMemsetAsync(coords, 0, std::size_t(c.max_voxels)*4*sizeof(int), stream));
  PP_CUDA_STEP(cudaMemsetAsync(w.cells_in, 0xff, std::size_t(cells)*sizeof(Key), stream));
  point_keys<<<(capacity+255)/256,256,0,stream>>>(points,count,w.points_in,capacity,c);
  PP_CUDA_STEP(cudaGetLastError());
  PP_CUDA_STEP(cub::DeviceRadixSort::SortKeys(w.temporary,w.sort_bytes,w.points_in,w.points_sorted,capacity,0,64,stream));
  cell_heads<<<(capacity+255)/256,256,0,stream>>>(w.points_sorted,w.cells_in,w.starts,capacity);
  PP_CUDA_STEP(cudaGetLastError());
  PP_CUDA_STEP(cub::DeviceRadixSort::SortKeys(w.temporary,w.sort_bytes,w.cells_in,w.cells_sorted,cells,0,64,stream));
  count_cells<<<1,1,0,stream>>>(w.cells_sorted,cells,c.max_voxels,pillars);
  PP_CUDA_STEP(cudaGetLastError());
  voxel_features<<<c.max_voxels,32,0,stream>>>(points,w.points_sorted,w.cells_sorted,w.starts,pillars,features,coords,capacity,c);
  PP_CUDA_STEP(cudaGetLastError());
#undef PP_CUDA_STEP
  return cudaSuccess;
}
} // namespace pp_infer
