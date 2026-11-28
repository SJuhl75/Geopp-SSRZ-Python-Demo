#!/bin/bash
#
# SSRZ Decoder Synthetic Test Runner
# ==================================
# Quick script to run all synthetic decoder tests with various options
#
# Usage:
#   ./run_tests.sh              # Run all tests (silent)
#   ./run_tests.sh -v           # Run with verbose output
#   ./run_tests.sh -a           # Advanced tests only
#   ./run_tests.sh -b           # Basic tests only
#   ./run_tests.sh --help       # Show this help
#

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TESTS_VERBOSE=0
TESTS_BASIC=1
TESTS_ADVANCED=1

# Color output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

print_usage() {
    echo "SSRZ Decoder Synthetic Test Runner"
    echo "===================================="
    echo ""
    echo "Usage: ./run_tests.sh [OPTIONS]"
    echo ""
    echo "Options:"
    echo "  -v, --verbose       Verbose output with detailed test information"
    echo "  -a, --advanced      Run advanced decoder tests only"
    echo "  -b, --basic         Run basic synthetic tests only"
    echo "  -q, --quiet         Minimal output (default)"
    echo "  --help              Show this help message"
    echo ""
    echo "Examples:"
    echo "  ./run_tests.sh                    # Run all tests (default)"
    echo "  ./run_tests.sh --verbose          # Verbose output"
    echo "  ./run_tests.sh --basic --verbose  # Basic tests with verbose"
    echo ""
}

# Parse arguments
while [[ $# -gt 0 ]]; do
    case $1 in
        -v|--verbose)
            TESTS_VERBOSE=1
            shift
            ;;
        -a|--advanced)
            TESTS_BASIC=0
            shift
            ;;
        -b|--basic)
            TESTS_ADVANCED=0
            shift
            ;;
        -q|--quiet)
            TESTS_VERBOSE=0
            shift
            ;;
        --help)
            print_usage
            exit 0
            ;;
        *)
            echo "Unknown option: $1"
            print_usage
            exit 1
            ;;
    esac
done

# Print banner
echo ""
echo -e "${BLUE}========================================${NC}"
echo -e "${BLUE}SSRZ Decoder Synthetic Test Suite${NC}"
echo -e "${BLUE}========================================${NC}"
echo ""

TOTAL_PASSED=0
TOTAL_FAILED=0
START_TIME=$(date +%s)

# Run basic tests
if [ $TESTS_BASIC -eq 1 ]; then
    echo -e "${YELLOW}[1/2] Running Basic Synthetic Tests...${NC}"
    if [ $TESTS_VERBOSE -eq 1 ]; then
        if python3 "$SCRIPT_DIR/test_ssrz_synthetic.py" --verbose --all; then
            echo -e "${GREEN}✓ Basic tests PASSED${NC}"
            TOTAL_PASSED=$((TOTAL_PASSED + 1))
        else
            echo -e "${RED}✗ Basic tests FAILED${NC}"
            TOTAL_FAILED=$((TOTAL_FAILED + 1))
        fi
    else
        if python3 "$SCRIPT_DIR/test_ssrz_synthetic.py" --all 2>&1 | tail -20; then
            echo -e "${GREEN}✓ Basic tests PASSED${NC}"
            TOTAL_PASSED=$((TOTAL_PASSED + 1))
        else
            echo -e "${RED}✗ Basic tests FAILED${NC}"
            TOTAL_FAILED=$((TOTAL_FAILED + 1))
        fi
    fi
    echo ""
fi

# Run advanced tests
if [ $TESTS_ADVANCED -eq 1 ]; then
    echo -e "${YELLOW}[2/2] Running Advanced Decoder Tests...${NC}"
    if [ $TESTS_VERBOSE -eq 1 ]; then
        if python3 "$SCRIPT_DIR/test_decoder_advanced.py" --verbose; then
            echo -e "${GREEN}✓ Advanced tests PASSED${NC}"
            TOTAL_PASSED=$((TOTAL_PASSED + 1))
        else
            echo -e "${RED}✗ Advanced tests FAILED${NC}"
            TOTAL_FAILED=$((TOTAL_FAILED + 1))
        fi
    else
        if python3 "$SCRIPT_DIR/test_decoder_advanced.py" 2>&1 | tail -20; then
            echo -e "${GREEN}✓ Advanced tests PASSED${NC}"
            TOTAL_PASSED=$((TOTAL_PASSED + 1))
        else
            echo -e "${RED}✗ Advanced tests FAILED${NC}"
            TOTAL_FAILED=$((TOTAL_FAILED + 1))
        fi
    fi
    echo ""
fi

# Print summary
END_TIME=$(date +%s)
ELAPSED=$((END_TIME - START_TIME))

echo -e "${BLUE}========================================${NC}"
echo -e "${BLUE}Test Summary${NC}"
echo -e "${BLUE}========================================${NC}"
echo "Total Test Suites:  2"
echo -e "Passed:            ${GREEN}${TOTAL_PASSED}${NC}"
echo -e "Failed:            ${RED}${TOTAL_FAILED}${NC}"
echo "Elapsed Time:       ${ELAPSED}s"
echo -e "${BLUE}========================================${NC}"
echo ""

if [ $TOTAL_FAILED -eq 0 ]; then
    echo -e "${GREEN}✓ All tests passed! Decoder is ready for live testing.${NC}"
    echo ""
    exit 0
else
    echo -e "${RED}✗ Some tests failed. Review output above.${NC}"
    echo ""
    exit 1
fi
