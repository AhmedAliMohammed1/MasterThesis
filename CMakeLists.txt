# SPDX-FileCopyrightText: Copyright (c) 2022 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: Apache-2.0
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
# http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

cmake_minimum_required(VERSION 3.18)
project(pp_infer LANGUAGES CXX)

include(CTest)
option(PP_BUILD_RUNTIME "Build the CUDA/TensorRT ROS inference executable" ON)
option(PP_BUILD_ROS_ADAPTER "Build ROS adapters without requiring GPU inference" ${PP_BUILD_RUNTIME})
option(PP_ENABLE_SANITIZERS "Enable address/undefined behavior sanitizers" OFF)
option(PP_BUILD_VOXEL_DIAGNOSTICS "Build the isolated GPU voxel capture tool" OFF)
option(PP_BUILD_POINT_DIAGNOSTICS "Build the offline packed-XYZI preparation tool" OFF)

add_library(pp_core src/postprocess.cpp src/point_policy.cpp)
target_compile_features(pp_core PUBLIC cxx_std_17)
target_include_directories(pp_core PUBLIC
  $<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}/include>
  $<INSTALL_INTERFACE:include>)
if(CMAKE_CXX_COMPILER_ID MATCHES "GNU|Clang")
  target_compile_options(pp_core PRIVATE -Wall -Wextra -Wpedantic)
endif()
if(PP_ENABLE_SANITIZERS)
  if(NOT CMAKE_CXX_COMPILER_ID MATCHES "GNU|Clang")
    message(FATAL_ERROR "PP_ENABLE_SANITIZERS requires GCC or Clang")
  endif()
  target_compile_options(pp_core PUBLIC -fsanitize=address,undefined -fno-omit-frame-pointer)
  target_link_options(pp_core PUBLIC -fsanitize=address,undefined)
endif()

if(PP_BUILD_POINT_DIAGNOSTICS)
  add_executable(pp_prepare_points tools/prepare_points.cpp)
  target_link_libraries(pp_prepare_points PRIVATE pp_core)
endif()

if(BUILD_TESTING)
  find_package(Threads REQUIRED)
  add_executable(test_frame_rotation tests/core/test_frame_rotation.cpp)
  target_link_libraries(test_frame_rotation PRIVATE pp_core)
  add_test(NAME frame_rotation COMMAND test_frame_rotation)
  add_executable(test_latest_frame tests/core/test_latest_frame.cpp)
  target_link_libraries(test_latest_frame PRIVATE pp_core Threads::Threads)
  add_test(NAME latest_frame COMMAND test_latest_frame)
  add_executable(test_postprocess tests/core/test_postprocess.cpp)
  target_link_libraries(test_postprocess PRIVATE pp_core)
  add_test(NAME postprocess COMMAND test_postprocess)
  add_executable(test_point_policy tests/core/test_point_policy.cpp)
  target_link_libraries(test_point_policy PRIVATE pp_core)
  add_test(NAME point_policy COMMAND test_point_policy)
  add_executable(test_output_contract tests/runtime/test_output_contract.cpp)
  target_link_libraries(test_output_contract PRIVATE pp_core)
  add_test(NAME output_contract COMMAND test_output_contract)
endif()

