# NVIDIA requirements and working compatibility checklist — 1 December 2026

**Later 1 December update:** [Input-height trial and floating-box investigation](BOX_HEIGHT_ALIGNMENT_STUDY_20261201.md). Optional `input_z_offset_m` defaults to 0.0. The measured +1.0 m trial improved ground alignment but increased vehicle false positives. The current live setting is **+1.05 m**, selected by manual tuning without a fresh accuracy evaluation. Calibration and accuracy remain unresolved.

**GPU/frame follow-up:** [Actual GPU feature audit and optional half-turn](GPU_PILLAR_AND_FRAME_ROTATION_20261201.md) verifies first-32 feature output and provides a live `yaw_180` trial. G2 remains provisional; P2 still requires a labeled selection study.

This is the reference to fill in one item at a time before further calibration changes. Public NVIDIA sources were fetched again; the local model was inspected without executing it. No model inference, runtime setting, transformation, source bag or point-selection policy was changed in this research step. Known fields are already filled. Unknowns stay unknown rather than being replaced with an average car height.

## Evidence levels

- **Exact export:** fresh publisher manifest/hash match and attributes extracted from the actual local ONNX.
- **Framework convention:** NVIDIA TAO/ROS guidance that describes the expected representation, without certifying the original training calibration for this particular export.
- **Example:** a recipe/default that must not override inspected export values or be treated as optimal Ouster tuning.
- **Our observation:** recording/runtime measurements and user statements, with their original limitations.
- **Unresolved:** not found in the reviewed public material or not measured for this recording. This is not a claim that NVIDIA has no private record.

## NVIDIA sources collected

