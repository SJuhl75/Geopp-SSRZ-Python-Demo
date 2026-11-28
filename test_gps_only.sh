#!/bin/bash
# Test GPS-only observations (disable GLONASS MT1010) to isolate time sync issues
# This helps determine if GLONASS time epoch mismatch is the root cause

export DISABLE_GLONASS=1
echo "[GPS-ONLY-TEST] Starting demo with GLONASS disabled..."
echo "[GPS-ONLY-TEST] VRS will broadcast MT1002 (GPS) only, no MT1010 (GLONASS)"
echo ""

cd /home/stefan/DEV/Geopp-SSRZ-Python-Demo
python main.py

