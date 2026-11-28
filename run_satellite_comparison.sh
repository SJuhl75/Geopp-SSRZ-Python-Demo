#!/bin/bash
# Quick start script for RTKLIB vs VRS satellite comparison

set -e

SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
RTKLIB_BIN="/home/stefan/DEV/RTKLIB/bin/rtkrcv"
RTKLIB_CONF="$SCRIPT_DIR/../test_data/rtkrcv.conf"
PYTHON_DIR="$SCRIPT_DIR/src"

echo "=========================================="
echo "RTKLIB vs VRS Satellite Comparison Setup"
echo "=========================================="

# Check if RTKLIB binary exists
if [ ! -f "$RTKLIB_BIN" ]; then
    echo "[ERROR] RTKLIB binary not found: $RTKLIB_BIN"
    exit 1
fi

# Check if RTKRCV config exists
if [ ! -f "$RTKLIB_CONF" ]; then
    echo "[WARNING] Config not found: $RTKLIB_CONF"
    echo "[WARNING] RTKLIB will use default settings"
fi

echo "[1/3] Starting RTKLIB rtkrcv with satellite stream..."
echo "      Command: $RTKLIB_BIN -s -sat 2107 -o $RTKLIB_CONF"
echo ""

# Start RTKLIB in background
$RTKLIB_BIN -s -sat 2107 -o "$RTKLIB_CONF" &
RTKLIB_PID=$!

# Wait for RTKLIB to start
sleep 2

echo "[2/3] RTKLIB started (PID: $RTKLIB_PID)"
echo ""
echo "[3/3] Starting Python satellite stream reader..."
echo "      Command: python3 $PYTHON_DIR/rtklib_sat_stream_reader.py"
echo ""

# Run Python reader in foreground
cd "$PYTHON_DIR"
python3 rtklib_sat_stream_reader.py

# Cleanup on exit
echo ""
echo "[CLEANUP] Stopping RTKLIB (PID: $RTKLIB_PID)..."
kill $RTKLIB_PID 2>/dev/null || true
wait $RTKLIB_PID 2>/dev/null || true

echo "[CLEANUP] Done"
