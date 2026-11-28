#!/usr/bin/env python3
"""
Quick test script for satellite stream on port 2107
Demonstrates cache and verifier usage with live RTKLIB data
"""

import time
from rtklib_sat_cache_v2 import RTKLibSatelliteCacheV2
from vrs_parameter_verifier_v2 import VRSParameterVerifierV2


def test_cache_only():
    """Test cache independently"""
    print("\n" + "="*100)
    print("TEST 1: CACHE ONLY - Reading satellite data from port 2107")
    print("="*100)
    
    cache = RTKLibSatelliteCacheV2(host='127.0.0.1', port=2107)
    cache.start()
    
    print("\nWaiting for data (5 seconds)...")
    time.sleep(5)
    
    print(f"\n✓ Connected and received {cache.message_count} messages")
    print(f"✓ Cached {len(cache.satellites)} satellites")
    
    cache.print_summary()
    
    cache.stop()


def test_verifier_with_vrs_data():
    """Test verifier with sample VRS data"""
    print("\n" + "="*100)
    print("TEST 2: VERIFIER - Comparing VRS data against RTKLIB")
    print("="*100)
    
    verifier = VRSParameterVerifierV2(rtklib_host='127.0.0.1', rtklib_port=2107)
    verifier.start_cache()
    
    print("\nWaiting for RTKLIB data (3 seconds)...")
    time.sleep(3)
    
    # Sample VRS data (with small errors for demonstration)
    vrs_data = {
        'G01': {'az': 132.5, 'el': 60.0, 'x': 20.0, 'y': 11.2, 'z': 13.5},
        'G02': {'az': 137.5, 'el': 27.0, 'x': 20.5, 'y': 17.0, 'z': 3.0},
        'G03': {'az': 1.0, 'el': 80.5, 'x': 14.5, 'y': 2.3, 'z': 22.0},
    }
    
    print(f"\nVerifying {len(vrs_data)} satellites...")
    results = verifier.verify_all(vrs_data)
    
    # Print report
    verifier.print_verification_report()
    
    verifier.stop_cache()


def test_get_satellite_data():
    """Test direct satellite data retrieval"""
    print("\n" + "="*100)
    print("TEST 3: DIRECT ACCESS - Getting satellite data for specific satellites")
    print("="*100)
    
    cache = RTKLibSatelliteCacheV2(host='127.0.0.1', port=2107)
    cache.start()
    
    print("\nWaiting for data (3 seconds)...")
    time.sleep(3)
    
    test_sats = ['G01', 'G02', 'G03']
    
    print(f"\n{'SAT':<6} {'AZ':<10} {'EL':<10} {'X(Mm)':<12} {'Y(Mm)':<12} {'Z(Mm)':<12} {'e':<10} {'M':<10}")
    print("-"*90)
    
    for sat_id in test_sats:
        sat = cache.get_satellite(sat_id)
        if sat:
            print(f"{sat_id:<6} {sat['az']:<10.1f} {sat['el']:<10.1f} {sat['x']:<12.3f} {sat['y']:<12.3f} {sat['z']:<12.3f} {sat['e']:<10.6f} {sat['M']:<10.4f}")
        else:
            print(f"{sat_id:<6} {'N/A':<10} {'N/A':<10} {'N/A':<12} {'N/A':<12} {'N/A':<12} {'N/A':<10} {'N/A':<10}")
    
    cache.stop()


if __name__ == '__main__':
    import sys
    
    if len(sys.argv) > 1:
        test = sys.argv[1].lower()
        if test == '1':
            test_cache_only()
        elif test == '2':
            test_verifier_with_vrs_data()
        elif test == '3':
            test_get_satellite_data()
        else:
            print("Unknown test. Usage: python3 test_sat_stream.py [1|2|3|all]")
    else:
        # Run all tests
        test_cache_only()
        test_get_satellite_data()
        test_verifier_with_vrs_data()
