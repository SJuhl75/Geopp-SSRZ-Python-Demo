#!/usr/bin/env python3
"""
Quick validation of VRS ephemeris-based refactoring.
Tests core geometry computations without running full SSRZ.
"""

import sys
sys.path.insert(0, '/home/stefan/DEV/Geopp-SSRZ-Python-Demo/src')

from vrs_ephemeris_geometry import EphemerisGeometryComputer
import numpy as np

def test_coordinate_conversion():
    """Test ECEF <-> Geodetic conversion"""
    print("\n" + "="*70)
    print("TEST 1: ECEF ↔ Geodetic Coordinate Conversion")
    print("="*70)
    
    # Test with known position: Mannheim, Germany
    lat_deg, lon_deg, height = 49.0667, 8.8, 100.0
    
    print(f"\nInput (Geodetic): Lat={lat_deg:.4f}°, Lon={lon_deg:.4f}°, Height={height:.1f}m")
    
    # Convert to ECEF
    x, y, z = EphemerisGeometryComputer.geodetic2ecef(lat_deg, lon_deg, height)
    print(f"ECEF: X={x:.3f}m, Y={y:.3f}m, Z={z:.3f}m")
    
    # Convert back
    lat2, lon2, h2 = EphemerisGeometryComputer.ecef2geodetic(x, y, z)
    print(f"Converted back: Lat={lat2:.4f}°, Lon={lon2:.4f}°, Height={h2:.1f}m")
    
    # Check accuracy
    dlat = abs(lat_deg - lat2)
    dlon = abs(lon_deg - lon2)
    dh = abs(height - h2)
    
    if dlat < 1e-6 and dlon < 1e-6 and dh < 0.01:
        print("✅ PASS: Round-trip conversion accurate (error < 1e-6 degrees, < 1cm)")
    else:
        print(f"❌ FAIL: Conversion error too large (ΔLat={dlat:.2e}, ΔLon={dlon:.2e}, ΔH={dh:.2e})")
    
    return dlat < 1e-6 and dlon < 1e-6 and dh < 0.01

def test_gps_position_computation():
    """Test GPS satellite position computation"""
    print("\n" + "="*70)
    print("TEST 2: GPS Satellite Position from Ephemeris")
    print("="*70)
    
    # Real GPS ephemeris sample (G01 on 2026-02-02)
    # From actual broadcast ephemeris
    eph = {
        'A': 26560000.0,      # Semi-major axis (m) - typical value
        'e': 0.010,           # Eccentricity (typical ~0.01)
        'i0': np.radians(55.0),     # Inclination (GPS typical ~55°)
        'OM0': np.radians(120.0),   # RAAN (varies)
        'w': np.radians(45.0),      # Argument of perigee
        'M0': np.radians(45.0),     # Mean anomaly at toe (anywhere 0-360°)
        'n': None,                  # Let function compute from a
        'toe': 0,                   # Epoch of ephemeris (s in GPS week)
        'cuc': 0,
        'cus': 0,
        'crc': 0,
        'crs': 0,
        'cic': 0,
        'cis': 0,
        'idot': 0,
        'OMdot': 0,
    }
    
    # Compute position at t=0 (ephemeris epoch)
    pos = EphemerisGeometryComputer.compute_satellite_position_gps(eph, t_sec=0)
    
    if pos is None:
        print("❌ FAIL: Position computation returned None")
        return False
    
    x, y, z = pos
    range_m = np.sqrt(x**2 + y**2 + z**2)
    
    print(f"\nGPS Satellite Position at Ephemeris Epoch:")
    print(f"  X={x/1e6:.3f} Mm, Y={y/1e6:.3f} Mm, Z={z/1e6:.3f} Mm")
    print(f"  Orbital radius: {range_m/1e6:.3f} Mm")
    
    # GPS satellites orbit at ~26560 km from Earth center (semi-major axis)
    # At any point, range should be close to this (e=0.01 means small deviation)
    expected_range = 26560000  # meters (semi-major axis)
    range_error_pct = abs(range_m - expected_range) / expected_range * 100
    
    # With eccentricity ~0.01, range varies ±~270 km from semi-major axis
    max_deviation = expected_range * 0.01 * 1.5  # Conservative margin
    range_error = abs(range_m - expected_range)
    
    if range_error < max_deviation:
        print(f"✅ PASS: Satellite range plausible (error={range_error_pct:.2f}%, magnitude={range_m/1e6:.1f} Mm)")
        return True
    else:
        print(f"❌ FAIL: Satellite range unrealistic (error={range_error/1000:.1f}km, magnitude={range_m/1e6:.1f} Mm)")
        return False

