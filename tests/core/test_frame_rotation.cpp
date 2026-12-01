#include "pp_infer/frame_rotation.hpp"
#include <cmath>
#include <cstring>
#include <iostream>
#include <stdexcept>
void require(bool ok, const char* message) { if (!ok) throw std::runtime_error(message); }
int main() { try {
  using namespace pp_infer;
  require(parse_input_frame_rotation("none") == InputFrameRotation::none, "none parse");
  require(parse_input_frame_rotation("yaw_180") == InputFrameRotation::yaw_180, "half-turn parse");
  bool rejected=false; try { parse_input_frame_rotation("swap_xy"); } catch(const std::invalid_argument&) { rejected=true; }
  require(rejected,"Ambiguous swap must be rejected");
  std::vector<float> p{1,-2,-.8F,.25F,-0.F,3,1,.75F}, original=p;
  rotate_input_xyzi(p,InputFrameRotation::none);
  require(std::memcmp(p.data(),original.data(),p.size()*4)==0,"Off mode changed bits");
  rotate_input_xyzi(p,InputFrameRotation::yaw_180);
  require(p[0]==-1 && p[1]==2 && p[2]==original[2] && p[3]==original[3],"Half-turn or preserved features wrong");
  rotate_input_xyzi(p,InputFrameRotation::yaw_180);
  require(std::memcmp(p.data(),original.data(),p.size()*4)==0,"Double input rotation must preserve bits, including signed zero");
  std::vector<Bndbox> boxes{{2,-3,.5,4,2,1.5,3.14159265358979323846F,1,.8F}};
  undo_input_rotation(boxes,InputFrameRotation::yaw_180);
  require(boxes[0].x==-2 && boxes[0].y==3 && boxes[0].z==.5F,"Output position wrong");
  require(std::abs(boxes[0].rt)<1e-6F && boxes[0].l==4 && boxes[0].w==2 && boxes[0].h==1.5F && boxes[0].score==.8F && boxes[0].id==1,"Output heading or invariant fields wrong");
  rejected=false;std::vector<float> bad{1,2,3};try { rotate_input_xyzi(bad,InputFrameRotation::yaw_180); } catch(const std::invalid_argument&) { rejected=true; }
  require(rejected,"Malformed XYZI accepted");
  std::cout << "Frame rotation controls passed\n";return 0;
} catch(const std::exception& e) {std::cerr << e.what() << '\n';return 1;} }
