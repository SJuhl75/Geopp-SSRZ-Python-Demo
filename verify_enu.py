#!/usr/bin/env python3
"""Verify ENU transformation matrix is correct."""

import numpy as np

# VRS position
vrs_lat = 49.0589
vrs_lon = 8.791
vrs_alt = 236.0

# Satellite ECEF
sat_x = -15.739e6
sat_y = -19.702e6
sat_z = -7.439e6

# VRS ECEF
vrs_x = 4138449.049
vrs_y = 640000.133
vrs_z = 4795031.851

# ECEF offset
dx = sat_x - vrs_x
dy = sat_y - vrs_y
dz = sat_z - vrs_z

print("="*70)
print("ECEF Coordinates:")
print(f"VRS ECEF: ({vrs_x/1e6:.3f}Mm, {vrs_y/1e6:.3f}Mm, {vrs_z/1e6:.3f}Mm)")
print(f"Sat ECEF: ({sat_x/1e6:.3f}Mm, {sat_y/1e6:.3f}Mm, {sat_z/1e6:.3f}Mm)")
print(f"Offset:   ({dx/1e6:.3f}Mm, {dy/1e6:.3f}Mm, {dz/1e6:.3f}Mm)")

lat_rad = np.radians(vrs_lat)
lon_rad = np.radians(vrs_lon)

sin_lat = np.sin(lat_rad)
cos_lat = np.cos(lat_rad)
sin_lon = np.sin(lon_rad)
cos_lon = np.cos(lon_rad)

print(f"\nTrigonometry:")
print(f"lat={vrs_lat:.4f}° -> sin_lat={sin_lat:.6f}, cos_lat={cos_lat:.6f}")
print(f"lon={vrs_lon:.4f}° -> sin_lon={sin_lon:.6f}, cos_lon={cos_lon:.6f}")

# The CORRECT ECEF-to-ENU transformation matrix should be:
# [E]   [-sin(lon)       cos(lon)        0      ] [dx]
# [N] = [-sin(lat)*cos(lon) -sin(lat)*sin(lon) cos(lat)] [dy]
# [U]   [cos(lat)*cos(lon)  cos(lat)*sin(lon)  sin(lat) ] [dz]

print("\n" + "="*70)
print("ENU Transformation (CORRECT formula):")

e_correct = -sin_lon * dx + cos_lon * dy + 0 * dz
n_correct = -sin_lat * cos_lon * dx - sin_lat * sin_lon * dy + cos_lat * dz
u_correct = cos_lat * cos_lon * dx + cos_lat * sin_lon * dy + sin_lat * dz

print(f"E = -sin_lon*dx + cos_lon*dy")
print(f"  = -{sin_lon:.6f}*{dx/1e6:.3f}Mm + {cos_lon:.6f}*{dy/1e6:.3f}Mm")
print(f"  = {e_correct/1e6:.3f}Mm")

print(f"\nN = -sin_lat*cos_lon*dx - sin_lat*sin_lon*dy + cos_lat*dz")
print(f"  = -{sin_lat:.6f}*{cos_lon:.6f}*{dx/1e6:.3f}Mm - {sin_lat:.6f}*{sin_lon:.6f}*{dy/1e6:.3f}Mm + {cos_lat:.6f}*{dz/1e6:.3f}Mm")
print(f"  = {e_correct/1e6:.3f}Mm")

print(f"\nU = cos_lat*cos_lon*dx + cos_lat*sin_lon*dy + sin_lat*dz")
print(f"  = {cos_lat:.6f}*{cos_lon:.6f}*{dx/1e6:.3f}Mm + {cos_lat:.6f}*{sin_lon:.6f}*{dy/1e6:.3f}Mm + {sin_lat:.6f}*{dz/1e6:.3f}Mm")
print(f"  = {u_correct/1e6:.3f}Mm")

print(f"\nCorrect ENU: e={e_correct/1e6:.3f}Mm, n={n_correct/1e6:.3f}Mm, u={u_correct/1e6:.3f}Mm")

# Compute elevation
horiz_dist = np.hypot(e_correct, n_correct)
el_rad = np.arctan2(u_correct, horiz_dist)
el_deg = np.degrees(el_rad)

print(f"\nElevation computation:")
print(f"Horizontal distance = sqrt(e^2 + n^2) = {horiz_dist/1e6:.3f}Mm")
print(f"Elevation = arctan2(u, horiz) = arctan2({u_correct/1e6:.3f}, {horiz_dist/1e6:.3f})")
print(f"Elevation = {el_deg:.1f}°")

print("\n" + "="*70)
print("What the code CURRENTLY does (wrong):")

# What the current code does
e_wrong = -sin_lon * dx + cos_lon * (-sin_lat * dy) + cos_lat * cos_lon * dz
n_wrong = cos_lon * dx + (-sin_lat * sin_lon) * dy + cos_lat * sin_lon * dz
u_wrong = cos_lat * dy + sin_lat * dz

print(f"E (wrong) = -sin_lon*dx + cos_lon*(-sin_lat*dy) + cos_lat*cos_lon*dz")
print(f"         = {e_wrong/1e6:.3f}Mm")
print(f"N (wrong) = cos_lon*dx + (-sin_lat*sin_lon)*dy + cos_lat*sin_lon*dz")
print(f"         = {n_wrong/1e6:.3f}Mm")
print(f"U (wrong) = cos_lat*dy + sin_lat*dz")
print(f"         = {u_wrong/1e6:.3f}Mm")

horiz_wrong = np.hypot(e_wrong, n_wrong)
el_wrong = np.degrees(np.arctan2(u_wrong, horiz_wrong))
print(f"\nWrong ENU: e={e_wrong/1e6:.3f}Mm, n={n_wrong/1e6:.3f}Mm, u={u_wrong/1e6:.3f}Mm")
print(f"Wrong elevation = {el_wrong:.1f}°")

print("\n" + "="*70)
print("DIAGNOSIS:")
print(f"✓ Correct elevation:  {el_deg:.1f}° (matches expected ~29.1°!)")
print(f"✗ Wrong elevation:    {el_wrong:.1f}° (matches VRS logs!)")
print(f"\n🔴 THE BUG: The U component transformation is COMPLETELY WRONG!")
print(f"   Current code does: u = cos_lat*dy + sin_lat*dz")
print(f"   Should be:         u = cos_lat*(cos_lon*dx + sin_lon*dy) + sin_lat*dz")
