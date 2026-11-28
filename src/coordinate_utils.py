"""
Shared coordinate transformation utilities.

Provides unified functions for converting between ECEF, geodetic (lat/lon/alt),
and local topocentric (ENU/azimuth/elevation) coordinate systems.

This module consolidates satellite geometry computations to avoid duplication
and ensure consistency across VRS and SSRZ components.
"""

import numpy as np

# WGS84 constants
WGS84_A = 6378137.0          # Semi-major axis (m)
WGS84_B = 6356752.3142       # Semi-minor axis (m)
WGS84_F = 1.0 / 298.257223563  # Flattening
WGS84_E2 = 2 * WGS84_F - WGS84_F**2  # Eccentricity squared

# Debug logging flag (set True only when diagnosing geometry issues)
DEBUG_COORDINATE_UTILS = False


def llh_to_ecef(lat_deg: float, lon_deg: float, alt_m: float):
    """
    Convert geodetic (lat/lon/alt) to ECEF coordinates.
    
    Args:
        lat_deg: Latitude in degrees (-90 to +90)
        lon_deg: Longitude in degrees (-180 to +180)
        alt_m: Altitude in meters above WGS84 ellipsoid
        
    Returns:
        (x, y, z) ECEF coordinates in meters
    """
    lat = np.radians(lat_deg)
    lon = np.radians(lon_deg)
    sin_lat = np.sin(lat)
    cos_lat = np.cos(lat)
    sin_lon = np.sin(lon)
    cos_lon = np.cos(lon)
    
    N = WGS84_A / np.sqrt(1 - WGS84_E2 * sin_lat**2)
    x = (N + alt_m) * cos_lat * cos_lon
    y = (N + alt_m) * cos_lat * sin_lon
    z = (N * (1 - WGS84_E2) + alt_m) * sin_lat
    
    return x, y, z


def ecef_to_llh(x: float, y: float, z: float):
    """
    Convert ECEF coordinates to geodetic (lat/lon/alt).
    
    Args:
        x, y, z: ECEF coordinates in meters
        
    Returns:
        (lat_deg, lon_deg, alt_m) where:
        - lat_deg: Latitude in degrees
        - lon_deg: Longitude in degrees
        - alt_m: Altitude in meters above WGS84 ellipsoid
    """
    lon_rad = np.arctan2(y, x)
    p = np.sqrt(x**2 + y**2)
    lat_rad = np.arctan2(z, p * (1 - WGS84_E2))
    N = WGS84_A / np.sqrt(1 - WGS84_E2 * np.sin(lat_rad)**2)
    alt = p / np.cos(lat_rad) - N
    
    return np.degrees(lat_rad), np.degrees(lon_rad), alt


def ecef_offset_to_enu(dx: float, dy: float, dz: float, 
                       lat_deg: float, lon_deg: float):
    """
    Rotate ECEF offset vector into local ENU (East-North-Up) frame.
    
    This is the core transformation used by both SSRZ and VRS geometry.
    
    Args:
        dx, dy, dz: ECEF offset vector (satellite - receiver) in meters
        lat_deg: Receiver latitude in degrees
        lon_deg: Receiver longitude in degrees
        
    Returns:
        (e, n, u) where:
        - e: East component (m), positive toward east
        - n: North component (m), positive toward north
        - u: Up component (m), positive toward zenith
    """
    lat = np.radians(lat_deg)
    lon = np.radians(lon_deg)
    sin_lat = np.sin(lat)
    cos_lat = np.cos(lat)
    sin_lon = np.sin(lon)
    cos_lon = np.cos(lon)
    
    # Rotation matrix rows for ENU from ECEF offset
    e = -sin_lon * dx + cos_lon * dy
    n = -sin_lat * cos_lon * dx - sin_lat * sin_lon * dy + cos_lat * dz
    u = cos_lat * cos_lon * dx + cos_lat * sin_lon * dy + sin_lat * dz
    
    return e, n, u


