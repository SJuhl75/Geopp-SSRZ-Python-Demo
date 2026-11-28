#!/usr/bin/env python3
"""
Compare ephemeris values between VRS and RTKLIB.
This helps identify corruption in VRS RTCM3 processing.
"""

import sys
sys.path.insert(0, '/home/stefan/DEV/Geopp-SSRZ-Python-Demo/src')

from ntrip_ephemeris_client import RTCM3EphemerisParser
from rtklib_sat_cache_v2 import RKTLIBSatelliteCache
import threading

def compare_ephemeris():
    """Collect ephemeris from both VRS and RTKLIB and compare."""
    
    # Initialize NTRIP ephemeris stream
    from ntrip_ephemeris_stream import NTRIPEphemerisStream
    
    vrs_eph = {}
    rtklib_eph = {}
    
    def on_ephemeris_update(nav_data):
        """Callback when ephemeris is updated."""
        # Copy current ephemeris
        with nav_data.lock:
            vrs_eph['gps'] = dict(nav_data.decoder.gps_ephs)
    
    # Start NTRIP stream
    eph_stream = NTRIPEphemerisStream(
        caster='caster.gepos.sapos.de',
        port=2101,
        mount_point='ZSS-EPH-DE',
        ephemeris_update_callback=on_ephemeris_update
    )
    eph_stream.start()
    
    # Start RTKLIB cache
    rtklib_cache = RKTLIBSatelliteCache('127.0.0.1', 2107)
    cache_thread = threading.Thread(target=rtklib_cache.run, daemon=True)
    cache_thread.start()
    
    # Wait for data collection
    print("Collecting ephemeris...")
    import time
    time.sleep(10)
    
    # Compare
    if vrs_eph.get('gps') and rtklib_cache.satellite_data:
        print("\n=== GPS Ephemeris Comparison ===")
        for sat_id in sorted(vrs_eph['gps'].keys()):
            if sat_id in rtklib_cache.satellite_data:
                vrs_sat = vrs_eph['gps'][sat_id]
                rtklib_sat = rtklib_cache.satellite_data[sat_id]
                
                print(f"\nSatellite G{sat_id:02d}:")
                print(f"  i0 (VRS): {vrs_sat.get('i0', 0):.10f} rad ({vrs_sat.get('i0', 0)*180/3.14159:.2f}°)")
                print(f"  i0 (RTKLIB): {rtklib_sat.get('i0', 0):.10f} rad ({rtklib_sat.get('i0', 0)*180/3.14159:.2f}°)")
                print(f"  Difference: {abs(vrs_sat.get('i0', 0) - rtklib_sat.get('i0', 0)):.10f} rad")
                
                print(f"  sqrt_a (VRS): {vrs_sat.get('sqrt_a', 0):.6f} m")
                print(f"  sqrt_a (RTKLIB): {rtklib_sat.get('sqrt_a', 0):.6f} m")
    else:
        print("Not enough data collected")
    
    eph_stream.stop()

if __name__ == '__main__':
    compare_ephemeris()
