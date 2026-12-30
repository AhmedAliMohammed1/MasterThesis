#pragma once

#include <Eigen/Geometry>
#include <stdexcept>
#include <vector>

namespace pp_infer {
// The shortest rotation from the measured ground normal to +Z. Apply it
// before horizontal rotation and translation, then invert it last on output.
class Leveling {
 public:
  explicit Leveling(const std::vector<double>& up = {0., 0., 1.}) {
    if (up.size() != 3) throw std::invalid_argument("ground_normal requires three components");
    Eigen::Vector3d n(up[0], up[1], up[2]);
    if (!n.allFinite() || n.z() <= 0 || std::abs(n.norm() - 1.) > 1e-4)
      throw std::invalid_argument("ground_normal must be a finite upward unit vector");
    n.normalize();
    // Quaternion for the shortest arc between two unit vectors.
    rotation_ = Eigen::Quaterniond(1. + n.z(), n.y(), -n.x(), 0.).normalized();
  }

  bool active() const { return rotation_.vec().squaredNorm() > 0; }

  void apply(std::vector<float>& points) const {
    if (points.size() % 4) throw std::invalid_argument("Expected packed XYZI");
    if (!active()) return;
    const auto matrix = rotation_.toRotationMatrix();
    for (std::size_t i = 0; i < points.size(); i += 4) {
      Eigen::Map<Eigen::Vector3f> point(points.data() + i);
      point = (matrix * point.cast<double>()).cast<float>().eval();
    }
  }

  template<typename Pose>
  void restore(Pose& pose) const {
    if (!active()) return;
    auto& p = pose.position;
    auto& q = pose.orientation;
    const auto inverse = rotation_.conjugate();
    const auto center = inverse * Eigen::Vector3d(p.x, p.y, p.z);
    const auto orientation = inverse * Eigen::Quaterniond(q.w, q.x, q.y, q.z);
    p.x = center.x(); p.y = center.y(); p.z = center.z();
    q.x = orientation.x(); q.y = orientation.y(); q.z = orientation.z(); q.w = orientation.w();
  }

 private:
  Eigen::Quaterniond rotation_;
};
}  // namespace pp_infer
