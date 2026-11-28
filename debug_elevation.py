#!/usr/bin/env python3
"""Debug script to verify elevation angle computation"""
import numpy as np
import sys
import os

# Add src to path
sys.path.insert(0, '/home/stefan/DEV/Geopp-SSRZ-Python-Demo/src')

# Test WGS84 parameters
WGS84_A = 6378137.0  # Earth semi-major axis (m)
WGS84_E2 = 0.00669438  # Earth eccentricity squared

def llh_to_ecef(lat, lon, alt):
    """Convert WGS84 lat/lon/alt to ECEF"""
    lat_rad = np.radians(lat)
    lon_rad = np.radians(lon)
    
    N = WGS84_A / np.sqrt(1 - WGS84_E2 * np.sin(lat_rad)**2)
    
    x = (N + alt) * np.cos(lat_rad) * np.cos(lon_rad)
    y = (N + alt) * np.cos(lat_rad) * np.sin(lon_rad)
    z = (N * (1 - WGS84_E2) + alt) * np.sin(lat_rad)
    
    return np.array([x, y, z])

def compute_azimuth_elevation_v1(sat_x, sat_y, sat_z, vrs_lat, vrs_lon, vrs_alt):
    """Version 1: From first _compute_azimuth_elevation (line 350)"""
    # Receiver ECEF position
    rx_ecef = llh_to_ecef(vrs_lat, vrs_lon, vrs_alt)
    
    # Vector from receiver to satellite
    dx = sat_x - rx_ecef[0]
    dy = sat_y - rx_ecef[1]
    dz = sat_z - rx_ecef[2]
    
    # Distance
    rho = np.sqrt(dx**2 + dy**2 + dz**2)
    
    # Receiver latitude and longitude in radians
    lat_rad = np.radians(vrs_lat)
    lon_rad = np.radians(vrs_lon)
    
    sin_lat = np.sin(lat_rad)
    cos_lat = np.cos(lat_rad)
    sin_lon = np.sin(lon_rad)
    cos_lon = np.cos(lon_rad)
    
    # Vector in topocentric horizon frame
    n = -sin_lat * cos_lon * dx - sin_lat * sin_lon * dy + cos_lat * dz
    e = -sin_lon * dx + cos_lon * dy
    d = -cos_lat * cos_lon * dx - cos_lat * sin_lon * dy - sin_lat * dz
    
    # Elevation and azimuth
    el_rad = np.arcsin(-d / rho) if rho != 0 else 0
    el_deg = np.degrees(el_rad)
    
    az_rad = np.arctan2(e, n)
    az_deg = np.degrees(az_rad)
    if az_deg < 0:
        az_deg += 360
    
    return el_deg, az_deg

def compute_azimuth_elevation_v2(sat_x, sat_y, sat_z, vrs_lat, vrs_lon, vrs_alt):
    """Version 2: From second _compute_azimuth_elevation (line 422)"""
    vrs_ecef = llh_to_ecef(vrs_lat, vrs_lon, vrs_alt)
    
    # Vector from receiver to satellite (in ECEF)
    dx = sat_x - vrs_ecef[0]
    dy = sat_y - vrs_ecef[1]
    dz = sat_z - vrs_ecef[2]
    
    # Rotation matrix: ECEF to ENU
    lat_rad = np.radians(vrs_lat)
    lon_rad = np.radians(vrs_lon)
    
    sin_lat = np.sin(lat_rad)
    cos_lat = np.cos(lat_rad)
    sin_lon = np.sin(lon_rad)
    cos_lon = np.cos(lon_rad)
    
    # WRONG VERSION (current code):
    # e = -sin_lon * dx + cos_lon * (-sin_lat * dy) + cos_lat * cos_lon * dz
    # n = cos_lon * dx + (-sin_lat * sin_lon) * dy + cos_lat * sin_lon * dz
    # u = cos_lat * dy + sin_lat * dz
    
    # CORRECT VERSION (standard ENU transformation):
    # ENU = R * [dx, dy, dz]^T where R is:
    # R = [[-sin_lon,           -cos_lon*sin_lat,  cos_lon*cos_lat],
    #      [ cos_lon,           -sin_lon*sin_lat,  cos_lon*sin_lat],
    #      [ 0,                  cos_lat,           sin_lat        ]]
    # Wait, let me verify the correct formula...
    
    # Actually, the STANDARD formula is:
    # u = cos_lat * (sin_lat*cos_lon*dx + sin_lat*sin_lon*dy) + cos_lat*dz  # UP component (radial)
    # e = -sin_lon*dx + cos_lon*dy  # EAST component
    # n = -sin_lat*cos_lon*dx - sin_lat*sin_lon*dy + cos_lat*dz  # NORTH component
    
    # But wait, that doesn't match either. Let me use the standard geodetic formulas:
    
    e = -sin_lon * dx + cos_lon * dy
    n = -sin_lat * cos_lon * dx - sin_lat * sin_lon * dy + cos_lat * dz
    u = cos_lat * cos_lon * dx + cos_lat * sin_lon * dy + sin_lat * dz
    
    # Azimuth from north, clockwise (0-360°)
    az_rad = np.arctan2(e, n)
    az_deg = np.degrees(az_rad)
    if az_deg < 0:
        az_deg += 360.0
    
    # Elevation above horizon (-90 to +90°)
    horiz_dist = np.hypot(e, n)
    el_rad = np.arctan2(u, horiz_dist)
    el_deg = np.degrees(el_rad)
    
    return el_deg, az_deg

