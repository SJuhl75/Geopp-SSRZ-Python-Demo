#!/usr/bin/env python3
"""
Debug elevation computation
"""
import numpy as np
import sys
sys.path.insert(0, 'src')

from coordinate_utils import llh_to_ecef, ecef_offset_to_enu

# Test G02
sat_ecef = (27023774.3, -6786450.3, 931886.1)
rx_lat, rx_lon, rx_alt = 49.0589, 8.791, 253.8
rtkrcv_el = 62.3

rx_x, rx_y, rx_z = llh_to_ecef(rx_lat, rx_lon, rx_alt)
dx = sat_ecef[0] - rx_x
dy = sat_ecef[1] - rx_y
dz = sat_ecef[2] - rx_z
distance = np.sqrt(dx**2 + dy**2 + dz**2)
dx_unit = dx / distance
dy_unit = dy / distance
dz_unit = dz / distance

print(f"Satellite ECEF: {sat_ecef}")
print(f"Receiver ECEF: ({rx_x:.1f}, {rx_y:.1f}, {rx_z:.1f})")
print(f"Offset (sat - rx): ({dx:.1f}, {dy:.1f}, {dz:.1f})")
print(f"Distance: {distance:.1f} m")
print(f"Unit vector: ({dx_unit:.6f}, {dy_unit:.6f}, {dz_unit:.6f})")

# ENU transformation
e, n, u = ecef_offset_to_enu(dx_unit, dy_unit, dz_unit, rx_lat, rx_lon)
print(f"ENU components: e={e:.6f}, n={n:.6f}, u={u:.6f}")

# Different elevation formulas
el_asin_u = np.degrees(np.arcsin(np.clip(u, -1, 1)))
el_atan2_u = np.degrees(np.arctan2(u, np.sqrt(e**2 + n**2)))
el_90_minus_atan = 90 - np.degrees(np.arctan2(np.sqrt(e**2 + n**2), u))

print(f"\nElevation formulas:")
print(f"  RTKRCV:              El={rtkrcv_el:6.1f}°")
print(f"  asin(u):             El={el_asin_u:6.1f}°")
print(f"  atan2(u, horiz):     El={el_atan2_u:6.1f}°")
print(f"  90 - atan2(horiz,u): El={el_90_minus_atan:6.1f}°")

# Maybe the issue is that the U component should be inverted?
print(f"\nAlternative: using -u instead of u:")
el_asin_minus_u = np.degrees(np.arcsin(np.clip(-u, -1, 1)))
el_atan2_minus_u = np.degrees(np.arctan2(-u, np.sqrt(e**2 + n**2)))
print(f"  asin(-u):            El={el_asin_minus_u:6.1f}°")
print(f"  atan2(-u, horiz):    El={el_atan2_minus_u:6.1f}°")
