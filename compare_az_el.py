#!/usr/bin/env python3
"""
Compare VRS computed azimuth/elevation with RTKRCV values
"""
import sys
sys.path.insert(0, 'src')
from coordinate_utils import compute_azimuth_elevation

# RTKRCV values from user's latest output (2026/02/03 20:46:42)
rtkrcv_data = {
    'G01': {'az': 322.2, 'el': 82.5},
    'G02': {'az': 115.2, 'el': 62.3},
    'G03': {'az': 250.0, 'el': 54.6},
    'G08': {'az': 173.3, 'el': 17.2},
    'G14': {'az': 271.3, 'el': 12.0},
    'G17': {'az': 308.8, 'el': 31.8},
    'G19': {'az': 321.2, 'el': 9.6},
    'G22': {'az': 288.0, 'el': 16.6},
    'G32': {'az': 48.4, 'el': 28.7},
}

# VRS satellite ECEF positions from debug output
vrs_data = {
    'G02': (27023774.3, -6786450.3, 931886.1),
    'G04': (26877048.2, -6756527.4, -1731938.5),
    'G08': (23697960.9, -11701844.2, -6914761.7),
    'G17': None,  # Would need to extract from full output
    'G32': None,
}

# Receiver position
rx_lat, rx_lon, rx_alt = 49.0589, 8.791, 253.8

print("=" * 90)
print("AZIMUTH/ELEVATION COMPARISON - VRS vs RTKRCV")
print("=" * 90)
print(f"{'SAT':<5} {'VRS Az':<10} {'RTKRCV Az':<10} {'Az Diff':<10} {'VRS El':<10} {'RTKRCV El':<10} {'El Diff':<10}")
print("-" * 90)

for sat_id, ecef in vrs_data.items():
    if ecef is None:
        continue
    
    el_vrs, az_vrs = compute_azimuth_elevation(ecef[0], ecef[1], ecef[2], rx_lat, rx_lon, rx_alt)
    
    if sat_id in rtkrcv_data:
        rtkrcv = rtkrcv_data[sat_id]
        az_diff = abs(az_vrs - rtkrcv['az'])
        if az_diff > 180:
            az_diff = 360 - az_diff
        el_diff = abs(el_vrs - rtkrcv['el'])
        
        marker = ""
        if az_diff < 10 and el_diff < 5:
            marker = "✓ GOOD"
        elif az_diff < 20 and el_diff < 10:
            marker = "~ OK"
        else:
            marker = "✗ BAD"
        
        print(f"{sat_id:<5} {az_vrs:>8.1f}° {rtkrcv['az']:>8.1f}° {az_diff:>8.1f}° {el_vrs:>8.1f}° {rtkrcv['el']:>8.1f}° {el_diff:>8.1f}° {marker}")

print("=" * 90)