if(PP_BUILD_RUNTIME OR PP_BUILD_ROS_ADAPTER)
  # Ubuntu's pcl_conversions exports PCL/VTK, whose MPI target requires C.
  # Keep this toolchain discovery out of the standalone CPU-only path.
  enable_language(C)
  find_package(ament_cmake REQUIRED)
  find_package(rclcpp REQUIRED)
  find_package(rcl_interfaces REQUIRED)
  find_package(std_msgs REQUIRED)
  find_package(sensor_msgs REQUIRED)
  find_package(geometry_msgs REQUIRED)
  find_package(vision_msgs REQUIRED)
  find_package(diagnostic_msgs REQUIRED)
  find_package(visualization_msgs REQUIRED)
  find_package(pcl_conversions REQUIRED)
  find_package(PCL REQUIRED COMPONENTS common)
  add_library(pp_ros_adapter src/pointcloud_adapter.cpp src/detection_output.cpp)
  target_link_libraries(pp_ros_adapter PUBLIC pp_core ${PCL_LIBRARIES})
  target_include_directories(pp_ros_adapter SYSTEM PUBLIC ${PCL_INCLUDE_DIRS})
  ament_target_dependencies(pp_ros_adapter PUBLIC rclcpp rcl_interfaces std_msgs
    sensor_msgs geometry_msgs vision_msgs diagnostic_msgs visualization_msgs pcl_conversions)
  add_library(pp_ouster_adapter src/ouster_adapter.cpp src/ouster_adapter_node.cpp)
  target_link_libraries(pp_ouster_adapter PUBLIC pp_core)
  ament_target_dependencies(pp_ouster_adapter PUBLIC rclcpp rcl_interfaces sensor_msgs diagnostic_msgs)
  add_executable(ouster_adapter src/ouster_adapter_main.cpp)
  target_link_libraries(ouster_adapter PRIVATE pp_ouster_adapter)
  install(TARGETS ouster_adapter DESTINATION lib/${PROJECT_NAME})
  install(TARGETS pp_ouster_adapter ARCHIVE DESTINATION lib LIBRARY DESTINATION lib)
  if(NOT PP_BUILD_RUNTIME)
    install(FILES launch/ouster_adapter_launch.py DESTINATION share/${PROJECT_NAME}/launch)
  endif()
  if(BUILD_TESTING)
    add_executable(test_ouster_adapter tests/ros/test_ouster_adapter.cpp)
    target_link_libraries(test_ouster_adapter PRIVATE pp_ouster_adapter pp_ros_adapter)
    add_test(NAME ouster_adapter_data COMMAND test_ouster_adapter --data-only)
    add_executable(ouster_adapter_probe tests/ros/ouster_adapter_probe.cpp)
    target_link_libraries(ouster_adapter_probe PRIVATE pp_ouster_adapter pp_ros_adapter)
    add_executable(test_ros_adapter tests/ros/test_ros_adapter.cpp)
    target_link_libraries(test_ros_adapter PRIVATE pp_ros_adapter)
    add_test(NAME ros_adapter_data COMMAND test_ros_adapter --data-only)
    # Keep distribution-provided ROS middleware/allocators outside instrumented
    # data checks. Local node parameter behavior is tested in the normal build.
    if(NOT PP_ENABLE_SANITIZERS)
      add_test(NAME ouster_adapter_transport COMMAND test_ouster_adapter --transport-only)
      set_tests_properties(ouster_adapter_transport PROPERTIES
        ENVIRONMENT "ROS_LOG_DIR=${CMAKE_CURRENT_BINARY_DIR}/ros-logs;ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST;ROS_DOMAIN_ID=114;FASTDDS_BUILTIN_TRANSPORTS=UDPv4"
        TIMEOUT 30)
      add_test(NAME ouster_adapter_reliable_transport COMMAND test_ouster_adapter --reliable-transport)
      set_tests_properties(ouster_adapter_reliable_transport PROPERTIES
        ENVIRONMENT "ROS_LOG_DIR=${CMAKE_CURRENT_BINARY_DIR}/ros-logs;ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST;ROS_DOMAIN_ID=115;FASTDDS_BUILTIN_TRANSPORTS=UDPv4"
        TIMEOUT 30)
      add_test(NAME ros_adapter_parameters COMMAND test_ros_adapter --parameters-only)
      add_executable(test_detection_output tests/ros/test_detection_output.cpp)
      target_link_libraries(test_detection_output PRIVATE pp_ros_adapter)
      add_test(NAME detection_output COMMAND test_detection_output)
    endif()
    file(MAKE_DIRECTORY "${CMAKE_CURRENT_BINARY_DIR}/ros-logs")
    if(NOT PP_ENABLE_SANITIZERS)
      set_tests_properties(ros_adapter_parameters PROPERTIES
        ENVIRONMENT "ROS_LOG_DIR=${CMAKE_CURRENT_BINARY_DIR}/ros-logs;ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST")
      set_tests_properties(detection_output PROPERTIES
        ENVIRONMENT "ROS_LOG_DIR=${CMAKE_CURRENT_BINARY_DIR}/ros-logs;ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST;ROS_DOMAIN_ID=113;FASTDDS_BUILTIN_TRANSPORTS=UDPv4"
        TIMEOUT 45)
    endif()
  endif()
endif()

