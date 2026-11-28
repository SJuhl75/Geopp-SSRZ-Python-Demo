#!/bin/bash
# Quick-start satellite debugging session
# Usage: ./start_satellite_debug.sh [duration_seconds]

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SRC_DIR="$SCRIPT_DIR/src"
DURATION=${1:-60}  # Default 60 seconds

echo "[SETUP] Satellite Comparison Debugging Session"
echo "[SETUP] Duration: $DURATION seconds"
echo "[SETUP] Working directory: $SRC_DIR"
echo ""

# Check prerequisites
echo "[CHECK] Verifying prerequisites..."

if [ ! -f "$SRC_DIR/satellite_comparison_debug.py" ]; then
    echo "[ERROR] satellite_comparison_debug.py not found!"
    exit 1
fi

if [ ! -f "$SRC_DIR/rtklib_extractor.py" ]; then
    echo "[ERROR] rtklib_extractor.py not found!"
    exit 1
fi

if [ ! -f "$SRC_DIR/analyze_satellite_comparison.py" ]; then
    echo "[ERROR] analyze_satellite_comparison.py not found!"
    exit 1
fi

echo "[CHECK] All files present ✓"
echo ""

# Create cleanup function
cleanup() {
    echo ""
    echo "[CLEANUP] Stopping services..."
    
    # Kill background processes
    jobs -p | xargs -r kill 2>/dev/null
    
    echo "[CLEANUP] Done"
}

trap cleanup EXIT

# Start services
echo "[START] Starting VRS system..."
cd "$SCRIPT_DIR" || exit 1
timeout $((DURATION + 5)) python "$SRC_DIR/main.py" >/dev/null 2>&1 &
VRS_PID=$!
sleep 5  # Give VRS time to start

echo "[START] Checking for RTKLIB..."
# Check if rtkrcv status socket is available on port 2000
if netstat -tlnp 2>/dev/null | grep -q :2000; then
    echo "[START] RTKLIB status socket detected on port 2000"
    echo "[START] Starting RTKLIB data extractor..."
    cd "$SRC_DIR" || exit 1
    timeout $((DURATION + 5)) python rtklib_extractor.py \
        --host 127.0.0.1 \
        --port 2000 \
        --output-dir "$SRC_DIR" \
        >/dev/null 2>&1 &
    EXTRACTOR_PID=$!
    HAS_RTKLIB=true
    USE_INTERACTIVE=false
else
    echo "[WARN] RTKLIB status socket not found on port 2000"
    echo "[START] Starting RTKLIB interactive data extractor..."
    echo "[START] (Capturing 'sat' command output from RTKLIB interactive terminal)"
    cd "$SRC_DIR" || exit 1
    timeout $((DURATION + 5)) python rtklib_interactive_extractor.py \
        --output-dir "$SRC_DIR" \
        --duration $DURATION \
        >/dev/null 2>&1 &
    EXTRACTOR_PID=$!
    HAS_RTKLIB=true
    USE_INTERACTIVE=true
fi

# Wait for data collection
echo ""
echo "[COLLECT] Collecting satellite data for $DURATION seconds..."
for i in $(seq 1 $DURATION); do
    echo -ne "[COLLECT] Progress: $i/$DURATION seconds\r"
    sleep 1
done
echo "[COLLECT] Data collection complete                    "
echo ""

# Kill processes
kill $VRS_PID 2>/dev/null
if [ -n "$EXTRACTOR_PID" ]; then
    kill $EXTRACTOR_PID 2>/dev/null
fi
wait $VRS_PID 2>/dev/null
if [ -n "$EXTRACTOR_PID" ]; then
    wait $EXTRACTOR_PID 2>/dev/null
fi

# Check if CSV files were created (they're in different locations)
echo "[CHECK] Verifying output files..."

# VRS CSV is created in test_data/ directory
VRS_CSV_FILE="$SCRIPT_DIR/test_data/vrs_satellites_debug.csv"
RTK_CSV_FILE="$SRC_DIR/rtklib_satellites_debug.csv"

