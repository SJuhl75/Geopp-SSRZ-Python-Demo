#!/bin/bash
###############################################################################
#
# VRS Parameter Verification - Quick Start Script
#
# This script:
# 1. Starts RTKLIB with satellite stream enabled
# 2. Runs VRS main application
# 3. Provides real-time comparison against RTKLIB reference
#
# Usage:
#   chmod +x verify_vrs_parameters.sh
#   ./verify_vrs_parameters.sh
#
###############################################################################

set -e

RTKLIB_BIN="/home/stefan/DEV/RTKLIB/bin/rtkrcv"
RTKLIB_CONF="/home/stefan/DEV/RTKLIB/rtkrcv.conf"
VRS_MAIN="/home/stefan/DEV/Geopp-SSRZ-Python-Demo/src/main.py"
VRS_VERIFY="/home/stefan/DEV/Geopp-SSRZ-Python-Demo/src/vrs_parameter_verifier.py"
CACHE_PORT=2107
CACHE_HOST="127.0.0.1"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

echo -e "${BLUE}╔════════════════════════════════════════════════════════════╗${NC}"
echo -e "${BLUE}║     VRS PARAMETER VERIFICATION - QUICK START SETUP         ║${NC}"
echo -e "${BLUE}╚════════════════════════════════════════════════════════════╝${NC}\n"

# Check prerequisites
echo -e "${YELLOW}[SETUP] Checking prerequisites...${NC}"

if [ ! -f "$RTKLIB_BIN" ]; then
    echo -e "${RED}✗ RTKLIB binary not found: $RTKLIB_BIN${NC}"
    echo -e "${YELLOW}Please build RTKLIB first:${NC}"
    echo "  cd /home/stefan/DEV/RTKLIB"
    echo "  make -C app/consapp/rtkrcv/gcc"
    exit 1
fi

if [ ! -f "$VRS_MAIN" ]; then
    echo -e "${RED}✗ VRS main.py not found: $VRS_MAIN${NC}"
    exit 1
fi

if [ ! -f "$VRS_VERIFY" ]; then
    echo -e "${RED}✗ VRS verifier not found: $VRS_VERIFY${NC}"
    exit 1
fi

echo -e "${GREEN}✓ All prerequisites found${NC}\n"

# Check if RTKLIB is already running
if netstat -tuln 2>/dev/null | grep -q ":$CACHE_PORT"; then
    echo -e "${YELLOW}[SETUP] Port $CACHE_PORT already in use (likely RTKLIB running)${NC}"
    read -p "Continue anyway? (y/n) " -n 1 -r
    echo
    if [[ ! $REPLY =~ ^[Yy]$ ]]; then
        exit 1
    fi
fi

echo -e "${BLUE}[SETUP] Configuration:${NC}"
echo "  RTKLIB binary:      $RTKLIB_BIN"
echo "  RTKLIB config:      $RTKLIB_CONF"
echo "  Satellite stream:   $CACHE_HOST:$CACHE_PORT"
echo "  VRS main:           $VRS_MAIN"
echo "  VRS verifier:       $VRS_VERIFY"
echo ""

# Function to cleanup on exit
cleanup() {
    echo -e "\n${YELLOW}[CLEANUP] Shutting down...${NC}"
    
    # Kill any background RTKLIB processes
    if pgrep -f "rtkrcv.*-sat" > /dev/null; then
        echo -e "${YELLOW}  Stopping RTKLIB...${NC}"
        pkill -f "rtkrcv.*-sat" || true
        sleep 2
    fi
    
    echo -e "${GREEN}✓ Cleanup complete${NC}"
}

# Set trap to cleanup on exit
trap cleanup EXIT

# Step 1: Start RTKLIB
echo -e "${BLUE}[STEP 1] Starting RTKLIB with satellite stream...${NC}"
echo -e "  Command: $RTKLIB_BIN -s -sat $CACHE_PORT -o $RTKLIB_CONF\n"

$RTKLIB_BIN -s -sat $CACHE_PORT -o "$RTKLIB_CONF" &
RTKLIB_PID=$!

echo -e "${GREEN}✓ RTKLIB started (PID: $RTKLIB_PID)${NC}"
echo -e "  Satellite stream listening on $CACHE_HOST:$CACHE_PORT\n"

# Wait for RTKLIB to initialize
echo -e "${YELLOW}[STEP 1] Waiting for RTKLIB to initialize...${NC}"
sleep 3

# Step 2: Start VRS (in background)
echo -e "${BLUE}[STEP 2] Starting VRS main application...${NC}"
echo -e "  Command: python3 $VRS_MAIN\n"

cd /home/stefan/DEV/Geopp-SSRZ-Python-Demo

# Run VRS in background, but capture output
python3 src/main.py &
VRS_PID=$!

echo -e "${GREEN}✓ VRS started (PID: $VRS_PID)${NC}\n"

# Wait for VRS to start processing
sleep 5

# Step 3: Run verification
echo -e "${BLUE}[STEP 3] Starting parameter verification...${NC}"
echo -e "  Command: python3 $VRS_VERIFY\n"

echo -e "${YELLOW}═══════════════════════════════════════════════════════════${NC}"
python3 src/vrs_parameter_verifier.py
echo -e "${YELLOW}═══════════════════════════════════════════════════════════${NC}\n"

echo -e "${GREEN}✓ Verification complete${NC}"

# Keep running
echo -e "\n${BLUE}[INFO] System is running:${NC}"
echo -e "  RTKLIB:     PID $RTKLIB_PID (port $CACHE_PORT)"
echo -e "  VRS:        PID $VRS_PID"
echo -e "${YELLOW}Press Ctrl+C to stop...${NC}\n"

wait
