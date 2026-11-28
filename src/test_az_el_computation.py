#!/usr/bin/env python3
"""
Test azimuth/elevation computation to verify if our ECEF positions are correct.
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

# Ephemeris data
GPS_EPHEMERIS = {
    'G04': {
        'sqrt_a': 5153.6,
        'e': 0.0063845704,
        'm0': 0.4050141703,
        'delta_n': 1.27e-09,
        'omega0': -0.5283369138,
        'i0': 0.3159967805,
        'omega': 0.3837363166,
        'omegadot': -2.55e-09,
        'cuc': 4.05e-06,
        'cus': 6.72e-06,
        'crc': 2.67e+02,
        'crs': 8.02e+01,
        'cic': -1.29e-07,
        'cis': 1.86e-09,
        'idot': 1.15e-10,
        'toe': 345600.0,
    },
    'G06': {
        'sqrt_a': 5153.6,
        'e': 0.016954,
        'm0': -0.445808,
        'delta_n': 0.0,
        'omega0': -0.894027,
        'i0': 0.306813,
        'omega': -0.264870,
        'omegadot': -0.000000,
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


# Test G04
print("\n" + "="*80)
print("TESTING G04 AZIMUTH/ELEVATION")
print("="*80)

eph_dict = GPS_EPHEMERIS['G04']
sat_ecef = compute_satellite_position_from_gps_ephemeris(eph_dict, GPS_SOW, EPH_WEEK, GPS_WEEK)

if sat_ecef:
    sat_x, sat_y, sat_z = sat_ecef
    print(f"\nComputed ECEF: x={sat_x/1e6:.3f} Mm, y={sat_y/1e6:.3f} Mm, z={sat_z/1e6:.3f} Mm")
    
    az, el = compute_az_el('G04', sat_ecef)
    print(f"Computed Az/El: az={az:.1f}°, el={el:.1f}°")
    print(f"Expected Az/El:  az=171.8°, el=43.5°")
    print(f"Difference: Δaz={az-171.8:.1f}°, Δel={el-43.5:.1f}°")
else:
    print("ERROR: Could not compute satellite position")


# Test G06
print("\n" + "="*80)
print("TESTING G06 AZIMUTH/ELEVATION")
print("="*80)

eph_dict = GPS_EPHEMERIS['G06']
sat_ecef = compute_satellite_position_from_gps_ephemeris(eph_dict, GPS_SOW, EPH_WEEK, GPS_WEEK)

if sat_ecef:
    sat_x, sat_y, sat_z = sat_ecef
    print(f"\nComputed ECEF: x={sat_x/1e6:.3f} Mm, y={sat_y/1e6:.3f} Mm, z={sat_z/1e6:.3f} Mm")
    
    az, el = compute_az_el('G06', sat_ecef)
    print(f"Computed Az/El: az={az:.1f}°, el={el:.1f}°")
    print(f"Expected Az/El:  az=227.4°, el=17.5°")
    print(f"Difference: Δaz={az-227.4:.1f}°, Δel={el-17.5:.1f}°")
else:
    print("ERROR: Could not compute satellite position")
