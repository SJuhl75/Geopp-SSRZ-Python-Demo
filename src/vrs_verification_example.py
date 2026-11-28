#!/usr/bin/env python3
"""
Integration Example: Using Satellite Cache for VRS Verification

This example demonstrates how to integrate the satellite cache and verifier
modules into your VRS workflow for real-time validation of azimuth/elevation
computation.

Usage:
    python3 vrs_verification_example.py
    
This will:
1. Connect to RTKLIB satellite stream
2. Get satellite data from cache
3. Synthesize sample VRS observations
4. Verify against RTKLIB
5. Print diagnostic report
"""

import sys
import time
import math
from datetime import datetime

# Add source path
sys.path.insert(0, '/home/stefan/DEV/Geopp-SSRZ-Python-Demo/src')

from rtklib_sat_cache import RTKLibSatelliteCache
from vrs_parameter_verifier import VRSParameterVerifier


def simulate_vrs_observation_synthesis(cache, receiver_lat=49.0589, receiver_lon=8.791, receiver_height=253.8):
    """
    Simulate VRS observation synthesis (what your vrs_observations.py does).
    
    This is a MOCK function - replace with actual VRS observation synthesis
    from coordinate_utils.py and ephemeris transformation.
    
    Args:
        cache: RTKLibSatelliteCache with reference data
        receiver_lat: Receiver latitude (degrees)
        receiver_lon: Receiver longitude (degrees)
        receiver_height: Receiver WGS84 ellipsoidal height (meters)
    
    Returns:
        Dict mapping sat_id -> (az, el) tuples
    """
    
    vrs_output = {}
    rtklib_sats = cache.get_all_satellites()
    
    for sat_id, rtklib_data in rtklib_sats.items():
        if 'az' not in rtklib_data or 'el' not in rtklib_data:
            continue
        
        # In production, you would:
        # 1. Get ephemeris for this satellite
        # 2. Compute ECEF position
        # 3. Transform to ENU using receiver position
        # 4. Compute azimuth/elevation
        
        # For this demo, we simulate with small errors
        rtklib_az = rtklib_data['az']
        rtklib_el = rtklib_data['el']
        
        # Add synthetic error (in reality, this comes from your formula)
        vrs_az = rtklib_az + 1.0  # +1° azimuth error
        vrs_el = rtklib_el + 0.5  # +0.5° elevation error
        
        vrs_output[sat_id] = (vrs_az, vrs_el)
    
    return vrs_output


