# NVIDIA GPU Monitor

Polls NVIDIA GPU metrics every second and ships 5-minute aggregated statistics to Splunk HTTP Event Collector (HEC).

## Features

- **Real-time polling** — reads GPU metrics at 1-second intervals via NVML
- **Aggregation** — computes min, average, median, and max over a configurable reporting window
- **Splunk HEC integration** — sends aggregated events in batch via a single HTTP POST
- **Multi-GPU support** — automatically detects and monitors all NVIDIA GPUs in the system
- **Configurable logging** — adjustable log level with optional file output
- **Graceful shutdown** — handles `Ctrl+C` cleanly and shuts down NVML

## Collected Metrics

| Metric | Unit | Aggregated Fields |
|---|---|---|
| GPU Temperature | Celsius | min, avg, max |
| Power Draw | Watts | min, avg, max |
| VRAM Used | MiB | min, avg, max |
| GPU Utilization | % | min, avg, max |

## Prerequisites

- Linux host with an NVIDIA GPU and the [NVIDIA driver](https://www.nvidia.com/drivers) installed
- Python 3.8+
- The `logging_handler` shared module (must be on `PYTHONPATH` or installed separately)

## Installation

**Create a virtual environment** and install dependencies:

   ```bash
   python3 -m venv venv
   source venv/bin/activate
   pip install -r requirements.txt
   ```

## Configuration

Create a JSON configuration file. A sample is provided below; copy and edit it:

### Sample `config.json`

```json
{
  "send_to_splunk": true,
  "splunk_hec_url": "https://your-splunk-instance:8088/services/collector/event",
  "splunk_hec_token": "your-hec-token-here",
  "splunk_index": "main",
  "splunk_sourcetype": "_json",
  "verify_ssl": true,
  "poll_interval_sec": 1,
  "report_interval_sec": 300,
  "logging_level": "INFO",
  "log_file": ""
}
```

### Configuration Fields

| Field | Type | Default | Description |
|---|---|---|---|
| `send_to_splunk` | boolean | `true` | Whether to ship metrics to Splunk HEC |
| `splunk_hec_url` | string | — | Splunk HEC endpoint URL (required if `send_to_splunk` is `true`) |
| `splunk_hec_token` | string | — | Splunk HEC authentication token |
| `splunk_index` | string | `"main"` | Splunk index to write events to |
| `splunk_sourcetype` | string | `"_json"` | Splunk sourcetype for the events |
| `verify_ssl` | boolean | `true` | Whether to verify SSL certificates on HEC requests |
| `poll_interval_sec` | integer | `1` | Seconds between metric polls |
| `report_interval_sec` | integer | `300` | Seconds between aggregated reports |
| `logging_level` | string | `"INFO"` | Log level — `DEBUG`, `INFO`, `WARNING`, `ERROR` |
| `log_file` | string | `""` (stdout only) | Optional path to a log file |

## Running

### Basic Usage

```bash
python nvidia-monitor.py -c /path/to/config.json
```

### With Virtual Environment

```bash
source venv/bin/activate
python nvidia-monitor.py -c local/config.json
```

### With PYTHONPATH for logging_handler

```bash
PYTHONPATH=/path/to/logging_handler python nvidia-monitor.py -c local/config.json
```

### Command-line Options

```
usage: nvidia-monitor.py [-h] -c CONFIG

Poll NVIDIA GPU metrics every second and ship 5-minute aggregations to
Splunk HEC.

options:
  -h, --help            show this help message and exit
  -c, --config CONFIG   Path to the JSON configuration file.
```

## Sending to Splunk Without Splunk

Set `"send_to_splunk": false` in the config to disable HTTP transmission. Metrics will still be polled, aggregated, and printed to the log output (or log file) for debugging or alternative shipping.

## Splunk Event Format

Each aggregated report is sent as a Splunk HEC event with the following structure:

```json
{
  "time": 1700000000,
  "host": "your-hostname",
  "source": "gpu_splunk_monitor",
  "sourcetype": "_json",
  "index": "main",
  "event": {
    "gpu_index": 0,
    "gpu_name": "NVIDIA A100-SXM4-80GB",
    "gpu_uuid": "GPU-xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx",
    "sample_count": 300,
    "vram_max_available_mb": 81920.0,
    "gpu_temp_c": { "min": 35.0, "avg": 42.5, "median": 43.0, "max": 51.0 },
    "power_draw_w": { "min": 45.0, "avg": 120.3, "median": 118.0, "max": 250.0 },
    "vram_usage_mb": { "min": 4096.0, "avg": 6144.5, "median": 6200.0, "max": 8192.0 },
    "gpu_utilization_pct": { "min": 0, "avg": 75.2, "median": 74.0, "max": 100 }
  }
}
```

## License

MIT License - see [LICENSE](LICENSE) for details.

Copyright (c) 2026 LearningToPi
