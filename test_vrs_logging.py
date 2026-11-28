#!/usr/bin/env python3
"""
Quick test to verify VRS logging redirects to /tmp/VRS.log
"""

import sys
sys.path.insert(0, '/home/stefan/DEV/Geopp-SSRZ-Python-Demo/src')

from vrs_stderr_redirect import configure_vrs_stderr

print("BEFORE: This should only go to console")

# Configure logging
configure_vrs_stderr("/tmp/VRS.log")

print("[TEST] This message should appear in BOTH console AND /tmp/VRS.log")
print("[TEST-1] First test message")
print("[TEST-2] Second test message")

# Check the log file
print("\n" + "="*80)
print("Contents of /tmp/VRS.log:")
print("="*80)

try:
    with open("/tmp/VRS.log", 'r') as f:
        print(f.read())
except Exception as e:
    print(f"Error reading log file: {e}")
