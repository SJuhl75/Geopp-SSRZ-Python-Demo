#!/usr/bin/env python3
"""
VRS DEBUG INTEGRATION TEST - Quick verification

This script tests the integrated VRS calculation debugging system
by synthesizing observations and comparing against RTKLIB reference.
"""

import sys
import time
import math
import numpy as np

# Import VRS observation synthesizer
try:
    from vrs_observations import VRSObservationSynthesizer
    from rtklib_sat_cache_v2 import RTKLibSatelliteCacheV2
    print("[TEST] Imports successful", file=sys.stderr, flush=True)
except ImportError as e:
    print(f"[ERROR] Import failed: {e}", file=sys.stderr, flush=True)
    sys.exit(1)

def test_vrs_debug_integration():
    """Test VRS observation synthesis with integrated debugging."""
    
    print("\n" + "="*80, file=sys.stderr, flush=True)
    print("VRS DEBUG INTEGRATION TEST", file=sys.stderr, flush=True)
    print("="*80, file=sys.stderr, flush=True)
    
    # Receiver position (Mannheim, Germany)
    LAT = 49.0589
    LON = 8.7910
    HEIGHT = 253.8
    
    print(f"\n[INIT] Receiver: Lat={LAT}° Lon={LON}° Height={HEIGHT}m", file=sys.stderr, flush=True)
    
    # Create VRS synthesizer with debugging enabled
    synthesizer = VRSObservationSynthesizer(LAT, LON, HEIGHT)
    print(f"[INIT] VRS synthesizer created", file=sys.stderr, flush=True)
    
    # Get RTKLIB satellite data for testing
    try:
        cache = RTKLibSatelliteCacheV2()
        if cache.start():
            print(f"[INIT] RTKLIB cache connected", file=sys.stderr, flush=True)
            
            # Wait for data
            time.sleep(1)
            
            # Get visible satellites
            visible_sats = cache.get_visible_satellites()
            print(f"[INIT] {len(visible_sats)} visible satellites from RTKLIB", file=sys.stderr, flush=True)
            
            if len(visible_sats) < 4:
                print(f"[WARNING] Only {len(visible_sats)} satellites visible (need at least 4)", file=sys.stderr, flush=True)
                cache.stop()
                return
            
            # Create synthetic satellite observations (with small intentional errors)
            satellites_in_view = []
            for i, sat_id in enumerate(visible_sats[:8]):  # Test first 8 satellites
                data = cache.get_satellite(sat_id)
                if data:
                    # Add small errors to test debugging
                    az_error = 0.3 if i % 2 == 0 else -0.2  # Alternate +/- errors
                    el_error = 0.2
                    
                    vrs_az = data['az'] + az_error
                    vrs_el = data['el'] + el_error
                    vrs_x = data['x'] * 1e6 + 2000  # 2km ECEF error
                    vrs_y = data['y'] * 1e6 + 1000
                    vrs_z = data['z'] * 1e6 + 500
                    
                    cnr = 45.0 + np.random.randn() * 2  # Random C/N0
                    
                    # Create the satellite tuple with full data
                    sat_tuple = (
                        int(sat_id[1:]),  # PRN as int
                        vrs_el,
                        vrs_az,
                        cnr,
                        vrs_x,  # ECEF X
                        vrs_y,  # ECEF Y
                        vrs_z,  # ECEF Z
                        0.0,  # vx (not used here)
                        0.0,  # vy
                        0.0,  # vz
                        0.0,  # clock bias
                        5.0,  # iono delay
                        2.0,  # tropo delay
                    )
                    satellites_in_view.append(sat_tuple)
                    
                    print(f"[SAT] {sat_id}: Az={vrs_az:6.2f}° El={vrs_el:6.2f}° ECEF=({vrs_x/1e6:7.3f},{vrs_y/1e6:7.3f},{vrs_z/1e6:7.3f})Mm", 
                          file=sys.stderr, flush=True)
            
            print(f"\n[SYNTH] Synthesizing observations with {len(satellites_in_view)} satellites", 
                  file=sys.stderr, flush=True)
            
            # Simulate GPS time
            gps_week = 2344
            gps_sow = 432000.0  # Friday noon
            
            # Synthesize observations (this will trigger debugging)
            print(f"\n[CALLING] synthesizer.synthesize_gps_observations()", file=sys.stderr, flush=True)
            mt1001, mt1002 = synthesizer.synthesize_gps_observations(gps_week, gps_sow, satellites_in_view)
            
            print(f"\n[RESULT] MT1001: {len(mt1001) if mt1001 else 0} bytes", file=sys.stderr, flush=True)
            print(f"[RESULT] MT1002: {len(mt1002) if mt1002 else 0} bytes", file=sys.stderr, flush=True)
            
            # Print debug summary
            print(f"\n[DEBUG] Printing calculation summary...", file=sys.stderr, flush=True)
            synthesizer.print_debug_summary()
            
            cache.stop()
            
            print(f"\n" + "="*80, file=sys.stderr, flush=True)
            print("[SUCCESS] VRS debug integration test completed", file=sys.stderr, flush=True)
            print("="*80 + "\n", file=sys.stderr, flush=True)
        else:
            print(f"[ERROR] Could not start RTKLIB cache", file=sys.stderr, flush=True)
    
    except Exception as e:
        print(f"[ERROR] Test failed: {e}", file=sys.stderr, flush=True)
        import traceback
        traceback.print_exc(file=sys.stderr)


if __name__ == '__main__':
    test_vrs_debug_integration()
