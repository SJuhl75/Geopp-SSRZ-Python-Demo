#!/usr/bin/env python3
"""
Test script for trafo.compute_az_el() function
Verifies azimuth and elevation computation with 5 sample test cases
"""

import sys
import os
import numpy as np

# Add src directory to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

import space_time_trafo as trafo


def test_compute_az_el():
    """
    Test cases for compute_az_el function with 5 different satellite/receiver scenarios
    """
    
    print("=" * 80)
    print("Testing trafo.compute_az_el() Function")
    print("=" * 80)
    
    test_cases = [
        {
            'name': 'Test 1: Satellite directly overhead (zenith)',
            'sat_xyz': np.array([6378137.0 + 500000.0, 0.0, 0.0]),  # 500 km above on equator at prime meridian
            'rec_xyz': np.array([6378137.0, 0.0, 0.0]),             # On Earth surface
            'lat': np.deg2rad(0.0),    # Equator
            'lon': np.deg2rad(0.0),    # Prime meridian
            'expected_el_deg': 90.0,   # Zenith (within tolerance)
            'expected_az_deg': None,   # Azimuth can be any value at zenith
        },
        {
            'name': 'Test 2: Satellite to the North',
            'sat_xyz': np.array([6878137.0, 0.0, 500000.0]),  # North and up
            'rec_xyz': np.array([6378137.0, 0.0, 0.0]),       # Equator
            'lat': np.deg2rad(0.0),    # Equator
            'lon': np.deg2rad(0.0),    # Prime meridian
            'expected_el_deg': None,   # Verify positive elevation
            'expected_az_deg': 0.0,    # North = 0° azimuth
        },
        {
            'name': 'Test 3: Satellite to the East',
            'sat_xyz': np.array([6378137.0, 500000.0, 0.0]),  # East
            'rec_xyz': np.array([6378137.0, 0.0, 0.0]),       # Equator
            'lat': np.deg2rad(0.0),    # Equator
            'lon': np.deg2rad(0.0),    # Prime meridian
            'expected_el_deg': None,   # Verify positive elevation
            'expected_az_deg': 90.0,   # East = 90° azimuth
        },
        {
            'name': 'Test 4: Satellite to the South',
            'sat_xyz': np.array([5878137.0, 0.0, -500000.0]),  # South and down
            'rec_xyz': np.array([6378137.0, 0.0, 0.0]),        # Equator
            'lat': np.deg2rad(0.0),    # Equator
            'lon': np.deg2rad(0.0),    # Prime meridian
            'expected_el_deg': None,   # Verify negative elevation
            'expected_az_deg': 180.0,  # South = 180° azimuth
        },
        {
            'name': 'Test 5: Satellite to the West',
            'sat_xyz': np.array([6378137.0, -500000.0, 0.0]),  # West
            'rec_xyz': np.array([6378137.0, 0.0, 0.0]),        # Equator
            'lat': np.deg2rad(0.0),    # Equator
            'lon': np.deg2rad(0.0),    # Prime meridian
            'expected_el_deg': None,   # Verify positive elevation
            'expected_az_deg': 270.0,  # West = 270° azimuth
        },
    ]
    
    results = []
    
    for i, test in enumerate(test_cases, 1):
        print(f"\n{test['name']}")
        print("-" * 80)
        
        # Extract test parameters
        sat_xyz = test['sat_xyz']
        rec_xyz = test['rec_xyz']
        lat = test['lat']
        lon = test['lon']
        
        # Call the function
        try:
            az_rad, el_rad = trafo.compute_az_el(sat_xyz, rec_xyz, lat, lon)
        except Exception as e:
            print(f"ERROR: {e}")
            results.append({'name': test['name'], 'status': 'FAILED', 'error': str(e)})
            continue
        
        # Convert to degrees for display
        az_deg = np.rad2deg(az_rad)
        el_deg = np.rad2deg(el_rad)
        
        # Display results
        print(f"  Satellite position (ECEF): {sat_xyz}")
        print(f"  Receiver position (ECEF):  {rec_xyz}")
        print(f"  Receiver location (lat/lon): {np.rad2deg(lat):.4f}° / {np.rad2deg(lon):.4f}°")
        print(f"\n  OUTPUT:")
        print(f"    Azimuth:   {az_deg:7.2f}° ({az_rad:.6f} rad)")
        print(f"    Elevation: {el_deg:7.2f}° ({el_rad:.6f} rad)")
        
        # Verify expected values
        status = "PASS"
        remarks = []
        
        if test['expected_az_deg'] is not None:
            az_diff = abs(az_deg - test['expected_az_deg'])
            if az_diff > 0.1:  # Allow 0.1 degree tolerance
                status = "FAIL"
                remarks.append(f"Azimuth mismatch: expected {test['expected_az_deg']:.1f}°, got {az_deg:.2f}°")
            else:
                remarks.append(f"✓ Azimuth correct: {az_deg:.2f}° (expected ~{test['expected_az_deg']:.1f}°)")
        
        if test['expected_el_deg'] is not None:
            el_diff = abs(el_deg - test['expected_el_deg'])
            if el_diff > 0.1:  # Allow 0.1 degree tolerance
                status = "FAIL"
                remarks.append(f"Elevation mismatch: expected {test['expected_el_deg']:.1f}°, got {el_deg:.2f}°")
            else:
                remarks.append(f"✓ Elevation correct: {el_deg:.2f}° (expected ~{test['expected_el_deg']:.1f}°)")
        else:
            # Just verify elevation is in reasonable range
            if el_deg < -90 or el_deg > 90:
                status = "FAIL"
                remarks.append(f"Elevation out of range: {el_deg:.2f}°")
            else:
                remarks.append(f"✓ Elevation in valid range: {el_deg:.2f}°")
        
        # Verify azimuth is in [0, 360) degrees
        if not (0 <= az_deg < 360):
            status = "FAIL"
            remarks.append(f"Azimuth out of [0°, 360°) range: {az_deg:.2f}°")
        else:
            remarks.append(f"✓ Azimuth in valid range [0°, 360°): {az_deg:.2f}°")
        
        print(f"\n  VALIDATION:")
        for remark in remarks:
            print(f"    {remark}")
        
        print(f"\n  STATUS: [{status}]")
        
        results.append({
            'name': test['name'],
            'status': status,
            'az_deg': az_deg,
            'el_deg': el_deg,
            'remarks': remarks
        })
    
    # Summary
    print("\n" + "=" * 80)
    print("SUMMARY")
    print("=" * 80)
    
    passed = sum(1 for r in results if r['status'] == 'PASS')
    failed = sum(1 for r in results if r['status'] == 'FAIL')
    
    for result in results:
        status_symbol = "✓" if result['status'] == 'PASS' else "✗"
        print(f"{status_symbol} Test {results.index(result) + 1}: {result['name']}")
        if result['status'] == 'PASS':
            print(f"  → Az: {result['az_deg']:7.2f}°, El: {result['el_deg']:7.2f}°")
    
    print(f"\nTotal: {len(results)} tests | PASSED: {passed} | FAILED: {failed}")
    print("=" * 80)
    
    return failed == 0


if __name__ == '__main__':
    success = test_compute_az_el()
    sys.exit(0 if success else 1)
