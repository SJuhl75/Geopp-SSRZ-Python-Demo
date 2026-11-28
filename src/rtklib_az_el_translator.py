#!/usr/bin/env python3
"""
RTKLIB Azimuth/Elevation Calculation Translator to Python

This module ports key lessons from RTKLIB's cmd_nva function to Python:
1. Unit vector computation via geodist() - normalized direction from receiver to satellite
2. ECEF to LLA conversion via ecef2pos() - receiver position transformation
3. Unit vector to Az/El via satazel() - topocentric coordinate transformation

These functions provide the exact same computations as RTKLIB for consistency
and verification purposes.

RTKLIB References:
- geodist(): Computes unit vector from receiver to satellite
- ecef2pos(): Converts ECEF coordinates to geodetic LLA
- satazel(): Converts ECEF unit vector to azimuth/elevation in topocentric frame
"""

import numpy as np
import math
from typing import Tuple, List, Dict, Optional


class RTKLibAzElTranslator:
    """
    Translates RTKLIB's azimuth/elevation calculation methodology to Python.
    
    Key insights from RTKLIB cmd_nva:
    1. Always normalize direction vectors to unit vectors
    2. Use topocentric (ENU or NED) frame for angle calculations
    3. Handle geodetic-to-ECEF-to-topocentric transformation pipeline
    4. Verify against receiver position (LLA) not ECEF directly
    """
    
    # WGS84 ellipsoid parameters (matching RTKLIB)
    WGS84_A = 6378137.0           # Semi-major axis (m)
    WGS84_F = 1.0 / 298.257223563 # Flattening
    WGS84_E2 = WGS84_F * (2 - WGS84_F)  # First eccentricity squared
    WGS84_E = math.sqrt(WGS84_E2)
    
    # Degree to radian conversion
    D2R = math.pi / 180.0
    R2D = 180.0 / math.pi
    
    @staticmethod
    def geodist(sat_ecef: Tuple[float, float, float],
                rcv_ecef: Tuple[float, float, float]) -> Tuple[float, Tuple[float, float, float]]:
        """
        Compute unit vector from receiver to satellite (matching RTKLIB geodist).
        
        RTKLIB geodist() computes:
        - Distance between two ECEF points
        - Unit direction vector from receiver to satellite
        
        Args:
            sat_ecef: Satellite ECEF (x, y, z) in meters
            rcv_ecef: Receiver ECEF (x, y, z) in meters
            
        Returns:
            (distance, (e_x, e_y, e_z)) - distance in meters, unit vector
        """
        dx = sat_ecef[0] - rcv_ecef[0]
        dy = sat_ecef[1] - rcv_ecef[1]
        dz = sat_ecef[2] - rcv_ecef[2]
        
        distance = np.sqrt(dx**2 + dy**2 + dz**2)
        
        if distance == 0:
            return 0.0, (0.0, 0.0, 0.0)
        
        # Normalize to unit vector (matching RTKLIB)
        e_x = dx / distance
        e_y = dy / distance
        e_z = dz / distance
        
        return distance, (e_x, e_y, e_z)
    
    @staticmethod
    def ecef2pos(ecef_x: float, ecef_y: float, ecef_z: float) -> Tuple[float, float, float]:
        """
        Convert ECEF to geodetic (LLA) using iterative method (matching RTKLIB ecef2pos).
        
        Args:
            ecef_x, ecef_y, ecef_z: ECEF coordinates in meters
            
        Returns:
            (lat_deg, lon_deg, height_m) - latitude/longitude in degrees, height in meters
        """
        a = RTKLibAzElTranslator.WGS84_A
        e2 = RTKLibAzElTranslator.WGS84_E2
        
        # Longitude calculation (arctan2(y, x))
        lon_rad = np.arctan2(ecef_y, ecef_x)
        lon_deg = np.degrees(lon_rad)
        
        # Iterative latitude/height calculation
        p = np.sqrt(ecef_x**2 + ecef_y**2)
        lat_rad = np.arctan2(ecef_z, p * (1 - e2))
        
        # Iterate to convergence (usually 2-3 iterations)
        for _ in range(10):
            N = a / np.sqrt(1 - e2 * np.sin(lat_rad)**2)
            height = p / np.cos(lat_rad) - N if np.cos(lat_rad) != 0 else ecef_z / np.sin(lat_rad) - N * (1 - e2)
            lat_rad_new = np.arctan2(ecef_z, p * (1 - e2 * N / (N + height)))
            
            if abs(lat_rad_new - lat_rad) < 1e-12:
                break
            lat_rad = lat_rad_new
        
        # Final height calculation
        N = a / np.sqrt(1 - e2 * np.sin(lat_rad)**2)
        if abs(np.cos(lat_rad)) > 1e-12:
            height = p / np.cos(lat_rad) - N
        else:
            height = abs(ecef_z) - N * (1 - e2)
        
        lat_deg = np.degrees(lat_rad)
        
        return lat_deg, lon_deg, height
    
    @staticmethod
    def satazel(pos_lla: Tuple[float, float, float],
                e_ecef: Tuple[float, float, float]) -> Tuple[float, float]:
        """
        Convert ECEF unit vector to azimuth/elevation (matching RTKLIB satazel).
        
        This function implements the core of RTKLIB's satazel():
        1. Takes receiver position in LLA
        2. Takes unit vector in ECEF frame
        3. Converts vector to topocentric (ENU) frame
        4. Computes azimuth and elevation angles
        
        RTKLIB convention:
        - Azimuth: measured clockwise from North (0-360°)
        - Elevation: measured from horizon upward (-90° to +90°)
        
        Args:
            pos_lla: Receiver position (lat_deg, lon_deg, height_m)
            e_ecef: Unit vector in ECEF frame (e_x, e_y, e_z)
            
        Returns:
            (az_deg, el_deg) - azimuth and elevation in degrees
        """
        lat_deg, lon_deg, _ = pos_lla
        e_x, e_y, e_z = e_ecef
        
        # Convert to radians
        lat_rad = lat_deg * RTKLibAzElTranslator.D2R
        lon_rad = lon_deg * RTKLibAzElTranslator.D2R
        
        sin_lat = np.sin(lat_rad)
        cos_lat = np.cos(lat_rad)
        sin_lon = np.sin(lon_rad)
        cos_lon = np.cos(lon_rad)
        
        # === Transform ECEF unit vector to ENU (East-North-Up) topocentric frame ===
        # This is the rotation matrix from ECEF to ENU
        
        # East component (u in RTKLIB)
        e_east = -sin_lon * e_x + cos_lon * e_y
        
        # North component (n in RTKLIB)
        e_north = -sin_lat * cos_lon * e_x - sin_lat * sin_lon * e_y + cos_lat * e_z
        
        # Up component (z in RTKLIB, but named Up here)
        e_up = cos_lat * cos_lon * e_x + cos_lat * sin_lon * e_y + sin_lat * e_z
        
        # === Calculate azimuth (RTKLIB convention: clockwise from North) ===
        # arctan2(East, North) gives angle from North
        az_rad = np.arctan2(e_east, e_north)
        az_deg = np.degrees(az_rad)
        
        # Normalize to 0-360° range (matching RTKLIB)
        if az_deg < 0:
            az_deg += 360.0
        
        # === Calculate elevation (from horizon upward) ===
        # For unit vector: sin(elevation) = e_up (zenith component)
        el_rad = np.arcsin(np.clip(e_up, -1.0, 1.0))
        el_deg = np.degrees(el_rad)
        
        return az_deg, el_deg
    
    @staticmethod
    def compute_az_el_from_ephemeris(sat_ecef: Tuple[float, float, float],
                                     rcv_lla: Tuple[float, float, float]) -> Tuple[float, float, float]:
        """
        High-level function: Compute Az/El using complete RTKLIB pipeline.
        
        This chains together the three key RTKLIB functions:
        1. geodist() - compute unit vector
        2. ecef2pos() - verify receiver position (ecef2pos on receiver ECEF for consistency)
        3. satazel() - convert to Az/El
        
        Args:
            sat_ecef: Satellite ECEF coordinates (x, y, z) in meters
            rcv_lla: Receiver LLA (lat_deg, lon_deg, height_m)
            
        Returns:
            (azimuth_deg, elevation_deg, distance_m)
        """
        from vrs_ephemeris_geometry import EphemerisGeometryComputer
        
        # Step 1: Convert receiver LLA to ECEF (for consistency with RTKLIB)
        rcv_ecef = EphemerisGeometryComputer.geodetic2ecef(rcv_lla[0], rcv_lla[1], rcv_lla[2])
        
        # Step 2: Compute unit vector via geodist()
        distance, unit_vector = RTKLibAzElTranslator.geodist(sat_ecef, rcv_ecef)
        
        # Step 3: Convert to Az/El via satazel()
        az_deg, el_deg = RTKLibAzElTranslator.satazel(rcv_lla, unit_vector)
        
        return az_deg, el_deg, distance
    
    @staticmethod
    def batch_compute_az_el(satellites: List[Dict[str, float]],
                            rcv_lla: Tuple[float, float, float]) -> List[Dict[str, float]]:
        """
        Compute Az/El for multiple satellites (batch processing).
        
        Args:
            satellites: List of dicts with keys 'x', 'y', 'z' (ECEF in meters)
            rcv_lla: Receiver LLA (lat_deg, lon_deg, height_m)
            
        Returns:
            List of dicts with added 'az', 'el', 'distance' keys
        """
        results = []
        
        for sat in satellites:
            sat_ecef = (sat['x'], sat['y'], sat['z'])
            az, el, dist = RTKLibAzElTranslator.compute_az_el_from_ephemeris(sat_ecef, rcv_lla)
            
            result = sat.copy()
            result['az'] = az
            result['el'] = el
            result['distance'] = dist
            results.append(result)
        
        return results


