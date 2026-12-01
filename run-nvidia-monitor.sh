#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV_DIR="/tmp/nvidia-monitor-venv"
REQUIREMENTS="${SCRIPT_DIR}/requirements.txt"
MONITOR_SCRIPT="${SCRIPT_DIR}/nvidia-monitor.py"
DEFAULT_CONFIG="${SCRIPT_DIR}/local/config.json"
CONFIG_PATH="${1:-${DEFAULT_CONFIG}}"

# Create venv if it does not exist
if [ ! -d "${VENV_DIR}" ]; then
    echo "[nvidia-monitor] Creating virtual environment in ${VENV_DIR}..."
    python3 -m venv "${VENV_DIR}"
fi

# Activate virtual environment
source "${VENV_DIR}/bin/activate"

# Install requirements if venv was just created
if [ ! -f "${VENV_DIR}/.installed" ]; then
    echo "[nvidia-monitor] Installing packages from ${REQUIREMENTS}..."
    pip install --upgrade pip
    pip install -r "${REQUIREMENTS}"
    touch "${VENV_DIR}/.installed"
else
    # Always ensure packages are up to date
    pip install -r "${REQUIREMENTS}" --quiet
fi

echo "[nvidia-monitor] Starting GPU monitor..."
exec python "${MONITOR_SCRIPT}" -c "${CONFIG_PATH}"
