#!/usr/bin/env python3
"""
Test script to compare VRS ephemeris decoding against RTKLIB.

This script loads the same RTCM3 stream and compares the decoded ephemeris
parameters and computed satellite positions to understand where divergence occurs.
"""

import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

import numpy as np
import math
from coordinate_utils import compute_satellite_position_from_gps_ephemeris, compute_azimuth_elevation

# Test data: known RTCM3 ephemeris parameters from same broadcast
# Using GPS week 2404, satellite G05

# RTKLIB reference values (from cache output):
rtklib_ref = {
    'sat_id': 5,
    'M': 1.830800,       # Mean anomaly (radians)
    'e': 0.0053610000,   # Eccentricity
    'i0': 0.9793670000,  # Inclination (radians)
    'omega0': -1.7201130000,  # RAAN (radians)
    'omega': 1.4204570000,     # Argument of perigee (radians)
    'dt': -0.0,  # Time offset
}

# VRS decoded values (from debug output):
# Need to create ephemeris dict matching the parsed values
vrs_eph = {
    'week': 2404,
    'toe': 453600,
    'sqrt_a': 5153.6 * 1000,  # Convert to meters (multiplied by 1000 to get m^0.5)
    'e': 0.0053610000,  # We don't have this value yet
    'm0': 0.362742,  # This might be different
    'i0': 0.9584482001,  # This doesn't match RTKLIB!
    'omega0': -2.6469518576,  # This doesn't match RTKLIB!
    'omega': 0.0313969723,  # This doesn't match RTKLIB!
    'omegadot': -8.03e-09,
    'delta_n': 4.41e-09,
    'cuc': -1.22e-06,
    'cus': 9.60e-06,
    'crc': 1.95e+02,
    'crs': -2.32e+01,
    'cic': 1.30e-08,
    'cis': -3.73e-09,
    'idot': -1.10e-10,
}

# Receiver position (fixed for all tests)
rx_lat = 49.058900
rx_lon = 8.791000
rx_alt = 253.8

# Current GPS time
gps_week = 2404
gps_sow = 453600  # Seconds of week

print("="*80)
print("VRS vs RTKLIB Ephemeris Comparison Test")
print("="*80)

print(f"\n[TEST] Receiver: lat={rx_lat:.6f}° lon={rx_lon:.6f}° alt={rx_alt:.1f}m")
print(f"[TEST] GPS Time: week {gps_week}, SOW {gps_sow}s (toe={vrs_eph['toe']}s)")

print(f"\n[TEST-EPHEMERIS] Comparing satellite G{rtklib_ref['sat_id']:02d} ephemeris:")
print(f"{"Parameter":<15} {"RTKLIB":<20} {"VRS Decoded":<20} {"Delta":<15} {"Match?":<10}")
print("-" * 80)

comparisons = [
    ('M', rtklib_ref['M'], vrs_eph.get('m0'), "rad"),
    ('e', rtklib_ref['e'], vrs_eph.get('e'), "unitless"),
    ('i0', rtklib_ref['i0'], vrs_eph.get('i0'), "rad"),
    ('omega0', rtklib_ref['omega0'], vrs_eph.get('omega0'), "rad"),
    ('omega', rtklib_ref['omega'], vrs_eph.get('omega'), "rad"),
]

for name, rtklib_val, vrs_val, unit in comparisons:
    if vrs_val is None:
        print(f"{name:<15} {rtklib_val:<20.10f} {'N/A':<20} {'N/A':<15} {'❌':<10}")
    else:
        delta = vrs_val - rtklib_val
        match = "✓" if abs(delta) < 0.01 else "❌"
        delta_str = f"{delta:+.2e}" if abs(delta) > 1e-5 else f"{delta:+.2e}"
        print(f"{name:<15} {rtklib_val:<20.10f} {vrs_val:<20.10f} {delta_str:<15} {match:<10}")

print("\n" + "="*80)
print("TEST: Computing satellite positions with both ephemeris sets")
print("="*80)

