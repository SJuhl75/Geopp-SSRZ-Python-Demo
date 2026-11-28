#!/usr/bin/env python3
"""
Test script to diagnose time offset between VRS and RTKLIB
Directly reads cached RTKLIB data and compares with VRS ephemeris computations
"""

import sys
import time
sys.path.insert(0, '/home/stefan/DEV/Geopp-SSRZ-Python-Demo/src')

from rtklib_sat_cache_v2 import RTKLibSatelliteCacheV2
from coordinate_utils import compute_satellite_position_from_gps_ephemeris
from ntrip_ephemeris_client import NTRIPEphemerisClient
from do_ssrz_demo import read_observable_log
import numpy as np

# Start RTKLIB cache
print("[TEST-TIME-OFFSET] Starting RTKLIB cache reader...")
cache = RTKLibSatelliteCacheV2('127.0.0.1', 2107)
cache.start()

#  Give it time to connect
print("[TEST-TIME-OFFSET] Waiting for RTKLIB data...")
time.sleep(5)

# Get current satellites from RTKLIB
rtklib_sats = cache.get_all_satellites()
print(f"[TEST-TIME-OFFSET] RTKLIB has {len(rtklib_sats)} satellites cached")

if not rtklib_sats:
    print("[TEST-TIME-OFFSET] ❌ No RTKLIB data available")
    sys.exit(1)

# Load ephemeris from NTRIP (simulated - using test data)
print("[TEST-TIME-OFFSET] Loading ephemeris decoder...")
decoder = NTRIPEphemerisClient()

# Check for observable log for recent ephemeris (simulated current test)
try:
    obs_data = read_observable_log('src/test_data/obs_data_current.txt')
    if obs_data:
        gps_week_vrs = obs_data.get('gps_week')
        gps_sow_vrs = obs_data.get('gps_sow')
        print(f"[TEST-TIME-OFFSET] VRS GPS time from observable log: week={gps_week_vrs}, sow={gps_sow_vrs:.3f}s")
    else:
        print("[TEST-TIME-OFFSET] ⚠️ No current observable data, using fixed test time")
        gps_week_vrs = 2395  # Example week
        gps_sow_vrs = 86400.0 * 3  # Example: 3 days into week = 259200 seconds
except:
    print("[TEST-TIME-OFFSET] ⚠️ Could not load observable log")
    gps_week_vrs = 2395
    gps_sow_vrs = 86400.0 * 3

vrs_gps_time_abs = gps_week_vrs * 604800.0 + gps_sow_vrs
print(f"[TEST-TIME-OFFSET] VRS using absolute GPS time: {vrs_gps_time_abs:.1f}s")

# Now compare RTKLIB timestamps with VRS time
print("\n[TEST-TIME-OFFSET] Comparing timestamps between VRS and RTKLIB:")
print("=" * 90)

time_deltas = []
for sat_id, rtklib_data in list(rtklib_sats.items())[:10]:
    rtklib_ts = rtklib_data.get('timestamp', 'UNKNOWN')
    rtklib_x = rtklib_data.get('x')
    rtklib_y = rtklib_data.get('y')
    rtklib_z = rtklib_data.get('z')
    
    # Try to parse RTKLIB timestamp if it contains GPS times
    rtklib_time_str = str(rtklib_ts)
    
    print(f"\n{sat_id}:")
    print(f"  VRS GPS time:        {vrs_gps_time_abs:.1f}s (week={gps_week_vrs}, sow={gps_sow_vrs:.1f}s)")
    print(f"  RTKLIB timestamp:    {rtklib_ts}")
    print(f"  RTKLIB ECEF:         ({rtklib_x:.3f}Mm, {rtklib_y:.3f}Mm, {rtklib_z:.3f}Mm)")
    
    # Pattern match for GPS times in RTKLIB timestamp
    import re
    sow_match = re.search(r'(\d{1,5}):(\d{2}):(\d{2})', rtklib_time_str)  # HH:MM:SS format
    if sow_match:
        hours, mins, secs = int(sow_match.group(1)), int(sow_match.group(2)), int(sow_match.group(3))
        rtklib_sow = hours * 3600 + mins * 60 + secs
        rtklib_gps_time_abs = gps_week_vrs * 604800.0 + rtklib_sow  # Assume same week
        time_delta = vrs_gps_time_abs - rtklib_gps_time_abs
        time_deltas.append(abs(time_delta) )
        print(f"  ⏱️  Parsed RTKLIB sow: {rtklib_sow:.0f}s (from {rtklib_time_str})")
        print(f"  ⏱️  Time offset (VRS - RTKLIB): {time_delta:+.1f}s")
        
        # Estimate orbital error from time offset
        sat_velocity = 3.87e3  # m/s, typical GPS satellite orbital speed
        orbital_error = abs(time_delta) * sat_velocity
        print(f"  📍 Estimated orbital displacement: {orbital_error/1000:.1f} km (from {abs(time_delta):.0f}s time difference)")

# Summary
print("\n" + "=" * 90)
if time_deltas:
    median_delta = np.median(time_deltas)
    print(f"[TEST-TIME-OFFSET] Summary: Median time offset = {median_delta:.1f}s")
    if median_delta > 10:
        print(f"[TEST-TIME-OFFSET] ❌ CRITICAL: {median_delta:.1f}s time offset detected")
        print(f"[TEST-TIME-OFFSET]    This would cause ~{median_delta*3.87:.0f} km orbital displacement")
    else:
        print(f"[TEST-TIME-OFFSET] ✓ Time offset acceptable: {median_delta:.1f}s")
else:
    print("[TEST-TIME-OFFSET] ⚠️ Could not parse RTKLIB timestamps to identify offset")

cache.stop()
print("\n[TEST-TIME-OFFSET] Complete")