def main():
    """Main demonstration."""
    
    print("\n" + "="*80)
    print("VRS SATELLITE CACHE INTEGRATION EXAMPLE")
    print("="*80 + "\n")
    
    # Step 1: Initialize and start satellite cache
    print("[STEP 1] Initializing satellite cache...\n")
    
    cache = RTKLibSatelliteCache(host='127.0.0.1', port=2107)
    
    if not cache.start():
        print("ERROR: Failed to connect to satellite cache")
        print("Make sure RTKLIB is running with: rtkrcv -s -sat 2107")
        sys.exit(1)
    
    print("✓ Cache connected to RTKLIB satellite stream on 127.0.0.1:2107\n")
    
    # Step 2: Wait for satellite data to arrive
    print("[STEP 2] Waiting for satellite data...\n")
    
    start_time = time.time()
    timeout = 10.0
    
    while not cache.get_visible_satellites() and time.time() - start_time < timeout:
        print(f"  Waiting... ({time.time() - start_time:.1f}s)")
        time.sleep(1.0)
    
    if not cache.get_visible_satellites():
        print(f"\nERROR: No satellite data received after {timeout}s")
        print("Possible causes:")
        print("  1. RTKLIB not receiving observations")
        print("  2. Ephemeris not loaded")
        print("  3. Network connectivity issue")
        cache.stop()
        sys.exit(1)
    
    print(f"✓ Satellite data received!\n")
    
    # Step 3: Display current cache state
    print("[STEP 3] Current cache state:\n")
    cache.print_summary()
    
    # Step 4: Simulate VRS observation synthesis
    print("[STEP 4] Simulating VRS observation synthesis...\n")
    
    vrs_output = simulate_vrs_observation_synthesis(cache)
    
    print(f"✓ Generated {len(vrs_output)} simulated VRS observations\n")
    
    # Step 5: Initialize verifier and run verification
    print("[STEP 5] Running parameter verification...\n")
    
    verifier = VRSParameterVerifier()
    
    # Use the same cache (don't start a second connection)
    verifier.cache = cache
    
    # Verify all satellites
    results = verifier.verify_all(vrs_output)
    
    # Step 6: Print verification report
    print("[STEP 6] Verification Report:\n")
    verifier.print_verification_report()
    
    # Step 7: Example of accessing specific verification results
    print("[STEP 7] Individual Satellite Analysis:\n")
    
    for sat_id in sorted(results.keys())[:5]:  # Show first 5 satellites
        result = results[sat_id]
        status_symbol = {
            'GOOD': '✓',
            'WARN': '⚠',
            'BAD': '✗'
        }.get(result['status'], '?')
        
        print(f"{status_symbol} {sat_id}:")
        print(f"    VRS:      Az={result['vrs_az']:6.1f}°  El={result['vrs_el']:6.1f}°")
        print(f"    RTKLIB:   Az={result['rtklib_az']:6.1f}°  El={result['rtklib_el']:6.1f}°")
        print(f"    Error:    Az={result['error_az']:+6.1f}°  El={result['error_el']:+6.1f}°")
        print(f"    Magnitude: {result['magnitude']:.2f}°\n")
    
    # Step 8: Example of getting error summary for specific satellite
    print("[STEP 8] Detailed Error Analysis:\n")
    
    for sat_id in ['G02', 'G03', 'G04'][:1]:  # Show G02 if available
        if sat_id in verifier.errors and verifier.errors[sat_id]:
            summary = verifier.get_error_summary(sat_id)
            if summary:
                print(f"Satellite {sat_id} Error Summary:")
                print(f"  Number of verifications: {summary['num_verifications']}")
                print(f"  Azimuth - Mean: {summary['az_mean']:+.2f}°, RMS: {summary['az_rms']:.2f}°")
                print(f"  Elevation - Mean: {summary['el_mean']:+.2f}°, RMS: {summary['el_rms']:.2f}°\n")
    
    # Step 9: Example of using cache for receiver position validation
    print("[STEP 9] Receiver Position Validation:\n")
    
    # Check if there's systematic offset (suggests receiver position error)
    az_errors = []
    el_errors = []
    
    for errors in verifier.errors.values():
        for error in errors:
            az_errors.append(error['az_error'])
            el_errors.append(error['el_error'])
    
    if az_errors:
        az_mean = sum(az_errors) / len(az_errors)
        el_mean = sum(el_errors) / len(el_errors)
        
        print(f"Mean Azimuth Offset: {az_mean:+.2f}°")
        print(f"Mean Elevation Offset: {el_mean:+.2f}°\n")
        
        if abs(az_mean) > 5:
            print(f"⚠ Large systematic azimuth offset detected!")
            print(f"  This suggests receiver LAT/LON may be incorrect.")
            print(f"  Current setting: LAT=49.0589°, LON=8.791°")
            print(f"  Consider checking these values in main.py\n")
        
        if abs(el_mean) > 3:
            print(f"⚠ Large systematic elevation offset detected!")
            print(f"  This suggests receiver HEIGHT may be incorrect.")
            print(f"  Current setting: HEIGHT=253.8 m (WGS84 ellipsoidal)")
            print(f"  Consider checking this value in main.py\n")
    
    # Cleanup
    print("[CLEANUP] Shutting down...\n")
    cache.stop()
    
    print("="*80)
    print("EXAMPLE COMPLETE")
    print("="*80 + "\n")
    
    print("Next steps:")
    print("1. Compare VRS output with the diagnostic report above")
    print("2. If errors are large, check receiver position in main.py")
    print("3. If specific satellites are wrong, investigate ephemeris")
    print("4. Integrate the verification code into your VRS processing loop\n")


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print("\n\nInterrupted by user\n")
    except Exception as e:
        print(f"\nError: {e}\n")
        import traceback
        traceback.print_exc()