# Test with VRS position: 49.059°N, 8.791°E, 236m
vrs_lat = 49.059
vrs_lon = 8.791
vrs_alt = 236.0

print(f"\n=== VRS Position ===")
print(f"Latitude: {vrs_lat}°N")
print(f"Longitude: {vrs_lon}°E")
print(f"Altitude: {vrs_alt}m")

vrs_ecef = llh_to_ecef(vrs_lat, vrs_lon, vrs_alt)
print(f"ECEF: {vrs_ecef[0]/1e6:.3f}Mm, {vrs_ecef[1]/1e6:.3f}Mm, {vrs_ecef[2]/1e6:.3f}Mm")

# Example satellite positions from logs:
# G03: ECEF x=-15.739Mm y=-19.702Mm z=-7.439Mm
# Physical station shows G03 at 29.1° elevation, 104.9° azimuth

test_sats = [
    ("G03", -15.739e6, -19.702e6, -7.439e6, 29.1),  # Physical: +29.1°
    ("G04", 24.348e6, -9.868e6, 2.510e6, 58.0),     # Physical: +58.0°
    ("G06", 10.842e6, -23.877e6, -3.630e6, 62.4),   # Physical: +62.4°
]

print(f"\n=== Test Satellites ===")
for sat_name, sat_x, sat_y, sat_z, physical_el in test_sats:
    print(f"\n{sat_name} (Physical elevation: {physical_el}°)")
    print(f"  ECEF: ({sat_x/1e6:.3f}, {sat_y/1e6:.3f}, {sat_z/1e6:.3f}) Mm")
    
    el_v1, az_v1 = compute_azimuth_elevation_v1(sat_x, sat_y, sat_z, vrs_lat, vrs_lon, vrs_alt)
    print(f"  Version 1 (line 350): El={el_v1:6.2f}° Az={az_v1:6.2f}° [WRONG]")
    
    el_v2, az_v2 = compute_azimuth_elevation_v2(sat_x, sat_y, sat_z, vrs_lat, vrs_lon, vrs_alt)
    print(f"  Version 2 (line 422): El={el_v2:6.2f}° Az={az_v2:6.2f}° [CURRENT]")
    
    # Version 3: Correct ENU transformation
    vrs_ecef = llh_to_ecef(vrs_lat, vrs_lon, vrs_alt)
    dx = sat_x - vrs_ecef[0]
    dy = sat_y - vrs_ecef[1]
    dz = sat_z - vrs_ecef[2]
    
    lat_rad = np.radians(vrs_lat)
    lon_rad = np.radians(vrs_lon)
    sin_lat = np.sin(lat_rad)
    cos_lat = np.cos(lat_rad)
    sin_lon = np.sin(lon_rad)
    cos_lon = np.cos(lon_rad)
    
    # CORRECT ENU transformation (from geodetic reference)
    e = -sin_lon * dx + cos_lon * dy
    n = -sin_lat * cos_lon * dx - sin_lat * sin_lon * dy + cos_lat * dz
    u = cos_lat * cos_lon * dx + cos_lat * sin_lon * dy + sin_lat * dz
    
    az_rad = np.arctan2(e, n)
    az_deg = np.degrees(az_rad)
    if az_deg < 0:
        az_deg += 360.0
    
    horiz_dist = np.hypot(e, n)
    el_rad = np.arctan2(u, horiz_dist)
    el_deg = np.degrees(el_rad)
    
    print(f"  Version 3 (CORRECT):   El={el_deg:6.2f}° Az={az_deg:6.2f}° [EXPECTED]")
    
    # Check difference
    diff = el_deg - physical_el
    print(f"  Error from physical: {diff:6.2f}°")
