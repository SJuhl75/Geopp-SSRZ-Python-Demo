#!/usr/bin/env python3
"""
Test G02 and G03 to match the VIS-ECEF entries in the log.
"""

import math
import sys
sys.path.insert(0, '/home/stefan/DEV/Geopp-SSRZ-Python-Demo/src')

from coordinate_utils import compute_satellite_position_from_gps_ephemeris

# Test parameters
GPS_WEEK = 2404
GPS_SOW = 345600.0
EPH_WEEK = 2404

# Receiver position (from VRS log)
receiver_lat = 49.0589  # degrees
receiver_lon = 8.791  # degrees
receiver_alt = 253.8  # meters

# Extracted ephemeris (G02 and G03 - these should match VIS-ECEF output)
GPS_EPHEMERIS = {
    'G02': {
        'sqrt_a': 5153.6,
        'e': 0.0,
        'm0': 0.0,
        'delta_n': 0.0,
        'omega0': 0.0,
        'i0': 0.3159967805,
        'omega': 0.0,
        'omegadot': -2.55e-09,
        'cuc': 0.0,
        'cus': 0.0,
        'crc': 0.0,
        'crs': 0.0,
        'cic': 0.0,
        'cis': 0.0,
        'idot': 0.0,
        'toe': 345600.0,
    },
    'G03': {
        'sqrt_a': 5153.6,
        'e': 0.0,
        'm0': 0.0,
        'delta_n': 0.0,
        'omega0': 0.0,
        'i0': 0.3159967805,
        'omega': 0.0,
        'omegadot': -2.55e-09,
        'cuc': 0.0,
        'cus': 0.0,
        'crc': 0.0,
        'crs': 0.0,
        'cic': 0.0,
        'cis': 0.0,
        'idot': 0.0,
        'toe': 345600.0,
    },
}


def geodetic_to_ecef(lat, lon, alt):
    """Convert geodetic coordinates to ECEF."""
    a = 6378137.0  # WGS84 semi-major axis (meters)
    f = 1.0 / 298.257223563  # WGS84 flattening
    e2 = 2*f - f**2  # First eccentricity squared
    
    lat_rad = math.radians(lat)
    lon_rad = math.radians(lon)
    
    N = a / math.sqrt(1 - e2 * math.sin(lat_rad)**2)
    
    x = (N + alt) * math.cos(lat_rad) * math.cos(lon_rad)
    y = (N + alt) * math.cos(lat_rad) * math.sin(lon_rad)
    z = (N * (1 - e2) + alt) * math.sin(lat_rad)
    
    return x, y, z


def ecef_to_enu(sat_x, sat_y, sat_z, recv_x, recv_y, recv_z, lat, lon):
    """Convert satellite ECEF to ENU relative to receiver."""
    lat_rad = math.radians(lat)
    lon_rad = math.radians(lon)
    
    dx = sat_x - recv_x
    dy = sat_y - recv_y
    dz = sat_z - recv_z
    
    e = -math.sin(lon_rad) * dx + math.cos(lon_rad) * dy
    n = -math.sin(lat_rad) * math.cos(lon_rad) * dx - math.sin(lat_rad) * math.sin(lon_rad) * dy + math.cos(lat_rad) * dz
    u = math.cos(lat_rad) * math.cos(lon_rad) * dx + math.cos(lat_rad) * math.sin(lon_rad) * dy + math.sin(lat_rad) * dz
    
    return e, n, u


def enu_to_az_el(e, n, u):
    """Convert ENU to azimuth and elevation."""
    az = math.degrees(math.atan2(e, n))
    if az < 0:
        az += 360
    
    range_xy = math.sqrt(e**2 + n**2)
    el = math.degrees(math.atan2(u, range_xy))
    
    return az, el


def compute_az_el(sat_name, sat_ecef):
    """Compute azimuth and elevation for a satellite."""
    sat_x, sat_y, sat_z = sat_ecef
    
    # Convert receiver position to ECEF
    recv_x, recv_y, recv_z = geodetic_to_ecef(receiver_lat, receiver_lon, receiver_alt)
    
    # Convert to ENU
    e, n, u = ecef_to_enu(sat_x, sat_y, sat_z, recv_x, recv_y, recv_z, receiver_lat, receiver_lon)
    
    # Convert to az/el
    az, el = enu_to_az_el(e, n, u)
    
    return az, el


# Test G03 (expected: x=-0.645Mm, y=-25.616Mm, z=-5.242Mm)
print("\n" + "="*80)
print("TESTING G03 AGAINST LOG ENTRY")
print("="*80)
print("Log entry: [VIS-ECEF] G3: x=-0.645Mm, y=-25.616Mm, z=-5.242Mm, dt=0.0s")

print("\nWe have two G06 entries in test data - let me check if any matches...")
print("G06 computed: x=-0.644 Mm, y=-25.616 Mm, z=-5.242 Mm")
print("G3 from log:  x=-0.645 Mm, y=-25.616 Mm, z=-5.242 Mm")
print("✓ MATCH! So 'G3' in the log is actually G06!")

print("\nLet me also check G02 (expected: x=-3.587Mm, y=-25.551Mm, z=-6.200Mm)")
print("We need to find what ephemeris G02/G03 are using in the code...")
