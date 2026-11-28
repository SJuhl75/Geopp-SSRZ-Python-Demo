#!/usr/bin/env python3
"""Debug elevation angle sign error in VRS observations."""

import sys
import numpy as np
sys.path.insert(0, '/home/stefan/DEV/Geopp-SSRZ-Python-Demo/src')

from vrs_observations import VRSObservationSynthesizer

# VRS position: 49.059°N, 8.791°E, 236m (from logs)
vrs_lat = 49.0589
vrs_lon = 8.791
vrs_alt = 236.0

synthesizer = VRSObservationSynthesizer(vrs_lat, vrs_lon, vrs_alt)

# Test case: satellite from logs
# G03: ECEF x=-15.739Mm y=-19.702Mm z=-7.439Mm
# Physical station shows G03 at 29.1° elevation
# VRS shows G03 at -46.8° elevation

sat_x = -15.739e6  # meters
sat_y = -19.702e6
sat_z = -7.439e6

print(f"[TEST] VRS position: {vrs_lat}°N, {vrs_lon}°E, {vrs_alt}m")
print(f"[TEST] VRS ECEF: {synthesizer.vrs_ecef}")
print(f"[TEST] Satellite ECEF: ({sat_x/1e6:.3f}Mm, {sat_y/1e6:.3f}Mm, {sat_z/1e6:.3f}Mm)")

# Compute elevation using the synthesizer's method
el_deg, az_deg = synthesizer._compute_azimuth_elevation(sat_x, sat_y, sat_z)

print(f"[TEST] Computed elevation: {el_deg:.1f}°")
print(f"[TEST] Computed azimuth: {az_deg:.1f}°")
print(f"[TEST] Expected elevation: ~29.1° (physical station)")
print(f"[TEST] Actual vs Expected difference: {el_deg - 29.1:.1f}°")

# Now let's manually compute to verify
print("\n[DEBUG] Manual computation:")

# Get VRS ECEF
vrs_ecef = synthesizer.vrs_ecef
print(f"VRS ECEF: x={vrs_ecef[0]/1e6:.3f}Mm, y={vrs_ecef[1]/1e6:.3f}Mm, z={vrs_ecef[2]/1e6:.3f}Mm")

# Vector from receiver to satellite
dx = sat_x - vrs_ecef[0]
dy = sat_y - vrs_ecef[1]
dz = sat_z - vrs_ecef[2]
print(f"ECEF offset: dx={dx/1e6:.3f}Mm, dy={dy/1e6:.3f}Mm, dz={dz/1e6:.3f}Mm")

# Convert VRS ECEF to geodetic for ENU frame
vrs_lat_check, vrs_lon_check, vrs_alt_check = synthesizer._ecef_to_llh(vrs_ecef)
print(f"VRS from ECEF: {vrs_lat_check:.4f}°N, {vrs_lon_check:.4f}°E, {vrs_alt_check:.1f}m")

lat_rad = np.radians(vrs_lat_check)
lon_rad = np.radians(vrs_lon_check)

sin_lat = np.sin(lat_rad)
cos_lat = np.cos(lat_rad)
sin_lon = np.sin(lon_rad)
cos_lon = np.cos(lon_rad)

print(f"Trig: sin_lat={sin_lat:.6f}, cos_lat={cos_lat:.6f}, sin_lon={sin_lon:.6f}, cos_lon={cos_lon:.6f}")

# ENU transformation
e = -sin_lon * dx + cos_lon * (-sin_lat * dy) + cos_lat * cos_lon * dz
n = cos_lon * dx + (-sin_lat * sin_lon) * dy + cos_lat * sin_lon * dz
u = cos_lat * dy + sin_lat * dz

print(f"ENU: e={e/1e6:.3f}Mm, n={n/1e6:.3f}Mm, u={u/1e6:.3f}Mm")

# Elevation
horiz_dist = np.hypot(e, n)
el_rad = np.arctan2(u, horiz_dist)
el_deg_check = np.degrees(el_rad)

print(f"Horizon distance: {horiz_dist/1e6:.3f}Mm")
print(f"Elevation: {el_deg_check:.1f}°")

# Try alternative formulation (using first method from vrs_observations.py)
print("\n[DEBUG] Alternative method (lines 350-420):")
rx_ecef = synthesizer._llh_to_ecef(vrs_lat_check, vrs_lon_check, vrs_alt_check)
dx2 = sat_x - rx_ecef[0]
dy2 = sat_y - rx_ecef[1]
dz2 = sat_z - rx_ecef[2]
rho = np.sqrt(dx2**2 + dy2**2 + dz2**2)

n2 = -sin_lat * cos_lon * dx2 - sin_lat * sin_lon * dy2 + cos_lat * dz2
e2 = -sin_lon * dx2 + cos_lon * dy2
d2 = -cos_lat * cos_lon * dx2 - cos_lat * sin_lon * dy2 - sin_lat * dz2

print(f"NED (alternative): n={n2/1e6:.3f}Mm, e={e2/1e6:.3f}Mm, d={d2/1e6:.3f}Mm")

el_rad_alt = np.arcsin(-d2 / rho) if rho != 0 else 0
el_deg_alt = np.degrees(el_rad_alt)
print(f"Elevation (alternative): {el_deg_alt:.1f}°")

print("\n" + "="*60)
if abs(el_deg_check - 29.1) < 2.0:
    print("✓ PASS: Elevation is approximately correct!")
else:
    print(f"✗ FAIL: Elevation {el_deg_check:.1f}° is wrong! Expected ~29.1°")
    print(f"   Difference: {el_deg_check - 29.1:.1f}°")
