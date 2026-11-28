#!/usr/bin/env python3
"""
Test script: Extract ephemeris from VRS and RTKLIB and compare i0 values.
"""
import sys
sys.path.insert(0, '/home/stefan/DEV/Geopp-SSRZ-Python-Demo/src')

import time
import threading
from ntrip_ephemeris_stream import NTRIPEphemerisStream
from rtklib_sat_cache_v2 import RKTLIBSatelliteCache

vrs_ephemeris = {}
rtklib_ephemeris = {}

def on_eph_update(nav_data):
    """Capture VRS ephemeris."""
    with nav_data.lock:
        vrs_ephemeris.update({k: v for k, v in nav_data.decoder.gps_ephs.items()})

# Start NTRIP ephemeris stream
print("[TEST] Starting VRS ephemeris stream...")
eph_stream = NTRIPEphemerisStream(
    'caster.gepos.sapos.de', 2101, 'ZSS-EPH-DE',
    ephemeris_update_callback=on_eph_update
)
eph_stream.start()

# Start RTKLIB cache
print("[TEST] Starting RTKLIB cache...")
rtklib_cache = RKTLIBSatelliteCache('127.0.0.1', 2107)
cache_thread = threading.Thread(target=rtklib_cache.run, daemon=True)
cache_thread.start()

# Wait for data
print("[TEST] Collecting data for 20 seconds...")
time.sleep(20)

# Compare
print("\n=== GPS EPHEMERIS COMPARISON ===")
print(f"VRS satellites: {len(vrs_ephemeris)}")
print(f"RTKLIB satellites: {len(rtklib_cache.satellite_data)}")

if vrs_ephemeris:
    sat_id = list(vrs_ephemeris.keys())[0]
    vrs_eph = vrs_ephemeris[sat_id]
    
    if sat_id in rtklib_cache.satellite_data:
        rtklib_eph = rtklib_cache.satellite_data[sat_id]
        
        print(f"\nSatellite G{sat_id:02d}:")
        print(f"  VRS i0: {vrs_eph.get('i0'):.10f} rad ({vrs_eph.get('i0')*180/3.14159:.2f}°)")
        print(f"  RTKLIB i0: {rtklib_eph.get('i0'):.10f} rad ({rtklib_eph.get('i0')*180/3.14159:.2f}°)")
        print(f"  Difference: {abs(vrs_eph.get('i0') - rtklib_eph.get('i0')):.10f} rad")
    else:
        print(f"\nSat {sat_id} not in RTKLIB")
else:
    print("\nNo VRS ephemeris collected")

eph_stream.stop()
print("\n[TEST] Done")
