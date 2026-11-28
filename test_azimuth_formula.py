#!/usr/bin/env python3
"""
Test different azimuth formulas to find which one matches RTKRCV values.
"""
import numpy as np
import sys
sys.path.insert(0, 'src')

from coordinate_utils import compute_azimuth_elevation, llh_to_ecef, ecef_offset_to_enu

# Test data from VRS debug output (satellite positions)
test_cases = [
    {
        'sat_id': 'G02',
        'sat_ecef': (27023774.3, -6786450.3, 931886.1),
        'rtkrcv_az': 115.2,
        'rtkrcv_el': 62.3,
    },
    {
        'sat_id': 'G17',
        'sat_ecef': None,  # Will compute from debug output later
        'rtkrcv_az': 308.9,
        'rtkrcv_el': 31.7,
    },
    {
        'sat_id': 'G32',
        'sat_ecef': None,
        'rtkrcv_az': 48.4,
        'rtkrcv_el': 28.7,
    },
]

# Receiver position (from VRS output)
rx_lat = 49.0589
rx_lon = 8.791
rx_alt = 253.8

print("=" * 80)
print("AZIMUTH FORMULA TEST - Finding which formula matches RTKRCV")
print("=" * 80)

for test in test_cases:
    if test['sat_ecef'] is None:
        continue
        
    sat_x, sat_y, sat_z = test['sat_ecef']
    
    # Current VRS formula (should match our current output)
    el_vrs, az_vrs = compute_azimuth_elevation(sat_x, sat_y, sat_z, rx_lat, rx_lon, rx_alt)
    
    # Compute ENU vector to test other formulas
    rx_x, rx_y, rx_z = llh_to_ecef(rx_lat, rx_lon, rx_alt)
    dx = sat_x - rx_x
    dy = sat_y - rx_y
    dz = sat_z - rx_z
    distance = np.sqrt(dx**2 + dy**2 + dz**2)
    dx_unit = dx / distance
    dy_unit = dy / distance
    dz_unit = dz / distance
    e, n, u = ecef_offset_to_enu(dx_unit, dy_unit, dz_unit, rx_lat, rx_lon)
    
    print(f"\nSatellite {test['sat_id']}:")
    print(f"  RTKRCV:   Az={test['rtkrcv_az']:7.1f}°  El={test['rtkrcv_el']:6.1f}°")
    print(f"  VRS (atan2(e,n)):   Az={az_vrs:7.1f}°  El={el_vrs:6.1f}°  ← CURRENT")
    print(f"  ENU components: e={e:8.4f}, n={n:8.4f}, u={u:8.4f}")
    
    # Try alternative formulas
    alt_formulas = [
        ("atan2(n, e)", np.degrees(np.arctan2(n, e)) % 360),
        ("atan2(-e, n)", (np.degrees(np.arctan2(-e, n)) + 360) % 360),
        ("atan2(e, -n)", (np.degrees(np.arctan2(e, -n)) + 360) % 360),
        ("atan2(-n, e)", (np.degrees(np.arctan2(-n, e)) + 360) % 360),
        ("90 - atan2(e,n)", (90 - np.degrees(np.arctan2(e, n)) + 360) % 360),
        ("180 - atan2(e,n)", (180 - np.degrees(np.arctan2(e, n)) + 360) % 360),
    ]
    
    for formula_name, az_alt in alt_formulas:
        diff = abs(az_alt - test['rtkrcv_az'])
        # Handle wrap-around
        if diff > 180:
            diff = 360 - diff
        marker = " ✓ CLOSE!" if diff < 5 else ""
        print(f"  {formula_name:20s}: Az={az_alt:7.1f}°  diff={diff:5.1f}°{marker}")

print("\n" + "=" * 80)
