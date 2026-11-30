#include "pp_infer/deterministic_voxel.hpp"
#include "pp_infer/cuda_resources.hpp"
#include "deterministic_voxel_kernels.hpp"
#include <NvInfer.h>
#include <NvInferPlugin.h>
#include <algorithm>
#include <array>
#include <cmath>
#include <cstring>
#include <iostream>
#include <limits>
#include <map>
#include <random>
#include <stdexcept>
#include <vector>
using namespace pp_infer;
void require(bool ok,const char* s) { if(!ok) throw std::runtime_error(s); }
float add(float a,float b) { volatile float v=a+b;return v; }
float sub(float a,float b) { volatile float v=a-b;return v; }
float mul(float a,float b) { volatile float v=a*b;return v; }
float divf(float a,float b) { volatile float v=a/b;return v; }
void check(const std::vector<float>& points,const VoxelConfig& c) {
  const int capacity=std::max(1,int(points.size()/4)+17),count=int(points.size()/4);
  std::map<std::pair<int,int>,int> assigned;
  std::vector<std::pair<int,int>> cells;
  std::vector<std::vector<std::array<float,4>>> selected;
  for(int i=0;i<count;++i) {
    const float* p=points.data()+i*4;
    if(!std::all_of(p,p+4,[](float x){return std::isfinite(x);}) || p[0]<c.xmin || p[0]>=c.xmax || p[1]<c.ymin || p[1]>=c.ymax || p[2]<c.zmin || p[2]>=c.zmax) continue;
    int x=int(std::floor(divf(sub(p[0],c.xmin),c.sx))),y=int(std::floor(divf(sub(p[1],c.ymin),c.sy)));
    if(x<0||x>=c.gx||y<0||y>=c.gy)continue;
    auto key=std::make_pair(y,x); auto found=assigned.find(key);
    if(found==assigned.end()) {
      if(cells.size()==std::size_t(c.max_voxels))continue;
      int id=int(cells.size());assigned[key]=id;cells.push_back(key);selected.emplace_back();found=assigned.find(key);
    }
    auto& rows=selected[found->second];if(rows.size()<32) rows.push_back({p[0],p[1],p[2],p[3]});
  }
  std::vector<float> expected(std::size_t(c.max_voxels)*32*10,0);
  std::vector<int> expected_coords(std::size_t(c.max_voxels)*4,0);
  for(std::size_t i=0;i<cells.size();++i) {
    auto [y,x]=cells[i];expected_coords[i*4+2]=y;expected_coords[i*4+3]=x;
    float sx=0,sy=0,sz=0;
    for(auto p:selected[i]) {sx=add(sx,p[0]);sy=add(sy,p[1]);sz=add(sz,p[2]);}
    float mx=divf(sx,float(selected[i].size())),my=divf(sy,float(selected[i].size())),mz=divf(sz,float(selected[i].size()));
    float cx=add(add(mul(c.sx,.5F),mul(float(x),c.sx)),c.xmin),cy=add(add(mul(c.sy,.5F),mul(float(y),c.sy)),c.ymin),cz=add(mul(c.sz,.5F),c.zmin);
    for(std::size_t j=0;j<selected[i].size();++j) {
      auto p=selected[i][j];float f[]{p[0],p[1],p[2],p[3],sub(p[0],mx),sub(p[1],my),sub(p[2],mz),sub(p[0],cx),sub(p[1],cy),sub(p[2],cz)};
      std::copy(f,f+10,expected.begin()+(i*32+j)*10);
    }
  }
  DeviceBuffer input(std::size_t(capacity)*16),num(4),feat(expected.size()*4),coord(expected_coords.size()*4),total(4);
  DeviceBuffer work(deterministic_voxel_workspace(capacity,c)); CudaStream stream;
  cuda_check(cudaMemset(input.get(),0xa5,std::size_t(capacity)*16),"poison padding");
  if(count) cuda_check(cudaMemcpy(input.get(),points.data(),points.size()*4,cudaMemcpyHostToDevice),"copy fixture");
  cuda_check(cudaMemcpy(num.get(),&count,4,cudaMemcpyHostToDevice),"copy count");
  std::vector<float> actual(expected.size());std::vector<int> coords(expected_coords.size());
  for(int rep=0;rep<10;++rep) {
    cuda_check(cudaMemset(work.get(),0xa5,deterministic_voxel_workspace(capacity,c)),"poison workspace");
    cuda_check(deterministic_voxel_enqueue(static_cast<float*>(input.get()),static_cast<int*>(num.get()),static_cast<float*>(feat.get()),static_cast<int*>(coord.get()),static_cast<int*>(total.get()),work.get(),capacity,c,stream.get()),"voxel enqueue");
    cuda_check(cudaStreamSynchronize(stream.get()),"complete voxel fixture");
    int n;cuda_check(cudaMemcpy(&n,total.get(),4,cudaMemcpyDeviceToHost),"read count");
    cuda_check(cudaMemcpy(actual.data(),feat.get(),actual.size()*4,cudaMemcpyDeviceToHost),"read features");
    cuda_check(cudaMemcpy(coords.data(),coord.get(),coords.size()*4,cudaMemcpyDeviceToHost),"read coordinates");
    require(n==int(cells.size()),"Pillar count mismatch");require(coords==expected_coords,"Coordinate/order mismatch");
    require(std::memcmp(actual.data(),expected.data(),expected.size()*4)==0,"Feature bits or padding mismatch");
  }
}
struct Log:nvinfer1::ILogger {void log(Severity,const char*)noexcept override{}};
int main() { try {
  const VoxelConfig c{3,32,10,0,4,0,4,-1,1,1,1,2,4,4,4,1};
  require(valid_voxel_config(c),"Valid config rejected");
  std::vector<float> p;
  for(int i=0;i<100;++i) p.insert(p.end(),{2.1F+float(i%3)*.01F,.2F,.1F,float(i)});
  p.insert(p.end(),{.2F,2.2F,0,1, 1.2F,1.2F,0,2, 3.2F,3.2F,0,3, 0,0,0,0});
  p.insert(p.end(),{4,0,0,1, -0.1F,0,0,1, 0,0,1,1, std::numeric_limits<float>::quiet_NaN(),0,0,1});
  check(p,c); check({},c);
  check({0,0,0,0, std::nextafter(1.F,0.F),1,0,.5F,1,1,0,.6F, std::nextafter(4.F,0.F),3,0,.7F},c);
  const VoxelConfig model{10000,32,10,-51.2F,51.2F,-51.2F,51.2F,-1.4F,4.4F,.2F,.2F,5.8F,4,512,512,1};
  check({-.6000038385391235F,2.1779274940490723F,.7238265872001648F,.0235294F, 2.7666862F,-3.6000011F,.9F,.4F},model);
  std::mt19937 rng(7);std::uniform_real_distribution<float> d(-.5F,4.5F);p.clear();
  for(int i=0;i<2000;++i)p.insert(p.end(),{d(rng),d(rng),d(rng)/4-0.5F,float(i%255)/255});
  check(p,c);
  Log log;require(initLibNvInferPlugins(&log,""),"Init NVIDIA plugins failed");
  auto* global=getPluginRegistry()->getCreator("VoxelGeneratorPlugin","1","");
  std::unique_ptr<DeterministicVoxelRegistration> registration;
  std::unique_ptr<nvinfer1::IRuntime> runtime(nvinfer1::createInferRuntime(log));
  registration=std::make_unique<DeterministicVoxelRegistration>(*runtime);
  auto* creator=runtime->getPluginRegistry().getPluginCreator("VoxelGeneratorPlugin","1","");
  require(creator && creator!=global,"Local creator not isolated");
  require(getPluginRegistry()->getCreator("VoxelGeneratorPlugin","1","")==global,"Global registry changed");
  require(!creator->deserializePlugin("bad",&c,sizeof(c)-1),"Truncated serialization accepted");
  auto bad=c;bad.features=11;require(!creator->deserializePlugin("bad",&bad,sizeof(bad)),"Unsupported features accepted");
  auto* plugin=creator->deserializePlugin("fixture",&c,sizeof(c));require(plugin,"Compatible serialization rejected");
  auto* dynamic = static_cast<nvinfer1::IPluginV2DynamicExt*>(plugin);
  nvinfer1::PluginTensorDesc desc[2]{};
  desc[0].dims = nvinfer1::Dims3{1,204800,4}; desc[1].dims = nvinfer1::Dims{1,{1}};
  require(dynamic->getWorkspaceSize(desc,2,nullptr,3)==0,"Oversized replacement workspace accepted");
  int dummy{}; const void* fake_inputs[]{&dummy,&dummy}; void* fake_outputs[]{&dummy,&dummy,&dummy};
  require(dynamic->enqueue(desc,nullptr,fake_inputs,fake_outputs,&dummy,nullptr)!=0,
          "Unsafe cached-workspace layout was launched");
  VoxelConfig roundtrip{};plugin->serialize(&roundtrip);require(!std::memcmp(&c,&roundtrip,sizeof(c)),"Serialization changed");plugin->destroy();
  require(registration->deserializations()==1,"Unexpected deserialize counter");
  std::cout << "PASS: crowded/overflow pillars, stable first selection, exact features, empty/invalid/ROI/boundary inputs, poisoned padding/workspace, runtime-local ABI checks\n";
  return 0;
} catch(const std::exception& e) {std::cerr<<e.what()<<'\n';return 1;} }