if [ ! -f "$VRS_CSV_FILE" ]; then
    echo "[ERROR] VRS CSV not created at $VRS_CSV_FILE"
    echo "[ERROR] Check that SSRZ decoder is generating OSR satellites"
    exit 1
fi

VRS_LINES=$(wc -l < "$VRS_CSV_FILE")
echo "[CHECK] VRS CSV: $VRS_LINES lines ✓"

# Check RTKLIB CSV if extractor was run
if [ "$HAS_RTKLIB" = true ]; then
    if [ ! -f "$RTK_CSV_FILE" ]; then
        echo "[ERROR] RTKLIB CSV not created (extractor may have failed)"
        echo "[ERROR] Try running RTKLIB manually or check for errors"
        HAVE_RTKLIB_DATA=false
    elif [ $(wc -l < "$RTK_CSV_FILE") -le 1 ]; then
        echo "[WARN] RTKLIB CSV created but no data (may still be collecting)"
        HAVE_RTKLIB_DATA=false
    else
        RTK_LINES=$(wc -l < "$RTK_CSV_FILE")
        echo "[CHECK] RTKLIB CSV: $RTK_LINES lines ✓"
        HAVE_RTKLIB_DATA=true
    fi
else
    echo "[WARN] Skipping RTKLIB data check (port 2000 not available)"
    RTK_CSV_FILE=""
    HAVE_RTKLIB_DATA=false
fi
echo ""

# Run analysis
echo "[ANALYZE] Running satellite comparison analysis..."

if [ "$HAVE_RTKLIB_DATA" = true ] && [ -n "$RTK_CSV_FILE" ] && [ -f "$RTK_CSV_FILE" ]; then
    echo "[ANALYZE] Comparing VRS and RTKLIB satellite data..."
    python "$SRC_DIR/analyze_satellite_comparison.py" \
        "$VRS_CSV_FILE" \
        "$RTK_CSV_FILE"
else
    echo "[ANALYZE] VRS data only (RTKLIB not available)"
    echo "[ANALYZE] VRS CSV location: $VRS_CSV_FILE"
    echo "[ANALYZE] To enable RTKLIB comparison:"
    echo "[ANALYZE]   1. Start RTKLIB with status socket on port 2000"
    echo "[ANALYZE]   2. Run this script again"
    echo ""
    echo "[ANALYZE] Creating VRS-only summary..."
    # Count satellites per constellation from VRS data
    echo ""
    echo "=== VRS Satellite Summary ===" 
    tail -n +2 "$VRS_CSV_FILE" | cut -d',' -f4 | sort | uniq -c | while read count const; do
        echo "  $const: $count satellites"
    done
    echo ""
    echo "Sample VRS satellites (first 10):"
    tail -n +2 "$VRS_CSV_FILE" | head -10 | while IFS=',' read ts week sow const prn el az cnr desc; do
        # Use awk to handle float formatting (avoids locale issues with printf)
        echo "$prn|$const|$el|$az|$cnr" | awk -F'|' '{printf "  PRN%-3d (%-7s): el=%6.1f° az=%6.1f° cnr=%5.1f\n", $1, $2, $3, $4, $5}'
    done
fi

echo ""
echo "[COMPLETE] Debug session complete!"
echo ""
echo "Output files:"
echo "  VRS Data: $VRS_CSV_FILE"
if [ "$HAVE_RTKLIB_DATA" = true ]; then
    echo "  RTKLIB Data: $RTK_CSV_FILE"
    echo "  Comparison Report: Check $SRC_DIR/ for satellite_comparison_report_*.json"
else
    echo "  RTKLIB Data: [Not collected - port 2000 not available]"
    echo "  Comparison Report: [Requires RTKLIB with port 2000 enabled]"
fi
echo ""
echo "Next: Review satellite_comparison_analysis.json for discrepancies"
echo ""