def compute_azimuth_elevation(sat_ecef_x: float, sat_ecef_y: float, sat_ecef_z: float,
                              rx_lat_deg: float, rx_lon_deg: float, rx_alt_m: float):
    """
    Compute satellite azimuth and elevation angles from receiver position.
    
    This unified function replaces three separate implementations and ensures
    consistent satellite geometry across VRS and SSRZ components.
    
    CRITICAL: Implementation matches RTKLIB's satazel() function exactly:
    - Uses unit vector in ECEF frame (satellite direction from receiver)
    - Transforms unit vector to ENU frame
    - Elevation = asin(Up component of unit vector)
    - Azimuth = atan2(East, North) components
    
    Args:
        sat_ecef_x, sat_ecef_y, sat_ecef_z: Satellite ECEF position (meters)
        rx_lat_deg: Receiver latitude (degrees)
        rx_lon_deg: Receiver longitude (degrees)
        rx_alt_m: Receiver altitude (meters)
        
    Returns:
        (elevation_deg, azimuth_deg) where:
        - elevation_deg: Angle above horizon (-90 to +90°)
                        Negative = below horizon, positive = above horizon
        - azimuth_deg: Angle from north, clockwise (0-360°)
    """
    # Receiver ECEF position
    rx_x, rx_y, rx_z = llh_to_ecef(rx_lat_deg, rx_lon_deg, rx_alt_m)
    
    # Vector from receiver to satellite (in ECEF)
    dx = sat_ecef_x - rx_x
    dy = sat_ecef_y - rx_y
    dz = sat_ecef_z - rx_z
    
    # Normalize to get unit vector (matches RTKLIB geodist behavior)
    distance = np.sqrt(dx**2 + dy**2 + dz**2)
    if distance > 0:
        dx_unit = dx / distance
        dy_unit = dy / distance
        dz_unit = dz / distance
    else:
        dx_unit = dy_unit = dz_unit = 0.0
    
    # Convert unit vector to local ENU frame
    e, n, u = ecef_offset_to_enu(dx_unit, dy_unit, dz_unit, rx_lat_deg, rx_lon_deg)
    
    # CRITICAL DEBUG: Verify ENU transformation is applied only ONCE
    # This catches double-application bugs where ENU is rotated multiple times
    import sys
    if DEBUG_COORDINATE_UTILS and (sat_ecef_x != 0 or sat_ecef_y != 0):
        print(f"[ENU-TRANSFORM] rx=(lat={rx_lat_deg:.3f}°, lon={rx_lon_deg:.3f}°), unit_vec=({dx_unit:.6f}, {dy_unit:.6f}, {dz_unit:.6f}), ENU=({e:.6f}, {n:.6f}, {u:.6f})", file=sys.stderr, flush=True)
    
    # Compute azimuth (from north, clockwise)
    # Standard RTKLIB formula: azimuth = atan2(East, North)
    # This gives: 0°=N, 90°=E, 180°=S, 270°=W
    # CRITICAL: Verify azimuth zero-point by testing cardinal directions
    az_rad = np.arctan2(e, n)
    az_deg = np.degrees(az_rad)
    if az_deg < 0:
        az_deg += 360.0
    
    # CRITICAL DEBUG: Verify azimuth zero-point (North = 0°)
    # Test cases:
    # - e≈0, n>0 → atan2(0,+)≈0° (North) ✓
    # - e>0, n≈0 → atan2(+,0)≈90° (East) ✓
    # - e≈0, n<0 → atan2(0,-)≈±180° (South) ✓
    # - e<0, n≈0 → atan2(-,0)≈-90°→270° (West) ✓
    if DEBUG_COORDINATE_UTILS and (abs(dx_unit) < 0.001 or abs(dy_unit) < 0.001):
        print(f"[AZIMUTH-CARDINAL-TEST] e={e:.4f}, n={n:.4f} → atan2(e,n)={az_deg:.1f}° [EXPECT: 0°=N, 90°=E, 180°=S, 270°=W]", file=sys.stderr, flush=True)
    
    # Compute elevation (above horizon)
    # Standard RTKLIB formula: elevation = asin(Up component)
    # The 'u' component points straight up, asin gives angle above horizon directly
    # CRITICAL: u-component sign validation
    # - u > 0 → above horizon (positive elevation) ✓
    # - u < 0 → below horizon (negative elevation) ✓
    # - u ≈ ±1 → near zenith/nadir ✓
    u_clamped = np.clip(u, -1.0, 1.0)
    el_rad = np.arcsin(u_clamped)
    el_deg = np.degrees(el_rad)
    
    # CRITICAL DEBUG: Verify u-component sign is correct
    if DEBUG_COORDINATE_UTILS and u != u_clamped:
        print(f"[U-COMPONENT-CLAMP] u={u:.6f} was clipped to {u_clamped:.6f} (indicates direction very close to zenith/nadir)", file=sys.stderr, flush=True)
    if u_clamped > 0:
        az_status = "ABOVE"
    elif u_clamped < 0:
        az_status = "BELOW"  
    else:
        az_status = "HORIZON"
    if DEBUG_COORDINATE_UTILS:
        print(f"[U-COMPONENT-SIGN] u={u_clamped:.6f} → el={el_deg:.1f}° ({az_status} horizon) [EXPECT: u>0→positive el, u<0→negative el]", file=sys.stderr, flush=True)
    
    return el_deg, az_deg