| Source | What it establishes | Scope |
|---|---|---|
| [Exact deployable_v1.1 files API](https://api.ngc.nvidia.com/v2/models/nvidia/tao/pointpillarnet/versions/deployable_v1.1/files) | Published artifact names, sizes and hashes | Exact export identity |
| [Exact version API](https://api.ngc.nvidia.com/v2/models/nvidia/tao/pointpillarnet/versions/deployable_v1.1) | Empty version description; shared model card returned alongside version | Distinguish shared card from version-specific specification |
| [NGC model card](https://catalog.ngc.nvidia.com/orgs/nvidia/tao/models/pointpillarnet/-?_lr=1) | Classes, proprietary solid-state-LiDAR domain, evaluation limitations | Shared card still describes v1.0/ETLT in places |
| [TAO 5.2 PointPillars](https://docs.nvidia.com/tao/tao-toolkit-archive/5.2.0/text/point_cloud/pointpillars.html) | Feature convention, axes, boxes and example preprocessing | Framework guide, not this export's training specification |
| [Official ROS repository](https://github.com/NVIDIA-TAO/ros2_tao_pointpillars) | Match sensor/configuration; ROS representation and intensity divisor | Deployment guidance |
| [Official launch example](https://raw.githubusercontent.com/NVIDIA-TAO/ros2_tao_pointpillars/main/launch/pp_infer_launch.py) | Example NMS/top-N/intensity settings | Example, not optimal settings for Ouster |
| [Official TensorRT sample](https://raw.githubusercontent.com/NVIDIA-TAO/tao_toolkit_recipes/main/tao_pointpillars/tensorrt_sample/README.md) | Historical engine conversion, batch-one shape and runtime example | Older ETLT/TRT8.2/OSS22.02 instructions |
| [Trainable v1.1 files API](https://api.ngc.nvidia.com/v2/models/nvidia/tao/pointpillarnet/versions/trainable_v1.1/files) | Contains one `pointpillars_trainable.tlt` file | No separate calibration/spec file in manifest; checkpoint not opened here |
| [Official recipe tree](https://api.github.com/repos/NVIDIA-TAO/tao_toolkit_recipes/git/trees/main?recursive=1) | Inspected PointPillars documentation/configuration paths | No separate PointPillars YAML/JSON training spec found in this tree |

The web reader could not open two API/catalog routes directly; ordinary HTTPS requests succeeded. All nine fetched sources returned HTTP200. Retrieval times, byte counts and SHA256 are in the [machine-readable checklist](../config/nvidia_compatibility_checklist_20261201.json); raw fetched bodies remain under `.recovery/verification/nvidia-compatibility-20261201/`. Framework HTML and model-card wording are not copied wholesale into this repository.

## Locked exact-export facts

Fresh publisher hashes match the local files, including a fresh download of the labels:

| Item | Confirmed value |
|---|---|
| Model | NVIDIA TAO PointPillarNet `deployable_v1.1` |
| ONNX | `pointpillars_deployable.onnx`, 5,572,374 bytes |
| ONNX SHA256 | `2dcabddc3a365e9608a112d7bbbb7db769a6dddeeaa59aa03611a83113326da1` |
| Label SHA256 | `0adaeb5a374421b61bf83b8fa4522e11abd68461f239a4c72cf5627de913b3da` |
| Class order | 0 Vehicle, 1 Pedestrian, 2 Cyclist |
| Input points | FLOAT32 `[batch, 204800, 4]`; deployment uses batch1 |
| Input count | INT32 `[batch]`, actual valid-point count |
| Input features | X, Y, Z, intensity; pillars are generated internally |
| Spatial range | Approximately X/Y [−51.2,+51.2), Z [−1.4,+4.4) metres |
| Pillar size | Approximately 0.2×0.2×5.8 m |
| Pillar capacity | 10,000 pillars, 32 points each |
| Generated feature count | 10; this does not change the four-feature input contract |
| Scatter grid | 512×512 |
| Output boxes | FLOAT32 `[batch,393216,9]`, plus INT32 `[batch]` actual count |
| Output columns | Centre X/Y/Z, local L/W/H, yaw, class ID, score; interpretation follows inspected NVIDIA deployment decoder |
| Embedded score floor | Approximately 0.1; separate from the ROS publication gate |
| Anchor L/W/H | Vehicle 3.9/1.6/1.56; Pedestrian 0.8/0.6/1.73; Cyclist 1.76/0.6/1.73 m |
| Anchor bottom heights | Vehicle −1.78; Pedestrian/Cyclist −0.60 m |

These numeric attributes were freshly extracted with `tools/inspect_onnx_metadata.py`, which is a bounded protobuf metadata reader, not an ONNX checker or inference test. Exact floating-point values and tensor metadata are preserved in JSON. Anchor bottom heights are class priors, **not measured sensor mounting heights**. Point-capacity attributes do not reveal the original training point order, original firmware or physical reflectance calibration.

The deployable manifest contains only the ONNX and labels, with an empty version description. Its manifest creation date is 20 September 2024 and artifact update date 1 March 2025. No separate calibration file, training YAML or trusted input/output fixture is listed.

## Documented conventions and limitations

NVIDIA's TAO guide uses a LiDAR-centred frame, X forward/Y left/Z up, with counterclockwise yaw around Z. Input features are floating XYZI and reflectance is normalized to [0,1]. Output geometry is centre-based. Its preprocessing example includes range masking, training-time shuffling and voxelization, but uses different spatial/grid values from this export. The example is not an instruction to replace our inspected attributes. [TAO guide](https://docs.nvidia.com/tao/tao-toolkit-archive/5.2.0/text/point_cloud/pointpillars.html).

The official ROS guide recommends matching the training sensor/configuration and explains intensity_scale as a divisor. Its 255 example applies to a corresponding raw range, not a proof that Ouster reflectivity equals the training feature. Batch-one deployment is documented. [ROS guide](https://github.com/NVIDIA-TAO/ros2_tao_pointpillars).

The launch example uses NMS IoU0.01 and top-N4096. Its intensity divisor255 is illustrative; our adapter already divides reflectivity, so the detector divisor remains1 to avoid double scaling. Publication threshold0.4 is our current setting, not a publisher-certified optimum. [Launch example](https://raw.githubusercontent.com/NVIDIA-TAO/ros2_tao_pointpillars/main/launch/pp_infer_launch.py).

The shared card describes proprietary solid-state-LiDAR training and reports BEV/3D mAP for older named artifacts. It does not certify target Ouster accuracy or an average confidence target. Its stale artifact references prevent attributing every shared-card claim to exact v1.1 ONNX. [NGC card](https://catalog.ngc.nvidia.com/orgs/nvidia/tao/models/pointpillarnet/-?_lr=1).

The [2022 NVIDIA demonstration](https://developer.nvidia.com/blog/detecting-objects-in-point-clouds-using-ros-2-and-tao-pointpillars/) names Zvision, but does not establish exact v1.1 training sensor identity. Do not silently fill that missing field with a particular Zvision model.

### Still not supplied by the reviewed public sources

- Exact original training sensor make/model, firmware, beam layout, field of view and acquisition mode for this export.
- Original mounting height, yaw/pitch/roll and complete extrinsic matrix.
- Exact physical intensity calibration and target preprocessing specification.
- A version-bound trusted input/output fixture for full training/export/runtime parity.

These need publisher clarification or a verified original training/reference package. The trainable file may contain further configuration, but it was not downloaded/opened/decrypted in this step. No private training properties are inferred from the current anchors or the generic example. No message was sent to NVIDIA.

## Working checklist — filled where evidence already exists

Statuses distinguish numerical checks from physical calibration. The collection details below help assess sensor/configuration matching; fields such as motion provenance are not asserted to be extra mandatory NVIDIA tensor inputs.

| ID | Item | Already known | Still needed / status |
|---|---|---|---|
| M1 | Exact model and labels | Fresh publisher hash match | Filled |
| M2 | Input shape/type/capacity | Exact export inspected; current packing previously checked | Filled |
| S1 | Exact Ouster model | User answered **unknown** on1December;128 rows measured | **Pending:** sensor label, original metadata or recording owner |
| S2 | Firmware/acquisition mode | 1024 columns,128 rows; roughly20Hz bag stream observed | Firmware and configured scan mode; observations alone do not identify sensor |
| S3 | Original metadata/driver | Both bags contain48-byte Ouster-style `/ouster1/points`; project XYZI adapter preserves XYZ | Original driver/republisher identity and transforms still unknown; retrieve config elsewhere |
| G1 | Origin/units | LiDAR-centred convention documented; metre scale supported by range comparison | Actual recording origin offset from metadata |
| G2 | Axes/mounting rotation | Clicks support rough180° reversal; body marks support approximate Z-up; user recalls a small downward mounting tilt | Exact yaw/pitch/roll and whether driver already levelled XYZ; no calibrated extrinsic accepted |
| G3 | Mounting height | Outside above windshield confirmed | Actual optical-centre measurement;1.58m remains an assumption; BMW model uncertain |
| I1 | Intensity | reflectivity/255, detector divisor1, clipping off; numerical bounds verified | Physical mapping/training-feature equivalence |
| P1 | ROI/pillars | Inspected values above; unshifted range coverage measured | Filled for contract; preserve export settings |
| P2 | Point selection | Stable first32, marked lower-body omissions measured | Coverage-aware comparison plus labeled accuracy; original training parity unknown |
| P3 | Numerical packing | Finite checks, count, layout and complete replay previously checked | Filled within recorded test scope |
| T1 | Motion/provenance | User reports the car was **stationary**; only cloud topic in inspected primary recording | Deskew/filter provenance remains unknown; moving targets can still change during a scan |
| O1 | Output convention/classes | Label order and centre geometry established | Filled within inspected decoder scope |
| O2 | Threshold/NMS | Embedded floor≈0.1, live publication0.4, NMS0.01/top4096 | Evaluate operating point on labels; do not maximize unlabeled scores |
| E1 | Accuracy acceptance | Partial user-marked points available | Independent complete labels, matching policy, fixed evaluation split and acceptance targets |

The [coordinate/coverage audit](COORDINATE_COVERAGE_AUDIT_20261201.md) records click and point-selection evidence. The [live input audit](PLAYBACK_MEMORY_AND_INPUT_AUDIT_20261130.md) records numerical conversion and scale checks. These are our observations, not missing NVIDIA training metadata.

## Fill one item at a time

Start with **S1: exact Ouster model**. The user need only provide the model name; if unknown, record “unknown” and use its sensor label/metadata when available. Do not guess OS0/OS1/OS2 from the128 rows alone. Do not ask again for already confirmed outside/above-windshield placement or for an exact BMW model that the user has said is uncertain.

After S1: S2/S3 acquisition and metadata → G1/G2 frame → G3 measured height/reference ground → I1 physical intensity → P2 sampling → T1 provenance → E1 matched labels. Update the JSON and this table as each field becomes supported. A checklist row is closed by evidence, not by choosing a convenient number. No arbitrary live transformation is needed to fill a row.

If original model metadata remains missing, questions for NVIDIA are: for the exact ONNX SHA above, can they supply the original training sensor/configuration and mounting convention, the reflectance mapping, version-specific preprocessing/specification, and a trusted input/output reference? These are unsent research questions, not a claimed publisher response.

## Verification

- Nine public NVIDIA/API/repository fetches succeeded, with timestamp/hash provenance.
- Model and label publisher hashes match local bytes; fresh downloaded labels match too.
- Fresh ONNX metadata extraction matches the known tensor/voxel contract.
- Trainable manifest and official recipe-tree inspection did not expose a separate PointPillars calibration/training YAML in the reviewed locations.
- No inference, recalibration, installation, model download replacement or live changes performed.

### First user response

S1: **unknown**, explicitly supplied by the user on1December. The field remains pending. Next establish whether the physical sensor is accessible or only recorded data is available, so we can choose how to recover its identity. Do not repeatedly request firmware/calibration values that depend on the same missing source.

### Acquisition condition supplied on1December

The sensor is accessible on another machine. No sensor metadata JSON or original driver configuration is available on this machine. The user reports that the car was **stationary** during the recordings under discussion. This reduces concern about vehicle ego-motion distortion, but is not an independent motion measurement and does not rule out moving people, objects or sensor vibration. S1/S2/S3 remain pending; T1 is partly filled. Next ask whether the sensor was mounted approximately level, tilted downward or tilted upward; exact angle remains uncalibrated.

### Mounting recollection supplied on1December

The user recalls that the LiDAR was tilted downward by a small, unmeasured angle. This is provisional physical-mount information, not measured pitch or a known coordinate transform. A ground slope in the cloud could reflect mounting, road slope or other surfaces; the recollection does not validate previous candidate planes. No correction was applied. Before compensating, establish whether the recorded XYZ is sensor-native or has already been transformed/levelled by the driver or another program, to avoid applying compensation twice.

### Recording-stage evidence supplied and checked on1December

The user recalls recording the project's point-cloud topics. Fresh topic inventory and first-message inspection of both raw01 and ouster1 confirms `/ouster1/points`, frame `ouster1_lidar`, point_step48, and fields x/y/z/t/ring/range/signal/near_ir/reflectivity/flags. This is not the known adapter output: the current adapter and its7November source snapshot (`5c969c8`) both emit16-byte FLOAT32 XYZI and copy XYZ without geometric transformation. Thus the saved format is consistent with the pipeline before the project's XYZI adapter. A republisher could preserve that layout while changing XYZ, so this does not prove a direct driver connection or absence of upstream levelling.

No original `ros2 bag record` command was found in the scoped tools/docker search or matching git-history search. The driver launch file/parameters from the other machine remain the next evidence needed to settle sensor-frame conversion, levelling or other upstream transforms. The user's recollection is not treated as calibrated provenance, and no new transform was applied.
