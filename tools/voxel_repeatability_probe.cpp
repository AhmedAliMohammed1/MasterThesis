// Diagnostic-only network exposing the installed NVIDIA voxel plugin outputs.
// Matches config/model_contract.json; never replaces the production engine.
#include "pp_infer/deterministic_voxel.hpp"
#include <NvInfer.h>
#include <NvInferPlugin.h>
#include <cuda_runtime_api.h>
#include <array>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <memory>
#include <stdexcept>
#include <vector>
namespace fs = std::filesystem;
using namespace nvinfer1;
struct Logger : ILogger {
  void log(Severity s, const char* m) noexcept override { if (s <= Severity::kWARNING) std::cerr << m << '\n'; }
};
void require(bool ok, const char* text) { if (!ok) throw std::runtime_error(text); }
void ck(cudaError_t e) { if (e != cudaSuccess) throw std::runtime_error(cudaGetErrorString(e)); }
struct Buffer {
  void* p{};
  explicit Buffer(std::size_t size) { ck(cudaMalloc(&p, size)); }
  ~Buffer() { cudaFree(p); }
};
void write(const fs::path& path, const void* data, std::size_t size) {
  require(!fs::exists(path), "Refusing to overwrite existing evidence");
  std::ofstream out(path, std::ios::binary);
  out.write(static_cast<const char*>(data), size);
  out.close(); require(bool(out), "Output write failed");
}
int main(int argc, char** argv) { try {
  require(argc == 4 || argc == 5, "Usage: voxel_probe JOBS_TSV NEW_OUTPUT_DIRECTORY REPEATS [deterministic|nvidia]");
  const std::string mode = argc == 5 ? argv[4] : "nvidia";
  require(mode == "deterministic" || mode == "nvidia", "Invalid voxelization mode");
  const int repeats = std::stoi(argv[3]); require(repeats >= 2 && repeats <= 20, "Invalid repeat count");
  require(!fs::exists(argv[2]), "Output directory must be new");
  fs::create_directories(argv[2]);
  Logger log; require(initLibNvInferPlugins(&log, ""), "Plugin initialization failed");
  auto* creator = getPluginRegistry()->getPluginCreator("VoxelGeneratorPlugin", "1", "");
  require(creator, "Installed voxel plugin creator not found");
  int32_t max_points = 32, max_voxels = 10000, feature_num = 10;
  float range[]{-51.20000076293945F, -51.20000076293945F, -1.399999976158142F,
                51.20000076293945F, 51.20000076293945F, 4.400000095367432F};
  float voxel_size[]{0.20000000298023224F, 0.20000000298023224F, 5.800000190734863F};
  std::array<PluginField, 5> fields{{
    {"max_num_points_per_voxel", &max_points, PluginFieldType::kINT32, 1},
    {"max_voxels", &max_voxels, PluginFieldType::kINT32, 1},
    {"voxel_feature_num", &feature_num, PluginFieldType::kINT32, 1},
    {"point_cloud_range", range, PluginFieldType::kFLOAT32, 6},
    {"voxel_size", voxel_size, PluginFieldType::kFLOAT32, 3}}};
  PluginFieldCollection collection{int32_t(fields.size()), fields.data()};
  std::unique_ptr<IPluginV2> plugin(creator->createPlugin("diagnostic_voxelizer", &collection));
  require(bool(plugin), "Plugin creation failed");
  std::unique_ptr<IBuilder> builder(createInferBuilder(log)); require(bool(builder), "Builder failed");
  std::unique_ptr<INetworkDefinition> network(builder->createNetworkV2(0));
  require(bool(network), "Network failed");
  auto* points = network->addInput("points", DataType::kFLOAT, Dims3{1, 204800, 4});
  auto* count = network->addInput("num_points", DataType::kINT32, Dims{1, {1}});
  require(points && count, "Inputs failed");
  ITensor* inputs[]{points, count};
  auto* voxel = network->addPluginV2(inputs, 2, *plugin); require(voxel, "Plugin layer failed");
  std::array<const char*, 3> outputs{"features", "coords", "pillar_count"};
  for (int i = 0; i < 3; ++i) { voxel->getOutput(i)->setName(outputs[i]); network->markOutput(*voxel->getOutput(i)); }
  std::unique_ptr<IBuilderConfig> config(builder->createBuilderConfig());
  config->setMemoryPoolLimit(MemoryPoolType::kWORKSPACE, 1ULL << 30);
  std::unique_ptr<IHostMemory> plan(builder->buildSerializedNetwork(*network, *config));
  require(bool(plan), "Diagnostic engine build failed");
  write(fs::path(argv[2]) / "voxel.engine", plan->data(), plan->size());
  std::unique_ptr<pp_infer::DeterministicVoxelRegistration> registration;
  std::unique_ptr<IRuntime> runtime(createInferRuntime(log));
  require(bool(runtime), "Runtime creation failed");
  if (mode == "deterministic") registration = std::make_unique<pp_infer::DeterministicVoxelRegistration>(*runtime);
  std::unique_ptr<ICudaEngine> engine(runtime->deserializeCudaEngine(plan->data(), plan->size()));
  require(bool(engine), "Deserialize failed");
  if (registration) require(registration->deserializations() == 1, "Require exactly one deterministic replacement");
  std::cout << "mode=" << mode << " production_runtime_local_replacements=" << (registration ? registration->deserializations() : 0) << std::endl;
  std::unique_ptr<IExecutionContext> context(engine->createExecutionContext()); require(bool(context), "Context failed");
  std::array<const char*, 5> names{"points", "num_points", "features", "coords", "pillar_count"};
  const std::array<std::size_t, 5> sizes{204800 * 16, 4, 10000 * 32 * 10 * 4, 10000 * 4 * 4, 4};
  std::array<std::unique_ptr<Buffer>, 5> buffers;
  for (int i = 0; i < 5; ++i) {
    auto shape = context->getTensorShape(names[i]);
    std::size_t elements = 1;
    for (int j = 0; j < shape.nbDims; ++j) { require(shape.d[j] > 0, "Unresolved shape"); elements *= shape.d[j]; }
    require(elements * 4 == sizes[i], "Unexpected plugin tensor shape");
    buffers[i] = std::make_unique<Buffer>(sizes[i]);
    require(context->setTensorAddress(names[i], buffers[i]->p), "Binding failed");
  }
  cudaStream_t stream{}; ck(cudaStreamCreate(&stream));
  std::ifstream jobs(argv[1]); require(bool(jobs), "Jobs read failed");
  std::string id, path;
  while (std::getline(jobs, id, '\t') && std::getline(jobs, path)) {
    require(id.size() == 6 && id.find_first_not_of("0123456789") == std::string::npos, "Invalid job ID");
    std::ifstream input(path, std::ios::binary | std::ios::ate); require(bool(input), "Input read failed");
    auto n = input.tellg(); require(n > 0 && n % 16 == 0 && n <= std::streamoff(sizes[0]), "Invalid XYZI input");
    std::vector<char> cloud(static_cast<std::size_t>(n)); input.seekg(0); input.read(cloud.data(), n);
    require(bool(input), "Short input");
    int32_t num_points = cloud.size() / 16;
    for (int repeat = 0; repeat < repeats; ++repeat) {
      for (int i = 0; i < 5; ++i) ck(cudaMemsetAsync(buffers[i]->p, 0, sizes[i], stream));
      ck(cudaMemcpyAsync(buffers[0]->p, cloud.data(), cloud.size(), cudaMemcpyHostToDevice, stream));
      ck(cudaMemcpyAsync(buffers[1]->p, &num_points, 4, cudaMemcpyHostToDevice, stream));
      require(context->enqueueV3(stream), "Enqueue failed");
      ck(cudaStreamSynchronize(stream));
      int32_t pillars{}; ck(cudaMemcpy(&pillars, buffers[4]->p, 4, cudaMemcpyDeviceToHost));
      require(pillars > 0 && pillars <= 10000, "Invalid pillar count");
      for (int i = 2; i < 5; ++i) {
        // Save only active pillars. Padded point slots inside each are retained.
        std::size_t bytes = i == 2 ? pillars * 32 * 10 * 4 : i == 3 ? pillars * 4 * 4 : 4;
        std::vector<char> output(bytes); ck(cudaMemcpy(output.data(), buffers[i]->p, bytes, cudaMemcpyDeviceToHost));
        write(fs::path(argv[2]) / (id + "-" + std::to_string(repeat) + "-" + names[i] + ".bin"), output.data(), bytes);
      }
      std::cout << id << " repeat=" << repeat << " pillars=" << pillars << std::endl;
    }
  }
  ck(cudaStreamDestroy(stream)); return 0;
} catch (const std::exception& error) { std::cerr << error.what() << '\n'; return 1; } }