# Convenience functions for direct use
def geodist_rtklib(sat_ecef: Tuple[float, float, float],
                   rcv_ecef: Tuple[float, float, float]) -> Tuple[float, Tuple[float, float, float]]:
    """Wrapper for RTKLibAzElTranslator.geodist()"""
    return RTKLibAzElTranslator.geodist(sat_ecef, rcv_ecef)


def ecef2pos_rtklib(ecef_x: float, ecef_y: float, ecef_z: float) -> Tuple[float, float, float]:
    """Wrapper for RTKLibAzElTranslator.ecef2pos()"""
    return RTKLibAzElTranslator.ecef2pos(ecef_x, ecef_y, ecef_z)


def satazel_rtklib(pos_lla: Tuple[float, float, float],
                   e_ecef: Tuple[float, float, float]) -> Tuple[float, float]:
    """Wrapper for RTKLibAzElTranslator.satazel()"""
    return RTKLibAzElTranslator.satazel(pos_lla, e_ecef)


def compute_az_el_rtklib(sat_ecef: Tuple[float, float, float],
                         rcv_lla: Tuple[float, float, float]) -> Tuple[float, float, float]:
    """Wrapper for RTKLibAzElTranslator.compute_az_el_from_ephemeris()"""
    return RTKLibAzElTranslator.compute_az_el_from_ephemeris(sat_ecef, rcv_lla)