# Test 1: Use VRS-decoded ephemeris
print(f"\n[POSITION-TEST-VRS] Using VRS-decoded ephemeris:")
pos_vrs = compute_satellite_position_from_gps_ephemeris(
    vrs_eph,
    gps_sow,
    eph_week=gps_week,
    gps_week=gps_week
)

if pos_vrs:
    sat_x_vrs, sat_y_vrs, sat_z_vrs = pos_vrs
    el_vrs, az_vrs = compute_azimuth_elevation(sat_x_vrs, sat_y_vrs, sat_z_vrs, rx_lat, rx_lon, rx_alt)
    print(f"  Satellite ECEF: x={sat_x_vrs/1e6:.3f}Mm y={sat_y_vrs/1e6:.3f}Mm z={sat_z_vrs/1e6:.3f}Mm")
    print(f"  Az/El: {az_vrs:.1f}° / {el_vrs:.1f}°")
else:
    print(f"  ERROR: Position computation failed")

# Test 2: Use RTKLIB reference values
print(f"\n[POSITION-TEST-RTKLIB] Using RTKLIB reference values:")
print(f"  NOTE: RTKLIB values are M and dt, but we need full ephemeris dict...")
print(f"  M={rtklib_ref['M']:.10f} (vs VRS m0={vrs_eph.get('m0'):.10f})")
print(f"  ECEF from cache: (not in text output, only computed ECEF x/y/z available)")

# The RTKLIB cache has x,y,z positions directly
# From earlier: [RTKLIB-ECEF-CACHE] G5: x=20.862Mm y=-6.131Mm z=15.109Mm
rtklib_x_mm = 20.862  # Megameters
rtklib_y_mm = -6.131
rtklib_z_mm = 15.109

print(f"  RTKLIB ECEF: x={rtklib_x_mm:.3f}Mm y={rtklib_y_mm:.3f}Mm z={rtklib_z_mm:.3f}Mm")

el_rtklib, az_rtklib = compute_azimuth_elevation(
    rtklib_x_mm * 1e6, rtklib_y_mm * 1e6, rtklib_z_mm * 1e6,
    rx_lat, rx_lon, rx_alt
)
print(f"  Az/El: {az_rtklib:.1f}° / {el_rtklib:.1f}°")

print("\n" + "="*80)
print("POSITION COMPARISON")
print("="*80)

if pos_vrs:
    delta_x = (sat_x_vrs/1e6) - rtklib_x_mm
    delta_y = (sat_y_vrs/1e6) - rtklib_y_mm
    delta_z = (sat_z_vrs/1e6) - rtklib_z_mm
    delta_mag = math.sqrt(delta_x**2 + delta_y**2 + delta_z**2)
    
    delta_az = az_vrs - az_rtklib
    delta_el = el_vrs - el_rtklib
    
    # Handle azimuth wrapping
    if delta_az > 180:
        delta_az -= 360
    if delta_az < -180:
        delta_az += 360
    
    print(f"\nECEF Position Differences:")
    print(f"  ΔX: {delta_x:+.3f}Mm")
    print(f"  ΔY: {delta_y:+.3f}Mm")
    print(f"  ΔZ: {delta_z:+.3f}Mm")
    print(f"  |Δ|: {delta_mag:.3f}Mm")
    
    print(f"\nAz/El Differences:")
    print(f"  ΔAz: {delta_az:+.1f}°")
    print(f"  ΔEl: {delta_el:+.1f}°")
    
    print(f"\nConclusion:")
    if delta_mag < 1.0:
        print(f"  ✓ ECEF position matches RTKLIB (<1Mm)")
    elif delta_mag < 5.0:
        print(f"  ⚠ ECEF position close to RTKLIB (1-5Mm)")
    else:
        print(f"  ✗ ECEF position DIVERGES from RTKLIB (>5Mm)")
        print(f"    This suggests ephemeris parameters or orbit computation differs")

print("\n" + "="*80)