if(PP_BUILD_RUNTIME)
  find_package(CUDAToolkit REQUIRED)
  set(TENSORRT_ROOT "$ENV{TENSORRT_ROOT}" CACHE PATH "Root of the selected TensorRT installation")
  find_path(TENSORRT_INCLUDE_DIR NvInfer.h HINTS ${TENSORRT_ROOT}
    PATH_SUFFIXES include include/${CMAKE_LIBRARY_ARCHITECTURE})
  foreach(component nvinfer nvinfer_plugin)
    find_library(TENSORRT_${component}_LIBRARY NAMES ${component}
      HINTS ${TENSORRT_ROOT} PATH_SUFFIXES lib lib64 lib/${CMAKE_LIBRARY_ARCHITECTURE})
    if(NOT TENSORRT_${component}_LIBRARY)
      message(FATAL_ERROR "Missing TensorRT ${component}; set TENSORRT_ROOT or use -DPP_BUILD_RUNTIME=OFF")
    endif()
    add_library(TensorRT::${component} UNKNOWN IMPORTED)
    set_target_properties(TensorRT::${component} PROPERTIES
      IMPORTED_LOCATION "${TENSORRT_${component}_LIBRARY}"
      INTERFACE_INCLUDE_DIRECTORIES "${TENSORRT_INCLUDE_DIR}")
  endforeach()
  if(NOT TENSORRT_INCLUDE_DIR)
    message(FATAL_ERROR "Missing NvInfer.h; set TENSORRT_ROOT or use -DPP_BUILD_RUNTIME=OFF")
  endif()
  # Prepared for TensorRT 10; target SDK/engine execution remains a W01/W04 gate.
  # SDK packages may define the major version through another macro. Ask the
  # preprocessor rather than parsing a numeric literal from the header.
  include(CheckCXXSourceCompiles)
  set(saved_required_includes "${CMAKE_REQUIRED_INCLUDES}")
  set(CMAKE_REQUIRED_INCLUDES "${TENSORRT_INCLUDE_DIR}")
  unset(PP_TENSORRT10_HEADERS CACHE)
  check_cxx_source_compiles("#include <NvInferVersion.h>
    #if NV_TENSORRT_MAJOR != 10
    #error TensorRT 10 required
    #endif
    int main() { return 0; }" PP_TENSORRT10_HEADERS)
  set(CMAKE_REQUIRED_INCLUDES "${saved_required_includes}")
  if(NOT PP_TENSORRT10_HEADERS)
    message(FATAL_ERROR "Runtime targets TensorRT 10. Select the matching SDK or disable PP_BUILD_RUNTIME.")
  endif()
  if(NOT DEFINED CMAKE_CUDA_ARCHITECTURES)
    set(CMAKE_CUDA_ARCHITECTURES 75 80 86 89 CACHE STRING "CUDA target architectures")
  endif()
  enable_language(CUDA)
  add_library(pp_deterministic_voxel src/deterministic_voxel.cpp src/deterministic_voxel.cu)
  target_compile_features(pp_deterministic_voxel PUBLIC cxx_std_17)
  set_target_properties(pp_deterministic_voxel PROPERTIES CUDA_STANDARD 17 CUDA_STANDARD_REQUIRED ON)
  target_include_directories(pp_deterministic_voxel PUBLIC include)
  target_link_libraries(pp_deterministic_voxel PUBLIC CUDA::cudart TensorRT::nvinfer)
  target_compile_options(pp_deterministic_voxel PRIVATE $<$<COMPILE_LANGUAGE:CUDA>:--fmad=false>)
  add_library(pp_runtime src/pointpillar.cpp)
  add_executable(pp_device_info src/device_info.cpp)
  target_include_directories(pp_device_info PRIVATE include)
  target_link_libraries(pp_device_info PRIVATE CUDA::cudart)
  target_link_libraries(pp_runtime PUBLIC pp_core pp_deterministic_voxel CUDA::cudart TensorRT::nvinfer
    TensorRT::nvinfer_plugin)
  if(PP_BUILD_VOXEL_DIAGNOSTICS)
    add_executable(voxel_repeatability_probe tools/voxel_repeatability_probe.cpp)
    target_link_libraries(voxel_repeatability_probe PRIVATE pp_deterministic_voxel TensorRT::nvinfer_plugin)
  endif()
  if(BUILD_TESTING)
    add_executable(runtime_repeat tests/runtime/repeatability_probe.cpp)
    target_link_libraries(runtime_repeat PRIVATE pp_runtime)
    add_executable(test_deterministic_voxel tests/runtime/test_deterministic_voxel.cpp)
    target_include_directories(test_deterministic_voxel PRIVATE src)
    target_link_libraries(test_deterministic_voxel PRIVATE pp_deterministic_voxel TensorRT::nvinfer_plugin)
    add_executable(runtime_smoke tests/runtime/runtime_smoke.cpp)
    target_link_libraries(runtime_smoke PRIVATE pp_runtime)
  endif()
  add_executable(pp_infer src/pp_inference_node.cpp)
  target_link_libraries(pp_infer PRIVATE pp_runtime pp_ros_adapter ${PCL_LIBRARIES})
  target_include_directories(pp_infer SYSTEM PRIVATE ${PCL_INCLUDE_DIRS})
  ament_target_dependencies(pp_infer PUBLIC rclcpp std_msgs sensor_msgs geometry_msgs
    vision_msgs pcl_conversions)
  install(TARGETS pp_infer pp_device_info DESTINATION lib/${PROJECT_NAME})
  install(TARGETS pp_core pp_runtime pp_deterministic_voxel ARCHIVE DESTINATION lib LIBRARY DESTINATION lib)
  install(DIRECTORY include/ DESTINATION include)
  install(DIRECTORY launch DESTINATION share/${PROJECT_NAME})
endif()

if(PP_BUILD_RUNTIME OR PP_BUILD_ROS_ADAPTER)
  ament_package()
endif()