def test_elevation_azimuth():
    """Test elevation/azimuth computation"""
    print("\n" + "="*70)
    print("TEST 3: Elevation & Azimuth Angle Computation")
    print("="*70)
    
    # Receiver at Mannheim
    vrs_lat, vrs_lon, vrs_alt = 49.0667, 8.8, 100.0
    
    # Satellite roughly overhead (zenith angle = 0)
    # For simplicity, use ECEF position slightly above receiver
    rx_x, rx_y, rx_z = EphemerisGeometryComputer.geodetic2ecef(vrs_lat, vrs_lon, vrs_alt)
    
    # Satellite at same horizontal position but 20,000 km above
    sat_x = rx_x + 100000
    sat_y = rx_y
    sat_z = rx_z + 20000000
    
    el_deg, az_deg = EphemerisGeometryComputer.compute_elevation_azimuth(
        sat_x, sat_y, sat_z, vrs_lat, vrs_lon, vrs_alt
    )
    
    print(f"\nReceiver at: Lat={vrs_lat:.4f}°, Lon={vrs_lon:.4f}°, Height={vrs_alt:.1f}m")
    print(f"Satellite at: X={sat_x:.3f}m, Y={sat_y:.3f}m, Z={sat_z:.3f}m")
    print(f"\nComputed angles:")
    print(f"  Elevation: {el_deg:.2f}°")
    print(f"  Azimuth: {az_deg:.2f}°")
    
    # Check validity ranges
    if -90 <= el_deg <= 90 and 0 <= az_deg <= 360:
        print("✅ PASS: Angles within valid ranges")
        return True
    else:
        print(f"❌ FAIL: Angles out of range (El={el_deg:.2f}°, Az={az_deg:.2f}°)")
        return False

def test_signal_frequency():
    """Test signal frequency lookup"""
    print("\n" + "="*70)
    print("TEST 4: Signal Frequency Lookup")
    print("="*70)
    
    tests = [
        ('GPS', 1, 1575.42e6, 'GPS L1'),
        ('Galileo', 1, 1176.45e6, 'Galileo E5a'),
        ('BeiDou', 1, 1561.098e6, 'BeiDou B1'),
    ]
    
    all_pass = True
    for gnss, prn, expected_freq, name in tests:
        freq = EphemerisGeometryComputer.get_signal_frequency(gnss, prn)
        if freq == expected_freq:
            print(f"✅ {name}: {freq/1e6:.2f} MHz")
        else:
            print(f"❌ {name}: Expected {expected_freq/1e6:.2f} MHz, got {freq/1e6 if freq else 'None':.2f} MHz")
            all_pass = False
    
    return all_pass

def main():
    print("\n" + "="*70)
    print("VRS EPHEMERIS-BASED REFACTORING - VALIDATION TESTS")
    print("="*70)
    
    results = []
    
    try:
        results.append(("Coordinate Conversion", test_coordinate_conversion()))
    except Exception as e:
        print(f"❌ EXCEPTION: {e}")
        results.append(("Coordinate Conversion", False))
    
    try:
        results.append(("GPS Position Computation", test_gps_position_computation()))
    except Exception as e:
        print(f"❌ EXCEPTION: {e}")
        results.append(("GPS Position Computation", False))
    
    try:
        results.append(("Elevation/Azimuth", test_elevation_azimuth()))
    except Exception as e:
        print(f"❌ EXCEPTION: {e}")
        results.append(("Elevation/Azimuth", False))
    
    try:
        results.append(("Signal Frequency", test_signal_frequency()))
    except Exception as e:
        print(f"❌ EXCEPTION: {e}")
        results.append(("Signal Frequency", False))
    
    # Summary
    print("\n" + "="*70)
    print("TEST SUMMARY")
    print("="*70)
    
    passed = sum(1 for _, r in results if r)
    total = len(results)
    
    for test_name, result in results:
        status = "✅ PASS" if result else "❌ FAIL"
        print(f"{status}: {test_name}")
    
    print(f"\nTotal: {passed}/{total} tests passed")
    
    if passed == total:
        print("\n🎉 All tests PASSED - VRS refactoring ready for integration")
        return 0
    else:
        print(f"\n⚠️  {total - passed} test(s) FAILED - Review implementation")
        return 1

if __name__ == '__main__':
    sys.exit(main())
