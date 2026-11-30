#include "pp_infer/pointpillar.h"
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <stdexcept>
#include <vector>
namespace fs = std::filesystem;
int main(int argc,char** argv) { try {
  if (argc != 6) throw std::runtime_error("Usage: runtime_repeat ENGINE JOBS_TSV NEW_OUTPUT REPEATS deterministic|nvidia");
  const int repeats=std::stoi(argv[4]);
  if (repeats<2 || repeats>100 || fs::exists(argv[3])) throw std::runtime_error("Invalid repeats or existing output");
  PointPillar runtime(argv[1],argv[5]);
  fs::create_directories(argv[3]);
  std::ofstream timings(fs::path(argv[3])/"timings.tsv");
  timings << "id\trepeat\tcount\tgpu_ms\tdecode_ms\tnms_ms\n" << std::setprecision(17);
  std::ifstream jobs(argv[2]); if(!jobs) throw std::runtime_error("Cannot read jobs");
  std::string id,path;
  while(std::getline(jobs,id,'\t') && std::getline(jobs,path)) {
    if(id.size()!=6 || id.find_first_not_of("0123456789")!=std::string::npos) throw std::runtime_error("Invalid ID");
    std::ifstream f(path,std::ios::binary|std::ios::ate); if(!f) throw std::runtime_error("Input missing");
    auto n=f.tellg(); if(n<0 || n%16 || n>std::streamoff(runtime.getPointCapacity()*16)) throw std::runtime_error("Invalid input size");
    std::vector<float> points(std::size_t(n)/4); f.seekg(0); f.read(reinterpret_cast<char*>(points.data()),n);
    if(!f) throw std::runtime_error("Short input");
    for(int r=0;r<repeats;++r) {
      InferenceTimings t;
      auto boxes=runtime.infer(points.data(),points.size()/4,.01F,4096,3,false,&t);
      auto outpath=fs::path(argv[3])/(id+"-"+std::to_string(r)+".bin");
      if(fs::exists(outpath)) throw std::runtime_error("Duplicate output");
      std::ofstream out(outpath,std::ios::binary);
      for(const auto& b:boxes) { float row[]{b.x,b.y,b.z,b.l,b.w,b.h,b.rt,float(b.id),b.score}; out.write(reinterpret_cast<char*>(row),sizeof(row)); }
      out.close(); if(!out) throw std::runtime_error("Write failed");
      timings << id << '\t' << r << '\t' << boxes.size() << '\t' << t.gpu_pipeline_ms << '\t' << t.decode_ms << '\t' << t.nms_ms << '\n';
    }
    std::cout << id << " points=" << points.size()/4 << " repetitions=" << repeats << std::endl;
  }
  return 0;
} catch(const std::exception& e) { std::cerr << e.what() << '\n'; return 1; } }
