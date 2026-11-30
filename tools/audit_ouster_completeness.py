#!/usr/bin/env python3
"""Audit a single Ouster MCAP through production conversion, DDS and GPU inference.

Requires ROS Jazzy, numpy, rosbag2 MCAP support and a built pp_infer runtime.
Uses an isolated domain (118 by default), never the launcher's domain 99.
Source bags are read-only. Distinct output directories prevent evidence overwrite.
"""
import argparse
from array import array
import struct
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import time


ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            result.update(chunk)
    return result.hexdigest()


def header_key(message):
    h = message.header
    return [h.stamp.sec, h.stamp.nanosec, h.frame_id]


def cloud_signature(message):
    # All points, including NaN bit patterns, are compared exactly.
    return [message.width, message.height, message.point_step, message.row_step,
            message.is_bigendian, message.is_dense,
            [[f.name, f.offset, f.datatype, f.count] for f in message.fields],
            hashlib.sha256(bytes(message.data)).hexdigest()]


def detection_signature(message):
    # Hash declared fields, not CDR padding. Preserve all float64 bits, including -0.
    def value(v):
        if hasattr(v, "get_fields_and_field_types"):
            return [[name, value(getattr(v, name))] for name in v.get_fields_and_field_types()]
        if isinstance(v, float):
            return {"float64_bits": struct.pack(">d", v).hex()}
        if hasattr(v, "tolist"):
            return value(v.tolist())
        if isinstance(v, (list, tuple, array)):
            return [value(item) for item in v]
        return v
    return hashlib.sha256(identity(value(message)).encode()).hexdigest()


def identity(value):
    return json.dumps(value, separators=(",", ":"))


def discrepancy(expected, observed):
    wanted, actual = Counter(expected), Counter(observed)
    return {"expected": sum(wanted.values()), "observed": sum(actual.values()),
            "missing": sum((wanted - actual).values()),
            "unexpected_or_excess": sum((actual - wanted).values()),
            "ordered_equal": expected == observed}


def save(path, value):
    path.write_text(json.dumps(value, indent=2) + "\n")


def inventory(args):
    import rosbag2_py
    from check_ouster_adapter_bags import Probe, verify
    from rclpy.serialization import deserialize_message
    from sensor_msgs.msg import PointCloud2

    fingerprint = {"bag_sha256": digest(args.bag), "source_topic": args.source_topic,
                   "probe_sha256": digest(args.build_dir / "ouster_adapter_probe"),
                   "converter_source_sha256": digest(ROOT / "src/ouster_adapter.cpp"),
                   "packer_source_sha256": digest(ROOT / "src/pointcloud_adapter.cpp"),
                   "intensity_source": "reflectivity", "divisor": 255.0, "clip_max": 0.0}
    if args.manifest.exists():
        result = json.loads(args.manifest.read_text())
        if result["identity"] != fingerprint:
            raise ValueError("Manifest identity mismatch; choose a fresh manifest path")
        return result
    reader = rosbag2_py.SequentialReader()
    reader.open(rosbag2_py.StorageOptions(uri=str(args.bag), storage_id="mcap"),
                rosbag2_py.ConverterOptions("", ""))
    metadata = reader.get_metadata()
    recorded_count = sum(t.message_count for t in metadata.topics_with_message_count
                         if t.topic_metadata.name == args.source_topic)
    rows = []
    probe = Probe(args.build_dir / "ouster_adapter_probe", "reflectivity", 255.0)
    try:
        while reader.has_next():
            topic, payload, record_ns = reader.read_next()
            if topic != args.source_topic:
                continue
            original = deserialize_message(payload, PointCloud2)
            adapted, valid = probe.convert(original)
            _, _, points = verify(original, adapted, valid, "reflectivity", 255.0)
            rows.append({"header": header_key(original), "signature": cloud_signature(adapted),
                         "source_points": points, "packed_points": valid,
                         "record_ns": record_ns})
            if len(rows) % 500 == 0:
                print(f"Offline verified {len(rows)} scans", flush=True)
    finally:
        probe.close()
    if not rows or len(rows) != recorded_count:
        raise ValueError("Source inventory is empty or differs from bag metadata")
    if digest(args.bag) != fingerprint["bag_sha256"]:
        raise ValueError("Source changed during inventory")
    result = {"identity": fingerprint, "metadata_source_scans": recorded_count, "rows": rows}
    args.manifest.parent.mkdir(parents=True, exist_ok=True)
    save(args.manifest, result)
    return result


