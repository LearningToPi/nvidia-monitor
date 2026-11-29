import argparse
import json
import socket
import statistics
import sys
import time
import pynvml
import requests
from logging_handler import create_logger


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Poll NVIDIA GPU metrics every second and ship 5-minute aggregations to Splunk HEC."
    )
    parser.add_argument(
        "-c",
        "--config",
        required=True,
        help="Path to the JSON configuration file.",
    )
    return parser.parse_args()


def load_config(config_path: str) -> dict:
    try:
        with open(config_path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError) as err:
        print(f"[FATAL] Unable to load configuration from '{config_path}': {err}", file=sys.stderr)
        sys.exit(1)


def compute_stats(values: list[float]) -> dict:
    """Calculate min, median, and max for a list of numeric samples."""
    if not values:
        return {"min": None, "avg": None, "median": None, "max": None}
    median_val = round(statistics.median(values), 2)
    return {
        "min": round(min(values), 2),
        "avg": round(statistics.mean(values), 2),
        "median": median_val,
        "max": round(max(values), 2),
    }


def dispatch_to_splunk(events: list[dict], config: dict, logger) -> None:
    """Send multiple JSON events to Splunk HEC in a single HTTP request."""
    if not events:
        logger.debug("No events queued for Splunk transmission.")
        return

    headers = {
        "Authorization": f"Splunk {config['splunk_hec_token']}",
        "Content-Type": "application/json",
    }
    payload = "\n".join(json.dumps(e) for e in events)
    logger.debug(f"Prepared Splunk HEC payload ({len(payload)} bytes) for {len(events)} GPU(s).")

    try:
        response = requests.post(
            config["splunk_hec_url"],
            headers=headers,
            data=payload,
            timeout=10,
            verify=config.get("verify_ssl", True),
        )
        response.raise_for_status()
        logger.info(
            f"Successfully sent {len(events)} GPU metric event(s) to Splunk (HTTP {response.status_code})."
        )
    except requests.RequestException as err:
        logger.error(f"Failed to send metrics to Splunk: {err}")


def main() -> None:
    args = parse_args()
    config = load_config(args.config)

    log_level = config.get("logging_level", "INFO").upper()
    log_file = config.get("log_file", "")

    logger = create_logger(
        console=True,
        console_level=log_level,
        log_file=log_file,
        file_level=log_level,
        name="gpu_splunk_monitor",
    )

    send_enabled = bool(config.get("send_to_splunk", True))
    poll_interval = config.get("poll_interval_sec", 1)
    report_interval = config.get("report_interval_sec", 300)
    splunk_index = config.get("splunk_index", "main")
    splunk_sourcetype = config.get("splunk_sourcetype", "_json")

    logger.info(
        f"Loaded configuration from '{args.config}' "
        f"(logging_level={log_level}, send_to_splunk={send_enabled})."
    )

    pynvml.nvmlInit()
    hostname = socket.gethostname()
    device_count = pynvml.nvmlDeviceGetCount()
    logger.info(f"Initialized NVML on '{hostname}'. Detected {device_count} NVIDIA GPU(s).")

    gpus = {}
    for i in range(device_count):
        handle = pynvml.nvmlDeviceGetHandleByIndex(i)
        name = pynvml.nvmlDeviceGetName(handle)
        if isinstance(name, bytes):
            name = name.decode("utf-8")

        uuid = pynvml.nvmlDeviceGetUUID(handle)
        if isinstance(uuid, bytes):
            uuid = uuid.decode("utf-8")

        mem_info = pynvml.nvmlDeviceGetMemoryInfo(handle)
        max_vram_mb = round(mem_info.total / (1024**2), 2)

        gpus[i] = {
            "handle": handle,
            "name": name,
            "uuid": uuid,
            "max_vram_mb": max_vram_mb,
            "samples": {"temp_c": [], "power_w": [], "vram_used_mb": [], "gpu_util_pct": []},
        }
        logger.info(f"Registered GPU {i}: {name} (UUID: {uuid}, Max VRAM: {max_vram_mb} MiB)")

    window_start = time.time()

    try:
        while True:
            loop_start = time.monotonic()

            # 1. Poll metrics every second for each GPU
            for idx, gpu in gpus.items():
                handle = gpu["handle"]
                try:
                    temp = pynvml.nvmlDeviceGetTemperature(handle, pynvml.NVML_TEMPERATURE_GPU)
                    power_w = pynvml.nvmlDeviceGetPowerUsage(handle) / 1000.0
                    mem = pynvml.nvmlDeviceGetMemoryInfo(handle)
                    vram_used_mb = mem.used / (1024**2)
                    util = pynvml.nvmlDeviceGetUtilizationRates(handle).gpu

                    gpu["samples"]["temp_c"].append(temp)
                    gpu["samples"]["power_w"].append(power_w)
                    gpu["samples"]["vram_used_mb"].append(vram_used_mb)
                    gpu["samples"]["gpu_util_pct"].append(util)

                    logger.debug(
                        f"GPU {idx} sample | Temp: {temp}C | Power: {power_w:.2f}W | "
                        f"VRAM: {vram_used_mb:.1f}/{gpu['max_vram_mb']} MiB | Util: {util}%"
                    )
                except pynvml.NVMLError as err:
                    logger.warning(f"Failed reading GPU {idx}: {err}")

            # 2. Check if reporting window has elapsed
            now = time.time()
            if now - window_start >= report_interval:
                logger.info(f"Reporting window ({report_interval}s) elapsed. Aggregating metrics...")
                splunk_events = []

                for idx, gpu in gpus.items():
                    s = gpu["samples"]
                    sample_count = len(s["temp_c"])
                    event_body = {
                        "gpu_index": idx,
                        "gpu_name": gpu["name"],
                        "gpu_uuid": gpu["uuid"],
                        "sample_count": sample_count,
                        "vram_max_available_mb": gpu["max_vram_mb"],
                        "gpu_temp_c": compute_stats(s["temp_c"]),
                        "power_draw_w": compute_stats(s["power_w"]),
                        "vram_usage_mb": compute_stats(s["vram_used_mb"]),
                        "gpu_utilization_pct": compute_stats(s["gpu_util_pct"]),
                    }

                    logger.debug(f"GPU {idx} aggregated stats ({sample_count} samples): {json.dumps(event_body)}")

                    splunk_events.append({
                        "time": int(now),
                        "host": hostname,
                        "source": "gpu_splunk_monitor",
                        "sourcetype": splunk_sourcetype,
                        "index": splunk_index,
                        "event": event_body,
                    })

                    for key in s:
                        s[key].clear()

                if send_enabled:
                    dispatch_to_splunk(splunk_events, config, logger)
                else:
                    logger.info(
                        f"Splunk forwarding disabled (send_to_splunk=False). "
                        f"Skipped sending {len(splunk_events)} event(s)."
                    )

                window_start = now

            # 3. Sleep precisely enough to maintain a 1-second cadence
            elapsed = time.monotonic() - loop_start
            sleep_time = max(0.0, poll_interval - elapsed)
            time.sleep(sleep_time)

    except KeyboardInterrupt:
        logger.info("Shutdown signal received. Stopping GPU monitor...")
    finally:
        pynvml.nvmlShutdown()
        logger.info("NVML shut down cleanly.")


if __name__ == "__main__":
    main()