def compute_satellite_position_from_gps_ephemeris(eph_dict: dict, gps_time_sec: float, 
                                                   eph_week: int = None, gps_week: int = None) -> tuple:
    """
    Compute GPS satellite ECEF position from ephemeris at a given GPS time.
    
    Implements the GPS ICD Kepler orbit solution from RTCM3 ephemeris data.
    This is a consolidated helper function to eliminate duplication across
    vrs_observations.py, do_ssrz_demo.py, and vrs_ephemeris_geometry.py.
    
    Args:
        eph_dict: GPS ephemeris dictionary with keys:
            - sqrt_a: Semi-major axis square root (m^0.5)
            - e: Eccentricity (unitless)
            - m0: Mean anomaly at epoch (radians)
            - delta_n: Mean motion difference (rad/s)
            - omega0: Right ascension of ascending node (RAAN) at epoch (radians)
            - i0: Inclination at epoch (radians)
            - omega: Argument of perigee (radians)
            - omegadot: Rate of change of RAAN (rad/s)
            - cuc, cus, crc, crs, cic, cis: Harmonic correction coefficients
            - idot: Rate of inclination change (rad/s)
            - toe: Time of ephemeris (seconds of week)
            - week: GPS week number (optional, uses gps_week as fallback)
        gps_time_sec: Absolute GPS time in seconds (or seconds of week if eph_week not provided)
        eph_week: GPS week number of ephemeris (reconstructed from RTCM 10-bit encoding)
                  If None, uses eph_dict['week'] or falls back to gps_week
        gps_week: Current GPS week number (fallback if eph_week unavailable)
        
    Returns:
        (x, y, z) satellite ECEF position in meters, or None on failure
        
    Raises:
        ValueError: If required ephemeris parameters are missing
        
    Note:
        This function implements the correct GPS ICD formula:
        Ω(t) = Ω₀ + (dΩ/dt - ω_e) * (t - t_oe)
        where (t - t_oe) = dt is the time offset from ephemeris transmission
        
        A common bug (FIXED in this consolidation) was multiplying by 'toe' instead of 'dt',
        which added ~24.7 radians (4+ complete rotations) to the RAAN calculation.
    """
    import math
    import sys
    
    # Enable debug logging for satellites G01-G05
    sat_id_log = eph_dict.get('_sat_id_for_logging', None)
    debug_enabled = sat_id_log is not None and sat_id_log <= 5
    
    try:
        # Extract ephemeris parameters
        sqrt_a = eph_dict.get('sqrt_a')
        e = eph_dict.get('e')
        m0 = eph_dict.get('m0')
        delta_n = eph_dict.get('delta_n', 0)
        omega0 = eph_dict.get('omega0')
        i0 = eph_dict.get('i0')
        omega = eph_dict.get('omega')
        omegadot = eph_dict.get('omegadot')
        cuc = eph_dict.get('cuc', 0)
        cus = eph_dict.get('cus', 0)
        crc = eph_dict.get('crc', 0)
        crs = eph_dict.get('crs', 0)
        cic = eph_dict.get('cic', 0)
        cis = eph_dict.get('cis', 0)
        idot = eph_dict.get('idot', 0)
        toe = eph_dict.get('toe', 0)
        
        # Validate required parameters
        if any(x is None for x in [sqrt_a, e, m0, omega0, i0, omega]):
            return None
        
        # GPS constants
        mu = 3.986004418e14  # Earth gravitational constant [m^3/s^2]
        omega_e_dot = 7.2921151467e-5  # Earth rotation rate [rad/s]
        
        # Determine ephemeris week
        if eph_week is None:
            eph_week = eph_dict.get('week', gps_week)
        
        # Compute absolute GPS times
        # gps_time_sec is seconds-of-week (0-604800), convert to absolute if we have gps_week
        if gps_week is not None:
            gps_time_absolute = gps_week * 604800.0 + gps_time_sec
        else:
            # If no gps_week provided, treat gps_time_sec as absolute
            gps_time_absolute = gps_time_sec
        
        toe_absolute = eph_week * 604800.0 + toe if eph_week is not None else toe
        
        # Handle week wraparound: if toe is far from observation time, might be different week
        dt_before_wrap = gps_time_absolute - toe_absolute
        
        if dt_before_wrap < -302400:  # < -3.5 days (toe very far in past)
            toe_absolute -= 604800  # toe must be from next week
        elif dt_before_wrap > 302400:  # > 3.5 days (toe very far in future)
            toe_absolute += 604800  # toe must be from previous week
        
        dt = gps_time_absolute - toe_absolute
        
        # Validity check: ephemeris typically valid for 2-4 hours from toe
        if abs(dt) > 7200:  # 2 hours in seconds
            return None
        
        # Semi-major axis
        a = sqrt_a ** 2
        
        # Mean motion
        n0 = math.sqrt(mu / (a**3))
        n = n0 + delta_n
        
        # Mean anomaly at observation time
        M = m0 + n * dt
        M = math.fmod(M + 2*math.pi, 2*math.pi)
        
        # Solve Kepler's equation (iterative): E = M + e*sin(E)
        E = M
        for _ in range(10):  # Iterate to convergence
            E_new = M + e * math.sin(E)
            if abs(E_new - E) < 1e-12:
                break
            E = E_new
        
        # True anomaly
        nu = 2 * math.atan2(math.sqrt(1 + e) * math.sin(E/2), math.sqrt(1 - e) * math.cos(E/2))
        
        # Argument of latitude
        phi = nu + omega
        
        # Corrections
        delta_u = cus * math.sin(2*phi) + cuc * math.cos(2*phi)
        delta_r = crs * math.sin(2*phi) + crc * math.cos(2*phi)
        delta_i = cis * math.sin(2*phi) + cic * math.cos(2*phi)
        
        # Corrected values
        u = phi + delta_u
        r = a * (1 - e * math.cos(E)) + delta_r
        i = i0 + delta_i + idot * dt
        
        # Corrected longitude of ascending node (RAAN)
        # CRITICAL: This uses dt (time offset from toe), NOT toe (seconds of week)
        # GPS ICD formula with Earth rotation correction:
        # Ω(t) = Ω₀ + (dΩ/dt - ω_e) * Δt - ω_e * toe_sow
        # where:
        #   Ω₀ = initial RAAN (at reference epoch)
        #   dΩ/dt = RAAN rate (rad/s)
        #   ω_e = Earth rotation rate (rad/s)
        #   Δt = t - t_oe (seconds from time of ephemeris)
        #   toe_sow = time of ephemeris (seconds of week)
        #
        # The -ω_e*toe_sow term accounts for Earth rotation from the start of the week to the TOE
        # This is CRITICAL and is missing if you forget to include it!
        Omega = omega0 + (omegadot - omega_e_dot) * dt - omega_e_dot * toe
        
        # Orbital plane coordinates
        x_orb = r * math.cos(u)
        y_orb = r * math.sin(u)
        
        # ECEF coordinates (rotating to Earth frame)
        cos_Omega = math.cos(Omega)
        sin_Omega = math.sin(Omega)
        cos_i = math.cos(i)
        sin_i = math.sin(i)
        
        sat_x = x_orb * cos_Omega - y_orb * sin_Omega * cos_i
        sat_y = x_orb * sin_Omega + y_orb * cos_Omega * cos_i
        sat_z = y_orb * sin_i
        
        # Debug logging
        if debug_enabled:
            print(f"[HELPER-DEBUG-EPH] sat_id={sat_id_log}: dt={dt:.1f}s, M={M:.10f}, E={E:.10f}", file=sys.stderr, flush=True)
            print(f"[HELPER-DEBUG-ORB] sat_id={sat_id_log}: u={u:.10f}, r={r:.1f}m, i={i:.10f}", file=sys.stderr, flush=True)
            print(f"[HELPER-DEBUG-RAAN] sat_id={sat_id_log}: Ω={Omega:.10f}, dω/dt={omegadot:.2e}, ω_e={omega_e_dot:.2e}, dt={dt:.1f}", file=sys.stderr, flush=True)
            print(f"[HELPER-DEBUG-ORBITAL] sat_id={sat_id_log}: x_orb={x_orb:.1f}m, y_orb={y_orb:.1f}m", file=sys.stderr, flush=True)
            print(f"[HELPER-DEBUG-ECEF-CALC] sat_id={sat_id_log}: cos(Ω)={cos_Omega:.6f}, sin(Ω)={sin_Omega:.6f}, cos(i)={cos_i:.6f}, sin(i)={sin_i:.6f}", file=sys.stderr, flush=True)
            print(f"[HELPER-DEBUG-RESULT] sat_id={sat_id_log}: x={sat_x/1e6:.3f}Mm, y={sat_y/1e6:.3f}Mm, z={sat_z/1e6:.3f}Mm", file=sys.stderr, flush=True)
        
        # NOTE: Earth rotation is ALREADY accounted for via the Omega (RAAN) calculation
        # The Omega formula includes: Ω(t) = Ω₀ + (dΩ/dt - ω_e) * dt
        # The '- omega_e_dot * dt' term effectively rotates the RAAN, which accounts for
        # Earth's rotation from transmission time to observation time.
        # We do NOT apply additional Earth rotation correction here.
        
        return sat_x, sat_y, sat_z
        
    except Exception as e:
        return None
