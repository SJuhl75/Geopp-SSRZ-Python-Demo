#!/bin/bash
# Test MT1002 with fixed lock time encoding (7-bit instead of 4-bit)
# This script:
# 1. Clears old logs
# 2. Runs the demo
# 3. Monitors /tmp/VRS.log for lock time values
# 4. Checks RTKLIB output for valid satellites

set -e

echo "======================================================================"
echo "MT1002 LOCK TIME FIX TEST"
echo "======================================================================"
echo ""
echo "Changes applied:"
echo "  - MT1002 lock time: 4-bit (WRONG) → 7-bit (CORRECT)"
echo "  - Encoding: lock_seconds = min(127, max(0, int(obs['lock_time'])))"
echo ""
echo "Expected behavior:"
echo "  - Observations should decode correctly"
echo "  - Lock time values 1-127 should be visible in MT1002 encoding"
echo "  - RTKLIB should mark observations as VALID (not 0 valid satellites)"
echo ""

# Clear old logs
echo "[TEST] Clearing old logs..."
rm -f /tmp/VRS.log
rm -f /tmp/MT1002_debug.log

# Create marker file to track test
TEST_START=$(date +%s)
echo "[TEST] Starting at $(date)" > /tmp/MT1002_test.log

# Start demo in background with output capture
echo "[TEST] Starting SSRZ demo with VRS observations..."
cd /home/stefan/DEV/Geopp-SSRZ-Python-Demo

# Run with GLONASS disabled to focus on GPS MT1002 only
export DISABLE_GLONASS=1
timeout 30 python main.py 2>&1 | tee /tmp/MT1002_full_output.log &
PID=$!

echo "[TEST] Demo started with PID=$PID"
echo "[TEST] Waiting 5 seconds for observations to start..."
sleep 5

# Monitor VRS.log for lock time encoding
if [ -f /tmp/VRS.log ]; then
    echo ""
    echo "======================================================================"
    echo "VRS OBSERVATION ENCODING DEBUG (first 20 lines with lock time):"
    echo "======================================================================"
    grep -i "lock\|lock_time\|lock_seconds" /tmp/VRS.log | head -20 || echo "[TEST] No lock time debug info found yet"
    
    echo ""
    echo "======================================================================"
    echo "MT1002 ENCODING DEBUG:"
    echo "======================================================================"
    grep -i "MT1002\|MT1004" /tmp/VRS.log | head -10 || echo "[TEST] No MT1002 encoding info"
else
    echo "[TEST] ⚠ VRS.log not created yet"
fi

# Wait for demo to complete or timeout
echo ""
echo "[TEST] Waiting for demo to complete (or timeout after 30s)..."
wait $PID 2>/dev/null || true

# Now check RTKLIB status
echo ""
echo "======================================================================"
echo "CHECKING RTKLIB OBSERVATIONS..."
echo "======================================================================"
echo "[TEST] Sleeping 2 seconds to allow RTKLIB to settle..."
sleep 2

# Try to get RTKLIB status via rtkrcv if available
if command -v rtkrcv &> /dev/null; then
    echo ""
    echo "[RTKLIB] Querying receiver status..."
    echo "stat" | timeout 5 rtkrcv -s stat.conf 2>/dev/null | grep -E "valid satellites|solution status|Lock|sat C1" || echo "[TEST] Could not connect to RTKLIB"
else
    echo "[TEST] rtkrcv command not found"
fi

# Extract key metrics from logs
echo ""
echo "======================================================================"
echo "TEST RESULTS SUMMARY:"
echo "======================================================================"
TEST_END=$(date +%s)
TEST_DURATION=$((TEST_END - TEST_START))
echo "[TEST] Duration: ${TEST_DURATION}s"

# Check for errors in VRS logs
if [ -f /tmp/VRS.log ]; then
    ERROR_COUNT=$(grep -i "error\|failed\|rejected" /tmp/VRS.log | wc -l || echo 0)
    echo "[TEST] Errors in VRS.log: $ERROR_COUNT"
    
    LOCK_TIME_VALS=$(grep -oP "lock_seconds=\K\d+" /tmp/VRS.log | sort -u)
    if [ -n "$LOCK_TIME_VALS" ]; then
        echo "[TEST] ✓ Lock time values found: $(echo $LOCK_TIME_VALS | tr '\n' ' ')"
    else
        echo "[TEST] ⚠ No lock time debug output found"
    fi
fi

# Check full output for key indicators
echo ""
echo "======================================================================"
echo "CHECKING FOR SUCCESSFUL OBSERVATIONS:"
echo "======================================================================"
if grep -q "valid satellites.*[1-9]" /tmp/MT1002_full_output.log 2>/dev/null; then
    echo "✓ SUCCESS: Found valid satellites in output!"
else
    echo "⚠ No valid satellites yet - may need more debugging"
fi

echo ""
echo "======================================================================"
echo "NEXT STEPS:"
echo "======================================================================"
echo "1. Check /tmp/VRS.log for encoding details:"
echo "   tail -100 /tmp/VRS.log | grep -i lock"
echo ""
echo "2. Check RTKLIB for observation validation:"
echo "   rtkrcv> sat"
echo "   rtkrcv> obs"
echo ""
echo "3. If still 0 valid satellites, check:"
echo "   - CNR values (may need > 20 dBHz for validation)"
echo "   - Pseudorange residuals (should be small)"
echo "   - Check RTKLIB logs for validation errors"
echo ""
