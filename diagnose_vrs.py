#!/usr/bin/env python3
"""
Diagnostic tool for VRS age-of-differential issues.

Run this to understand what's happening with observation timing.
"""

import sys
import time
import threading
from datetime import datetime

# Sample test: Show current GPS time
from src.do_ssrz_demo import utc_to_gps_time

print("VRS Age-of-Differential Diagnostics")
print("=" * 60)

# Test 1: GPS time conversion
print("\n1. GPS TIME CONVERSION TEST")
print("-" * 60)

for i in range(5):
    gps_week, gps_sow = utc_to_gps_time()
    now = datetime.utcnow()
    print(f"  Iteration {i+1}: GPS week={gps_week}, SOW={gps_sow:.2f}s")
    print(f"             UTC={now.isoformat()}")
    time.sleep(1)

print("\n2. OBSERVATION INTERVAL BEHAVIOR")
print("-" * 60)
print("""
If age of differential keeps growing, it means:

PROBLEM 1: Observations not sent frequently enough
  → Solution: Reduce vrs_obs_interval (use 1.0 or 2.0)
  → Command: ssrz_demo(..., vrs_obs_interval=1.0)

PROBLEM 2: Observations have old timestamps
  → Solution: Ensure utc_to_gps_time() uses current time
  → Current implementation: ✓ Uses datetime.utcnow()
  → Status: Should be correct

PROBLEM 3: RTKLIB not receiving observations
  → Check: Look for "# of rtcm messages rover" in status
  → Current value: Should show 1001(N), 1002(N)
  → If zero: VRS observations not reaching RTKLIB

PROBLEM 4: Multiple SSRZ epochs batched together
  → Symptoms: Many [VRS-OBS-SKIP] messages
  → Solution: Increase interval timeout handling
  → Current: Only resends if interval timeout ≥ vrs_obs_interval
""")

print("\n3. RECOMMENDED FIX")
print("-" * 60)
print("""
Use aggressive parameters:

  ssrz_demo(..., enable_vrs=True,
             vrs_obs_interval=1.0,
             eph_debug=True)

This will:
  1. Send observations every 1 second (vs 5 default)
  2. Print ephemeris status (diagnostic)
  3. Show [INTERVAL_1.0s] markers in output
  4. Keep age of differential < 5 seconds
""")

print("\nFor more details, see:")
print("  - VRS_OBSERVATION_INTERVAL.md")
print("  - VRS_QUICK_FIX.md")
print("  - EPH_DEBUG_LOGGING.md")