def run(args):
    import rclpy
    from rclpy.qos import QoSProfile, DurabilityPolicy, HistoryPolicy
    from sensor_msgs.msg import PointCloud2
    from vision_msgs.msg import Detection3DArray
    from diagnostic_msgs.msg import DiagnosticArray

    args.output.mkdir(parents=True, exist_ok=False)
    source = inventory(args)
    rows = source["rows"]
    expected_headers = [identity(r["header"]) for r in rows]
    expected_clouds = [identity([r["header"], r["signature"]]) for r in rows]
    report = {"started_utc": datetime.now(timezone.utc).isoformat(),
              "source": source["identity"], "source_scans": len(rows),
              "source_points": sum(r["source_points"] for r in rows),
              "packed_points": sum(r["packed_points"] for r in rows),
              "repeated_header_occurrences": len(rows) - len(set(expected_headers)),
              "settings": {"domain": args.domain, "input_reliability": args.input_reliability,
                           "input_queue_depth": args.input_queue_depth, "input_history": "keep_all",
                           "output_history": "keep_all", "audit_history": "keep_all", "per_frame_ack_wait": False, "player_ack_wait_ms": 30000, "rate": args.rate,
                           "read_ahead": args.read_ahead, "processing_mode": "all_frames", "voxelization_mode": args.voxelization_mode,
                           "FASTDDS_BUILTIN_TRANSPORTS": os.environ.get("FASTDDS_BUILTIN_TRANSPORTS", "default")},
              "engine_sha256": digest(args.engine),
              "binary_sha256": {name: digest(args.build_dir / name) for name in ("pp_infer", "ouster_adapter")},
              "scope": "native isolated replay, not the Docker deployment or model-internal voxel selection"}
    save(args.output / "initial.json", report)
    received = {name: [] for name in ("clouds", "boxes", "diagnostics", "detection_payloads")}
    adapter_stats, detection_stats, modes, failures = {}, {}, set(), []
    voxel_modes = set()
    rclpy.init()
    node = rclpy.create_node("completeness_auditor")

    def cloud_cb(message):
        received["clouds"].append(identity([header_key(message), cloud_signature(message)]))

    def boxes_cb(message):
        received["boxes"].append(identity(header_key(message)))
        received["detection_payloads"].append(detection_signature(message))

    def diagnostics_cb(message):
        received["diagnostics"].append(identity(header_key(message)))
        if message.status:
            detection_stats.clear()
            detection_stats.update((v.key, v.value) for v in message.status[0].values)
            if detection_stats.get("frame_status") != "ok":
                failures.append({"header": header_key(message), "status": dict(detection_stats)})

    def adapter_cb(message):
        if message.status:
            adapter_stats.clear()
            adapter_stats.update((v.key, v.value) for v in message.status[0].values)

    def performance_cb(message):
        if message.status:
            modes.update(v.value for v in message.status[0].values if v.key == "processing_mode")
            voxel_modes.update(v.value for v in message.status[0].values if v.key == "voxelization_mode")

    complete = QoSProfile(history=HistoryPolicy.KEEP_ALL, depth=0)
    retained = QoSProfile(history=HistoryPolicy.KEEP_ALL, depth=0, durability=DurabilityPolicy.TRANSIENT_LOCAL)
    subs = [node.create_subscription(PointCloud2, "/audit/points", cloud_cb, complete),
            node.create_subscription(Detection3DArray, "/audit/bbox", boxes_cb, complete),
            node.create_subscription(DiagnosticArray, "/audit/bbox/stats", diagnostics_cb, retained),
            node.create_subscription(DiagnosticArray, "/audit_adapter/stats", adapter_cb, 10),
            node.create_subscription(DiagnosticArray, "/audit_detector/performance", performance_cb, retained)]
    children, logs = [], []

    def start(name, command):
        save(args.output / (name + "-command.json"), command)
        log = (args.output / (name + ".log")).open("w")
        logs.append(log)
        child = subprocess.Popen(command, stdout=log, stderr=log, start_new_session=True)
        children.append((name, child))
        return child

    def spin(seconds):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            rclpy.spin_once(node, timeout_sec=0.05)

    try:
        adapter = start("adapter", [str(args.build_dir / "ouster_adapter"), "--ros-args",
            "-r", "__node:=audit_adapter", "-p", "input_topic:=/audit/raw", "-p", "output_topic:=/audit/points",
            "-p", "input_history:=keep_all", "-p", "output_history:=keep_all", "-p", f"input_reliability:={args.input_reliability}", "-p", f"input_queue_depth:={args.input_queue_depth}"])
        detector = start("detector", [str(args.build_dir / "pp_infer"), "--ros-args", "--params-file",
            str(ROOT / "docker/node.yaml"), "-r", "__node:=audit_detector", "-r", "/point_cloud:=/audit/points",
            "-r", "bbox:=/audit/bbox", "-p", "processing_mode:=all_frames", "-p", f"voxelization_mode:={args.voxelization_mode}", "-p", f"engine_path:={args.engine}"])
        deadline = time.monotonic() + 45
        while not (node.count_publishers("/audit/points") and node.count_publishers("/audit/bbox")
                   and node.count_subscribers("/audit/raw")):
            rclpy.spin_once(node, timeout_sec=0.1)
            if adapter.poll() is not None or detector.poll() is not None or time.monotonic() > deadline:
                raise RuntimeError("Native startup failed; inspect logs")
        spin(3)
        # Recorded sensor QoS is often best-effort. A reliable subscriber
        # requires a reliable publisher too; set the original source topic.
        qos_file = args.output / "player-qos.json"
        save(qos_file, {args.source_topic: {"reliability": "reliable", "durability": "volatile", "history": "keep_all", "depth": 10}})
        player = start("player", ["ros2", "bag", "play", "-i", str(args.bag), "mcap", "--rate", str(args.rate),
            "--read-ahead-queue-size", str(args.read_ahead), "--disable-keyboard-controls",
            "--wait-for-all-acked", "30000", "--qos-profile-overrides-path", str(qos_file), "--topics", args.source_topic, "--remap", args.source_topic + ":=/audit/raw"])
        started = progress = time.monotonic()
        deadline = started + args.timeout
        while player.poll() is None:
            rclpy.spin_once(node, timeout_sec=0.05)
            if time.monotonic() - progress > 25:
                print(f"Replay: adapter {adapter_stats.get('received', '?')}, observed clouds {len(received['clouds'])}, boxes {len(received['boxes'])} / {len(rows)}", flush=True)
                progress = time.monotonic()
            if time.monotonic() > deadline:
                raise RuntimeError("Playback timed out")
            if adapter.poll() is not None or detector.poll() is not None:
                raise RuntimeError("Pipeline exited during replay")
        drain_started = time.monotonic()
        drain_deadline = drain_started + args.drain_seconds
        drain_snapshots = []
        while time.monotonic() < drain_deadline:
            spin(0.2)
            snapshot = {"elapsed_seconds": time.monotonic() - drain_started,
                        "adapter_received": adapter_stats.get("received"),
                        "detector_processed": detection_stats.get("processed_frames_total"),
                        "clouds_observed": len(received["clouds"]), "boxes_observed": len(received["boxes"])}
            drain_snapshots.append(snapshot)
            if (adapter_stats.get("converted") == str(len(rows)) and
                detection_stats.get("processed_frames_total") == str(len(rows)) and
                all(len(values) >= len(rows) for values in received.values())):
                spin(1)
                break
        report["drain_snapshots"] = drain_snapshots
        report["drain_seconds_limit"] = args.drain_seconds
        report.update({"playback_elapsed_seconds": time.monotonic() - started,
                       "player_exit_code": player.returncode,
                       "player_ack_timeout_logged": "Timed out while waiting for all published messages" in (args.output / "player.log").read_text(), "adapter": dict(adapter_stats),
                       "detector": dict(detection_stats), "observed_processing_modes": sorted(modes), "observed_voxelization_modes": sorted(voxel_modes),
                       "ordered_detection_payload_sha256": hashlib.sha256(identity(received["detection_payloads"]).encode()).hexdigest(),
                       "frame_failures": failures,
                       "cloud_comparison": discrepancy(expected_clouds, received["clouds"]),
                       "box_header_comparison": discrepancy(expected_headers, received["boxes"]),
                       "diagnostic_header_comparison": discrepancy(expected_headers, received["diagnostics"]),
                       "source_sha256_after": digest(args.bag)})
        checks = [report[name]["ordered_equal"] for name in ("cloud_comparison", "box_header_comparison", "diagnostic_header_comparison")]
        checks += [not report["player_ack_timeout_logged"], player.returncode == 0, modes == {"all_frames"}, voxel_modes == {args.voxelization_mode}, not failures,
                   adapter_stats.get("received") == str(len(rows)), adapter_stats.get("converted") == str(len(rows)),
                   adapter_stats.get("input_history") == "keep_all", adapter_stats.get("output_history") == "keep_all", adapter_stats.get("rejected") == "0", detection_stats.get("processed_frames_total") == str(len(rows)),
                   detection_stats.get("invalid_cloud_frames_total") == "0", detection_stats.get("inference_error_frames_total") == "0",
                   report["source_sha256_after"] == source["identity"]["bag_sha256"],
                   adapter_stats.get("input_reliability") == args.input_reliability,
                   adapter_stats.get("input_queue_depth") == str(args.input_queue_depth)]
        report["status"] = "passed" if all(checks) else "incomplete_or_failed"
    except BaseException as error:
        report.update(status="interrupted" if isinstance(error, KeyboardInterrupt) else "error", error=repr(error))
        raise
    finally:
        for _, child in reversed(children):
            if child.poll() is None:
                os.killpg(child.pid, signal.SIGINT)
        for _, child in children:
            try:
                child.wait(timeout=10)
            except subprocess.TimeoutExpired:
                os.killpg(child.pid, signal.SIGKILL)
                child.wait()
        report["child_exit_codes"] = {name: child.returncode for name, child in children}
        if report.get("status") == "passed" and any(child.returncode != 0 for _, child in children):
            report["status"] = "unclean_shutdown"
        for log in logs:
            log.close()
        # Keep all occurrence identities so comparisons can be independently recomputed.
        save(args.output / "observed.json", received)
        save(args.output / "report.json", report)
        node.destroy_node()
        rclpy.try_shutdown()
    print(json.dumps({k: v for k, v in report.items() if k != "drain_snapshots"}, indent=2), flush=True)
    return 0 if report["status"] == "passed" else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("bag", "build-dir", "engine", "output", "manifest"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--source-topic", default="/ouster1/points")
    parser.add_argument("--voxelization-mode", choices=("deterministic", "nvidia"), default="deterministic")
    parser.add_argument("--input-reliability", choices=("best_effort", "reliable"), default="reliable")
    parser.add_argument("--input-queue-depth", type=int, default=10)
    parser.add_argument("--rate", type=float, default=0.5)
    parser.add_argument("--read-ahead", type=int, default=30)
    parser.add_argument("--timeout", type=float, default=600)
    parser.add_argument("--drain-seconds", type=float, default=30)
    parser.add_argument("--domain", type=int, default=118)
    args = parser.parse_args()
    if args.domain in (0, 99) or not 1 <= args.domain <= 232:
        parser.error("Use an isolated domain 1..232, excluding 99")
    if not 1 <= args.input_queue_depth <= 100 or not args.rate > 0 or not args.timeout > 0 or args.read_ahead < 1 or not args.drain_seconds >= 2:
        parser.error("Require depth 1..100, positive rate/timeout/read-ahead and drain >=2 seconds")
    for name in ("bag", "build_dir", "engine", "output", "manifest"):
        setattr(args, name, getattr(args, name).resolve())
    os.environ.update(ROS_DOMAIN_ID=str(args.domain), ROS_AUTOMATIC_DISCOVERY_RANGE="LOCALHOST",
                      RMW_IMPLEMENTATION="rmw_fastrtps_cpp")
    try:
        return run(args)
    except BaseException as error:
        # Inventory/init failures also leave an explicit diagnostic report.
        if args.output.exists() and not (args.output / "report.json").exists():
            save(args.output / "report.json", {"status": "interrupted" if isinstance(error, KeyboardInterrupt) else "error", "error": repr(error)})
        raise


if __name__ == "__main__":
    raise SystemExit(main())
