#include "pp_infer/deterministic_voxel.hpp"
#include "deterministic_voxel_kernels.hpp"
#include <NvInfer.h>
#include <atomic>
#include <cmath>
#include <cstring>
#include <stdexcept>
#include <string>

namespace pp_infer {
bool valid_voxel_config(const VoxelConfig& c) noexcept {
  if (c.max_voxels <= 0 || c.max_voxels > 100000 || c.max_points != 32 ||
      c.features != 10 || c.point_features != 4 || c.gx <= 0 || c.gy <= 0 ||
      c.gx > 4096 || c.gy > 4096 || std::int64_t(c.gx)*c.gy > (1<<20) ||
      c.gz != 1 || c.max_voxels > std::int64_t(c.gx)*c.gy) return false;
  for (float v : {c.xmin,c.xmax,c.ymin,c.ymax,c.zmin,c.zmax,c.sx,c.sy,c.sz})
    if (!std::isfinite(v)) return false;
  if (!(c.xmax > c.xmin && c.ymax > c.ymin && c.zmax > c.zmin && c.sx > 0 && c.sy > 0 && c.sz > 0)) return false;
  // Require a complete single-height grid, not an inferred alternative geometry.
  return std::abs(double(c.xmax-c.xmin)/c.sx-c.gx) < 1e-3 &&
         std::abs(double(c.ymax-c.ymin)/c.sy-c.gy) < 1e-3 &&
         std::abs(double(c.zmax-c.zmin)/c.sz-1) < 1e-5;
}
namespace {
constexpr const char* type = "VoxelGeneratorPlugin";
constexpr const char* version = "1";
bool inputs_ok(const nvinfer1::Dims& p, const nvinfer1::Dims& n) noexcept {
  return p.nbDims == 3 && p.d[0] == 1 && p.d[1] > 0 && p.d[1] <= (1<<20) && p.d[2] == 4 &&
         n.nbDims == 1 && n.d[0] == 1;
}
std::size_t compatible_workspace(int capacity, const VoxelConfig& c) noexcept {
  if (!valid_voxel_config(c)) return 0;
  const auto required = deterministic_voxel_workspace(capacity, c);
  const auto align = [](std::size_t n) { return (n + 255U) & ~std::size_t(255U); };
  const std::size_t dense = std::size_t(c.gx) * c.gy * c.gz;
  const auto mask = dense * sizeof(std::uint32_t);
  const auto voxels = dense * c.max_points * c.point_features * sizeof(float);
  // The cached NVIDIA plan may retain its original workspace allocation. Never
  // assume deserialization grows it to fit a replacement implementation.
  const auto legacy = 2 * align(mask) + 2 * align(voxels);
  return required && required <= legacy ? required : 0;
}
class VoxelPlugin final : public nvinfer1::IPluginV2DynamicExt {
 public:
  explicit VoxelPlugin(VoxelConfig c) : c_(c) {}
  const char* getPluginType() const noexcept override { return type; }
  const char* getPluginVersion() const noexcept override { return version; }
  int getNbOutputs() const noexcept override { return 3; }
  int initialize() noexcept override { return 0; }
  void terminate() noexcept override {}
  std::size_t getSerializationSize() const noexcept override { return sizeof(c_); }
  void serialize(void* data) const noexcept override { if (data) std::memcpy(data,&c_,sizeof(c_)); }
  void destroy() noexcept override { delete this; }
  void setPluginNamespace(const char* value) noexcept override { if (value) namespace_ = value; }
  const char* getPluginNamespace() const noexcept override { return namespace_.c_str(); }
  nvinfer1::IPluginV2DynamicExt* clone() const noexcept override {
    try { auto* p = new VoxelPlugin(c_); p->namespace_ = namespace_; return p; } catch (...) { return nullptr; }
  }
  nvinfer1::DataType getOutputDataType(int index, const nvinfer1::DataType*, int) const noexcept override {
    return index == 0 ? nvinfer1::DataType::kFLOAT : nvinfer1::DataType::kINT32;
  }
  nvinfer1::DimsExprs getOutputDimensions(int index, const nvinfer1::DimsExprs* in,
      int nbInputs, nvinfer1::IExprBuilder& b) noexcept override {
    nvinfer1::DimsExprs out{};
    if (!in || nbInputs != 2 || index < 0 || index > 2) return out;
    out.nbDims = index == 0 ? 4 : index == 1 ? 3 : 1;
    out.d[0] = in[0].d[0];
    if (index != 2) { out.d[1] = b.constant(c_.max_voxels); out.d[2] = b.constant(index == 0 ? c_.max_points : 4); }
    if (index == 0) out.d[3] = b.constant(c_.features);
    return out;
  }
  bool supportsFormatCombination(int pos, const nvinfer1::PluginTensorDesc* io, int n, int m) noexcept override {
    if (!io || n != 2 || m != 3 || pos < 0 || pos >= 5) return false;
    const auto dt = pos == 0 || pos == 2 ? nvinfer1::DataType::kFLOAT : nvinfer1::DataType::kINT32;
    return io[pos].type == dt && io[pos].format == nvinfer1::TensorFormat::kLINEAR;
  }
  void configurePlugin(const nvinfer1::DynamicPluginTensorDesc* in, int n,
      const nvinfer1::DynamicPluginTensorDesc*, int m) noexcept override {
    // Concrete shapes are validated by getWorkspaceSize and enqueue.
    (void)in; (void)n; (void)m;
  }
  std::size_t getWorkspaceSize(const nvinfer1::PluginTensorDesc* in, int n,
      const nvinfer1::PluginTensorDesc*, int m) const noexcept override {
    if (!in || n != 2 || m != 3 || !inputs_ok(in[0].dims,in[1].dims)) return 0;
    return compatible_workspace(int(in[0].dims.d[1]),c_);
  }
  int enqueue(const nvinfer1::PluginTensorDesc* in, const nvinfer1::PluginTensorDesc*,
      const void* const* inputs, void* const* outputs, void* workspace, cudaStream_t stream) noexcept override {
    if (!in || !inputs || !outputs || !workspace || !inputs_ok(in[0].dims,in[1].dims) || !valid_voxel_config(c_)) return 1;
    if (!compatible_workspace(int(in[0].dims.d[1]),c_)) return 1;
    for (int i=0;i<2;++i) if (!inputs[i]) return 1;
    for (int i=0;i<3;++i) if (!outputs[i]) return 1;
    return deterministic_voxel_enqueue(static_cast<const float*>(inputs[0]),static_cast<const int*>(inputs[1]),
        static_cast<float*>(outputs[0]),static_cast<int*>(outputs[1]),static_cast<int*>(outputs[2]),
        workspace,int(in[0].dims.d[1]),c_,stream) == cudaSuccess ? 0 : 1;
  }
 private:
  VoxelConfig c_;
  std::string namespace_;
};
class Creator final : public nvinfer1::IPluginCreator {
 public:
  std::atomic<std::size_t> deserialized{0};
  const char* getPluginName() const noexcept override { return type; }
  const char* getPluginVersion() const noexcept override { return version; }
  const nvinfer1::PluginFieldCollection* getFieldNames() noexcept override { return &fields_; }
  // This creator only loads the inspected engine ABI. It does not masquerade as
  // NVIDIA's builder: arbitrary field-based graph construction is rejected.
  nvinfer1::IPluginV2* createPlugin(const char*, const nvinfer1::PluginFieldCollection*) noexcept override { return nullptr; }
  nvinfer1::IPluginV2* deserializePlugin(const char*, const void* bytes, std::size_t size) noexcept override {
    if (!bytes || size != sizeof(VoxelConfig)) return nullptr;
    VoxelConfig c{}; std::memcpy(&c,bytes,sizeof(c));
    if (!valid_voxel_config(c)) return nullptr;
    try { auto* p = new VoxelPlugin(c); p->setPluginNamespace(namespace_.c_str()); ++deserialized; return p; }
    catch (...) { return nullptr; }
  }
  void setPluginNamespace(const char* value) noexcept override { if (value) namespace_=value; }
  const char* getPluginNamespace() const noexcept override { return namespace_.c_str(); }
 private:
  nvinfer1::PluginFieldCollection fields_{0,nullptr};
  std::string namespace_;
};
} // namespace
struct DeterministicVoxelRegistration::Impl { Creator creator; };
DeterministicVoxelRegistration::DeterministicVoxelRegistration(nvinfer1::IRuntime& runtime) : impl_(std::make_unique<Impl>()) {
  auto& registry = runtime.getPluginRegistry();
  const bool parent = registry.isParentSearchEnabled();
  registry.setParentSearchEnabled(false);
  const bool ok = registry.registerCreator(static_cast<nvinfer1::IPluginCreatorInterface&>(impl_->creator), "");
  registry.setParentSearchEnabled(parent);
  if (!ok || registry.getCreator(type,version,"") != &impl_->creator)
    throw std::runtime_error("Cannot install runtime-local deterministic voxelizer; refusing fallback");
}
DeterministicVoxelRegistration::~DeterministicVoxelRegistration() = default;
std::size_t DeterministicVoxelRegistration::deserializations() const noexcept { return impl_->creator.deserialized.load(); }
} // namespace pp_infer
