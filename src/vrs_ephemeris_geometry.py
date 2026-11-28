#!/usr/bin/env python3
"""
VRS Ephemeris-Based Satellite Geometry Computer

Computes satellite positions and elevation angles directly from ephemeris data,
bypassing the need for OSR corrections.

Provides:
- Real-time satellite position computation from ephemeris (ECEF)
- Elevation angle calculation at VRS receiver position
- Azimuth angle calculation
- Signal frequency computation
"""

import numpy as np
import math
from typing import Optional, Tuple, Dict, List


class EphemerisGeometryComputer:
    """Compute satellite geometry directly from ephemeris without OSR dependency."""
    
    # WGS84 ellipsoid parameters
    WGS84_A = 6378137.0           # Semi-major axis (m)
    WGS84_F = 1.0 / 298.257223563 # Flattening
    WGS84_E2 = WGS84_F * (2 - WGS84_F)  # First eccentricity squared
    WGS84_E = math.sqrt(WGS84_E2)
    
    # Earth rotation rate (rad/s)
    OMEGA_E = 7.2921151467e-5
    
    # Speed of light
    CLIGHT = 299792458.0
    
    # GPS signal frequencies
    GPS_L1_FREQ = 1575.42e6  # Hz
    GPS_L2_FREQ = 1227.60e6  # Hz
    GPS_L5_FREQ = 1176.45e6  # Hz
    
    # GLONASS channel frequencies (satellite slot dependent)
    GLO_L1_BASE = 1602.0e6   # MHz base
    GLO_L1_SPACING = 562.5e3  # Hz spacing per slot
    GLO_L2_BASE = 1246.0e6
    GLO_L2_SPACING = 437.5e3
    
    # Galileo E5a frequency
    GAL_E5A_FREQ = 1176.45e6  # Hz
    
    @staticmethod
    def geodetic2ecef(lat_deg: float, lon_deg: float, height_m: float) -> Tuple[float, float, float]:
        """
        Convert geodetic coordinates to ECEF.
        
        Args:
            lat_deg: Latitude in degrees
            lon_deg: Longitude in degrees
            height_m: Ellipsoidal height in meters
            
        Returns:
            (x, y, z) ECEF coordinates in meters
        """
        lat_rad = np.radians(lat_deg)
        lon_rad = np.radians(lon_deg)
        
        sin_lat = np.sin(lat_rad)
        cos_lat = np.cos(lat_rad)
        sin_lon = np.sin(lon_rad)
        cos_lon = np.cos(lon_rad)
        
        # Radius of curvature in prime vertical
        N = EphemerisGeometryComputer.WGS84_A / np.sqrt(1 - EphemerisGeometryComputer.WGS84_E2 * sin_lat**2)
        
        x = (N + height_m) * cos_lat * cos_lon
        y = (N + height_m) * cos_lat * sin_lon
        z = (N * (1 - EphemerisGeometryComputer.WGS84_E2) + height_m) * sin_lat
        
        return x, y, z
    
    @staticmethod
    def ecef2geodetic(x: float, y: float, z: float) -> Tuple[float, float, float]:
        """
        Convert ECEF to geodetic coordinates using iterative method.
        
        Args:
            x, y, z: ECEF coordinates in meters
            
        Returns:
            (lat_deg, lon_deg, height_m)
        """
        a = EphemerisGeometryComputer.WGS84_A
        e2 = EphemerisGeometryComputer.WGS84_E2
        
        # Calculate longitude
        lon_rad = np.arctan2(y, x)
        lon_deg = np.degrees(lon_rad)
        
        # Iterative calculation of latitude and height
        p = np.sqrt(x**2 + y**2)
        lat_rad = np.arctan2(z, p * (1 - e2))
        
        for _ in range(10):  # Usually converges in 2-3 iterations
            N = a / np.sqrt(1 - e2 * np.sin(lat_rad)**2)
            height = p / np.cos(lat_rad) - N
            lat_rad = np.arctan2(z, p * (1 - e2 * N / (N + height)))
        
        N = a / np.sqrt(1 - e2 * np.sin(lat_rad)**2)
        height = p / np.cos(lat_rad) - N
        lat_deg = np.degrees(lat_rad)
        
        return lat_deg, lon_deg, height
    
    @staticmethod
    def compute_satellite_position_gps(eph: Dict, t_sec: float) -> Optional[Tuple[float, float, float]]:
        """
        Compute GPS satellite ECEF position at given time using ephemeris.
        
        This method now delegates to the consolidated helper function in coordinate_utils.py
        to eliminate code duplication and prevent regression of the Omega (RAAN) bug.
        
        Args:
            eph: GPS ephemeris dict with keys: A, e, i0, OM0, w, M0, n, toe, etc.
            t_sec: Time of observation (seconds, GPS week)
            
        Returns:
            (x, y, z) ECEF position in meters, or None if computation fails
        """
        try:
            from coordinate_utils import compute_satellite_position_from_gps_ephemeris
            
            # Convert from vrs_ephemeris_geometry.py naming convention to standard GPS ICD names
            # This file uses 'A' for semi-major axis, but the helper expects 'sqrt_a'
            sqrt_a = np.sqrt(eph.get('A', 0)) if eph.get('A') else None
            
            eph_dict_standard = {
                'sqrt_a': sqrt_a,
                'e': eph.get('e'),
                'm0': eph.get('M0'),
                'delta_n': eph.get('n', 0) - (np.sqrt(3.986005e14 / (sqrt_a**2)**3) if sqrt_a else 0),
                'omega0': eph.get('OM0'),
                'i0': eph.get('i0'),
                'omega': eph.get('w'),
                'omegadot': eph.get('OMdot', 0),
                'cuc': eph.get('cuc', 0) / 1e6,
                'cus': eph.get('cus', 0) / 1e6,
                'crc': eph.get('crc', 0),
                'crs': eph.get('crs', 0),
                'cic': eph.get('cic', 0) / 1e6,
                'cis': eph.get('cis', 0) / 1e6,
                'idot': eph.get('idot', 0) / 1e14,
                'toe': eph.get('toe'),
            }
            
            return compute_satellite_position_from_gps_ephemeris(
                eph_dict_standard, t_sec
            )
            
        except Exception as e:
            return None
    
    @staticmethod
    def compute_elevation_azimuth(sat_x: float, sat_y: float, sat_z: float,
                                  vrs_lat: float, vrs_lon: float, vrs_alt: float
                                  ) -> Tuple[float, float]:
        """
        Compute elevation and azimuth angles from VRS to satellite.
        
        Enhanced with RTKLIB satazel() methodology:
        1. Compute unit vector from receiver to satellite (ECEF)
        2. Transform receiver position to LLA (redundant but matches RTKLIB flow)
        3. Convert unit vector to topocentric Az/El angles
        
        This approach aligns with RTKLIB's cmd_nva implementation for consistency.
        
        Args:
            sat_x, sat_y, sat_z: Satellite ECEF position (m)
            vrs_lat, vrs_lon, vrs_alt: VRS receiver position (degrees, meters)
            
        Returns:
            (elevation_deg, azimuth_deg) - elevation: -90 to +90, azimuth: 0 to 360
        """
        # VRS position in ECEF (matching RTKLIB geodist call)
        vrs_x, vrs_y, vrs_z = EphemerisGeometryComputer.geodetic2ecef(
            vrs_lat, vrs_lon, vrs_alt
        )
        
        # Vector from receiver to satellite (matching RTKLIB geodist output)
        dx = sat_x - vrs_x
        dy = sat_y - vrs_y
        dz = sat_z - vrs_z
        
        # Distance for unit vector normalization
        rho = np.sqrt(dx**2 + dy**2 + dz**2)
        
        if rho == 0:
            return 0.0, 0.0
        
        # Unit vector (matching RTKLIB geodist normalized unit vector)
        e_x = dx / rho
        e_y = dy / rho
        e_z = dz / rho
        
        # Convert receiver position to LLA (matching RTKLIB satazel input)
        # This is redundant since we already have LLA, but preserves RTKLIB flow
        # for potential debugging/verification
        
        # Receiver latitude/longitude in radians
        lat_rad = np.radians(vrs_lat)
        lon_rad = np.radians(vrs_lon)
        
        sin_lat = np.sin(lat_rad)
        cos_lat = np.cos(lat_rad)
        sin_lon = np.sin(lon_rad)
        cos_lon = np.cos(lon_rad)
        
        # === SATAZEL TRANSFORMATION (matching RTKLIB satazel() function) ===
        # Transform ECEF unit vector to topocentric East-North-Up coordinates
        
        # Topocentric coordinates (ENU frame - matching RTKLIB convention)
        # East component
        e_east = -sin_lon * e_x + cos_lon * e_y
        
        # North component  
        e_north = -sin_lat * cos_lon * e_x - sin_lat * sin_lon * e_y + cos_lat * e_z
        
        # Up component (zenith)
        e_up = cos_lat * cos_lon * e_x + cos_lat * sin_lon * e_y + sin_lat * e_z
        
        # === ELEVATION ANGLE ===
        # Elevation is measured from horizon upward
        # sin(El) = e_up (since it's a unit vector)
        el_rad = np.arcsin(np.clip(e_up, -1.0, 1.0))
        el_deg = np.degrees(el_rad)
        
        # === AZIMUTH ANGLE ===
        # Azimuth measured clockwise from North (matching RTKLIB convention)
        # arctan2(East, North) gives azimuth
        az_rad = np.arctan2(e_east, e_north)
        az_deg = np.degrees(az_rad)
        if az_deg < 0:
            az_deg += 360.0
        
        return el_deg, az_deg
    
    @staticmethod
    def compute_elevation_azimuth_via_ned(sat_x: float, sat_y: float, sat_z: float,
                                          vrs_lat: float, vrs_lon: float, vrs_alt: float
                                          ) -> Tuple[float, float]:
        """
        Alternative elevation/azimuth computation using NED frame.
        
        This is the original implementation (North-East-Down convention).
        Kept for backward compatibility and testing.
        
        Args:
            sat_x, sat_y, sat_z: Satellite ECEF position (m)
            vrs_lat, vrs_lon, vrs_alt: VRS receiver position (degrees, meters)
            
        Returns:
            (elevation_deg, azimuth_deg)
        """
        # VRS position in ECEF
        vrs_x, vrs_y, vrs_z = EphemerisGeometryComputer.geodetic2ecef(
            vrs_lat, vrs_lon, vrs_alt
        )
        
        # Vector from receiver to satellite
        dx = sat_x - vrs_x
        dy = sat_y - vrs_y
        dz = sat_z - vrs_z
        
        # Distance
        rho = np.sqrt(dx**2 + dy**2 + dz**2)
        
        if rho == 0:
            return 0.0, 0.0
        
        # Receiver local NED frame
        lat_rad = np.radians(vrs_lat)
        lon_rad = np.radians(vrs_lon)
        
        sin_lat = np.sin(lat_rad)
        cos_lat = np.cos(lat_rad)
        sin_lon = np.sin(lon_rad)
        cos_lon = np.cos(lon_rad)
        
        # Transformation matrix ECEF to NED
        # North component
        n = -sin_lat * cos_lon * dx - sin_lat * sin_lon * dy + cos_lat * dz
        # East component
        e = -sin_lon * dx + cos_lon * dy
        # Down component
        d = -cos_lat * cos_lon * dx - cos_lat * sin_lon * dy - sin_lat * dz
        
        # Elevation angle (from horizon, -90 to +90)
        el_rad = np.arcsin(-d / rho)
        el_deg = np.degrees(el_rad)
        
        # Azimuth angle (measured clockwise from North)
        az_rad = np.arctan2(e, n)
        az_deg = np.degrees(az_rad)
        if az_deg < 0:
            az_deg += 360
        
        return el_deg, az_deg
    
    @staticmethod
    def get_signal_frequency(gnss: str, prn: int = 1) -> Optional[float]:
        """
        Get signal frequency for a given GNSS and PRN.
        
        Args:
            gnss: GNSS system ('GPS', 'GLONASS', 'Galileo', 'BeiDou')
            prn: Satellite PRN (slot number for GLONASS)
            
        Returns:
            Frequency in Hz, or None if unknown
        """
        if gnss == 'GPS':
            return EphemerisGeometryComputer.GPS_L1_FREQ
        elif gnss == 'GLONASS':
            # GLONASS uses different frequencies per slot
            # k = slot_number (1-27)
            k = prn % 27
            if k == 0:
                k = 27
            return EphemerisGeometryComputer.GLO_L1_BASE + k * EphemerisGeometryComputer.GLO_L1_SPACING
        elif gnss == 'Galileo':
            return EphemerisGeometryComputer.GAL_E5A_FREQ
        elif gnss == 'BeiDou':
            return 1561.098e6  # B1 frequency (Hz)
        else:
            return None
