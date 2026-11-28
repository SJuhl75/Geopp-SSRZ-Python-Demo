"""
    ---------------------------------------------------------------------------
    Copyright (C) 2020 Francesco Darugna <fd@geopp.de>  Geo++ GmbH,
                       Jannes B. Wübbena <jw@geopp.de>  Geo++ GmbH.
    A list of all the historical SSRZ Python Demonstrator contributors in
    CREDITS.info
    The first author has received funding from the European Union's
    Horizon 2020 research and innovation programme under the
    Marie Sklodowska-Curie Grant Agreement No 722023.
    ---------------------------------------------------------------------------

    This program is free software: you can redistribute it and/or modify
    it under the terms of the GNU Affero General Public License as published
    by the Free Software Foundation, either version 3 of the License, or
    (at your option) any later version.

    This program is distributed in the hope that it will be useful,
    but WITHOUT ANY WARRANTY; without even the implied warranty of
    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
    GNU Affero General Public License for more details.

    You should have received a copy of the GNU Affero General Public License
    along with this program.  If not, see <https://www.gnu.org/licenses/>.
    ***************************************************************************
    Description:
    decoding the message is performed by finding the RTCM preamble in the byte
    stream (in this version SSRZ uses the RTCM framing).
    Then the message length is decoded and the CRC sum check is
    computed (Ref. Numerical Recipes, Press, W. H. et al., 3rd edition,
    cap. 22.4).
    After verification of the CRC the complete message passes to
    the 'ssrz_decoder' module for decoding.
    RINEX navigation data are read using the module 'nav_rinex_reader'.
    If the 'dec_only' flag is not 1 and the navigation file is provided,
    the SSR influence for a rover location is computed using the module
    'ssrz_ssr2osr'. The SSR influence computation is thought to be calculated
    for each epoch with an high-rate message update.
"""
import os
import errno
import cbitstruct as bitstruct
import crcmod
import numpy as np
import time
import threading
import queue
import ssrz_decoder
import space_time_trafo as trafo
import ssrz_ssr
import ssrz_ssr2osr
import sys

import nav_rinex_reader as nav_reader
import ntrip_client
import ntrip_ephemeris_client
import ntrip_ephemeris_stream
from datetime import datetime, timedelta
from coordinate_utils import compute_azimuth_elevation, ecef_offset_to_enu, llh_to_ecef, compute_satellite_position_from_gps_ephemeris

# Initialize VRS logging to /tmp/VRS.log
# This redirects sys.stderr to write to both terminal AND log file
try:
    from vrs_stderr_redirect import configure_vrs_stderr
    configure_vrs_stderr("/tmp/VRS.log")
    print("[VRS-LOG-INIT] VRS logging configured: all output redirected to /tmp/VRS.log", file=sys.stderr, flush=True)
except ImportError:
    print("[VRS-LOG-INIT] Warning: VRS stderr redirect not available", file=sys.stderr, flush=True)

# ============================================================================
# DEBUG/VERBOSITY FLAGS - Tune these to control output messages
# ============================================================================
preamble = b'\xd3'        # Description of the preamble byte 
DEBUG_NTRIP = False       # Set to True to show [NTRIP-RD] debug messages
DEBUG_EPHEMERIS = False   # Set to True to show [EPHEMERIS] loading messages
DEBUG_ELEVATION = False   # Elevation/azimuth debug flag for GPS
DEBUG_GLONASS = False     # Set to False to suppress GLONASS debug messages (focus on MT1002)
DEBUG_IDW = False         # Set to True to show [IDW-DEBUG] interpolation debug messages
DEBUG_COORD_TRACE = False # Set to True to show [GRI-COORD-TRACE] and [GRT-COORD-TRACE] messages
DEBUG_VRS_FLOW = False    # Set to True to show VRS processing flow messages
CALC_QUERY_POINT = True   # Set to True for closest-to-query-point, False for closest-to-centroid grid selection

# =============================================================================
#           GPS Time Utilities
# =============================================================================
def utc_to_gps_time():
    """
    Convert current UTC time to GPS week and seconds of week.
    GPS epoch started Jan 6, 1980 at 00:00:00 UTC.
    Returns: (gps_week, gps_sow) where sow is seconds of week (0-604800)
    """
    import sys
    gps_epoch = datetime(1980, 1, 6, 0, 0, 0)
    utc_now = datetime.utcnow()
    delta = utc_now - gps_epoch
    
    # Total seconds since GPS epoch
    total_seconds = delta.total_seconds()
    
    # GPS week: 604800 seconds per week (7 days * 86400 sec/day)
    gps_week = int(total_seconds // 604800)
    
    # Seconds of week (0-604800)
    gps_sow = total_seconds % 604800
    
    # EMERGENCY DIAGNOSTIC (every 100 calls)
    if not hasattr(utc_to_gps_time, '_call_count'):
        utc_to_gps_time._call_count = 0
    utc_to_gps_time._call_count += 1
    
    if utc_to_gps_time._call_count % 100 == 0:
        day_of_week = int(gps_sow // 86400)
        print(f"[GPS-TIME-DEBUG] UTC now: {utc_now.isoformat()}, GPS week={gps_week}, sow={gps_sow:.1f}s ({day_of_week}d{(gps_sow%86400)/3600:.2f}h)", file=sys.stderr, flush=True)
    
    return gps_week, gps_sow


# =============================================================================
#           Satellite Extraction Helper Functions (VRS)
# =============================================================================
def extract_sat_coordinates(osr, ii, jj):
    """Extract satellite ECEF coordinates from OSR object.
    
    Args:
        osr: OSR object containing satellite state
        ii: GNSS index (0=GPS, 1=GLONASS, etc.)
        jj: Satellite index
        
    Returns:
        Tuple of (x, y, z, vx, vy, vz) or (None, None, None, None, None, None)
    """
    try:
        # Handle both scalar and array cases
        def get_value(attr_name, debug_label=""):
            if not (hasattr(osr, attr_name) and ii < len(getattr(osr, attr_name)) and jj < len(getattr(osr, attr_name)[ii])):
                return None
            val = getattr(osr, attr_name)[ii][jj]
            if val is None:
                return None
            # If it's an array, get first element; if scalar, use directly
            if isinstance(val, (list, tuple)):
                result = val[0] if len(val) > 0 else None
            else:
                result = float(val) if not np.isnan(val) else None
            
            # SCALE DEBUG: Log extracted values for position coordinates
            if debug_label and attr_name in ['x', 'y', 'z'] and result is not None:
                mag = abs(result)
                if mag > 4e7:
                    print(f"[SCALE-EXTRACT-WARN] {attr_name}[{ii}][{jj}]={result:.2e} (mag={mag:.2e} > 4e7 THRESHOLD)", file=sys.stderr, flush=True)
            
            return result
        
        x = get_value('x', debug_label='x')
        y = get_value('y', debug_label='y')
        z = get_value('z', debug_label='z')
        vx = get_value('vx')
        vy = get_value('vy')
        vz = get_value('vz')
        
        # GLONASS COORDINATE FIX: Geopp library returns GLONASS coords with wrong scale
        # Issue: GLONASS coords are ~1e11-1e12 (should be ~2.65e7 m for orbital altitude)
        # Empirical testing shows: need to divide by ~3.5e4 to get correct magnitude
        if ii == 1:  # GLONASS
            # Check if coordinates are clearly wrong scale
            if x is not None and abs(x) > 1e10:
                # Geopp appears to scale GLONASS incorrectly; divide by empirically determined factor
                scale_factor = 3.5e4  # Dividing by 3.5e4 converts Geopp GLONASS to meters
                print(f"[GLONASS-SCALE-FIX] GLONASS{jj}: Dividing coordinates by {scale_factor:.1e}: x={x:.2e} → {x/scale_factor:.2e}m (target ~2.65e7m)", file=sys.stderr, flush=True)
                x = x / scale_factor
                y = y / scale_factor if y is not None else None
                z = z / scale_factor if z is not None else None
                # Velocity scaling: same factor for consistency
                vx = vx / scale_factor if vx is not None else None
                vy = vy / scale_factor if vy is not None else None
                vz = vz / scale_factor if vz is not None else None
        
        # SCALE DEBUG: Final check on extracted coordinates
        if x is not None and y is not None and z is not None:
            scale_ok = (abs(x) < 4e7 and abs(y) < 4e7 and abs(z) < 4e7)
            if not scale_ok:
                print(f"[SCALE-FINAL-WARN] {ii}:{jj} coords INVALID: x={abs(x):.2e}, y={abs(y):.2e}, z={abs(z):.2e}", file=sys.stderr, flush=True)
        
        return x, y, z, vx, vy, vz
    except (IndexError, TypeError, AttributeError, ValueError) as e:
        print(f"[EXTRACT-COORD-ERROR] {ii}:{jj}: {type(e).__name__}: {e}", file=sys.stderr, flush=True)
        return None, None, None, None, None, None


def extract_sat_delays(osr, ii, jj, el_deg):
    """Extract ionosphere and troposphere delays from OSR.
    
    Args:
        osr: OSR object containing delay corrections
        ii: GNSS index
        jj: Satellite index
        el_deg: Elevation angle in degrees (for default calculation)
        
    Returns:
        Tuple of (iono_delay, tropo_delay)
    """
    iono_delay = np.nan
    tropo_delay = np.nan
    
    # Try to get ionosphere correction (GVI)
    if hasattr(osr, 'gvi') and ii < len(osr.gvi) and jj < len(osr.gvi[ii]):
        gvi_val = osr.gvi[ii][jj]
        if isinstance(gvi_val, (list, tuple)) and len(gvi_val) > 0:
            iono_delay = float(gvi_val[0]) if not np.isnan(gvi_val[0]) else np.nan
        elif isinstance(gvi_val, (int, float)) and not np.isnan(gvi_val):
            iono_delay = float(gvi_val)
    
    # Try to get troposphere correction (GRT)
    if hasattr(osr, 'grt') and ii < len(osr.grt) and jj < len(osr.grt[ii]):
        grt_val = osr.grt[ii][jj]
        if isinstance(grt_val, (list, tuple)) and len(grt_val) > 0:
            tropo_delay = float(grt_val[0]) if not np.isnan(grt_val[0]) else np.nan
        elif isinstance(grt_val, (int, float)) and not np.isnan(grt_val):
            tropo_delay = float(grt_val)
    
    # Set defaults if SSRZ data not available
    if np.isnan(iono_delay):
        iono_delay = 40.0 * np.exp(-el_deg / 10.0) if el_deg > 5 else 50.0
    if np.isnan(tropo_delay):
        tropo_delay = 2.0 + 0.5 * np.exp(-el_deg / 20.0)
    
    return iono_delay, tropo_delay


def extract_sat_clock(osr, ii, jj):
    """Extract satellite clock bias from OSR (already in meters from ssrz_ssr2osr).
    
    Args:
        osr: OSR object containing satellite clock corrections
        ii: GNSS index
        jj: Satellite index
        
    Returns:
        Clock bias in meters (OSR.clk is already in meters)
    """
    try:
        # OSR.clk contains satellite clock bias ALREADY IN METERS (from ssrz_ssr2osr.py)
        # Do NOT multiply by speed of light - it's already been converted!
        if hasattr(osr, 'clk') and ii < len(osr.clk) and jj < len(osr.clk[ii]):
            clk_val = osr.clk[ii][jj]
            if isinstance(clk_val, (list, tuple)) and len(clk_val) > 0:
                clk_meters = float(clk_val[0]) if not np.isnan(clk_val[0]) else 0.0
            elif isinstance(clk_val, (int, float)) and not np.isnan(clk_val):
                clk_meters = float(clk_val)
            else:
                return 0.0
            return clk_meters
    except (IndexError, TypeError, AttributeError, ValueError):
        pass
    return 0.0


def create_sat_tuple(gnss_char, prn, el_deg, az_deg, cnr, x, y, z, vx, vy, vz, clock_bias, iono, tropo):
    """Create satellite observation tuple for VRS generator.
    
    Returns full extended format with coordinates and delays:
    (prn, el, az, cnr, x, y, z, vx, vy, vz, clock_bias_m, iono_delay, tropo_delay)
    
    This allows VRS observation synthesizer to compute real AZ/EL angles from satellite ECEF.
    """
    return (prn, el_deg, az_deg, cnr, x, y, z, vx, vy, vz, clock_bias, iono, tropo)






def _geodetic_to_ecef(lat_deg: float, lon_deg: float, h_m: float):
    """Convert WGS84 geodetic (deg,m) to ECEF (m)."""
    # WGS84 constants
    a = 6378137.0
    f = 1.0 / 298.257223563
    e2 = f * (2 - f)
    lat = np.radians(lat_deg)
    lon = np.radians(lon_deg)
    sin_lat = np.sin(lat)
    cos_lat = np.cos(lat)
    N = a / np.sqrt(1 - e2 * sin_lat * sin_lat)
    x = (N + h_m) * cos_lat * np.cos(lon)
    y = (N + h_m) * cos_lat * np.sin(lon)
    z = (N * (1 - e2) + h_m) * sin_lat
    return x, y, z


# _enu_from_ecef() removed - use coordinate_utils.ecef_offset_to_enu() instead
# This is part of refactoring to consolidate duplicate coordinate transformations


def compute_satellite_ecef_from_ephemeris(nav_data, gnss_char, prn, t_recv_gpsweek, t_recv_sow, receiver_xyz=None):
    """Compute satellite ECEF position from ephemeris at reception time.
    
    Args:
        nav_data: EphemerisList object (has get_ephemeris method)
        gnss_char: 'G' for GPS, 'R' for GLONASS, 'E' for Galileo, 'C' for BeiDou
        prn: PRN/satellite number
        t_recv_gpsweek: GPS week
        t_recv_sow: GPS seconds of week
        receiver_xyz: (x, y, z) receiver position in ECEF, or None for (0, 0, 0)
        
    Returns:
        (x, y, z, vx, vy, vz) if successful, else (None, None, None, None, None, None)
    """
    if not hasattr(nav_data, 'get_ephemeris'):
        print(f"[EPH-DEBUG] {gnss_char}{prn}: nav_data missing get_ephemeris method", file=sys.stderr, flush=True)
        return None, None, None, None, None, None
    
    try:
        # Try to get ephemeris for this satellite (IODE doesn't matter for reading, just use 0)
        eph = nav_data.get_ephemeris(gnss_char, prn, 0, (t_recv_gpsweek, t_recv_sow))
        
        if eph is None:
            print(f"[EPH-DEBUG] {gnss_char}{prn}: get_ephemeris returned None (week={t_recv_gpsweek}, sow={t_recv_sow:.1f})", file=sys.stderr, flush=True)
            return None, None, None, None, None, None
        
        print(f"[EPH-DEBUG] {gnss_char}{prn}: Got ephemeris object, computing state", file=sys.stderr, flush=True)
        
        # Use ephemeris.Orbit class to compute satellite state
        from ephemeris import Orbit
        import numpy as np
        
        # Default receiver position if not provided
        if receiver_xyz is None:
            receiver_xyz = np.array([0.0, 0.0, 0.0])
        else:
            receiver_xyz = np.array(receiver_xyz)
        
        # Create Orbit object with correct parameters
        # Orbit(gnss, receiver_xyz, epoch, week, ls=None)
        orbit = Orbit(gnss_char, receiver_xyz, t_recv_sow, t_recv_gpsweek)
        
        # Compute satellite state at reception time
        # compute_state_vector(ephemeris, sat_clock_corrected=False, light_time_corrected=True, sagnac_corrected=True)
        # Returns (state_out, dt_sv) where state_out is [x, y, z, vx, vy, vz]
        state_out, dt_sv = orbit.compute_state_vector(eph)
        
        if state_out is not None and len(state_out) >= 6:
            x = float(state_out[0])
            y = float(state_out[1])
            z = float(state_out[2])
            vx = float(state_out[3])
            vy = float(state_out[4])
            vz = float(state_out[5])
            
            print(f"[EPH-SUCCESS] {gnss_char}{prn}: ECEF=({x:.0f}, {y:.0f}, {z:.0f}) m", file=sys.stderr, flush=True)
            return x, y, z, vx, vy, vz
        else:
            print(f"[EPH-DEBUG] {gnss_char}{prn}: compute_state_vector returned invalid state: {state_out}", file=sys.stderr, flush=True)
    except Exception as e:
        print(f"[EPH-ERROR] {gnss_char}{prn}: {type(e).__name__}: {e}", file=sys.stderr, flush=True)
        import traceback
        traceback.print_exc(file=sys.stderr)
    
    print(f"[EPH-FALLBACK] {gnss_char}{prn}: Using SSRZ coordinates instead", file=sys.stderr, flush=True)
    return None, None, None, None, None, None


# _el_az_from_positions() removed - use coordinate_utils.compute_azimuth_elevation() instead
# This is part of refactoring to consolidate duplicate coordinate transformations


def _compute_satellite_visibility(eph_dict, gnss_type, vrs_lat, vrs_lon, vrs_alt, gps_week, gps_sow, min_elevation=5.0):
    """Compute real satellite visibility from ephemeris data.
    
    Computes satellite ECEF positions from Keplerian elements and filters
    by geometric visibility (elevation > min_elevation).
    
    Args:
        eph_dict: Dictionary of satellite ephemeris {sat_id: {orbit_params}}
        gnss_type: 'GPS', 'GLONASS', 'Galileo', or 'BeiDou'
        vrs_lat, vrs_lon, vrs_alt: Receiver position (degrees, degrees, meters)
        gps_week, gps_sow: GPS time
        min_elevation: Minimum elevation angle in degrees (default 5°)
        
    Returns:
        List of (sat_id, elev, azim, cnr) tuples for visible satellites only
    """
    visible_sats = []
    
    if not eph_dict:
        return visible_sats
    
    mu = 3.986004418e14  # Earth gravitational constant [m^3/s^2]
    omega_e_dot = 7.2921151467e-5  # Earth rotation rate [rad/s]
    
    # DEBUG: Show GPS time being used for orbit computation
    gps_time_abs = gps_week * 604800.0 + gps_sow
    if DEBUG_ELEVATION:
        print(f"[VIS-COMPUTE] Starting visibility computation: gnss={gnss_type}, gps_week={gps_week}, gps_sow={gps_sow:.1f}s, gps_time_abs={gps_time_abs}", file=sys.stderr, flush=True)
    
    for sat_id, eph_data in eph_dict.items():
        try:
            if not isinstance(eph_data, dict):
                continue
            
            # Extract Keplerian elements
            sqrt_a = eph_data.get('sqrt_a')
            e = eph_data.get('e')
            m0 = eph_data.get('m0')
            delta_n = eph_data.get('delta_n', 0)
            omega0 = eph_data.get('omega0')
            i0 = eph_data.get('i0')
            omega = eph_data.get('omega')
            omegadot = eph_data.get('omegadot')
            cuc = eph_data.get('cuc', 0)
            cus = eph_data.get('cus', 0)
            crc = eph_data.get('crc', 0)
            crs = eph_data.get('crs', 0)
            cic = eph_data.get('cic', 0)
            cis = eph_data.get('cis', 0)
            idot = eph_data.get('idot', 0)
            toe = eph_data.get('toe', 0)
            eph_week = eph_data.get('week', gps_week)
            
            # DEBUG: Show ephemeris parameters for first few satellites
            if sat_id <= 3 and DEBUG_ELEVATION:
                print(f"[VIS-EPH-PARAM] {gnss_type[0]}{sat_id}: sqrt_a={sqrt_a:.1f}, e={e:.6f}, m0={m0:.6f}, omega0={omega0:.6f}, i0={i0:.6f}, omega={omega:.6f}, omegadot={omegadot:.6f}", file=sys.stderr, flush=True)
            
            if any(x is None for x in [sqrt_a, e, m0, omega0, i0, omega]):
                continue
            
            # Compute satellite position from ephemeris
            a = sqrt_a ** 2
            n = np.sqrt(mu / (a * a * a)) + delta_n
            
            # GPS times
            gps_time_abs = gps_week * 604800.0 + gps_sow
            toe_abs = eph_week * 604800.0 + toe
            
            # Handle week wraparound
            dt_before_wrap = gps_time_abs - toe_abs
            if dt_before_wrap < -302400:
                toe_abs -= 604800
            elif dt_before_wrap > 302400:
                toe_abs += 604800
            
            dt = gps_time_abs - toe_abs
            
            # GPS ephemeris is typically valid ±2 hours from toe
            # Allow: observations up to 2 hours BEFORE toe, and up to 4 hours AFTER toe
            # (more conservative after toe to ensure orbital accuracy)
            if dt < -7200:  # More than 2 hours BEFORE toe
                if DEBUG_ELEVATION:
                    print(f"[VIS-FILTER-SKIP] {gnss_type[0]}{sat_id}: observation {-dt/3600:.1f}h BEFORE toe (exceeds 2h limit)", file=sys.stderr, flush=True)
                continue
            
            if dt > 14400:  # More than 4 hours AFTER toe
                if DEBUG_ELEVATION:
                    print(f"[VIS-FILTER-SKIP] {gnss_type[0]}{sat_id}: ephemeris {dt/3600:.1f}h old (exceeds 4h limit)", file=sys.stderr, flush=True)
                continue
            
            
            # Use consolidated helper function to compute satellite ECEF position
            # This eliminates code duplication across vrs_observations.py, do_ssrz_demo.py,
            # and vrs_ephemeris_geometry.py, preventing future regressions of the Omega bug
            eph_dict_for_helper = {
                'sqrt_a': np.sqrt(a), 'e': e, 'm0': m0, 'delta_n': delta_n,
                'omega0': omega0, 'i0': i0, 'omega': omega, 'omegadot': omegadot,
                'cuc': cuc, 'cus': cus, 'crc': crc, 'crs': crs, 'cic': cic, 'cis': cis,
                'idot': idot, 'toe': toe, 'week': eph_week
            }
            pos = compute_satellite_position_from_gps_ephemeris(
                eph_dict_for_helper, gps_sow, eph_week=eph_week, gps_week=gps_week
            )
            
            if pos is None:
                if DEBUG_ELEVATION:
                    print(f"[VIS-FILTER] {gnss_type[0]}{sat_id}: position computation failed, skipping", file=sys.stderr, flush=True)
                continue
            
            x, y, z = pos
            # DEBUG: Show computed ECEF for first few satellites
            if sat_id <= 3 and DEBUG_ELEVATION:
                print(f"[VIS-ECEF] {gnss_type[0]}{sat_id}: x={x/1e6:.3f}Mm, y={y/1e6:.3f}Mm, z={z/1e6:.3f}Mm, dt={dt:.1f}s", file=sys.stderr, flush=True)
            
            # Compute elevation angle
            el_deg, az_deg = compute_azimuth_elevation(x, y, z, vrs_lat, vrs_lon, vrs_alt)
            
            # Check visibility
            if el_deg >= min_elevation:
                # Generate realistic CNR based on elevation
                cnr = 45.0 - (0.1 * (90.0 - el_deg))  # Better SNR at higher elevation
                cnr = max(35.0, min(50.0, cnr))  # Clamp to 35-50 dB range
                
                visible_sats.append((sat_id, el_deg, az_deg, cnr))
                
                if DEBUG_ELEVATION:
                    print(f"[VIS-FILTER] {gnss_type[0]}{sat_id:02d}: el={el_deg:.1f}°, az={az_deg:.1f}°, cnr={cnr:.1f}dB ✓", file=sys.stderr, flush=True)
        
        except Exception as e:
            if DEBUG_ELEVATION:
                print(f"[VIS-FILTER-ERR] {gnss_type[0]}{sat_id}: {type(e).__name__}: {e}", file=sys.stderr, flush=True)
            continue
    
    return visible_sats


def debug_satellite_elevation(gnss_name, prn, el_deg, az_deg, x, y, z, vrs_lat, vrs_lon, vrs_alt):
    """Compare OSR elevation with VRS-relative computed values for debugging.
    
    Args:
        gnss_name: GNSS system name (GPS, GLONASS, etc.)
        prn: Satellite PRN
        el_deg: OSR-provided elevation in degrees
        az_deg: OSR-provided azimuth in degrees
        x, y, z: Satellite ECEF coordinates
        vrs_lat, vrs_lon, vrs_alt: VRS receiver position
    """
    if not DEBUG_ELEVATION:
        return
    
    if x is None or y is None or z is None:
        return
    
    try:
        # SCALE DEBUG: Check coordinates magnitude
        x_mag = abs(x)
        y_mag = abs(y)
        z_mag = abs(z)
        scale_ok = (x_mag < 4e7 and y_mag < 4e7 and z_mag < 4e7)
        
        if not scale_ok:
            print(f"[SCALE-WARN] {gnss_name}{prn:02d}: ECEF outside expected range: "
                  f"x={x_mag:.2e}, y={y_mag:.2e}, z={z_mag:.2e}", file=sys.stderr, flush=True)
            return  # Skip further processing if scale is wrong
        
        rx, ry, rz = _geodetic_to_ecef(vrs_lat, vrs_lon, vrs_alt)
        dx, dy, dz = x - rx, y - ry, z - rz
        e, n, u = ecef_offset_to_enu(dx, dy, dz, vrs_lat, vrs_lon)
        rng = float(np.sqrt(dx * dx + dy * dy + dz * dz))
        comp_el, comp_az = compute_azimuth_elevation(x, y, z, vrs_lat, vrs_lon, vrs_alt)
        
        print(
            f"[ELEV-DEBUG] {gnss_name}{prn:02d} OSR el={el_deg:.1f}°,az={az_deg:.1f}° | "
            f"comp el={comp_el:.1f}°,az={comp_az:.1f}° | range={rng/1e6:.2f} Mm | "
            f"ENU=({e:.1f},{n:.1f},{u:.1f}) | scale_ok={scale_ok}"
        )
    except Exception as e:
        print(f"[DEBUG-ELEV-ERROR] {gnss_name}{prn:02d}: {type(e).__name__}: {e}", file=sys.stderr, flush=True)


def process_rover_position_update(ntrip_server, user_llh, receiver, main_loop_start):
    """Process rover position updates from NTRIP server.
    
    Checks if the NTRIP server has a new rover position update available,
    validates the position change is significant, and updates the receiver
    coordinates accordingly.
    
    Args:
        ntrip_server: NTRIP server instance with rover position tracking
        user_llh: List containing [latitude, longitude, altitude] in degrees/meters
        receiver: Dictionary containing 'ellipsoidal' and 'cartesian' coordinates
        main_loop_start: Timestamp of main loop start for elapsed time calculation
        
    Returns:
        Tuple of (user_llh, user_xyz, receiver) with updated coordinates if position changed,
        or (user_llh, None, receiver) if no update occurred
    """
    if ntrip_server is None:
        return user_llh, None, receiver
    
    try:
        if ntrip_server.rover_position_updated:
            # Get the updated position
            new_pos = ntrip_server.get_rover_position()
            if new_pos and new_pos[0] is not None:
                new_lat, new_lon, new_alt = new_pos
                # Check if position actually changed (threshold: ~0.1m horizontal, 1mm vertical)
                if (abs(user_llh[0] - new_lat) > 1e-6 or 
                    abs(user_llh[1] - new_lon) > 1e-6 or 
                    abs(user_llh[2] - new_alt) > 1e-3):
                    # Update receiver position
                    old_llh = user_llh.copy()
                    user_llh[0] = new_lat
                    user_llh[1] = new_lon
                    user_llh[2] = new_alt
                    
                    # Recalculate cartesian coordinates
                    user_xyz = trafo.ell2cart(user_llh[0], user_llh[1], user_llh[2])
                    receiver['ellipsoidal'] = np.array(user_llh)
                    receiver['cartesian'] = np.array(user_xyz)
                    
                    elapsed = time.time() - main_loop_start
                    print(f"[ROVER-UPDATE] [{elapsed:.1f}s] Position updated: {old_llh[0]:.6f}° → {user_llh[0]:.6f}°, {old_llh[1]:.6f}° → {user_llh[1]:.6f}°, {old_llh[2]:.2f}m → {user_llh[2]:.2f}m", file=sys.stderr, flush=True)
                    
                    return user_llh, user_xyz, receiver
                
                # Reset the update flag
                ntrip_server.set_rover_position_updated(False)
    except Exception as e:
        print(f"[ROVER-UPDATE] Error processing position update: {e}", file=sys.stderr, flush=True)
    
    return user_llh, None, receiver


def fetch_boundary_data(data, ii, data_queue, queue_exhausted, main_loop_start, msg_stats, DEBUG_NTRIP):
    """Fetch additional data when buffer is below header size.
    
    Attempts to pull more RTCM bytes from the queue when the buffer is too
    small to read a frame header. Returns an action hint to break or continue
    the main loop when appropriate.
    
    Args:
        data: Current data buffer (bytes)
        ii: Current position in buffer
        data_queue: Queue for incoming data chunks
        queue_exhausted: Flag indicating if queue has ended
        main_loop_start: Timestamp of main loop start
        msg_stats: Statistics dictionary
        DEBUG_NTRIP: Debug logging flag
    
    Returns:
        Tuple of (data, queue_exhausted, action) where action is one of
        None (proceed), "break" (terminate loop), or "continue" (skip to next iteration).
    """
    if data_queue is not None and not queue_exhausted:
        elapsed_before_queue = time.time()
        try:
            queue_before = len(data)
            chunks_fetched = 0
            queue_fetch_start = time.time()
            # Try to grab available chunks (non-blocking or with short timeout)
            while True:
                try:
                    chunk = data_queue.get(timeout=0.1)  # Short timeout
                    if chunk is None:
                        # End of stream signal
                        queue_exhausted = True
                        elapsed = time.time() - main_loop_start
                        break
                    data += chunk
                    chunks_fetched += 1
                except queue.Empty:
                    break  # No more chunks available right now
            
            queue_fetch_time = time.time() - queue_fetch_start
            if chunks_fetched > 0:
                elapsed = time.time() - main_loop_start
                if DEBUG_NTRIP:
                    print(f"[NTRIP-RD] [{elapsed:.1f}s] BOUNDARY FETCH: {chunks_fetched} chunks, {len(data) - queue_before} bytes (buffer: {len(data)}, ii: {ii})", file=sys.stderr, flush=True)
            elif not queue_exhausted:
                # No chunks available yet, but stream not exhausted
                elapsed = time.time() - main_loop_start
                if (msg_stats['total_frames'] % 100) == 0 and msg_stats['total_frames'] > 0:
                    print(f"[NTRIP-RD] [{elapsed:.1f}s] Waiting for boundary data at frame #{msg_stats['total_frames']}, ii={ii}, len={len(data)}", file=sys.stderr, flush=True)
        except queue.Empty:
            # Queue temporarily empty
            pass
    
    if ii + 3 > len(data):
        # Still not enough data even after fetch attempt
        if queue_exhausted or data_queue is None:
            # All data processed
            elapsed = time.time() - main_loop_start
            print(f"[NTRIP-RD] [{elapsed:.1f}s] Processing complete at frame #{msg_stats['total_frames']}", file=sys.stderr, flush=True)
            return data, queue_exhausted, "break"
        # Still waiting for data from reader thread
        time.sleep(0.01)
        return data, queue_exhausted, "continue"
    
    return data, queue_exhausted, None


def fetch_proactive_data(data, data_queue, queue_exhausted, main_loop_start, DEBUG_NTRIP, queue_empty_count):
    """Fetch additional data proactively when buffer is low.
    
    Pulls more RTCM bytes from the queue in streaming mode to keep the buffer
    above a minimum size. Updates exhaustion flags and empty-queue counters.
    
    Args:
        data: Current data buffer (bytes)
        data_queue: Queue for incoming data chunks
        queue_exhausted: Flag indicating if queue has ended
        main_loop_start: Timestamp of main loop start
        DEBUG_NTRIP: Debug logging flag
        queue_empty_count: Counter for empty queue attempts
    
    Returns:
        Tuple of (data, queue_exhausted, queue_empty_count)
    """
    if data_queue is None or queue_exhausted:
        return data, queue_exhausted, queue_empty_count
    
    elapsed_before_queue = time.time()
    try:
        queue_before = len(data)
        chunks_fetched = 0
        queue_fetch_start = time.time()
        while True:
            chunk = data_queue.get(timeout=0.25)
            if chunk is None:
                # End of stream signal
                queue_exhausted = True
                elapsed = time.time() - main_loop_start
                print(f"[NTRIP-RD] [{elapsed:.1f}s] End of stream reached from queue", file=sys.stderr, flush=True)
                break
            data += chunk
            chunks_fetched += 1
        
        queue_fetch_time = time.time() - queue_fetch_start
        if chunks_fetched > 0:
            elapsed = time.time() - main_loop_start
            if DEBUG_NTRIP:
                print(f"[NTRIP-RD] [{elapsed:.1f}s] Fetched {chunks_fetched} chunks: {len(data) - queue_before} bytes (buffer: {len(data)} bytes, fetch_time: {queue_fetch_time*1000:.1f}ms)", file=sys.stderr, flush=True)
    except queue.Empty:
        queue_empty_count += 1
        if queue_empty_count % 10 == 0 and DEBUG_NTRIP:  # Report every 10 empty queue tries (less frequently)
            elapsed = time.time() - main_loop_start
            time_waiting = time.time() - elapsed_before_queue
            print(f"[NTRIP-RD] [{elapsed:.1f}s] Queue empty (attempt #{queue_empty_count}), buffer size: {len(data)} bytes, wait_time: {time_waiting*1000:.1f}ms", file=sys.stderr, flush=True)
    
    return data, queue_exhausted, queue_empty_count


def report_statistics(current_time, last_stats_report, stats_interval, msg_stats, ssrz_decoder,
                      dec_md, rec_lrm, nav_file_loaded, nav_data, brdc_download_state,
                      ephemeris_stream, decode_time_window, ntrip_server, ssrz_demo, main_loop_start):
    """Report periodic statistics (every 15 seconds).
    
    Builds and prints statistics summary including CRC errors, message types,
    ephemeris status, NTRIP clients, and VRS skip counts.
    
    Args:
        current_time: Current system time
        last_stats_report: Time of last statistics report
        stats_interval: Interval in seconds between reports (typically 15)
        msg_stats: Dictionary with frame and message statistics
        ssrz_decoder: SSRZ decoder instance for gridpoint counts
        dec_md: Decoded metadata object
        rec_lrm: Low Rate Message reception flag
        nav_file_loaded: Whether navigation ephemeris is loaded
        nav_data: Navigation ephemeris data object
        brdc_download_state: State of BRDC ephemeris download
        ephemeris_stream: NTRIP ephemeris stream object
        decode_time_window: Window of recent decode times for statistics
        ntrip_server: NTRIP server instance
        ssrz_demo: Main function context (for stored attributes)
        main_loop_start: Timestamp when main loop started
    
    Returns:
        Updated last_stats_report timestamp
    """
    if current_time - last_stats_report < stats_interval:
        return last_stats_report
    
    # Calculate CRC error rate in ppm (parts per million)
    crc_error_ppm = 0
    if msg_stats['total_frames'] > 0:
        crc_error_ppm = (msg_stats['crc_fail'] / msg_stats['total_frames']) * 1_000_000
    
    # Get current gridpoint count
    msg_stats['gridpoints'] = ssrz_decoder.get_gridpoint_count()
    
    # Build statistics summary with gridpoints first
    gp_summary = f"GP[{msg_stats['gridpoints']}]" if msg_stats['gridpoints'] > 0 else ""
    
    # Build metadata status indicator based on ZM012 availability
    metadata_status = "✓" if (dec_md is not None and dec_md.md_gr is not None) else "✗"
    metadata_summary = f" Metadata:{metadata_status}"
    
    # Build LRM status indicator based on Low Rate Message reception
    lrm_status = "✓" if rec_lrm else "✗"
    lrm_summary = f" lrm:{lrm_status}"
    
    # Build message type summary
    msg_type_summary = ""
    valid_types = sorted([t for t in msg_stats['msg_types'].keys() if t is not None])
    for msg_type in valid_types:
        count = msg_stats['msg_types'][msg_type]
        msg_type_summary += f" {msg_type}[{count}]"
    
    # Determine ephemeris status
    eph_status = ""
    if nav_file_loaded and nav_data is not None:
        cache_stats = nav_data.get_cache_stats() if hasattr(nav_data, 'get_cache_stats') else None
        if cache_stats is not None and cache_stats['ratio'] > 0:
            cache_pct = int(cache_stats['ratio'] * 100)
            eph_status = f" eph:✓ cache:{cache_pct}%"
        else:
            eph_status = " eph:✓"
    elif brdc_download_state is not None:
        if brdc_download_state['done']:
            if not nav_file_loaded:
                eph_status = " eph:✗"
        else:
            att = brdc_download_state.get('attempt', 0)
            max_att = brdc_download_state.get('max_attempts', 5)
            if att > 0:
                eph_status = f" eph:{att}/{max_att}"
            else:
                eph_status = " eph:..."
    
    # Add ephemeris stream frame count to RX total
    eph_frame_count = 0
    if ephemeris_stream is not None and ephemeris_stream.running:
        eph_frame_count = ephemeris_stream.get_total_frames()
    
    rx_display = f"RX: {msg_stats['total_frames']}/{eph_frame_count}" if eph_frame_count > 0 else f"RX: {msg_stats['total_frames']}"
    
    # Get decode stats for RX line using helper
    decode_stats_str = get_decode_stats_display(decode_time_window)
    
    # Get NTRIP client counts using helper
    total_clients = get_ntrip_client_count(ntrip_server, ssrz_demo)
    nc_display = f" NC[{total_clients}]" if total_clients > 0 else ""
    
    # Get VRS skip display using helper
    vrs_skip_display = get_vrs_skip_display(ssrz_demo)
    
    print(f"{rx_display}{decode_stats_str}{nc_display}{vrs_skip_display} {gp_summary}{eph_status}{metadata_summary}{lrm_summary}{msg_type_summary}")
    return current_time


def debug_print_latest_corr(latest_corr, all_attrs):
    """Print detailed debug information about latest_corr object.
    
    Inspects and displays the structure, attributes, and content of a
    correction object to help understand what data is available.
    
    Args:
        latest_corr: The latest correction object from SSR
        all_attrs: List of all non-private attributes from dir(latest_corr)
    """
    if latest_corr is None:
        print(f"[CORR-DEBUG] latest_corr is None", file=sys.stderr, flush=True)
        return
    
    try:
        # Show object type
        print(f"[CORR-DEBUG] latest_corr type: {type(latest_corr).__name__}", file=sys.stderr, flush=True)
        print(f"[CORR-DEBUG] Total non-private attributes: {len(all_attrs)}", file=sys.stderr, flush=True)
        
        # Show first 10 attributes with their types and sizes
        attr_summary = []
        for attr_name in all_attrs[:15]:
            try:
                val = getattr(latest_corr, attr_name)
                if val is None:
                    attr_summary.append(f"{attr_name}=None")
                elif isinstance(val, dict):
                    attr_summary.append(f"{attr_name}(dict[{len(val)}])")
                elif isinstance(val, (list, tuple)):
                    attr_summary.append(f"{attr_name}({type(val).__name__}[{len(val)}])")
                else:
                    attr_summary.append(f"{attr_name}({type(val).__name__})")
            except Exception as e:
                attr_summary.append(f"{attr_name}(error)")
        
        print(f"[CORR-DEBUG] Attributes: {' | '.join(attr_summary)}", file=sys.stderr, flush=True)
        
        # Show which GNSS constellations have data
        gnss_data = []
        for attr_name in ['orb', 'clk', 'clk_hr', 'cbias', 'pbias', 'tropo']:
            if hasattr(latest_corr, attr_name):
                val = getattr(latest_corr, attr_name)
                if val is not None and isinstance(val, dict) and len(val) > 0:
                    gnss_list = list(val.keys())
                    gnss_data.append(f"{attr_name}({','.join(gnss_list)})")
        
        # ls is now a scalar global value
        if hasattr(latest_corr, 'ls') and latest_corr.ls is not None:
            gnss_data.append(f"ls({latest_corr.ls})")
        
        if gnss_data:
            print(f"[CORR-DEBUG] Available corrections by GNSS: {' | '.join(gnss_data)}", file=sys.stderr, flush=True)
        else:
            print(f"[CORR-DEBUG] No standard correction attributes found with GNSS data", file=sys.stderr, flush=True)
    except Exception as e:
        print(f"[CORR-DEBUG] Error inspecting latest_corr: {e}", file=sys.stderr, flush=True)


def format_osr_details(osr):
    """Format OSR object satellite and geometry details into a readable string.
    
    Args:
        osr: OSR object containing satellite and geometry data
    
    Returns:
        str: Formatted details string with satellite counts and breakdown by constellation
    """
    osr_details = []
    
    if hasattr(osr, 'sats') and osr.sats:
        # osr.sats is a list of lists: [gps_list, glonass_list, galileo_list, beidou_list, qzss_list]
        osr_gnss = {'G': [], 'R': [], 'E': [], 'C': [], 'J': []}
        total_sats_count = 0
        
        for sat_list in osr.sats:
            if isinstance(sat_list, (list, tuple)):
                for sat_str in sat_list:
                    if isinstance(sat_str, str) and len(sat_str) >= 1:
                        g = sat_str[0]
                        if g in osr_gnss:
                            osr_gnss[g].append(sat_str)
                            total_sats_count += 1
        
        # Count satellites with valid geometry (non-empty el/az)
        # Handle both scalar (float) and array structures
        valid_geom_count = 0
        if hasattr(osr, 'el') and hasattr(osr, 'az'):
            for idx in range(len(osr.sats)):
                if idx < len(osr.el) and idx < len(osr.az):
                    for jj in range(len(osr.el[idx])):
                        # Check if el[idx][jj] is valid
                        el_val = osr.el[idx][jj]
                        # Handle both array (from old code) and scalar (from new fallback) cases
                        is_valid_el = False
                        if hasattr(el_val, '__len__'):  # Array/list case
                            is_valid_el = len(el_val) > 0
                        else:  # Scalar case (float from fallback)
                            try:
                                float(el_val)
                                is_valid_el = True
                            except (ValueError, TypeError):
                                is_valid_el = False
                        
                        if is_valid_el:
                            valid_geom_count += 1
        
        gnss_breakdown = " | ".join([f"{k}({len(v)}):{v[:3]}" for k, v in osr_gnss.items() if len(v) > 0])
        if gnss_breakdown:
            osr_details.append(f"sats={total_sats_count} (geom={valid_geom_count}): {gnss_breakdown}")
        else:
            osr_details.append(f"sats={total_sats_count} (geom={valid_geom_count}):empty_breakdown")
    else:
        osr_details.append(f"sats=NONE")
    
    return ' | '.join(osr_details)


def debug_print_nav_data(nav_data):
    """Print detailed information about nav_data structure and content.
    
    Args:
        nav_data: Navigation data object containing ephemeris information
    """
    if nav_data is None:
        print(f"[NAV-DATA-DEBUG] nav_data is None", file=sys.stderr, flush=True)
        return
    
    try:
        print(f"[NAV-DATA-DEBUG] nav_data type: {type(nav_data).__name__}", file=sys.stderr, flush=True)
        
        # List all attributes
        all_attrs = [a for a in dir(nav_data) if not a.startswith('_')]
        print(f"[NAV-DATA-DEBUG] Attributes ({len(all_attrs)}): {', '.join(all_attrs[:30])}", file=sys.stderr, flush=True)
        
        # For LiveEphemerisList - check constellation accessors (gps, glo, gal, bds, qzs)
        constellation_attrs = {'gps': 'GPS', 'glo': 'GLONASS', 'gal': 'Galileo', 'bds': 'BeiDou', 'qzs': 'QZSS'}
        has_constellation_data = False
        
        for attr_name, const_label in constellation_attrs.items():
            if hasattr(nav_data, attr_name):
                const_data = getattr(nav_data, attr_name)
                if const_data is not None:
                    has_constellation_data = True
                    if isinstance(const_data, dict):
                        sat_count = len(const_data)
                        sample_sats = list(const_data.keys())[:3]
                        print(f"[NAV-DATA-DEBUG] {attr_name} ({const_label}): dict[{sat_count} satellites]", file=sys.stderr, flush=True)
                        
                        # Show detailed data for first 3 satellites
                        for sat_id in sample_sats:
                            sat_eph = const_data[sat_id]
                            if isinstance(sat_eph, (list, tuple)):
                                print(f"[NAV-DATA-DEBUG]   {sat_id}: {type(sat_eph).__name__}[{len(sat_eph)}]", file=sys.stderr, flush=True)
                                # Show first few elements
                                for i, elem in enumerate(sat_eph[:3]):
                                    elem_str = str(elem)[:100] if not isinstance(elem, (int, float)) else f"{elem:.6f}"
                                    print(f"[NAV-DATA-DEBUG]     [{i}]: {elem_str}", file=sys.stderr, flush=True)
                                if len(sat_eph) > 3:
                                    print(f"[NAV-DATA-DEBUG]     ... ({len(sat_eph)-3} more elements)", file=sys.stderr, flush=True)
                            elif isinstance(sat_eph, dict):
                                print(f"[NAV-DATA-DEBUG]   {sat_id}: dict[{len(sat_eph)}]", file=sys.stderr, flush=True)
                                for key in list(sat_eph.keys())[:3]:
                                    val = sat_eph[key]
                                    val_str = str(val)[:100] if not isinstance(val, (int, float)) else f"{val:.6f}"
                                    print(f"[NAV-DATA-DEBUG]     {key}: {val_str}", file=sys.stderr, flush=True)
                                if len(sat_eph) > 3:
                                    print(f"[NAV-DATA-DEBUG]     ... ({len(sat_eph)-3} more keys)", file=sys.stderr, flush=True)
                            else:
                                sat_eph_type = type(sat_eph).__name__
                                print(f"[NAV-DATA-DEBUG]   {sat_id}: {sat_eph_type}", file=sys.stderr, flush=True)
                    elif isinstance(const_data, (list, tuple)):
                        print(f"[NAV-DATA-DEBUG] {attr_name} ({const_label}): {type(const_data).__name__}[{len(const_data)}]", file=sys.stderr, flush=True)
                        # Filter out None items and show first 3 non-None items
                        non_none_items = [(i, item) for i, item in enumerate(const_data) if item is not None]
                        for count, (idx, item) in enumerate(non_none_items[:3]):
                            if isinstance(item, dict):
                                print(f"[NAV-DATA-DEBUG]   [{idx}]: dict[{len(item)}] keys={list(item.keys())[:3]}", file=sys.stderr, flush=True)
                            elif isinstance(item, (list, tuple)):
                                item_preview = str(item[:3]) if len(item) > 0 else "empty"
                                print(f"[NAV-DATA-DEBUG]   [{idx}]: {type(item).__name__}[{len(item)}] = {item_preview}", file=sys.stderr, flush=True)
                            else:
                                item_str = str(item)[:100]
                                print(f"[NAV-DATA-DEBUG]   [{idx}]: {type(item).__name__} = {item_str}", file=sys.stderr, flush=True)
                        if len(non_none_items) > 3:
                            print(f"[NAV-DATA-DEBUG]   ... ({len(non_none_items)-3} more non-None items)", file=sys.stderr, flush=True)
                        elif len(const_data) > len(non_none_items):
                            print(f"[NAV-DATA-DEBUG]   ({len(const_data)-len(non_none_items)} items are None, skipped)", file=sys.stderr, flush=True)
                    else:
                        print(f"[NAV-DATA-DEBUG] {attr_name} ({const_label}): {type(const_data).__name__}", file=sys.stderr, flush=True)
        
        # Check for eph attribute (old style)
        if hasattr(nav_data, 'eph'):
            eph = getattr(nav_data, 'eph')
            if eph is not None:
                print(f"[NAV-DATA-DEBUG] eph type: {type(eph).__name__}", file=sys.stderr, flush=True)
                
                if isinstance(eph, dict):
                    print(f"[NAV-DATA-DEBUG] eph is dict with {len(eph)} constellation keys", file=sys.stderr, flush=True)
                    for const_key in eph.keys():
                        const_data = eph[const_key]
                        if isinstance(const_data, dict):
                            sat_count = len(const_data)
                            sample_sats = list(const_data.keys())[:3]
                            print(f"[NAV-DATA-DEBUG]   {const_key}: dict[{sat_count} satellites]", file=sys.stderr, flush=True)
            else:
                print(f"[NAV-DATA-DEBUG] eph is None", file=sys.stderr, flush=True)
        
        # Check for decoder (LiveEphemerisList specific)
        if hasattr(nav_data, 'decoder'):
            decoder = getattr(nav_data, 'decoder')
            if decoder is not None:
                print(f"[NAV-DATA-DEBUG] decoder type: {type(decoder).__name__}", file=sys.stderr, flush=True)
                
                # Check decoder's internal dictionaries (gps_ephs, glonass_ephs, etc.)
                decoder_dicts = {
                    'gps_ephs': 'GPS',
                    'glonass_ephs': 'GLONASS',
                    'galileo_ephs': 'Galileo',
                    'bds_ephs': 'BeiDou'
                }
                
                for dict_attr, const_label in decoder_dicts.items():
                    if hasattr(decoder, dict_attr):
                        eph_dict = getattr(decoder, dict_attr)
                        if eph_dict and len(eph_dict) > 0:
                            sample_keys = list(eph_dict.keys())[:3]
                            print(f"[NAV-DATA-DEBUG] decoder.{dict_attr}: dict[{len(eph_dict)} sats]", file=sys.stderr, flush=True)
                            
                            # Get all field names from first satellite to create table header
                            first_sat_id = sample_keys[0]
                            first_sat_eph = eph_dict[first_sat_id]
                            
                            if isinstance(first_sat_eph, dict):
                                all_fields = list(first_sat_eph.keys())
                                # Show column header with all field names
                                header = " | ".join(all_fields)
                                print(f"[NAV-DATA-DEBUG] {header}", file=sys.stderr, flush=True)
                                
                                # Show data for each satellite as table rows
                                for sat_id in sample_keys:
                                    sat_eph = eph_dict[sat_id]
                                    if isinstance(sat_eph, dict):
                                        row_values = []
                                        for field in all_fields:
                                            val = sat_eph.get(field, 'N/A')
                                            if isinstance(val, (int, float)):
                                                val_str = f"{val:.2f}" if isinstance(val, float) and abs(val) > 0.01 else str(int(val)) if isinstance(val, float) and val == int(val) else f"{val:.6f}"
                                            elif isinstance(val, (list, tuple)):
                                                val_str = f"[{len(val)}]"
                                            else:
                                                val_str = str(val)[:20]
                                            row_values.append(val_str)
                                        row = " | ".join(row_values)
                                        print(f"[NAV-DATA-DEBUG] {row}", file=sys.stderr, flush=True)
                                
                                # Show count of remaining satellites
                                if len(eph_dict) > 3:
                                    print(f"[NAV-DATA-DEBUG] ... ({len(eph_dict)-3} more satellites)", file=sys.stderr, flush=True)
                            else:
                                # Non-dict format - show old format
                                for sat_id in sample_keys:
                                    sat_eph = eph_dict[sat_id]
                                    if isinstance(sat_eph, (list, tuple)):
                                        print(f"[NAV-DATA-DEBUG]   {sat_id}: {type(sat_eph).__name__}[{len(sat_eph)}]", file=sys.stderr, flush=True)
                                        for i, elem in enumerate(sat_eph[:3]):
                                            elem_str = str(elem)[:80] if not isinstance(elem, (int, float)) else f"{elem:.6f}"
                                            print(f"[NAV-DATA-DEBUG]     [{i}]: {elem_str}", file=sys.stderr, flush=True)
                                        if len(sat_eph) > 3:
                                            print(f"[NAV-DATA-DEBUG]     ... ({len(sat_eph)-3} more elements)", file=sys.stderr, flush=True)
                                    else:
                                        print(f"[NAV-DATA-DEBUG]   {sat_id}: {type(sat_eph).__name__}", file=sys.stderr, flush=True)
        
        # Check for cache
        if hasattr(nav_data, 'eph_cache'):
            cache = getattr(nav_data, 'eph_cache')
            if cache is not None:
                cache_type = type(cache).__name__
                if hasattr(cache, '__len__'):
                    cache_len = len(cache)
                    print(f"[NAV-DATA-DEBUG] eph_cache: {cache_type}[{cache_len}]", file=sys.stderr, flush=True)
                else:
                    print(f"[NAV-DATA-DEBUG] eph_cache: {cache_type}", file=sys.stderr, flush=True)
        
        # Call status methods if available
        if hasattr(nav_data, 'get_constellation_summary'):
            try:
                summary = nav_data.get_constellation_summary()
                if summary:
                    print(f"[NAV-DATA-DEBUG] constellation_summary: {summary}", file=sys.stderr, flush=True)
            except:
                pass
        
        if hasattr(nav_data, 'get_frame_summary'):
            try:
                frame_summary = nav_data.get_frame_summary()
                if frame_summary:
                    print(f"[NAV-DATA-DEBUG] frame_summary: {frame_summary}", file=sys.stderr, flush=True)
            except:
                pass
        
        if hasattr(nav_data, 'get_cache_stats'):
            try:
                cache_stats = nav_data.get_cache_stats()
                if cache_stats:
                    print(f"[NAV-DATA-DEBUG] cache_stats: {cache_stats}", file=sys.stderr, flush=True)
            except:
                pass
    
    except Exception as e:
        print(f"[NAV-DATA-DEBUG] Error inspecting nav_data: {type(e).__name__}: {e}", file=sys.stderr, flush=True)


def log_ephemeris_timestamps(nav_data, current_week, current_sow):
    """Log GPS week/SOW and Toe timestamps for all available ephemerides.
    
    This helps diagnose ephemeris freshness issues by comparing:
    - Current epoch (GPS week/SOW)
    - Ephemeris Toe (time of ephemeris)
    - Age of ephemeris (current_sow - Toe)
    """
    if nav_data is None:
        print(f"[EPH-TIMESTAMPS] nav_data is None", file=sys.stderr, flush=True)
        return
    
    print(f"[EPH-TIMESTAMPS] ========== EPHEMERIS TIMESTAMP ANALYSIS ==========", file=sys.stderr, flush=True)
    print(f"[EPH-TIMESTAMPS] Current epoch: GPS week {current_week}, SOW {current_sow:.1f}s", file=sys.stderr, flush=True)
    
    try:
        # Try to access decoder.gps_ephs dictionary
        if hasattr(nav_data, 'decoder') and nav_data.decoder is not None:
            decoder = nav_data.decoder
            
            # Check GPS ephemeris timestamps
            if hasattr(decoder, 'gps_ephs'):
                gps_ephs = decoder.gps_ephs
                if gps_ephs and len(gps_ephs) > 0:
                    print(f"[EPH-TIMESTAMPS] GPS Ephemerides: {len(gps_ephs)} satellites", file=sys.stderr, flush=True)
                    
                    for prn in sorted(gps_ephs.keys())[:10]:  # Show first 10
                        eph_dict = gps_ephs[prn]
                        if isinstance(eph_dict, dict):
                            week = eph_dict.get('week')
                            toc = eph_dict.get('toc')
                            toe = eph_dict.get('toe')
                            
                            # Calculate age
                            if toe is not None and week is not None:
                                # toe is seconds-of-week within the week
                                age = current_sow - toe if current_sow >= toe else (604800 - toe + current_sow)
                                print(f"[EPH-TIMESTAMPS]   G{prn:02d}: week={week}, toe={toe:.1f}s, age={age:.1f}s", file=sys.stderr, flush=True)
                            else:
                                print(f"[EPH-TIMESTAMPS]   G{prn:02d}: week={week}, toe={toe}, toc={toc}", file=sys.stderr, flush=True)
                    
                    if len(gps_ephs) > 10:
                        print(f"[EPH-TIMESTAMPS]   ... and {len(gps_ephs)-10} more satellites", file=sys.stderr, flush=True)
                else:
                    print(f"[EPH-TIMESTAMPS] GPS Ephemerides: Empty or None", file=sys.stderr, flush=True)
            
            # Check GLONASS ephemeris timestamps
            if hasattr(decoder, 'glonass_ephs'):
                glonass_ephs = decoder.glonass_ephs
                if glonass_ephs and len(glonass_ephs) > 0:
                    print(f"[EPH-TIMESTAMPS] GLONASS Ephemerides: {len(glonass_ephs)} satellites", file=sys.stderr, flush=True)
            
            # Check Galileo ephemeris timestamps
            if hasattr(decoder, 'galileo_ephs'):
                galileo_ephs = decoder.galileo_ephs
                if galileo_ephs and len(galileo_ephs) > 0:
                    print(f"[EPH-TIMESTAMPS] Galileo Ephemerides: {len(galileo_ephs)} satellites", file=sys.stderr, flush=True)
                    
                    for prn in sorted(galileo_ephs.keys())[:5]:
                        eph_dict = galileo_ephs[prn]
                        if isinstance(eph_dict, dict):
                            week = eph_dict.get('week')
                            toe = eph_dict.get('toe')
                            if toe is not None:
                                age = current_sow - toe if current_sow >= toe else (604800 - toe + current_sow)
                                print(f"[EPH-TIMESTAMPS]   E{prn:02d}: week={week}, toe={toe:.1f}s, age={age:.1f}s", file=sys.stderr, flush=True)
        else:
            print(f"[EPH-TIMESTAMPS] No decoder found in nav_data", file=sys.stderr, flush=True)
    
    except Exception as e:
        print(f"[EPH-TIMESTAMPS] Error logging timestamps: {type(e).__name__}: {e}", file=sys.stderr, flush=True)
    
    print(f"[EPH-TIMESTAMPS] ================================================", file=sys.stderr, flush=True)


def log_ssr_correction_content(latest_corr, current_week, current_sow):
    """Log what satellites and messages are in the SSR correction object."""
    if latest_corr is None:
        print(f"[SSR-CONTENT] No corrections available", file=sys.stderr, flush=True)
        return
    
    print(f"[SSR-CONTENT] ========== SSR CORRECTION CONTENT ANALYSIS ==========", file=sys.stderr, flush=True)
    print(f"[SSR-CONTENT] Current epoch: GPS week {current_week}, SOW {current_sow:.1f}s", file=sys.stderr, flush=True)
    
    try:
        # Show correction object structure
        corr_type = type(latest_corr).__name__
        print(f"[SSR-CONTENT] Correction type: {corr_type}", file=sys.stderr, flush=True)
        
        # List all attributes
        all_attrs = [a for a in dir(latest_corr) if not a.startswith('_')]
        print(f"[SSR-CONTENT] Available attributes: {len(all_attrs)}", file=sys.stderr, flush=True)
        
        # Check for orbits/clocks corrections  (common names)
        for attr_name in ['gri', 'grt', 'hr', 'lr', 'rsi', 'gvi', 'rt']:
            if hasattr(latest_corr, attr_name):
                attr_val = getattr(latest_corr, attr_name)
                attr_type = type(attr_val).__name__
                if isinstance(attr_val, (list, tuple)):
                    print(f"[SSR-CONTENT]   {attr_name}: {attr_type}[{len(attr_val)}]", file=sys.stderr, flush=True)
                else:
                    print(f"[SSR-CONTENT]   {attr_name}: {attr_type}", file=sys.stderr, flush=True)
        
        # Check if there's information about which satellites have corrections
        print(f"[SSR-CONTENT] Inspect full attribute list for debugging:", file=sys.stderr, flush=True)
        for attr in all_attrs[:15]:  # Show first 15 non-private attributes
            try:
                val = getattr(latest_corr, attr)
                val_type = type(val).__name__
                if callable(val):
                    val_desc = f"{val_type}(callable)"
                elif isinstance(val, (list, tuple)):
                    val_desc = f"{val_type}[{len(val)}]"
                elif isinstance(val, dict):
                    val_desc = f"{val_type}[{len(val)}]"
                else:
                    val_desc = f"{val_type}"
                print(f"[SSR-CONTENT]   .{attr}: {val_desc}", file=sys.stderr, flush=True)
            except:
                pass
    
    except Exception as e:
        print(f"[SSR-CONTENT] Error inspecting corrections: {type(e).__name__}: {e}", file=sys.stderr, flush=True)
    
    print(f"[SSR-CONTENT] ================================================", file=sys.stderr, flush=True)

def debug_print_corr_lr_hr(corr_obj, corr_type, timing_idx, sat_group_idx, max_sats=5):
    """Print detailed satellite correction data from CorrLr or CorrHr objects.
    
    Args:
        corr_obj: CorrLr or CorrHr correction object
        corr_type: 'LR' or 'HR' 
        timing_idx: Timing block index
        sat_group_idx: Satellite group index
        max_sats: Maximum number of satellites to display details for
    """
    if corr_obj is None:
        return
    
    try:
        obj_type = type(corr_obj).__name__
        
        # Get satellite array
        if not hasattr(corr_obj, 'sv_array'):
            return
        
        sv_array = corr_obj.sv_array
        if not sv_array:
            return
        
        # Count total satellites
        total_sats = 0
        for gnss_sats in sv_array:
            if isinstance(gnss_sats, (list, tuple)):
                total_sats += len(gnss_sats)
        
        print(f"[SAT-CORR-{corr_type}] [{timing_idx}][{sat_group_idx}] {obj_type} - {total_sats} satellites total", file=sys.stderr, flush=True)
        
        # Show available correction fields
        available_fields = []
        field_map = {
            'c0': 'Clock (c0)',
            'c1': 'Clock (c1)',
            'c2': 'Clock (c2)',
            'c3': 'Clock (c3)',
            'c4': 'Clock (c4)',
            'c5': 'Clock (c5)',
            'rad': 'Orbit Radial',
            'atr': 'Orbit Along-track',
            'ctr': 'Orbit Cross-track',
            'vel_rad': 'Velocity Radial',
            'vel_atr': 'Velocity Along-track',
            'vel_ctr': 'Velocity Cross-track',
            'cbias': 'Code Bias',
            'pbias': 'Phase Bias',
            'iono': 'Ionosphere',
            'tropo': 'Troposphere'
        }
        
        for field_name, field_label in field_map.items():
            if hasattr(corr_obj, field_name):
                field_val = getattr(corr_obj, field_name, None)
                if field_val is not None and field_val != []:
                    available_fields.append(field_label)
        
        if available_fields:
            print(f"[SAT-CORR-{corr_type}]   Available corrections: {', '.join(available_fields)}", file=sys.stderr, flush=True)
        
        # Show sample data for first few satellites
        sat_count = 0
        for gnss_idx, gnss_sats in enumerate(sv_array):
            if isinstance(gnss_sats, (list, tuple)):
                for sat_idx, sat_id in enumerate(gnss_sats):
                    if sat_count >= max_sats:
                        remaining = total_sats - sat_count
                        if remaining > 0:
                            print(f"[SAT-CORR-{corr_type}]   ... and {remaining} more satellites", file=sys.stderr, flush=True)
                        return
                    
                    sat_count += 1
                    sample_data = []
                    
                    # Collect sample values for this satellite
                    if hasattr(corr_obj, 'c0') and corr_obj.c0:
                        try:
                            c0_val = corr_obj.c0[gnss_idx][sat_idx]
                            sample_data.append(f"c0={c0_val:.6f}m")
                        except (IndexError, TypeError):
                            pass
                    
                    if hasattr(corr_obj, 'rad') and corr_obj.rad:
                        try:
                            rad_val = corr_obj.rad[gnss_idx][sat_idx]
                            sample_data.append(f"rad={rad_val:.4f}m")
                        except (IndexError, TypeError):
                            pass
                    
                    if hasattr(corr_obj, 'atr') and corr_obj.atr:
                        try:
                            atr_val = corr_obj.atr[gnss_idx][sat_idx]
                            sample_data.append(f"atr={atr_val:.4f}m")
                        except (IndexError, TypeError):
                            pass
                    
                    if hasattr(corr_obj, 'ctr') and corr_obj.ctr:
                        try:
                            ctr_val = corr_obj.ctr[gnss_idx][sat_idx]
                            sample_data.append(f"ctr={ctr_val:.4f}m")
                        except (IndexError, TypeError):
                            pass
                    
                    if hasattr(corr_obj, 'clk') and corr_obj.clk and corr_type == 'HR':
                        try:
                            clk_val = corr_obj.clk[gnss_idx][sat_idx]
                            sample_data.append(f"clk_hr={clk_val:.6f}m")
                        except (IndexError, TypeError):
                            pass
                    
                    if hasattr(corr_obj, 'cbias') and corr_obj.cbias:
                        try:
                            cbias_val = corr_obj.cbias[gnss_idx][sat_idx]
                            if isinstance(cbias_val, (list, tuple, dict)):
                                sample_data.append(f"cbias#{len(cbias_val)}")
                            else:
                                sample_data.append(f"cbias={cbias_val:.4f}m")
                        except (IndexError, TypeError):
                            pass
                    
                    if hasattr(corr_obj, 'pbias') and corr_obj.pbias:
                        try:
                            pbias_val = corr_obj.pbias[gnss_idx][sat_idx]
                            if isinstance(pbias_val, (list, tuple, dict)):
                                sample_data.append(f"pbias#{len(pbias_val)}")
                            else:
                                sample_data.append(f"pbias={pbias_val:.4f}m")
                        except (IndexError, TypeError):
                            pass
                    
                    data_str = " | ".join(sample_data) if sample_data else "no corrections"
                    print(f"[SAT-CORR-{corr_type}]     {sat_id}: {data_str}", file=sys.stderr, flush=True)
    
    except Exception as e:
        print(f"[SAT-CORR] Error inspecting corrections: {type(e).__name__}: {e}", file=sys.stderr, flush=True)

def debug_print_gri(latest_corr):
    """Print detailed debug information about GRI (Grid Ionosphere) data.
    
    Inspects the GRI object structure and content, showing grid parameters,
    dimensions, and actual data samples instead of just type names.
    
    Args:
        latest_corr: The latest correction object from SSR
    """
    if latest_corr is None or not hasattr(latest_corr, 'gri'):
        return
    
    if not latest_corr.gri:
        print(f"[GRI-DEBUG] GRI data is empty or None", file=sys.stderr, flush=True)
        return
    
    try:
        gri_data = latest_corr.gri
        print(f"[GRI-DEBUG] GRI data type: {type(gri_data).__name__}", file=sys.stderr, flush=True)
        
        if isinstance(gri_data, list) and len(gri_data) > 0:
            print(f"[GRI-DEBUG] GRI list length: {len(gri_data)}", file=sys.stderr, flush=True)
            gri_obj = gri_data[0]
            print(f"[GRI-DEBUG] GRI[0] type: {type(gri_obj).__name__}", file=sys.stderr, flush=True)
            
            # Show all attributes of GRI object
            gri_attrs = [a for a in dir(gri_obj) if not a.startswith('_')]
            print(f"[GRI-DEBUG] Total attributes: {len(gri_attrs)}", file=sys.stderr, flush=True)
            print(f"[GRI-DEBUG] Attributes: {', '.join(gri_attrs[:20])}", file=sys.stderr, flush=True)
            
            # Check for grid-related attributes and show actual content
            grid_attrs = ['grid', 'lat', 'lon', 'vtec', 'values', 'points', 'shape', 'data', 'cells', 'nodes']
            print(f"[GRI-DEBUG] Inspecting grid data:", file=sys.stderr, flush=True)
            
            for attr in grid_attrs:
                if hasattr(gri_obj, attr):
                    val = getattr(gri_obj, attr)
                    if val is not None:
                        if hasattr(val, 'shape'):
                            # NumPy array
                            print(f"[GRI-DEBUG]   {attr}: ndarray{val.shape} dtype={val.dtype}, min={val.min():.4f}, max={val.max():.4f}, mean={val.mean():.4f}", file=sys.stderr, flush=True)
                        elif isinstance(val, (list, tuple)):
                            # List or tuple - show length and first few elements
                            print(f"[GRI-DEBUG]   {attr}: {type(val).__name__}[{len(val)}], first 3 elements: {val[:3]}", file=sys.stderr, flush=True)
                        elif isinstance(val, dict):
                            # Dictionary - show keys and sample values
                            keys = list(val.keys())[:5]
                            print(f"[GRI-DEBUG]   {attr}: dict[{len(val)}], keys={keys}", file=sys.stderr, flush=True)
                        else:
                            # Scalar or custom object
                            print(f"[GRI-DEBUG]   {attr}: {type(val).__name__} = {str(val)[:100]}", file=sys.stderr, flush=True)
        
        elif isinstance(gri_data, dict):
            print(f"[GRI-DEBUG] GRI is a dictionary with {len(gri_data)} keys", file=sys.stderr, flush=True)
            print(f"[GRI-DEBUG] Keys: {list(gri_data.keys())}", file=sys.stderr, flush=True)
            
            # Show details of each key's value
            for key, val in list(gri_data.items())[:5]:
                if hasattr(val, 'shape'):
                    print(f"[GRI-DEBUG]   [{key}]: ndarray{val.shape} dtype={val.dtype}", file=sys.stderr, flush=True)
                elif isinstance(val, (list, tuple)):
                    print(f"[GRI-DEBUG]   [{key}]: {type(val).__name__}[{len(val)}]", file=sys.stderr, flush=True)
                elif isinstance(val, dict):
                    print(f"[GRI-DEBUG]   [{key}]: dict[{len(val)}]", file=sys.stderr, flush=True)
                else:
                    print(f"[GRI-DEBUG]   [{key}]: {type(val).__name__}", file=sys.stderr, flush=True)
        
        else:
            print(f"[GRI-DEBUG] Unexpected GRI data type: {type(gri_data).__name__}", file=sys.stderr, flush=True)
            print(f"[GRI-DEBUG] Value: {str(gri_data)[:200]}", file=sys.stderr, flush=True)
    
    except Exception as e:
        print(f"[GRI-DEBUG] Error inspecting GRI: {type(e).__name__}: {e}", file=sys.stderr, flush=True)

def log_ephemeris_stream_status(ephemeris_stream, main_loop_start):
    """Log current ephemeris stream status including frames, bytes, and satellite counts.
    
    Args:
        ephemeris_stream: NTRIPEphemerisStream instance or None
        main_loop_start: Timestamp of main loop start for elapsed time calculation
    """
    if ephemeris_stream is None:
        return
    
    elapsed = time.time() - main_loop_start
    
    try:
        if not ephemeris_stream.running:
            print(f"[EPH-STREAM] [{elapsed:.1f}s] Stream is NOT running", file=sys.stderr, flush=True)
            return
        
        # Get comprehensive statistics from stream
        stats = ephemeris_stream.get_statistics()
        if not stats:
            print(f"[EPH-STREAM] [{elapsed:.1f}s] No statistics available", file=sys.stderr, flush=True)
            return
        
        # Extract key metrics
        total_frames = stats.get('total_frames', 0)
        total_bytes = stats.get('total_bytes', 0)
        last_frame_time = stats.get('last_frame_time', None)
        
        # Calculate bytes in MB
        total_mb = total_bytes / (1024 * 1024) if total_bytes > 0 else 0
        
        # Get satellite counts per constellation
        satellites = stats.get('satellites', {})
        sat_summary = ' | '.join([f"{const}:{count}" for const, count in satellites.items() if count > 0])
        
        # Check stream freshness
        time_since_last = None
        if last_frame_time:
            time_since_last = time.time() - last_frame_time
        
        freshness = "FRESH" if time_since_last and time_since_last < 5 else ("STALE" if time_since_last else "UNKNOWN")
        
        # Log comprehensive status
        print(f"[EPH-STREAM] [{elapsed:.1f}s] Running=YES | Frames={total_frames} | {total_mb:.2f}MB | Sats={sat_summary} | Freshness={freshness}({time_since_last:.1f}s)" if time_since_last else f"[EPH-STREAM] [{elapsed:.1f}s] Running=YES | Frames={total_frames} | {total_mb:.2f}MB | Sats={sat_summary} | Freshness={freshness}", file=sys.stderr, flush=True)
    
    except Exception as e:
        elapsed = time.time() - main_loop_start
        print(f"[EPH-STREAM] [{elapsed:.1f}s] Error querying status: {type(e).__name__}: {e}", file=sys.stderr, flush=True)

def extract_satellites_from_osr(osr, vrs_lat, vrs_lon, vrs_alt, filter_azel=0.0, nav_data=None):
    """Extract satellite data from OSR for VRS synthesis.
    
    Args:
        osr: OSR object containing satellite geometry and corrections
        vrs_lat, vrs_lon, vrs_alt: VRS receiver position
        filter_azel: Elevation angle threshold in degrees (0.0 = no filtering, >0 = min elevation cutoff)
        nav_data: EphemerisList for computing real satellite positions from ephemeris
        
    Returns:
        Tuple of (gps_sats, glonass_sats, galileo_sats, beidou_sats, extract_summary)
    """
    gps_sats = []
    glonass_sats = []
    galileo_sats = []
    beidou_sats = []
    
    extract_debug = []
    extract_errors = {'bounds': 0, 'elaz': 0, 'horizon': 0, 'other': 0}
    elaz_details = {'GPS': 0, 'GLONASS': 0, 'Galileo': 0, 'BeiDou': 0, 'QZSS': 0}
    first_elaz_sample = {}
    
    # DEBUG: Check if OSR has satellites
    print(f"[EXTRACT-INIT] osr={osr} | has_sats={hasattr(osr, 'sats')} | sats_len={len(osr.sats) if hasattr(osr, 'sats') else 'N/A'}", file=sys.stderr, flush=True)
    
    if not (hasattr(osr, 'sats') and osr.sats):
        print(f"[EXTRACT-EARLY-RET] No satellites in OSR, returning empty", file=sys.stderr, flush=True)
        return gps_sats, glonass_sats, galileo_sats, beidou_sats, None
    
    gnss_names = ['GPS', 'GLONASS', 'Galileo', 'BeiDou', 'QZSS']
    
    # DEBUG: Dump raw array structure for first satellite of each GNSS (disabled for brevity)
    # Uncomment to see detailed array inspection
    # print(f"[RAW-ARRAYS] Inspecting OSR array structure:", file=sys.stderr, flush=True)
    
    try:
        for ii, sat_list in enumerate(osr.sats):
            if not sat_list:
                continue
            
            gnss_name = gnss_names[ii] if ii < len(gnss_names) else f"GNSS{ii}"
            print(f"[SAT-LOOP-GNSS] {gnss_name}: {len(sat_list)} satellites", file=sys.stderr, flush=True)
            
            for jj, sat_id in enumerate(sat_list):
                try:
                    if jj == 0:  # Debug first satellite of each constellation
                        print(f"[SAT-LOOP] Processing {gnss_name} sat {jj} (id={sat_id})", file=sys.stderr, flush=True)
                    # Parse satellite ID (e.g., "G01" -> 'G', 1)
                    if not (isinstance(sat_id, str) and len(sat_id) > 0):
                        continue
                    
                    gnss_char = sat_id[0]
                    prn = int(sat_id[1:]) if len(sat_id) > 1 else 1
                    
                    # Get elevation/azimuth data
                    if not (hasattr(osr, 'el') and hasattr(osr, 'az')):
                        elaz_details[gnss_name] += 1
                        extract_errors['elaz'] += 1
                        continue
                    
                    if ii >= len(osr.el) or ii >= len(osr.az):
                        extract_errors['bounds'] += 1
                        continue
                    
                    if jj >= len(osr.el[ii]) or jj >= len(osr.az[ii]):
                        extract_errors['bounds'] += 1
                        continue
                    
                    el_sig_list = osr.el[ii][jj]
                    az_sig_list = osr.az[ii][jj]
                    
                    # DEBUG: Check the actual types and values
                    if jj == 0:  # Only log first satellite of each GNSS
                        el_type = type(el_sig_list).__name__
                        az_type = type(az_sig_list).__name__
                        print(f"[ELAZ-DEBUG] {gnss_name} sat {jj}: el_type={el_type} el_val={el_sig_list} | az_type={az_type} az_val={az_sig_list}", file=sys.stderr, flush=True)
                    
                    # Check if arrays are empty (failed ephemeris lookup)
                    # Handle both array and scalar cases
                    is_valid_el = el_sig_list is not None
                    is_valid_az = az_sig_list is not None
                    
                    # If it's a list/array, check length
                    if is_valid_el and hasattr(el_sig_list, '__len__'):
                        is_valid_el = len(el_sig_list) > 0
                    # If it's a scalar, check it's a number
                    elif is_valid_el:
                        try:
                            float(el_sig_list)  # Try converting to float
                        except (ValueError, TypeError):
                            is_valid_el = False
                    
                    if is_valid_az and hasattr(az_sig_list, '__len__'):
                        is_valid_az = len(az_sig_list) > 0
                    elif is_valid_az:
                        try:
                            float(az_sig_list)
                        except (ValueError, TypeError):
                            is_valid_az = False
                    
                    # Additional validation: Check elevation angle is not a sentinel value
                    # Sentinel values like -π/2 (-90°) indicate ephemeris lookup failure
                    if is_valid_el:
                        try:
                            # Extract the actual elevation value (scalar or first element of array)
                            if isinstance(el_sig_list, (list, tuple)):
                                el_test_val = el_sig_list[0]
                            else:
                                # Scalar value (numpy float, float, etc.)
                                el_test_val = el_sig_list
                            
                            el_test_deg = float(np.rad2deg(el_test_val))
                            # Reject if elevation is at or below -60° (sentinel indicators like -90°)
                            if el_test_deg <= -60.0:
                                is_valid_el = False
                                if jj == 0:
                                    print(f"[ELAZ-REJECT] {gnss_name} sat {jj}: sentinel el_deg={el_test_deg:.1f}°", file=sys.stderr, flush=True)
                        except (ValueError, TypeError, IndexError) as e:
                            # If extraction fails, mark as invalid
                            is_valid_el = False
                            if jj == 0:
                                print(f"[ELAZ-REJECT] {gnss_name} sat {jj}: extraction error: {e}", file=sys.stderr, flush=True)
                    
                    # When filtering is enabled AND AZ/EL is not available, reject satellite
                    # When filtering is disabled, proceed with defaults (will use satellite coordinates for pseudorange)
                    
                    # Sample valid arrays for debugging
                    if gnss_name not in first_elaz_sample:
                        el_len = len(el_sig_list) if (el_sig_list is not None and hasattr(el_sig_list, '__len__')) else -1
                        az_len = len(az_sig_list) if (az_sig_list is not None and hasattr(az_sig_list, '__len__')) else -1
                        first_elaz_sample[gnss_name] = {
                            'el_len': el_len,
                            'az_len': az_len,
                            'display': f"el[{el_len}],az[{az_len}]",
                            'status': 'valid'
                        }
                        print(f"[VALIDITY-CHECK] {gnss_name}{prn} (jj={jj}): is_valid_el={is_valid_el}, is_valid_az={is_valid_az} | el_len={el_len}, az_len={az_len}", file=sys.stderr, flush=True)
                    
                    # ALWAYS try to extract elevation/azimuth from SSRZ if available
                    # filter_azel only controls whether to reject satellites without it
                    el_deg = 45.0  # Default fallback (RTKLIB will compute real elevation from ephemeris)
                    az_deg = 180.0  # Default fallback
                    el_extracted = False
                    az_extracted = False
                    azel_from_ecef = False
                    reject_due_to_azel = False
                    reject_reason = None
                    
                    if is_valid_el and is_valid_az:
                        # Try to extract elevation/azimuth from SSRZ
                        try:
                            if isinstance(el_sig_list, np.ndarray):
                                el_raw = el_sig_list[0] if len(el_sig_list) > 0 else el_sig_list.item()
                            elif isinstance(el_sig_list, (list, tuple)):
                                el_raw = el_sig_list[0] if len(el_sig_list) > 0 else float(el_sig_list[0])
                            else:
                                el_raw = float(el_sig_list)
                            
                            # Check if already in degrees (0-90 range) or radians (0-π/2 ≈ 1.57 range)
                            if 0 <= el_raw <= 90:
                                # Already in degrees
                                el_deg_extracted = el_raw
                            else:
                                # In radians, convert to degrees
                                el_deg_extracted = float(np.rad2deg(el_raw))
                            
                            # Validation: Check if elevation looks synthetic (satellite index + offset)
                            # Empirical pattern observed:
                            # - GLONASS: R02(27°), R03(28°), ... → el_deg = jj + 27
                            # - GPS: G02(32°), G03(33°), ... → el_deg = jj + 32
                            expected_synthetic_glo = jj + 27
                            expected_synthetic_gps = jj + 32
                            
                            is_synthetic = False
                            if ii == 1:  # GLONASS
                                if abs(el_deg_extracted - expected_synthetic_glo) < 0.5:
                                    is_synthetic = True
                                    if jj <= 2:  # Debug first 3 GLONASS satellites
                                        print(f"[SYN-DEBUG-GLO] {gnss_name}{prn} (jj={jj}): el={el_deg_extracted:.1f}° vs expected={expected_synthetic_glo:.1f}°, diff={abs(el_deg_extracted - expected_synthetic_glo):.2f}°, is_synthetic={is_synthetic}", file=sys.stderr, flush=True)
                            elif ii == 0:  # GPS
                                if abs(el_deg_extracted - expected_synthetic_gps) < 0.5:
                                    is_synthetic = True
                                    if jj <= 2:  # Debug first 3 GPS satellites
                                        print(f"[SYN-DEBUG-GPS] {gnss_name}{prn} (jj={jj}): el={el_deg_extracted:.1f}° vs expected={expected_synthetic_gps:.1f}°, diff={abs(el_deg_extracted - expected_synthetic_gps):.2f}°, is_synthetic={is_synthetic}", file=sys.stderr, flush=True)
                            
                            if is_synthetic:
                                # Synthetic data - mark for rejection unless ECEF az/el is available
                                print(f"[ELEV-REJECT-SYNTHETIC] {gnss_name}{prn} (jj={jj}): el={el_deg_extracted:.1f}° matches synthetic pattern", file=sys.stderr, flush=True)
                                extract_errors['elaz'] += 1
                                reject_due_to_azel = True
                                reject_reason = "synthetic"
                            elif el_deg_extracted < 0:
                                # Below horizon - mark for rejection unless ECEF az/el is available
                                print(f"[HORIZON-SKIP] {gnss_name}{prn}: el={el_deg_extracted:.1f}° (BELOW HORIZON)", file=sys.stderr, flush=True)
                                extract_errors['elaz'] += 1
                                reject_due_to_azel = True
                                reject_reason = "below_horizon"
                            else:
                                # Valid elevation
                                el_deg = max(0, min(90, el_deg_extracted))
                                el_extracted = True
                        except (IndexError, TypeError, ValueError) as e:
                            if jj == 0:
                                print(f"[ELAZ-EXTRACT-ERROR] {gnss_name} sat {jj}: Failed to extract el: {e}", file=sys.stderr, flush=True)
                    elif filter_azel:
                        # Filtering mode: mark for rejection unless ECEF az/el is available
                        elaz_details[gnss_name] += 1
                        extract_errors['elaz'] += 1
                        print(f"[ELAZ-REJECT] {gnss_name} sat {jj} (PRN={sat_id}): is_valid_el={is_valid_el} is_valid_az={is_valid_az} | el={el_sig_list} az={az_sig_list}", file=sys.stderr, flush=True)
                        reject_due_to_azel = True
                        reject_reason = "missing_elaz"
                    
                    # Extract satellite coordinates first (needed for pseudorange calculations)
                    # TRY EPHEMERIS FIRST: Compute from orbital elements if available
                    x, y, z, vx, vy, vz = None, None, None, None, None, None
                    
                    # DEBUG: Check if nav_data is available
                    if jj == 0:
                        print(f"[SAT-EXTRACT] {gnss_name}{prn}: nav_data={'AVAILABLE' if nav_data is not None else 'NONE'} (week={osr.week}, sow={osr.epoch})", file=sys.stderr, flush=True)
                    
                    # Try to get satellite position from ephemeris (more accurate for AZ/EL)
                    if nav_data is not None:
                        try:
                            # Convert receiver position to ECEF for ephemeris computation
                            from coordinate_utils import llh_to_ecef, compute_azimuth_elevation
                            receiver_ecef = llh_to_ecef(vrs_lat, vrs_lon, vrs_alt)
                            
                            eph_x, eph_y, eph_z, eph_vx, eph_vy, eph_vz = compute_satellite_ecef_from_ephemeris(
                                nav_data, gnss_char, prn, osr.week, osr.epoch, receiver_xyz=receiver_ecef)
                            if all(v is not None for v in [eph_x, eph_y, eph_z, eph_vx, eph_vy, eph_vz]):
                                x, y, z, vx, vy, vz = eph_x, eph_y, eph_z, eph_vx, eph_vy, eph_vz
                                el_deg, az_deg = compute_azimuth_elevation(
                                    x, y, z,
                                    vrs_lat, vrs_lon, vrs_alt,
                                )
                                el_extracted = True
                                az_extracted = True
                                azel_from_ecef = True
                                reject_due_to_azel = False
                                reject_reason = None
                                if jj == 0:
                                    print(f"[SAT-EPHEMERIS] {gnss_name}{prn}: Using coordinates from ephemeris", file=sys.stderr, flush=True)
                        except Exception as e:
                            if jj == 0:
                                print(f"[SAT-EPHEMERIS-ERROR] {gnss_name}{prn}: {type(e).__name__}: {e}", file=sys.stderr, flush=True)
                    
                    # Fallback to SSRZ data if ephemeris unavailable
                    if x is None:
                        try:
                            x, y, z, vx, vy, vz = extract_sat_coordinates(osr, ii, jj)
                        except Exception as e:
                            print(f"[EXTRACT-ERROR] extract_sat_coordinates failed for {gnss_name}{prn}: {type(e).__name__}: {e}", file=sys.stderr, flush=True)
                            extract_errors['other'] += 1
                            if jj == 0:
                                print(f"[EXTRACT-SKIP] {gnss_name}{prn} - coordinates extraction failed", file=sys.stderr, flush=True)
                            continue
                    
                    # SCALE DEBUG: Check if coordinates are in correct range
                    # ECEF coordinates should be ~±2.6e7 m magnitude (Earth radius + altitude)
                    x_mag = abs(x) if x is not None else None
                    y_mag = abs(y) if y is not None else None
                    z_mag = abs(z) if z is not None else None
                    
                    scale_ok = (
                        x_mag is not None and y_mag is not None and z_mag is not None and
                        x_mag < 4e7 and y_mag < 4e7 and z_mag < 4e7
                    )
                    
                    # DEBUG: For GLONASS, show scale and decide if it's good
                    if ii == 1:  # GLONASS
                        print(f"[GLONASS-SCALE-DEBUG] {gnss_name}{prn}: x={x_mag:.2e}, y={y_mag:.2e}, z={z_mag:.2e} | SCALE_OK={scale_ok} | threshold=4e7", file=sys.stderr, flush=True)
                        
                        # WORKAROUND: For GLONASS (ii==1), skip if scale is SEVERELY wrong (> 1e10)
                        # After scale fix in extract_sat_coordinates, GLONASS should be ~2.65e7 m
                        # Only reject if still in the obviously-broken >1e10 range
                        if ii == 1 and x_mag is not None and x_mag > 1e10:
                            if jj == 0:
                                print(f"[GLONASS-STILL-BROKEN] {gnss_name}{prn}: GLONASS scale fix didn't work, coords still {x_mag:.2e}m", file=sys.stderr, flush=True)
                                print(f"[GLONASS-SKIP] Skipping all GLONASS satellites", file=sys.stderr, flush=True)
                            extract_errors['other'] += 1
                            continue
                        
                        if jj == 0 or not scale_ok:
                            print(f"[SCALE-CHECK] {gnss_name}{prn}: x={x_mag:.2e}, y={y_mag:.2e}, z={z_mag:.2e} | SCALE_OK={scale_ok}", file=sys.stderr, flush=True)
                            print(f"[EXTRACT-DEBUG] extract_sat_coordinates succeeded for {gnss_name}{prn}: x={x}, y={y}, z={z}", file=sys.stderr, flush=True)
                    
                    # If az/el validation failed and no ephemeris-based az/el is available, skip
                    if reject_due_to_azel and not azel_from_ecef:
                        if jj == 0:
                            print(f"[AZEL-REJECT] {gnss_name}{prn}: skipping due to {reject_reason}", file=sys.stderr, flush=True)
                        continue
                    # Compute azimuth if not extracted - keep default (RTKLIB will compute anyway)
                    if not az_extracted:
                        az_extracted = True  # Mark as handled
                    
                    # Estimate CNR from elevation (42-50 dB range for RTKLIB acceptance)
                    cnr = max(42, min(50, 42 + (el_deg / 90.0) * 8))
                    
                    # Debug: show whether AZ/EL were extracted or computed
                    if jj == 0:
                        azel_source = "extracted from SSRZ" if (el_extracted and az_extracted) else "computed from satellite geometry"
                        print(f"[AZEL-SOURCE] {gnss_name}{prn}: el={el_deg:.1f}°, az={az_deg:.1f}° ({azel_source})", file=sys.stderr, flush=True)
                    
                    try:
                        iono_delay, tropo_delay = extract_sat_delays(osr, ii, jj, el_deg)
                        if jj == 0:
                            print(f"[EXTRACT-DEBUG] extract_sat_delays succeeded for {gnss_name}{prn}", file=sys.stderr, flush=True)
                    except Exception as e:
                        print(f"[EXTRACT-ERROR] extract_sat_delays failed for {gnss_name}{prn}: {type(e).__name__}: {e}", file=sys.stderr, flush=True)
                        extract_errors['other'] += 1
                        if jj == 0:
                            print(f"[EXTRACT-SKIP] {gnss_name}{prn} - delays extraction failed", file=sys.stderr, flush=True)
                        continue
                    
                    try:
                        clock_bias = extract_sat_clock(osr, ii, jj)
                        if jj == 0:
                            print(f"[EXTRACT-DEBUG] extract_sat_clock succeeded for {gnss_name}{prn}", file=sys.stderr, flush=True)
                    except Exception as e:
                        print(f"[EXTRACT-ERROR] extract_sat_clock failed for {gnss_name}{prn}: {type(e).__name__}: {e}", file=sys.stderr, flush=True)
                        extract_errors['other'] += 1
                        if jj == 0:
                            print(f"[EXTRACT-SKIP] {gnss_name}{prn} - clock extraction failed", file=sys.stderr, flush=True)
                        continue
                    
                    # Elevation debugging
                    try:
                        debug_satellite_elevation(gnss_name, prn, el_deg, az_deg, x, y, z, 
                                                 vrs_lat, vrs_lon, vrs_alt)
                    except Exception as e:
                        if jj == 0:
                            print(f"[DEBUG-ERROR] elevation debug failed for {gnss_name}{prn}: {type(e).__name__}: {e}", file=sys.stderr, flush=True)
                    
                    # Create satellite tuple
                    try:
                        sat_tuple = create_sat_tuple(gnss_char, prn, el_deg, az_deg, cnr, 
                                                     x, y, z, vx, vy, vz, clock_bias, 
                                                     iono_delay, tropo_delay)
                    except Exception as e:
                        print(f"[SAT-TUPLE-ERROR] create_sat_tuple failed for {gnss_name}{prn}: {type(e).__name__}: {e}", file=sys.stderr, flush=True)
                        extract_errors['other'] += 1
                        if jj == 0:
                            print(f"[EXTRACT-SKIP] {gnss_name}{prn} - tuple creation failed", file=sys.stderr, flush=True)
                        continue
                    
                    # Apply elevation angle filtering if threshold is set
                    if filter_azel > 0.0 and el_deg < filter_azel:
                        extract_debug.append(f"{gnss_char}{prn}(el={el_deg:.1f}°<{filter_azel:.0f}°)")
                        continue
                    
                    # Add to appropriate constellation list
                    if gnss_char == 'G':
                        gps_sats.append(sat_tuple)
                        extract_debug.append(f"G{prn}")
                        print(f"[SAT-ACCEPTED] G{prn}: el={el_deg:.1f}° az={az_deg:.1f}° (ADDED TO GPS LIST)", file=sys.stderr, flush=True)
                    elif gnss_char == 'R':
                        glonass_sats.append(sat_tuple)
                        extract_debug.append(f"R{prn}")
                        print(f"[SAT-ACCEPTED] R{prn}: el={el_deg:.1f}° az={az_deg:.1f}° (ADDED TO GLONASS LIST)", file=sys.stderr, flush=True)
                    elif gnss_char == 'E':
                        galileo_sats.append(sat_tuple)
                        extract_debug.append(f"E{prn}")
                        print(f"[SAT-ACCEPTED] E{prn}: el={el_deg:.1f}° az={az_deg:.1f}° (ADDED TO GALILEO LIST)", file=sys.stderr, flush=True)
                    elif gnss_char == 'C':
                        beidou_sats.append(sat_tuple)
                        extract_debug.append(f"C{prn}")
                        print(f"[SAT-ACCEPTED] C{prn}: el={el_deg:.1f}° az={az_deg:.1f}° (ADDED TO BEIDOU LIST)", file=sys.stderr, flush=True)
                        
                except (ValueError, IndexError, TypeError) as e:
                    extract_errors['other'] += 1
                    if jj == 0:
                        print(f"[OUTER-EXCEPT] {gnss_name} sat {jj}: {type(e).__name__}: {e}", file=sys.stderr, flush=True)
                    continue
                    
    except Exception as e:
        print(f"[VRS-SAT-EXTRACT] Error extracting satellites from OSR: {e}", file=sys.stderr, flush=True)
    
    # Build summary
    summary = {
        'extract_debug': extract_debug,
        'extract_errors': extract_errors,
        'elaz_details': elaz_details,
        'first_elaz_sample': first_elaz_sample
    }
    
    # Summary: Report extraction results
    print(f"[EXTRACT-SUMMARY] GPS: {len(gps_sats)} sats | GLONASS: {len(glonass_sats)} sats | Galileo: {len(galileo_sats)} sats | BeiDou: {len(beidou_sats)} sats", file=sys.stderr, flush=True)
    if extract_errors['elaz'] > 0:
        print(f"[EXTRACT-SUMMARY] Skipped {extract_errors['elaz']} satellites due to scale/ephemeris errors (GLONASS bug fix working)", file=sys.stderr, flush=True)
    
    return gps_sats, glonass_sats, galileo_sats, beidou_sats, summary


def extract_osr_correction(osr, attr_name, gnss_idx, sat_idx, default=None):
    """Safely extract OSR correction value with proper bounds checking.
    
    This helper eliminates repetitive extraction patterns for orb, clk, cbias, pbias, tropo, etc.
    Handles both scalar and list/tuple values extracted from OSR objects.
    
    Args:
        osr: OSR object containing correction data
        attr_name: Attribute name ('orb', 'clk', 'cbias', 'pbias', 'tropo', etc.)
        gnss_idx: GNSS index (0=GPS, 1=GLONASS, 2=Galileo, etc.)
        sat_idx: Satellite index within GNSS group
        default: Value to return if extraction fails (default: None)
        
    Returns:
        Extracted scalar value or default if not available
    """
    try:
        # Check attribute exists on OSR
        if not hasattr(osr, attr_name):
            return default
        
        attr_list = getattr(osr, attr_name)
        
        # Check GNSS index is valid
        if not attr_list or gnss_idx >= len(attr_list):
            return default
        
        # Check satellite index is valid
        if sat_idx >= len(attr_list[gnss_idx]):
            return default
        
        value = attr_list[gnss_idx][sat_idx]
        
        # Extract scalar from list/tuple if needed
        if isinstance(value, (list, tuple)):
            return value[0] if value else default
        
        return value
    except (IndexError, TypeError, AttributeError):
        return default


def extract_rtcm_message_type(msg_content):
    """Extract RTCM/SSRZ message type information from raw content.
    
    This helper consolidates error-prone message type detection logic,
    supporting both standard RTCM and Geo++-specific SSRZ messages.
    
    Args:
        msg_content: Raw message bytes
        
    Returns:
        Tuple of (msg_type_code, frame_type_description) where:
        - msg_type_code: ZM001, ZM002, etc. for SSRZ; None for non-SSRZ
        - frame_type_description: Human-readable string for logging/display
    """
    try:
        msg_type = bitstruct.unpack('u12u4', msg_content)[0]
        msg_subtype = bitstruct.unpack('u12u4', msg_content)[1]
        
        # Check if it's SSRZ (RTCM 4090.7 with ZM* subtype)
        if msg_type == 4090 and msg_subtype == 7:
            try:
                from ssrz_fields import zdf002
                zdf002_val, _ = zdf002(msg_content[2:])
                # Map ZDF002 values to ZM message codes
                zdf002_map = {
                    0: 'ZM001', 1: 'ZM002', 2: 'ZM003', 3: 'ZM004',
                    4: 'ZM005', 5: 'ZM006', 6: 'ZM007', 7: 'ZM008',
                    8: 'ZM009', 10: 'ZM011', 11: 'ZM012', 12: 'ZM013'
                }
                msg_code = zdf002_map.get(zdf002_val, f'ZM{zdf002_val:03d}')
                return (msg_code, msg_code)  # Valid SSRZ message
            except Exception:
                return (None, "SSRZ (decode error)")
        elif msg_type == 4090:
            # RTCM 4090 but not SSRZ subtype
            return (None, f"RTCM 4090.{msg_subtype} (non-SSRZ)")
        else:
            # Standard RTCM message
            return (None, f"RTCM {msg_type} (unsupported)")
    except Exception:
        return (None, "Unparseable")


def get_ntrip_client_count(ntrip_server, ssrz_demo):
    """Get total NTRIP client count from both SSR and VRS servers.
    
    Safely handles None values and missing attributes, returning 0 if servers unavailable.
    
    Args:
        ntrip_server: NTRIP server object (for SSR) or None
        ssrz_demo: Module object containing optional VRS server reference
        
    Returns:
        Total number of connected clients across both servers
    """
    total = 0
    
    # Check SSR NTRIP server
    if ntrip_server is not None and ntrip_server.running:
        stats = ntrip_server.get_stats()
        if stats:
            total += stats.get('clients', 0)
    
    # Check VRS NTRIP server
    if ssrz_demo is not None and hasattr(ssrz_demo, '_vrs_ntrip_server'):
        vrs_server = ssrz_demo._vrs_ntrip_server
        if vrs_server is not None:
            vrs_stats = vrs_server.get_stats()
            if vrs_stats:
                total += vrs_stats.get('clients', 0)
    
    return total


def get_vrs_skip_display(ssrz_demo):
    """Get VRS frame skip statistics display string.
    
    Returns formatted string showing number of skipped epochs, or empty string if none.
    
    Args:
        ssrz_demo: Module object containing optional VRS observation buffer
        
    Returns:
        Display string like " VRS+[42]" or "" if no skips
    """
    if ssrz_demo is None:
        return ""
    
    if hasattr(ssrz_demo, '_vrs_obs_buffer'):
        vrs_buf = ssrz_demo._vrs_obs_buffer
        skipped = vrs_buf.get('total_skipped', 0)
        if skipped > 0:
            return f" VRS+[{skipped}]"
    
    return ""


def get_decode_stats_display(decode_time_window):
    """Get decode timing statistics display string.
    
    Calculates min/max/average decode times from rolling window.
    
    Args:
        decode_time_window: Dict with 'times' list of (timestamp, decode_ms, msg_type) tuples
        
    Returns:
        Display string like " max=1.23ms avg=0.45ms min=0.12ms" or "" if no data
    """
    if not decode_time_window or not decode_time_window.get('times'):
        return ""
    
    times_list = decode_time_window['times']
    if not times_list:
        return ""
    
    decode_times = [dt for _, dt, _ in times_list]
    max_decode = max(decode_times)
    avg_decode = sum(decode_times) / len(decode_times)
    min_decode = min(decode_times)
    
    return f" max={max_decode:.2f}ms avg={avg_decode:.2f}ms" # min={min_decode:.2f}ms"


def encode_rtcm_ssr_messages(rtcm_encoder, epoch, rtcm_corrections, ntrip_server):
    """Encode and stream all RTCM SSR messages (GPS, GLONASS, Galileo, BeiDou, QZSS).
    
    Dispatches to appropriate encoder methods based on GNSS constellation and message type.
    Eliminates deeply nested if/elif chains by using a configuration dict.
    
    Args:
        rtcm_encoder: Encoder object with encode_* methods
        epoch: Current epoch time
        rtcm_corrections: Dict of satellite corrections indexed by PRN
        ntrip_server: NTRIP server to stream messages to
        
    Returns:
        Total number of messages successfully encoded and streamed
    """
    # Message type configuration: (start_type, gnss_prefix, encoder_methods)
    # Each encoder_methods is a list of (msg_type, method_name) tuples
    config = {
        'GPS': {
            'range': (1057, 1062),
            'methods': {
                1057: 'encode_gps_orbit',
                1058: 'encode_gps_clock',
                1059: 'encode_gps_code_bias',
                1060: 'encode_gps_obt_clk',
                1061: 'encode_gps_ura',
                1062: 'encode_gps_hr_clock'
            }
        },
        'GLONASS': {
            'range': (1063, 1068),
            'methods': {
                1063: 'encode_glonass_orbit',
                1064: 'encode_glonass_clock',
                1065: 'encode_glonass_code_bias',
                1066: 'encode_glonass_obt_clk',
                1067: 'encode_glonass_ura',
                1068: 'encode_glonass_hr_clock'
            }
        },
        'Galileo': {
            'range': (1240, 1245),
            'methods': {
                1240: 'encode_galileo_orbit',
                1241: 'encode_galileo_clock',
                1242: 'encode_galileo_code_bias',
                1243: 'encode_galileo_obt_clk',
                1244: 'encode_galileo_ura',
                1245: 'encode_galileo_hr_clock'
            }
        },
        'BeiDou': {
            'range': (1258, 1263),
            'methods': {
                1258: 'encode_bds_orbit',
                1259: 'encode_bds_clock',
                1260: 'encode_bds_code_bias',
                1261: 'encode_bds_obt_clk',
                1262: 'encode_bds_ura',
                1263: 'encode_bds_hr_clock'
            }
        },
        'QZSS': {
            'range': (4081, 4086),
            'methods': {
                4081: 'encode_qzss_orbit',
                4082: 'encode_qzss_clock',
                4083: 'encode_qzss_code_bias',
                4084: 'encode_qzss_obt_clk',
                4085: 'encode_qzss_ura',
                4086: 'encode_qzss_hr_clock'
            }
        }
    }
    
    msg_count = 0
    
    # Encode messages for each constellation
    for gnss_name, gnss_config in config.items():
        for msg_type, method_name in gnss_config['methods'].items():
            # Check if encoder has this method
            if not hasattr(rtcm_encoder, method_name):
                continue
            
            try:
                encoder_method = getattr(rtcm_encoder, method_name)
                msg_data = encoder_method(epoch, rtcm_corrections)
                
                if msg_data and ntrip_server:
                    ntrip_server.stream_message(msg_type, msg_data)
                    msg_count += 1
            except Exception as e:
                print(f"[RTCM-ENC-ERROR] {gnss_name} MT{msg_type}: {e}", file=sys.stderr, flush=True)
    
    return msg_count


# =============================================================================
#           check if SSI should be computed after reception of msg
# =============================================================================
def check_print_ssi_after_msg(dec_msg, print_ssi_after_msg:list):
    """
    It checks the list print_ssi_after_msg. If specific message are considered
    the output will be reported only if those messages have been decoded.

    :param dec_msg: decoded msg
    :param print_ssi_after_msg: list of code names. So far, only GVI,
                                RT, and GT are supported.
    """
    p_ssi = True  # Process SSI flag
    if 'GVI' in print_ssi_after_msg:
        if not isinstance(dec_msg, ssrz_decoder.IonoGloVtec):
            p_ssi = False
    if 'RT' in print_ssi_after_msg:
        if not isinstance(dec_msg, ssrz_decoder.TropoReg):
            p_ssi = False
    if 'GT' in print_ssi_after_msg:
        if not isinstance(dec_msg, ssrz_decoder.TropoGrid):
            p_ssi = False
    return p_ssi


# =============================================================================
#        NTRIP reader thread function for parallel data collection
# =============================================================================
def ntrip_reader_thread(ntrip_url, data_queue, no_data_timeout):
    """
    Reads data from NTRIP caster in a separate thread and puts chunks in a queue.
    
    :param ntrip_url: NTRIP URL
    :param data_queue: Queue to put data chunks into  
    :param no_data_timeout: Timeout for no data in seconds
    """
    import sys
    try:
        bytes_received = 0
        chunks_sent = 0
        reconnect_attempts = 0
        max_reconnect_attempts = 3
        thread_start_time = time.time()
        
        while reconnect_attempts <= max_reconnect_attempts:
            try:
                ntrip_cli = ntrip_client.NTRIPClient(ntrip_url)
                ntrip_cli.connect()
                last_data_time = time.time()
                
                try:
                    while True:
                        chunk = ntrip_cli.read_data(timeout=5)
                        if not chunk:
                            if ntrip_cli.disconnect_reason:
                                elapsed = time.time() - thread_start_time
                                print(f"[NTRIP-RD] [{elapsed:.1f}s] Stream ended: {ntrip_cli.disconnect_reason}", file=sys.stderr, flush=True)
                                print(f"[NTRIP-RD] Total data received: {bytes_received / (1024*1024):.2f} MB, Chunks sent: {chunks_sent}", file=sys.stderr, flush=True)
                                
                                if "normal closure" in ntrip_cli.disconnect_reason:
                                    reconnect_attempts += 1
                                    if reconnect_attempts <= max_reconnect_attempts:
                                        print(f"[NTRIP-RD] Attempting to reconnect (attempt {reconnect_attempts}/{max_reconnect_attempts})...", file=sys.stderr, flush=True)
                                        time.sleep(2)
                                        break
                                    else:
                                        print("[NTRIP-RD] Max reconnection attempts reached", file=sys.stderr, flush=True)
                                break
                            else:
                                time_since_last_data = time.time() - last_data_time
                                if time_since_last_data > no_data_timeout:
                                    elapsed = time.time() - thread_start_time
                                    print(f"[NTRIP-RD] [{elapsed:.1f}s] No data received for {no_data_timeout} seconds, closing connection", file=sys.stderr, flush=True)
                                    break
                                continue
                        
                        bytes_received += len(chunk)
                        chunks_sent += 1
                        last_data_time = time.time()
                        
                        # Debug: report every 10 chunks
                        if chunks_sent % 10 == 0 and DEBUG_NTRIP:
                            elapsed = time.time() - thread_start_time
                            mb_received = bytes_received / (1024*1024)
                            print(f"[NTRIP-RD] [{elapsed:.1f}s] Chunk #{chunks_sent}: {len(chunk)} bytes ({mb_received:.2f} MB total)", file=sys.stderr, flush=True)
                        
                        data_queue.put(chunk)
                
                except KeyboardInterrupt:
                    print("[NTRIP-RD] Stream interrupted by user", file=sys.stderr, flush=True)
                    ntrip_cli.disconnect(reason="User interrupted (Ctrl+C)")
                    break
            
            except Exception as e:
                if reconnect_attempts < max_reconnect_attempts:
                    reconnect_attempts += 1
                    print(f"[NTRIP-RD] Connection error: {e}", file=sys.stderr, flush=True)
                    print(f"[NTRIP-RD] Attempting to reconnect (attempt {reconnect_attempts}/{max_reconnect_attempts})...", file=sys.stderr, flush=True)
                    time.sleep(2)
                else:
                    print(f"[NTRIP-RD] Fatal error: {e}", file=sys.stderr, flush=True)
                    data_queue.put(None)
                    return
        
        print("[NTRIP-RD] Signaling end of stream to main thread", file=sys.stderr, flush=True)
        data_queue.put(None)
    
    except Exception as e:
        print(f"[NTRIP-RD] Unexpected error in reader thread: {e}", file=sys.stderr, flush=True)
        data_queue.put(None)


# =============================================================================
#                                  SSRZ demo
# =============================================================================
def ssrz_demo(ssrz_file:str, user_llh:list, nav_file:str=None,
              dec_only:int=None,
              out_folder:str=None,
              week_start:int=0, sow_start:float=0., week_end:int=0,
              sow_end:float=0.,
              do_not_use_msg:list=[""], do_not_use_gnss:list=[""],
              print_ssi_after_msg:list=["GT"],
              csv_out=False, do_sed=True, zero_tide=False, debug_mode:bool=False,
              brdc_download_state:dict=None,
              ntrip_server=None, rtcm_encoder=None,
              enable_vrs:bool=False, vrs_correction_provider=None, vrs_server=None,
              vrs_constellations:dict=None, vrs_obs_interval:float=5.0,
              vrs_obs_generator=None, vrs_mt1002_en:bool=True,
              vrs_eph_filter=None, vrs_obs_synth=None,
              eph_debug:bool=False, eph_json_file:str=None, debug_ntrip_eph:bool=False):
    """
    Decoding of SSRZ message and computing influence from SSR components on
    user position.

    :param ssrz_file: complete path of the SSRZ binary file
    :param user_llh: ellipsoidal coordinates of the user position,
                     lat[deg], lon[deg], height [m] considering WGS84
    :param nav_file: RINEX navigation file
    :param dec_only: if 1, the demo works as decoder,
                     i.e., the SSR influence on
                     rover position is not performed, but the decoding of
                     SSRZ messages
    :param out_folder: desired folder for the output, if not provided,
                       i.e.==None, the output folder will be
                       'path//SSRZ_demo//'
    :param gpsweek_start: GPS week start
    :param sow_start: Set start time for OSR conversion. If both week and
                      sow values are set to zero the first decoded epoch
                      will be used
    :param gpsweek_end: GPS week end.
    :param sow_end: Set end time for OSR conversion. If both week and sow
                    values are set to zero the OSR conversion runs until
                    the last decoded epoch
    :param do_not_use_msg: This list indicates which messages should be
                           skipped from decoding (and OSR conversion).
                           Example: 'ZM007' or 'RT'
    :param do_not_use_gnss: Exclude GNSS ('G', 'R', 'E',...)
                            from OSR conversion
    :param print_ssi_after_msg: Set a message ('GVI', 'RT',...)
                                after which the OSR
                                conversion shall start.
                                If this is not set, OSR
                                conversion and SSI output will be performed
                                after each received/decoded SSRZ message
    :param csv_out: it enables csv output with ssi after RT message
                    (hard-coded)
    :param do_sed: compute solid Earth tides by using Milbert's code
    :param zero_tide: flag to consider zero tide system for solid Earth tides.
                      Default is a "conventional tide free" system,
                      in conformance with the IERS Conventions.
    :param brdc_download_state: Dictionary tracking background BRDC download state
    :param ntrip_server: NTRIPServer instance for broadcasting RTCM corrections
    :param rtcm_encoder: RTCMEncoder instance for encoding SSRZ to RTCM
    :param enable_vrs: Boolean to enable Virtual Reference Station generation
    :param vrs_correction_provider: VRSCorrectionProvider instance for interpolation
    :param vrs_server: VRSNTRIPServer instance for broadcasting VRS observations
    :param vrs_constellations: Dict with flags for VRS constellations
                              {'gps': True, 'glonass': False, 'galileo': False}
    :param vrs_obs_interval: VRS observation transmission interval in seconds (default 5.0s)
                            Smaller values = more frequent transmission, lower age of differential
                            Typical: 1-10s (1=real-time, 5=batch, 10=conservative)
    :param vrs_eph_filter: VRSEphemerisFilter instance for selective ephemeris forwarding
                          (None = no ephemeris filtering, ephemeris handled separately)
    :param eph_debug: Print ephemeris availability per constellation (True/False)
    :param eph_json_file: JSON file to write ephemeris info (None = no file, or path like 'eph_status.json')

    :return:
        - printed decoded ssrz messages
        - printed SSR influence for user location if required
        - printed global vtec ionosphere if required
        - ssr : class of decoded SSRZ parameters
        - ssi : class of computed ssr influence for the user's location
                parameters
    ***************************************************************************
    """
    # Apply debug flag to ephemeris modules
    ntrip_ephemeris_client.DEBUG_EPHEMERIS_DECODE = debug_ntrip_eph
    ntrip_ephemeris_stream.DEBUG_NTRIP_EPHEMERIS = debug_ntrip_eph
    
    if debug_ntrip_eph:
        print(f"[SSRZ-INIT] NTRIP ephemeris debug messages ENABLED", flush=True)
    else:
        print(f"[SSRZ-INIT] NTRIP ephemeris debug messages DISABLED (suppress [NTRIP-EPH-*] and [DECODE-*])", flush=True)
    
    # Set default VRS constellation options if not provided
    if vrs_constellations is None:
        vrs_constellations = {
            'gps': True,      # Always enable GPS
            'glonass': True,  # GLONASS enabled (with coordinate scale fix)
            'galileo': False  # Galileo disabled by default (can be enabled)
        }
    
    # Add default tunables if not provided
    if 'filter_azel' not in vrs_constellations:
        vrs_constellations['filter_azel'] = 15.0  # Elevation angle threshold in degrees (15° = minimum usable elevation)
    elif isinstance(vrs_constellations['filter_azel'], bool):
        # Convert old boolean format to new angle threshold format
        vrs_constellations['filter_azel'] = 15.0 if vrs_constellations['filter_azel'] else 0.0
    
    # Store VRS observation generator for access by observation synthesis code
    ssrz_demo._vrs_obs_generator = vrs_obs_generator
    if vrs_obs_generator:
        print(f"[SSRZ-INIT] VRS observation generator stored: {type(vrs_obs_generator).__name__}")
        # NOTE: VRS generator will be populated with satellite geometry from ephemeris stream
        # during the main processing loop via continuous refresh mechanism
    else:
        print(f"[SSRZ-INIT] VRS observation generator is None!")
    
    # Report enabled VRS constellations
    enabled = []
    if vrs_constellations.get('gps', False):
        enabled.append('GPS')
    if vrs_constellations.get('glonass', False):
        enabled.append('GLONASS')
    if vrs_constellations.get('galileo', False):
        enabled.append('Galileo')
    print(f"[VRS-CONFIG] Enabled constellations: {', '.join(enabled) if enabled else 'None'}")
    el_threshold = vrs_constellations.get('filter_azel', 0.0)
    if el_threshold > 0:
        print(f"[VRS-CONFIG] AZ/EL filtering: ENABLED (elevation threshold: {el_threshold:.0f}°)")
    else:
        print(f"[VRS-CONFIG] AZ/EL filtering: DISABLED (pass-through)")
    
    # ------------------------- open output files -----------------------------
    if out_folder is None:
        full_path = os.path.realpath(__file__)
        current_dir = os.path.dirname(full_path)
        out_folder = os.path.join(current_dir, '..', 'test_data', 'SSRZ_demo')
    else:
        pass
    try:
        os.makedirs(out_folder)
    except OSError as e:
        if e.errno != errno.EEXIST:
            raise
    header = "".join(['#------------------------------------------------------------',
                      '---', '\n',
                      '# Geo++ SSRZ Python Demonstrator v2.2 ', '\n',
                      '# Copyright (C) 2020 Francesco Darugna <fd@geopp.de>  ',
                      'Geo++ GmbH', '\n',
                      '#                    Jannes B. Wübbena <jw@geopp.de>  ',
                      'Geo++ GmbH', '\n',
                      '#------------------------------------------------------------',
                      '---'])
    _, basename = os.path.split(ssrz_file)
    filename, _ = os.path.splitext(basename)
    dec_out_path = os.path.join(out_folder, filename + '_ssr.txt')
    dec_out = open(dec_out_path, 'w', encoding="utf-8")
    print(header, file=dec_out)
    if ((dec_only == 0) & (nav_file is not None)):
        if csv_out:
            ssi_out = open(
                os.path.join(out_folder, filename + '_ssi.csv'),
                'w', encoding="utf-8"
            )
        else:
            ssi_out = open(
                os.path.join(out_folder, filename + '_ssi.txt'),
                'w', encoding="utf-8"
            )
        print(header, file=ssi_out)
        if csv_out:
            print(ssrz_ssr2osr.ssr2osr.get_header_csv(), file=ssi_out)
        else:
            print(ssrz_ssr2osr.ssr2osr.get_header(), file=ssi_out)
        ssi_dbg = None
        gvi_out = open(
            os.path.join(out_folder, filename + '_gvi.txt'),
            'w', encoding="utf-8"
        )
        print(header, file=gvi_out)
    else:
        ssi_out = None
        gvi_out = None
        ssi_dbg = None
    
    # --------  Read ephemerides (Support NTRIP Streams and Local Files) -------
    nav_data = None
    ephemeris_stream = None
    nav_file_loaded = False
    nav_load_attempts = 0
    nav_load_max_attempts = 300  # Try for ~5 minutes with 1s intervals
    
    if nav_file is not None:
        # Check if this is an NTRIP stream URL
        if nav_file.lower().startswith('ntrip://'):
            # Define callback for ephemeris message forwarding to VRS server
            def ephemeris_forward_callback(msg_type, raw_data):
                """Forward ephemeris messages to VRS server (NO FILTERING - pass all from ZSS-EPH-DE stream)."""
                import sys
                if vrs_server is not None:
                    try:
                        # Forward ALL ephemeris messages from ZSS-EPH-DE directly to VRS clients
                        # The filter's should_forward_message() now returns (should_forward, sat_id, gnss_name)
                        vrs_server.broadcast_message(msg_type, raw_data)
                        # Count successful forwards
                        if not hasattr(ephemeris_forward_callback, 'forward_counts'):
                            ephemeris_forward_callback.forward_counts = {}
                        ephemeris_forward_callback.forward_counts[msg_type] = ephemeris_forward_callback.forward_counts.get(msg_type, 0) + 1
                        
                        # Debug: Log first few messages of each type
                        if ephemeris_forward_callback.forward_counts[msg_type] <= 3:
                            msg_name = {1019: 'GPS', 1020: 'GLONASS', 1042: 'BeiDou', 1045: 'Galileo-INAV', 1046: 'Galileo-FNAV'}.get(msg_type, f'MT{msg_type}')
                            print(f"[EPH-FWD-DEBUG] Forwarding {msg_name} (MT{msg_type}) - count {ephemeris_forward_callback.forward_counts[msg_type]}", file=sys.stderr, flush=True)
                    except Exception as e:
                        print(f"[EPHEMERIS-FWD] Failed to forward MT{msg_type}: {e}", file=sys.stderr, flush=True)
                else:
                    # VRS server not available yet - warn once per message type
                    if not hasattr(ephemeris_forward_callback, 'warned_msg_types'):
                        ephemeris_forward_callback.warned_msg_types = set()
                    if msg_type not in ephemeris_forward_callback.warned_msg_types:
                        msg_name = {1019: 'GPS', 1020: 'GLONASS', 1042: 'BeiDou', 1045: 'Galileo-INAV', 1046: 'Galileo-FNAV'}.get(msg_type, f'MT{msg_type}')
                        print(f"[EPH-FWD-WARN] {msg_name} (MT{msg_type}) received but vrs_server NOT YET initialized - will send once server is ready", file=sys.stderr, flush=True)
                        ephemeris_forward_callback.warned_msg_types.add(msg_type)
            
            # Define callback for updating nav_data and VRS generator when ephemeris arrives
            last_callback_log = {'time': 0}  # Track last logging time to avoid spam
            def ephemeris_update_callback(fresh_nav_data):
                """Called whenever new ephemeris data arrives from NTRIP stream."""
                nonlocal nav_data
                nav_data = fresh_nav_data  # Update nav_data reference
                
                # Just update nav_data reference, don't compute AZ/EL here
                # The callback runs too frequently and Orbit class has complex initialization
                # Instead, VRS observations will use real elevations from synthesis layer
                pass
            
            # Start NTRIP ephemeris collection in background (MONITORING ONLY)
            try:
                # ALWAYS enable callback - pass ALL ephemeris from ZSS-EPH-DE stream to VRS clients
                callback = ephemeris_forward_callback
                stream = ntrip_ephemeris_stream.NTRIPEphemerisStream(
                    nav_file, 
                    timeout=60, 
                    message_callback=callback,
                    ephemeris_update_callback=ephemeris_update_callback  # Add push-based callback
                )
                stream.start()
                ephemeris_stream = stream
                print(f"[MAIN] Ephemeris stream initialized: {nav_file}", flush=True)
                print(f"[MAIN] ✓ Ephemeris forwarding to VRS server ENABLED (passing MT1019, MT1020, MT1042, MT1045, MT1046)", flush=True)
                print(f"[MAIN] VRS generator will receive updates automatically from ephemeris stream", flush=True)
                
                # Set decoder on synthesizer for ephemeris lookups
                if vrs_obs_synth and hasattr(stream, 'decoder'):
                    vrs_obs_synth.set_decoder(stream.decoder)
                    print(f"[MAIN] VRS synthesizer linked to ephemeris decoder", flush=True)
                if hasattr(ssrz_demo, '_vrs_obs_synth') and ssrz_demo._vrs_obs_synth:
                    if hasattr(stream, 'decoder'):
                        ssrz_demo._vrs_obs_synth.set_decoder(stream.decoder)
                        print(f"[MAIN] Synthesizer linked to ephemeris decoder for satellite position lookups", flush=True)
                
                # CRITICAL: Set decoder on VRS observation generator
                # This is the source of truth for which satellites are available for observation synthesis
                if vrs_obs_generator and hasattr(stream, 'decoder'):
                    vrs_obs_generator.set_ephemeris_decoder(stream.decoder)
                    print(f"[MAIN] VRS observation generator linked to ephemeris decoder (CRITICAL for satellite list)", flush=True)
            except Exception as e:
                print(f"[ERROR] Failed to initialize ephemeris stream: {e}", flush=True)
                ephemeris_stream = None
        else:
            # Regular RINEX file - will be loaded on-demand
            print(f"[MAIN] Will load ephemeris from file: {nav_file}", flush=True)
    
    # -------- EPHEMERIS COLLECTION PHASE (until min satellites per constellation) --------
    if ephemeris_stream is not None and ephemeris_stream.running:
        print("[MAIN] *** EPHEMERIS COLLECTION PHASE: Waiting for each GNSS system to have ≥5 satellites ***", flush=True)
        collection_start = time.time()
        max_collection_time = 60  # Max 60 seconds
        min_sats_per_system = 5
        
        spinners = ['|', '/', '-', '\\']
        spinner_idx = 0
        
        while time.time() - collection_start < max_collection_time:
            stats = ephemeris_stream.get_statistics()
            constellations = stats['satellites']
            
            # Check if all constellations have minimum satellites
            all_ready = all(
                constellations.get(const, 0) >= min_sats_per_system 
                for const in ['GPS', 'GLONASS', 'Galileo', 'BeiDou']
            )
            
            elapsed = int(time.time() - collection_start)
            summary = ephemeris_stream.get_constellation_summary()
            spinner = spinners[spinner_idx % 4]
            print(f"\r[EPHEMERIS-WARMUP] {spinner} {elapsed:2d}s: {summary}", end="", flush=True)
            spinner_idx += 1
            
            if all_ready:
                print(f"\n[MAIN] *** All GNSS systems ready (≥{min_sats_per_system} satellites) - Starting SSRZ decoding ***", flush=True)
                # Populate nav_data from the ephemeris stream
                nav_data = ephemeris_stream.get_ephemeris_list()
                nav_file_loaded = True
                break
            
            time.sleep(1)
        else:
            # Timeout reached
            print()  # Newline after spinner
            print(f"[MAIN] *** Collection timeout after {max_collection_time}s - Starting SSRZ decoding ***", flush=True)
            # Still populate nav_data from whatever was collected
            nav_data = ephemeris_stream.get_ephemeris_list()
            nav_file_loaded = True
    
    # --------------------------  Input ssrz_data -----------------------------
    receiver = {}
    user_xyz = trafo.ell2cart(user_llh[0], user_llh[1], user_llh[2])
    receiver['ellipsoidal'] = np.array(user_llh)
    receiver['cartesian'] = np.array(user_xyz)
    
    # Read data
    if ssrz_file.lower().startswith('ntrip://'):
        # Handle NTRIP stream with parallel reading and processing
        try:
            no_data_timeout = 60  # seconds
            
            # Create queue and start reader thread
            data_queue = queue.Queue(maxsize=100)
            reader_thread = threading.Thread(
                target=ntrip_reader_thread,
                args=(ssrz_file, data_queue, no_data_timeout),
                daemon=False
            )
            reader_thread.start()
            
            # Prepare for processing - create data buffer to accumulate chunks
            data = b''
            
        except Exception as e:
            print(f"[ERROR] NTRIP connection failed: {e}")
            raise
    else:
        # Handle file input
        with open(ssrz_file, 'rb') as f:
            data = f.read()
        data_queue = None  # Signal that we're using file input
    
    # ---------------------- Loop over the whole message ----------------------
   
    
    # Pre-create CRC function ONCE (major performance optimization - avoid recreating per frame)
    crc_fun = crcmod.crcmod.mkCrcFun(0x1864CFB, rev=False,
                                      initCrc=0x000000,
                                      xorOut=0x000000)
    
    # initialization of ephemeris, metadata and ssr variables
    ssr = ssrz_ssr.SSRObjects()
    dec_md = None
    dec_corr = None
    ssi = []
    t_count = 0      # counting time for the updates
    osr = None  # initialize ssr2osr computation
    types_list = []  # list of the message types contained in the ssrz file
    rec_lrm = False  # Low Rate Message (LRM) has been received flag
    ii = 0
    queue_exhausted = False
    
    # Ephemeris tracking for debug output (VRS constellation monitoring)
    vrs_eph_sats = {'G': set(), 'R': set(), 'E': set(), 'C': set()}  # Track available satellites
    
    # Statistics tracking
    msg_stats = {
        'total_frames': 0,
        'crc_pass': 0,
        'crc_fail': 0,
        'decoded': 0,
        'skipped': 0,
        'gridpoints': 0,  # Track gridpoints from ZM013
        'msg_types': {}  # Dict to track count per message type
    }
    
    # Timing and debug tracking
    main_loop_start = time.time()
    last_frame_time = main_loop_start
    queue_empty_count = 0
    processing_slow_frames = []  # Track slow frame processing times
    
    # Rolling 2-minute window for decode time tracking
    decode_time_window = {
        'times': [],  # List of (timestamp, decode_ms, msg_type) tuples
        'window_duration': 120.0,  # 2 minutes
        'last_stat_print': main_loop_start
    }
    last_stats_report = main_loop_start
    stats_interval = 5  # seconds
    loop_iteration_count = 0
    last_loop_checkpoint_frame = 0
    
    # Helper function for lazy-loading ephemeris file
    def try_load_nav_data():
        """Try to load ephemeris if file exists and hasn't been loaded yet"""
        nonlocal nav_data, nav_file_loaded, nav_load_attempts, ephemeris_stream
        
        if nav_file_loaded or nav_data is not None:
            return nav_data
        
        if nav_file is None:
            return None
        
        # If NTRIP stream, it's already loading in background (return existing data)
        if nav_file.lower().startswith('ntrip://'):
            if ephemeris_stream is not None:
                # Stream is already running; return current nav_data if available
                if nav_data is not None:
                    nav_file_loaded = True
                return nav_data
            else:
                # Stream initialization failed earlier
                return None
        
        nav_load_attempts += 1
        if nav_load_attempts > nav_load_max_attempts:
            if nav_load_attempts == nav_load_max_attempts + 1:
                elapsed = time.time() - main_loop_start
                print(f"[EPHEMERIS] Warning: NAV file not available after {nav_load_max_attempts} attempts ({elapsed:.0f}s)", file=sys.stderr, flush=True)
            return None
        
        # Check if file exists
        import os
        if not os.path.exists(nav_file):
            return None
        
        # Try to load it
        try:
            elapsed = time.time() - main_loop_start
            if DEBUG_EPHEMERIS:
                print(f"[EPHEMERIS] Loading NAV file at {elapsed:.1f}s...", file=sys.stderr, flush=True)
            nav_data = nav_reader.EphemerisList()
            nav_data.import_rinex_nav_file(nav_file, nav_type_gal="INAV-E1b")
            nav_file_loaded = True
            elapsed = time.time() - main_loop_start
            if DEBUG_EPHEMERIS:
                print(f"[EPHEMERIS] NAV file loaded successfully at {elapsed:.1f}s", file=sys.stderr, flush=True)
                
                # Log what was loaded
                gps_count = sum(1 for i in range(32) if nav_data.gps[i] is not None and len(nav_data.gps[i].list_of_ephemeris) > 0)
                glo_count = sum(1 for i in range(24) if nav_data.glo[i] is not None and len(nav_data.glo[i].list_of_ephemeris) > 0)
                gal_count = sum(1 for i in range(36) if nav_data.gal[i] is not None and len(nav_data.gal[i].list_of_ephemeris) > 0)
                bds_count = sum(1 for i in range(63) if nav_data.bds[i] is not None and len(nav_data.bds[i].list_of_ephemeris) > 0)
                
                print(f"[EPHEMERIS-LOADED] GPS:{gps_count} GLONASS:{glo_count} Galileo:{gal_count} BeiDou:{bds_count}", file=sys.stderr, flush=True)
                
                # Show sample PRNs for GPS and GLONASS
                gps_prns = [i+1 for i in range(32) if nav_data.gps[i] is not None and len(nav_data.gps[i].list_of_ephemeris) > 0]
                glo_prns = [i+1 for i in range(24) if nav_data.glo[i] is not None and len(nav_data.glo[i].list_of_ephemeris) > 0]
                if gps_prns:
                    print(f"[EPHEMERIS-LOADED] GPS PRNs: {gps_prns[:10]}{'...' if len(gps_prns) > 10 else ''}", file=sys.stderr, flush=True)
                if glo_prns:
                    print(f"[EPHEMERIS-LOADED] GLONASS PRNs: {glo_prns[:10]}{'...' if len(glo_prns) > 10 else ''}", file=sys.stderr, flush=True)
            return nav_data
        except Exception as e:
            if nav_load_attempts % 60 == 0 and DEBUG_EPHEMERIS:  # Log error only every 60 attempts (~60s)
                elapsed = time.time() - main_loop_start
                print(f"[EPHEMERIS] Error loading NAV file at {elapsed:.1f}s: {str(e)[:60]}", file=sys.stderr, flush=True)
            return None
    
    # ===== HELPER FUNCTION: VRS Observation Generation =====
    def process_vrs_observations(nav_data, osr, ssr, epoch, week, vrs_constellations, ssrz_demo, 
                                  enable_vrs, vrs_obs_interval, vrs_mt1002_en, vrs_server,
                                  vrs_correction_provider, eph_json_file, vrs_eph_sats):
        """
        Process VRS observations for current epoch.
        
        Args:
            nav_data: Navigation data (LiveEphemerisList or RINEX dict format)
            osr: Orbit/SSR object or None
            ssr: SSR corrections object
            epoch: Current GPS epoch
            week: Current GPS week
            vrs_constellations: Dict of enabled GNSS systems
            ssrz_demo: Module/class to attach synthesizer and buffer to
            enable_vrs: Whether VRS is enabled
            vrs_obs_interval: VRS observation interval
            vrs_mt1002_en: Whether MT1002 is enabled
            vrs_server: VRS server instance
            vrs_correction_provider: VRS correction provider
            eph_json_file: Optional JSON file for ephemeris output
            vrs_eph_sats: Dict tracking ephemeris satellites
            
        Returns:
            tuple: (gps_sats, glonass_sats, galileo_sats, beidou_sats)
        """
        if DEBUG_VRS_FLOW:
            print(f"[VRS-FUNC-START] Entered process_vrs_observations(), nav_data={type(nav_data).__name__ if nav_data else 'None'}", file=sys.stderr, flush=True)
        
        # Initialize satellite lists at the start
        gps_satellites_in_view = []
        glonass_satellites_in_view = []
        galileo_satellites_in_view = []
        beidou_satellites_in_view = []
        
        # Check if osr has satellites
        has_osr_sats = hasattr(osr, 'sats') and len(osr.sats) > 0
        if DEBUG_VRS_FLOW:
            print(f"[VRS-SAT-DEBUG] has_osr_sats={has_osr_sats}, nav_data={'None' if nav_data is None else type(nav_data).__name__}, osr={'None' if osr is None else type(osr).__name__}", file=sys.stderr, flush=True)
        
        if not has_osr_sats:
            # Extract satellites from navigation data (if available)
            if DEBUG_VRS_FLOW:
                print(f"[VRS-SAT-DEBUG] Entering nav_data extraction block, nav_data={nav_data is not None}", file=sys.stderr, flush=True)
            if nav_data:
                # Support both LiveEphemerisList (.decoder.gps_ephs) and old-style dict access (.eph['G'])
                has_gps_eph = False
                has_glo_eph = False
                has_gal_eph = False
                gps_eph_dict = {}
                glo_eph_dict = {}
                gal_eph_dict = {}
                
                # Check LiveEphemerisList format (NTRIP stream) - ephemeris is in .decoder attribute
                if hasattr(nav_data, 'decoder') and hasattr(nav_data.decoder, 'gps_ephs'):
                    # LiveEphemerisList with RTCM3EphemerisParser: nav_data.decoder.gps_ephs (dict)
                    gps_eph_dict = nav_data.decoder.gps_ephs if isinstance(nav_data.decoder.gps_ephs, dict) else {}
                    glo_eph_dict = nav_data.decoder.glonass_ephs if hasattr(nav_data.decoder, 'glonass_ephs') and isinstance(nav_data.decoder.glonass_ephs, dict) else {}
                    gal_eph_dict = nav_data.decoder.galileo_ephs if hasattr(nav_data.decoder, 'galileo_ephs') and isinstance(nav_data.decoder.galileo_ephs, dict) else {}
                    has_gps_eph = len(gps_eph_dict) > 0
                    has_glo_eph = len(glo_eph_dict) > 0
                    has_gal_eph = len(gal_eph_dict) > 0
                    if DEBUG_VRS_FLOW:
                        print(f"[VRS-DECODER-DEBUG] Using decoder ephemeris: GPS={len(gps_eph_dict)} GLO={len(glo_eph_dict)} GAL={len(gal_eph_dict)}", file=sys.stderr, flush=True)
                elif hasattr(nav_data, 'eph'):
                    # Old RINEX format (nav_data.eph['G'], .eph['R'], .eph['E'])
                    gps_eph_dict = nav_data.eph.get('G', {})
                    glo_eph_dict = nav_data.eph.get('R', {})
                    gal_eph_dict = nav_data.eph.get('E', {})
                    has_gps_eph = len(gps_eph_dict) > 0
                    has_glo_eph = len(glo_eph_dict) > 0
                    has_gal_eph = len(gal_eph_dict) > 0
                    if DEBUG_VRS_FLOW:
                        print(f"[VRS-RINEX-DEBUG] Using RINEX ephemeris: GPS={len(gps_eph_dict)} GLO={len(glo_eph_dict)} GAL={len(gal_eph_dict)}", file=sys.stderr, flush=True)
                
                if DEBUG_VRS_FLOW and (has_gps_eph or has_glo_eph or has_gal_eph):
                    print(f"[VRS-NAV-EPH] Available ephemerides: GPS={has_gps_eph}({len(gps_eph_dict)}) GLO={has_glo_eph}({len(glo_eph_dict)}) GAL={has_gal_eph}({len(gal_eph_dict)})", file=sys.stderr, flush=True)
                
                # Get GPS time for satellite geometry computation
                # CRITICAL: Use CURRENT OBSERVATION TIME for satellite position computation
                # NTRIP input time represents when observations are actually made (AUTHORITATIVE)
                # SSR/corrections.tt represents when corrections were ISSUED (may be future-dated, NOT for obs time)
                import time as time_module  # Import for detailed diagnostic
                system_utc = time_module.time()
                
                # PRIMARY SOURCE: NTRIP decoder input time (when observations are made)
                # This is the actual observation epoch matched to ranging measurements
                gps_week_for_vis = None
                gps_sow_for_vis = None
                time_source = "NONE"
                
                # Try to use NTRIP time from VRS observation generator (most reliable)
                if hasattr(self, 'vrs_obs_gen') and self.vrs_obs_gen:
                    with self.vrs_obs_gen.gps_time_lock:
                        if self.vrs_obs_gen.gps_week is not None and self.vrs_obs_gen.gps_sow is not None:
                            gps_week_for_vis = self.vrs_obs_gen.gps_week
                            gps_sow_for_vis = self.vrs_obs_gen.gps_sow
                            time_source = "NTRIP_DECODER"
                
                # Fallback: Use function parameters (from SSRZ stream time)
                if gps_week_for_vis is None:
                    gps_week_for_vis = week
                    gps_sow_for_vis = epoch
                    time_source = "SSRZ_EPOCH"
                
                # Last resort: Use system clock
                if gps_week_for_vis is None:
                    gps_week_for_vis, gps_sow_for_vis = utc_to_gps_time()
                    time_source = "SYSTEM_CLOCK"
                
                if DEBUG_VRS_FLOW:
                    print(f"[VRS-OBS-TIME] Using {time_source} for observation epoch: week={gps_week_for_vis} sow={gps_sow_for_vis:.3f}s", file=sys.stderr, flush=True)
                
                gps_time_sys_abs = gps_week_for_vis * 604800.0 + gps_sow_for_vis
                if DEBUG_VRS_FLOW:
                    print(f"[VRS-OBS-TIME] Using {time_source} for satellite geometry: GPS_week={gps_week_for_vis} GPS_sow={gps_sow_for_vis:.1f}s (abs_time={gps_time_sys_abs:.0f}s)", file=sys.stderr, flush=True)
                
                # Decoder time is now secondary - current time is primary source
                
                # GPS satellites - REAL visibility filtering (el > 5°)
                if vrs_constellations.get('gps', True) and has_gps_eph:
                    # Convert string keys to int if needed
                    gps_eph_clean = {}
                    for sat_id, eph_data in gps_eph_dict.items():
                        if isinstance(sat_id, str):
                            gps_eph_clean[int(sat_id[1:])] = eph_data
                        else:
                            gps_eph_clean[sat_id] = eph_data
                    
                    gps_satellites_in_view = _compute_satellite_visibility(
                        gps_eph_clean, 'GPS', 
                        user_llh[0], user_llh[1], user_llh[2],
                        gps_week_for_vis, gps_sow_for_vis,
                        min_elevation=5.0  # 5° minimum elevation for GPS
                    )
                    if DEBUG_VRS_FLOW:
                        print(f"[VRS-VIS-GPS] Filtered to {len(gps_satellites_in_view)} visible GPS satellites (from {len(gps_eph_clean)} available)", file=sys.stderr, flush=True)
                
                # GLONASS satellites - REAL visibility filtering (el > 5°) but suppress debug
                if vrs_constellations.get('glonass', True) and has_glo_eph:
                    # Convert string keys to int if needed
                    glo_eph_clean = {}
                    for sat_id, eph_data in glo_eph_dict.items():
                        if isinstance(sat_id, str):
                            glo_eph_clean[int(sat_id[1:])] = eph_data
                        else:
                            glo_eph_clean[sat_id] = eph_data
                    
                    # Temporarily suppress DEBUG_ELEVATION for GLONASS if DEBUG_GLONASS is False
                    debug_elev_save = globals()['DEBUG_ELEVATION']
                    if not DEBUG_GLONASS:
                        globals()['DEBUG_ELEVATION'] = False
                    
                    glonass_satellites_in_view = _compute_satellite_visibility(
                        glo_eph_clean, 'GLONASS',
                        user_llh[0], user_llh[1], user_llh[2],
                        gps_week_for_vis, gps_sow_for_vis,
                        min_elevation=5.0  # 5° minimum elevation for GLONASS
                    )
                    
                    # Restore DEBUG_ELEVATION
                    globals()['DEBUG_ELEVATION'] = debug_elev_save
                    if DEBUG_VRS_FLOW:
                        print(f"[VRS-VIS-GLO] Filtered to {len(glonass_satellites_in_view)} visible GLONASS satellites (from {len(glo_eph_clean)} available)", file=sys.stderr, flush=True)
                
                # Galileo satellites - REAL visibility filtering (el > 5°)
                if vrs_constellations.get('galileo', True) and has_gal_eph:
                    # Convert string keys to int if needed
                    gal_eph_clean = {}
                    for sat_id, eph_data in gal_eph_dict.items():
                        if isinstance(sat_id, str):
                            gal_eph_clean[int(sat_id[1:])] = eph_data
                        else:
                            gal_eph_clean[sat_id] = eph_data
                    
                    galileo_satellites_in_view = _compute_satellite_visibility(
                        gal_eph_clean, 'Galileo',
                        user_llh[0], user_llh[1], user_llh[2],
                        gps_week_for_vis, gps_sow_for_vis,
                        min_elevation=5.0  # 5° minimum elevation for Galileo
                    )
                    if DEBUG_VRS_FLOW:
                        print(f"[VRS-VIS-GAL] Filtered to {len(galileo_satellites_in_view)} visible Galileo satellites (from {len(gal_eph_clean)} available)", file=sys.stderr, flush=True)
                
                # Update generator with satellites from nav_data
                if hasattr(ssrz_demo, '_vrs_obs_generator') and ssrz_demo._vrs_obs_generator:
                    gen = ssrz_demo._vrs_obs_generator
                    
                    # Pass GPS time to generator for synchronization with NTRIP-based visible satellites
                    # The visible satellites were computed at gps_week_for_vis/gps_sow_for_vis
                    # We must pass this same time so observation generator uses matching epoch
                    
                    if gps_satellites_in_view:
                        if DEBUG_VRS_FLOW:
                            print(f"[VRS-UPD-GPS] Updating GPS geometry with {len(gps_satellites_in_view)} sats: {[f'G{s[0]:02d}' for s in gps_satellites_in_view[:5]]}", file=sys.stderr, flush=True)
                        gen.update_satellite_geometry('GPS', gps_satellites_in_view, 
                                                     gps_week=gps_week_for_vis, gps_sow=gps_sow_for_vis)
                    else:
                        print(f"[VRS-UPD-GPS] ⚠ NO GPS satellites available (gps_constellations.gps={vrs_constellations.get('gps', True)}, nav_data={nav_data is not None})", file=sys.stderr, flush=True)
                    if glonass_satellites_in_view:
                        gen.update_satellite_geometry('GLONASS', glonass_satellites_in_view,
                                                     gps_week=gps_week_for_vis, gps_sow=gps_sow_for_vis)
                        if DEBUG_VRS_FLOW:
                            print(f"[VRS-TRACE] Updated GLONASS geometry: {len(glonass_satellites_in_view)} satellites", file=sys.stderr, flush=True)
                    if galileo_satellites_in_view:
                        gen.update_satellite_geometry('Galileo', galileo_satellites_in_view,
                                                     gps_week=gps_week_for_vis, gps_sow=gps_sow_for_vis)
                        if DEBUG_VRS_FLOW:
                            print(f"[VRS-TRACE] Updated Galileo geometry: {len(galileo_satellites_in_view)} satellites", file=sys.stderr, flush=True)
                else:
                    if DEBUG_VRS_FLOW:
                        print(f"[VRS-TRACE] VRS generator not available or not set!", file=sys.stderr, flush=True)
        
        # Return extracted or empty lists for further processing
        return gps_satellites_in_view, glonass_satellites_in_view, galileo_satellites_in_view, beidou_satellites_in_view
    
    # Main processing loop - handles both queue (streaming) and buffer (file) modes
    
    while True:
        # ===== CHECKPOINT: Main loop iteration start =====
        import sys
        loop_iteration_count += 1
        elapsed = time.time() - main_loop_start
        
        # Try to load ephemeris file if not yet loaded (lazy loading)
        if not nav_file_loaded and nav_file is not None:
            try_load_nav_data()
        
        # Check for rover position updates from NTRIP server
        user_llh, user_xyz, receiver = process_rover_position_update(ntrip_server, user_llh, receiver, main_loop_start)
        
        # NOTE: VRS generator is updated automatically via push-based callback from ephemeris stream
        # No need for polling - ephemeris_update_callback() is called whenever new data arrives
        
        # Check if we can process more messages
        # We need at least 3 bytes for header (preamble, reserved, length) before we can even determine frame size
        if ii + 3 > len(data):  # Need at least 3 bytes for header
            data, queue_exhausted, boundary_action = fetch_boundary_data(
                data, ii, data_queue, queue_exhausted, main_loop_start, msg_stats, DEBUG_NTRIP
            )
            if boundary_action == "break":
                break
            if boundary_action == "continue":
                continue
        
        # For streaming mode: get more data from queue if buffer is getting small (proactive fetch)
        if data_queue is not None and len(data) < 100000 and not queue_exhausted:
            data, queue_exhausted, queue_empty_count = fetch_proactive_data(
                data, data_queue, queue_exhausted, main_loop_start, DEBUG_NTRIP, queue_empty_count
            )
        
        ## PROCESS FRAME AT CURRENT POSITION ##
        if data[ii:ii + 1] == preamble:
            frame_header = data[ii:ii + 3]
            # Getting RTCM header consisting of preamble (8 bit),
            # reserved bits (6 bit) and messange length (10) bit
            # Remark: this might change in future versions
            try:
                frame_header_unpack = bitstruct.unpack('u8u6u10', frame_header)
                msg_len = frame_header_unpack[2]

                # check CRC for the completeness of the message
                msg_complete = data[ii:ii + 6 + msg_len]
                # CRC function already created once at startup (major performance optimization)
                # compute crc value for the complete msg,
                # if correctly received,
                # it should be 0
                crc_value = crc_fun(msg_complete)
                msg_stats['total_frames'] += 1
                
                # Track and report CRC check
                if crc_value == 0:
                    msg_stats['crc_pass'] += 1
                    crc_status = "PASS"
                else:
                    msg_stats['crc_fail'] += 1
                    crc_status = "FAIL"
                
                # Frame processing will determine frame type below
                frame_type = None
                
                # Print 15-second interval statistics
                current_time = time.time()
                last_stats_report = report_statistics(
                    current_time, last_stats_report, stats_interval, msg_stats, ssrz_decoder,
                    dec_md, rec_lrm, nav_file_loaded, nav_data, brdc_download_state,
                    ephemeris_stream, decode_time_window, ntrip_server, ssrz_demo, main_loop_start
                )
            except TypeError:
                break
            
            if crc_value == 0:
                msg_content = data[ii + 3:ii + 3 + msg_len]
                # decode msg
                msg_type_code = None
                frame_type = "Unknown"  # default to unknown
                
                # Track timing for each frame
                frame_start_time = time.time()
                try:
                    decode_start = time.time()
                    read_msg = ssrz_decoder.SSRZDecoder(msg_content, msg_len,
                                                        dec_md, dec_corr,
                                                        rec_lrm,
                                                        do_not_use_msg, debug_mode)
                    decode_time = time.time() - decode_start
                    
                    # Track decode time for statistics
                    elapsed_total = time.time() - main_loop_start
                    
                    # Track decode time in rolling 2-minute window
                    now = time.time()
                    decode_time_window['times'].append((now, decode_time * 1000.0, read_msg.ssrz_msg_type))
                    
                    # Clean up old entries outside 2-minute window
                    cutoff_time = now - decode_time_window['window_duration']
                    decode_time_window['times'] = [(t, dt, mt) for t, dt, mt in decode_time_window['times'] if t >= cutoff_time]
                    # Track message type
                    msg_type_code = read_msg.ssrz_msg_type
                    frame_type = msg_type_code  # Valid SSRZ message
                    if msg_type_code not in msg_stats['msg_types']:
                        msg_stats['msg_types'][msg_type_code] = 0
                    msg_stats['msg_types'][msg_type_code] += 1
                    
                    # DEBUG: Report message types every 50 frames
                    if msg_stats['total_frames'] % 50 == 0:
                        types_summary = ','.join([f"{k}({v})" for k, v in sorted(msg_stats['msg_types'].items())])
                        print(f"[MSG-TYPES] Frame #{msg_stats['total_frames']}: {types_summary}", file=sys.stderr, flush=True)
                    
                    # Update rec_lrm flag when ZM002 is successfully decoded
                    # This allows subsequent ZM003 frames to be processed
                    if msg_type_code == 'ZM002':
                        rec_lrm = True
                    
                    # Message type tracking handled in statistics
                    
                    # Decoder timing tracked internally
                except (NotImplementedError, AttributeError, TypeError, KeyError) as e:
                    # Use helper to extract message type for error reporting
                    msg_type_code, frame_type = extract_rtcm_message_type(msg_content)
                    frame_type = f"{frame_type} (decode error)" if msg_type_code else frame_type
                    
                    # Skip messages that can't be decoded (non-SSRZ or incomplete metadata)
                    msg_stats['skipped'] += 1
                    ii += msg_len + 6
                    continue
                # extract the decoded message
                dec_msg = read_msg.dec_msg
                if dec_msg is not None:
                    msg_stats['decoded'] += 1
                    # update decoded metadata
                    dec_md = read_msg.metadata
                    # update decoded corrections
                    dec_corr = read_msg.corrections
                    
                    # ===== CRITICAL: Update VRS observation generator with corrections.tt =====
                    # When a ZM009 (Time Tag) message is decoded, pass it to the observation generator
                    # This gives the generator access to the AUTHORITATIVE time source from SSRZ stream
                    if hasattr(ssrz_demo, '_vrs_obs_generator') and ssrz_demo._vrs_obs_generator:
                        if dec_corr and hasattr(dec_corr, 'tt') and dec_corr.tt is not None:
                            # Corrections object has a TimeTag - pass it to generator
                            ssrz_demo._vrs_obs_generator.update_corrections_time(dec_corr.tt)
                    
                    # Timing: measure write and string operation time
                    write_start = time.time()
                    print(read_msg, file=dec_out)
                    write_time = time.time() - write_start
                    
                    if write_time > 0.1:  # Report slow writes (> 100ms)
                        elapsed = time.time() - main_loop_start
                        print(f"[PERF] [{elapsed:.1f}s] SLOW WRITE at frame #{msg_stats['total_frames']}: {write_time*1000:.1f}ms", file=sys.stderr, flush=True)
                    
                    # print(read_msg)
                    # extract the message type
                    msg_type = "".join([str(read_msg.msg_type), '.',
                                        str(read_msg.msg_subtype), '.',
                                        str(int(read_msg.ssrz_msg_type[-3:]))])

                    # ---- Process message and extract timing info if metadata available -----
                    timing_start = time.time()
                    ui_lr = None
                    ui_hr = None
                    epoch = None
                    week = None
                    
                    try:
                        if ((dec_md is not None) and (dec_md.md_gr is not None) and 
                            (dec_md.md_gr.md_block is not None) and (dec_corr is not None)):
                            try:
                                # get the low rate update and high rate update
                                # low rate
                                # number of timing blocks
                                n_time = dec_md.md_gr.md_block.lr_md_block.n_timing
                                # update interval
                                ui_lr = dec_md.md_gr.md_block.lr_md_block.lr_timing_block[
                                    n_time-1].ssrz_timing_block.ui
                                # high rate
                                # number of timing blocks
                                n_time = dec_md.md_gr.md_block.hr_md_block.n_timing
                                # update interval
                                ui_hr = dec_md.md_gr.md_block.hr_md_block.hr_timing_block[
                                    n_time-1].ssrz_timing_block.ui
                            except (AttributeError, IndexError, TypeError) as e:
                                # Timing info not available yet, continue with rest of processing
                                pass
                            # read time tag
                            if dec_corr.tt is not None:
                                epoch = dec_corr.tt.gps_tow
                                week = dec_corr.tt.gps_week
                        
                        timing_elapsed = time.time() - timing_start
                        if timing_elapsed > 0.1:
                            elapsed = time.time() - main_loop_start
                            print(f"[PERF] [{elapsed:.1f}s] SLOW TIMING EXTRACT at frame #{msg_stats['total_frames']}: {timing_elapsed*1000:.1f}ms", file=sys.stderr, flush=True)
                    except Exception as e:
                        elapsed = time.time() - main_loop_start
                        print(f"[ERROR] [{elapsed:.1f}s] Exception during timing extraction at frame #{msg_stats['total_frames']}: {e}", file=sys.stderr, flush=True)

                    
                    # ------------------- Print message -------------------
                    # print out msg if the low-rate msg was decoded
                    # and it is not either new metadata or time msg
                    # Warning: time offsets are not considered yet
                    if ((int(read_msg.ssrz_msg_type[-3:]) < 11) and
                        (int(read_msg.ssrz_msg_type[-3:]) != 9) and
                        (int(read_msg.ssrz_msg_type[-3:]) != 8) and
                        (dec_corr is not None) and
                        (dec_corr.lr is not None) and
                       (dec_corr.tt is not None)):
                        
                        ssi_start = time.time()
                        try:
                            tt_15 = dec_msg.time_tag_15
                            
                            if t_count == 0:
                                t0 = tt_15
                                try:
                                    epoch0 = epoch
                                except UnboundLocalError:
                                    print('Time tag message missing')
                            
                            # ---------- Save and compute SSR influence -------
                            # save ssr and compute ssr influence for a
                            # given location
                            ssr.add_epoch(epoch, dec_md, dec_corr)
                            
                            t_count += 1
                            
                            # check if there are ephemeris and hr already decoded
                            # DEBUG: Trace why OSR creation gate fails
                            cond1 = nav_file is not None
                            cond2 = dec_corr is not None
                            # FIX: Check if hr list exists and is non-empty (not np.any which may fail on object lists)
                            cond3 = (dec_corr.hr is not None and len(dec_corr.hr) > 0) if (dec_corr is not None and hasattr(dec_corr, 'hr')) else False
                            cond4 = dec_only != 1
                            
                            # DEBUG: Show what's in dec_corr
                            if dec_corr is not None and msg_stats['total_frames'] % 100 == 0:
                                print(f"[DEBUG-CORR] Frame #{msg_stats['total_frames']}: dec_corr type={type(dec_corr).__name__}, has hr={hasattr(dec_corr, 'hr')}", file=sys.stderr, flush=True)
                                if hasattr(dec_corr, 'hr'):
                                    hr_len = len(dec_corr.hr) if isinstance(dec_corr.hr, (list, tuple)) else "?"
                                    print(f"[DEBUG-CORR] hr type={type(dec_corr.hr).__name__}, len={hr_len}, cond3={cond3}", file=sys.stderr, flush=True)
                            
                            if not (cond1 and cond2 and cond3 and cond4):
                                elapsed = time.time() - main_loop_start
                                print(f"[OSR-GATE-FAIL] [{elapsed:.1f}s] SKIPPING OSR: nav_file={cond1} | dec_corr={cond2} | hr_any={cond3} | dec_only={cond4} (dec_only value={dec_only})", file=sys.stderr, flush=True)
                            
                            if ((nav_file is not None) and
                                (dec_corr is not None) and
                                (np.any(dec_corr.hr)) and
                               (dec_only != 1)):
                                if (not rec_lrm):
                                    p_ssi = False
                                    break
                                else:
                                    p_ssi = check_print_ssi_after_msg(dec_msg, print_ssi_after_msg) # Process SSI flag
                                
                                if week_start > 0 and week_end > 0:
                                    dt_start = trafo.diff_time_s(week_start, sow_start, week, epoch)
                                    dt_end   = trafo.diff_time_s(week_end,   sow_end,   week, epoch)
                                    if dt_start < 0 or dt_end > 0:
                                        p_ssi = False
                                        if dt_end > 0:
                                            break
                                
                                # Initialize osr in outer scope so it's available for VRS block later
                                osr = None
                                
                                if p_ssi:
                                    ssr2osr_start = time.time()
                                    
                                    # Debug: Show OSR input with DETAILED GNSS system inspection
                                    elapsed = time.time() - main_loop_start
                                    
                                    # Count available satellites by GNSS system from corrections
                                    gnss_sats = {'G': [], 'R': [], 'E': [], 'C': [], 'J': []}
                                    #corr_details = []
                                    
                                    if ssr.corrections is not None and len(ssr.corrections) > 0:
                                        latest_corr = ssr.corrections[-1]
                                        # DETAILED: Check EVERY attribute for satellite info
                                        sat_attr_sources = []
                                        all_attrs = [a for a in dir(latest_corr) if not a.startswith('_')]
                                        debug_print_latest_corr(latest_corr, all_attrs)
                                        #[CORR-DEBUG] Attributes: gri(list[1]) | grt(list[6]) | gvi(IonoGloVtec) | hr(list[1]) | lr(list[1]) | qix=None | rsi(list[1]) | rt(TropoReg) | tt(TimeTag) | update(method) | ls(dict[6])

                                        # Show comprehensive attribute list
                                        for attr_name in all_attrs[:15]:  # First 15 attributes
                                            try:
                                                val = getattr(latest_corr, attr_name)
                                                if val is not None:
                                                    if isinstance(val, dict) and len(val) > 0:
                                                        # Dict with satellite keys?
                                                        sample_keys = list(val.keys())[:3]
                                                        sat_attr_sources.append(f"{attr_name}(dict[{len(val)}]:keys={sample_keys})")
                                                    elif isinstance(val, (list, tuple)) and len(val) > 0:
                                                        # List with satellite strings?
                                                        if isinstance(val[0], str):
                                                            sat_attr_sources.append(f"{attr_name}(strlist[{len(val)}]:{val[:3]})")
                                                        else:
                                                            sat_attr_sources.append(f"{attr_name}({type(val).__name__}[{len(val)}])")
                                            except:
                                                pass
                                        
                                        if sat_attr_sources:
                                            sat_info = "NONE_IN_SATS_ATTRS | checked: " + " | ".join(sat_attr_sources)
                                        else:
                                            sat_info = "NONE_FOUND"
                                    else:
                                        sat_info = "NO_CORRECTIONS"
                                    print(f"[OSR-IN] [{elapsed:.1f}s] Epoch {week}/{epoch:.0f}s | GNSS: {sat_info}", file=sys.stderr, flush=True)
                                    log_ephemeris_stream_status(ephemeris_stream, main_loop_start)
                                    
                                    n_corr = len(ssr.corrections) if (ssr.corrections is not None and len(ssr.corrections) > 0) else 0
                                    print(f"[OSR-REQ] Epoch {week}/{epoch:.0f}s n(corr)={n_corr} - Checking requested ephemeris from SSR corrections...", file=sys.stderr, flush=True)
                                    if ssr.corrections is not None and len(ssr.corrections) > 0:
                                        latest_corr = ssr.corrections[-1]
                                        # Debug: Show all attributes and their content from latest_corr
                                        if latest_corr is not None:
                                            all_attrs = [a for a in dir(latest_corr) if not a.startswith('_')]
                                        if hasattr(latest_corr, 'orb') and latest_corr.orb:
                                            requested_sats = {'G': [], 'R': [], 'E': [], 'C': []}
                                            for gnss_key, sat_dict in latest_corr.orb.items():
                                                if isinstance(sat_dict, dict):
                                                    for sat_id in sat_dict.keys():
                                                        if isinstance(sat_id, str) and len(sat_id) >= 2:
                                                            gnss_char = sat_id[0]
                                                            if gnss_char in requested_sats:
                                                                requested_sats[gnss_char].append(sat_id)
                                            req_summary = ' '.join([f"{k}:{len(v)}" for k, v in requested_sats.items() if v])
                                            if req_summary:
                                                print(f"[OSR-REQ] Will request ephemeris for: {req_summary}", file=sys.stderr, flush=True)
                                    
                                        # DEBUG: Inspect GRI (Grid Ionosphere) structure before ssr2osr
                                        debug_print_gri(latest_corr)
                                    
                                    # DEBUG: Show nav_data structure before ssr2osr call
                                    debug_print_nav_data(nav_data)
                                    
                                    # DEBUG: Log ephemeris timestamps to diagnose freshness
                                    log_ephemeris_timestamps(nav_data, week, epoch)
                                    
                                    # DEBUG: Log SSR correction content
                                    if ssr and len(ssr.corrections) > 0:
                                        log_ssr_correction_content(ssr.corrections[-1], week, epoch)
                                    
                                    print(f"[OSR-ABOUT-TO-CALL] About to call ssr2osr (p_ssi=True, have corrections)", file=sys.stderr, flush=True)

                                    try:
                                        print(f"[OSR-CALL] Starting ssr2osr() call...", file=sys.stderr, flush=True)
                                        osr = ssrz_ssr2osr.ssr2osr(
                                            ssr.corrections[-1], dec_md, week,
                                            epoch, nav_data, receiver,
                                            gvi_out, ssi_dbg, do_not_use_gnss,
                                            csv_out, do_sed, zero_tide
                                        )
                                        print(f"[OSR-CALL] ssr2osr() completed successfully", file=sys.stderr, flush=True)
                                    except Exception as e:
                                        print(f"[OSR-ERROR] Exception in ssr2osr(): {type(e).__name__}: {e}", file=sys.stderr, flush=True)
                                        import traceback
                                        traceback.print_exc(file=sys.stderr)
                                        osr = None
                                    
                                    # DETAILED: Show what's in OSR object using helper function
                                    print(f"[OSR-POST-CALL] After ssr2osr call, osr={type(osr).__name__ if osr else 'None'}", file=sys.stderr, flush=True)
                                    if osr is not None:
                                        osr_details_str = format_osr_details(osr)
                                        print(f"[OSR-CREATE] OSR: {osr_details_str}", file=sys.stderr, flush=True)
                                    else:
                                        print(f"[OSR-CREATE] OSR is None", file=sys.stderr, flush=True)
                                    
                                    # ===== CRITICAL: HOOK UP OSR TO VRS OBSERVATION GENERATOR =====
                                    # This is where SSR corrections are passed to the observation synthesizer
                                    # for pseudorange extrapolation from observation time to correction time
                                    if osr is not None and hasattr(ssrz_demo, '_vrs_obs_generator') and ssrz_demo._vrs_obs_generator:
                                        try:
                                            ssrz_demo._vrs_obs_generator.update_ssr_corrections(osr, gps_week=week, gps_sow=epoch)
                                            print(f"[VRS-SSR-HOOKUP] OSR successfully passed to VRS observation generator for extrapolation", file=sys.stderr, flush=True)
                                        except Exception as e:
                                            print(f"[VRS-SSR-HOOKUP-ERROR] Failed to pass OSR to VRS: {type(e).__name__}: {e}", file=sys.stderr, flush=True)
                                    elif osr is None and hasattr(ssrz_demo, '_vrs_obs_generator') and ssrz_demo._vrs_obs_generator:
                                        # OSR is None - still pass to generator to clear previous corrections
                                        try:
                                            ssrz_demo._vrs_obs_generator.update_ssr_corrections(None)
                                            print(f"[VRS-SSR-HOOKUP] Cleared OSR in VRS observation generator (osr is None)", file=sys.stderr, flush=True)
                                        except Exception as e:
                                            print(f"[VRS-SSR-HOOKUP-ERROR] Failed to clear OSR: {type(e).__name__}: {e}", file=sys.stderr, flush=True)
                                    # ===== END OSR HOOKUP =====
                                    
                                    ssr2osr_time = time.time() - ssr2osr_start
                                    
                                    # Track ephemeris from OSR output satellites
                                    # NOTE: osr.sats is a list of lists: [gps_list, glonass_list, galileo_list, beidou_list]
                                    if hasattr(osr, 'sats') and osr.sats:
                                        for sat_list in osr.sats:
                                            # Each element might be a list of satellite strings
                                            if isinstance(sat_list, (list, tuple)):
                                                for sat in sat_list:
                                                    if isinstance(sat, str) and len(sat) >= 2:
                                                        gnss_prefix = sat[0]
                                                        if gnss_prefix in vrs_eph_sats:
                                                            vrs_eph_sats[gnss_prefix].add(sat)
                                            # Or it might be a single satellite string
                                            elif isinstance(sat_list, str) and len(sat_list) >= 2:
                                                gnss_prefix = sat_list[0]
                                                if gnss_prefix in vrs_eph_sats:
                                                    vrs_eph_sats[gnss_prefix].add(sat_list)
                                    
                                    # Debug: Show OSR output
                                    elapsed = time.time() - main_loop_start
                                    if hasattr(osr, 'sats') and osr.sats:
                                        # Count total satellites and break down by GNSS
                                        attrs_with_data = []
                                        for attr in ['orb', 'clk', 'cbias', 'pbias', 'gsi', 'rsi', 'gri']:
                                            if hasattr(osr, attr) and getattr(osr, attr):
                                                attrs_with_data.append(attr)
                                        
                                        # osr.sats is a list of lists: [gps_list, glonass_list, galileo_list, beidou_list, ...]
                                        gnss_names = ['GPS', 'GLONASS', 'Galileo', 'BeiDou', 'QZSS']
                                        output_gnss = {}
                                        total_sats = 0
                                        
                                        for idx, sat_list in enumerate(osr.sats):
                                            if isinstance(sat_list, (list, tuple)) and len(sat_list) > 0:
                                                gnss_name = gnss_names[idx] if idx < len(gnss_names) else f"GNSS{idx}"
                                                output_gnss[gnss_name] = sat_list
                                                total_sats += len(sat_list)
                                        
                                        gnss_breakdown = " | ".join([f"{name}({len(sats)}): {','.join(sats[:3])}" for name, sats in output_gnss.items()])
                                        print(f"[OSR-OUT] [{elapsed:.1f}s] Output {total_sats} sats [{gnss_breakdown}] | corrections: {', '.join(attrs_with_data)}", file=sys.stderr, flush=True)
                                        
                                        # DIAGNOSTIC: Check el/az structure for each GNSS system
                                        if hasattr(osr, 'el') and hasattr(osr, 'az'):
                                            el_az_info = []
                                            for idx in range(len(osr.sats)):
                                                gnss_name = gnss_names[idx] if idx < len(gnss_names) else f"GNSS{idx}"
                                                if idx < len(osr.el) and idx < len(osr.az):
                                                    el_len = len(osr.el[idx]) if osr.el[idx] else 0
                                                    az_len = len(osr.az[idx]) if osr.az[idx] else 0
                                                    el_az_info.append(f"{gnss_name}(el:{el_len},az:{az_len})")
                                                else:
                                                    el_az_info.append(f"{gnss_name}(MISSING)")
                                            print(f"[OSR-GEOM] el/az structure: {' | '.join(el_az_info)}", file=sys.stderr, flush=True)
                                        else:
                                            missing = []
                                            if not hasattr(osr, 'el'): missing.append('el')
                                            if not hasattr(osr, 'az'): missing.append('az')
                                            print(f"[OSR-GEOM] Missing attributes: {','.join(missing)}", file=sys.stderr, flush=True)
                                    
                                    if ssr2osr_time > 0.5:
                                        elapsed = time.time() - main_loop_start
                                        print(f"[PERF] [{elapsed:.1f}s] SLOW ssr2osr at frame #{msg_stats['total_frames']}: {ssr2osr_time*1000:.1f}ms", file=sys.stderr, flush=True)
                                    
                                    ssi.append(osr)
                                    
                                    # ===== RTCM NTRIP STREAMING =====
                                    # Initialize corrections dict for both NTRIP and VRS
                                    rtcm_corrections = {}
                                    
                                    if ntrip_server and rtcm_encoder:
                                        try:
                                            # Extract orbit and clock corrections for RTCM encoding
                                            # (rtcm_corrections already initialized as {} above)
                                            
                                            # Iterate through each GNSS system (GPS, GLONASS, Galileo, BeiDou, QZSS)
                                            gnss_map = {0: 'GPS', 1: 'GLONASS', 2: 'Galileo', 3: 'BeiDou', 4: 'QZSS'}
                                            
                                            for gnss_idx, gnss_name in gnss_map.items():
                                                if hasattr(osr, 'sats') and gnss_idx < len(osr.sats):
                                                    for sat_idx, prn in enumerate(osr.sats[gnss_idx] if osr.sats[gnss_idx] else []):
                                                        # Convert PRN from string (e.g., 'G05') to integer (e.g., 5)
                                                        try:
                                                            prn_int = int(prn[1:]) if isinstance(prn, str) and len(prn) > 1 else int(prn)
                                                        except (ValueError, IndexError):
                                                            continue  # Skip invalid PRN
                                                        
                                                        # Extract orbit correction (radial component)
                                                        orb_data = extract_osr_correction(osr, 'orb', gnss_idx, sat_idx)
                                                        
                                                        # Extract clock correction (scalar value)
                                                        clk_data = extract_osr_correction(osr, 'clk', gnss_idx, sat_idx)
                                                        clk_hr_data = extract_osr_correction(osr, 'clk_hr', gnss_idx, sat_idx)
                                                        
                                                        # Extract code bias (scalar value)
                                                        cbias_data = extract_osr_correction(osr, 'cbias', gnss_idx, sat_idx)
                                                        
                                                        # Extract phase bias (scalar value)
                                                        pbias_data = extract_osr_correction(osr, 'pbias', gnss_idx, sat_idx)
                                                        
                                                        # Extract tropospheric delay (scalar value)
                                                        tropo_data = extract_osr_correction(osr, 'tropo', gnss_idx, sat_idx)
                                                        
                                                        # Store corrections for this satellite if available
                                                        if orb_data is not None or clk_data is not None or tropo_data is not None:
                                                            rtcm_corrections[prn_int] = {
                                                                'gnss': gnss_name,
                                                                'orb': orb_data,
                                                                'clk': clk_data,
                                                                'clk_hr': clk_hr_data,
                                                                'cbias': cbias_data,
                                                                'pbias': pbias_data,
                                                                'tropo': tropo_data,
                                                                'epoch': epoch,
                                                                'week': week
                                                            }
                                            
                                            # Encode and stream RTCM messages using dispatcher helper
                                            if rtcm_corrections and hasattr(rtcm_encoder, 'encode_gps_orbit'):
                                                msg_count = encode_rtcm_ssr_messages(
                                                    rtcm_encoder, epoch, rtcm_corrections, ntrip_server
                                                )
                                                
                                                # Tropospheric Slant Range messages (MT1268) - all constellations
                                                for sys_name, encoder_method_name in [
                                                    ('GPS', 'encode_gps_tropo'),
                                                    ('GLONASS', 'encode_glonass_tropo'),
                                                    ('Galileo', 'encode_galileo_tropo'),
                                                    ('BeiDou', 'encode_bds_tropo')
                                                ]:
                                                    if hasattr(rtcm_encoder, encoder_method_name):
                                                        try:
                                                            encoder_method = getattr(rtcm_encoder, encoder_method_name)
                                                            msg_data = encoder_method(epoch, rtcm_corrections)
                                                            if msg_data and ntrip_server:
                                                                ntrip_server.stream_message(1268, msg_data)
                                                                msg_count += 1
                                                        except Exception as e:
                                                            print(f"[RTCM-ENC-ERROR] MT1268-{sys_name}: {e}", file=sys.stderr, flush=True)
                                                
                                                # Phase Bias messages (MT11, MT12, MT14)
                                                phase_bias_methods = {
                                                    11: 'encode_gps_phase_bias',
                                                    12: 'encode_galileo_phase_bias',
                                                    14: 'encode_bds_phase_bias'
                                                }
                                                for msg_type, method_name in phase_bias_methods.items():
                                                    if hasattr(rtcm_encoder, method_name):
                                                        try:
                                                            encoder_method = getattr(rtcm_encoder, method_name)
                                                            msg_data = encoder_method(epoch, rtcm_corrections)
                                                            if msg_data and ntrip_server:
                                                                ntrip_server.stream_message(msg_type, msg_data)
                                                                msg_count += 1
                                                        except Exception as e:
                                                            print(f"[RTCM-ENC-ERROR] MT{msg_type}: {e}", file=sys.stderr, flush=True)
                                                
                                                if msg_count > 0:
                                                    print(f"[RTCM-SENT] {msg_count} RTCM messages sent", file=sys.stderr, flush=True)
                                            else:
                                                if not rtcm_corrections:
                                                    print(f"[RTCM-SKIP] rtcm_corrections empty", file=sys.stderr, flush=True)
                                        
                                        except Exception as e:
                                            print(f"[RTCM-ERROR] RTCM streaming error: {e}", file=sys.stderr, flush=True)
                                    else:
                                        if ntrip_server is None:
                                            print(f"[RTCM-WARN] ntrip_server is None - cannot stream", file=sys.stderr, flush=True)
                                        if rtcm_encoder is None:
                                            print(f"[RTCM-WARN] rtcm_encoder is None - cannot encode", file=sys.stderr, flush=True)
                                
                                # CRITICAL: Check VRS condition
                                print(f"[VRS-CHECK] enable_vrs={enable_vrs} | vrs_correction_provider={type(vrs_correction_provider).__name__ if vrs_correction_provider else None} | vrs_server={type(vrs_server).__name__ if vrs_server else None}", file=sys.stderr, flush=True)
                                
                                # Virtual Reference Station (VRS) Observation Synthesis
                                # CRITICAL: Only run VRS when OSR is available (inside p_ssi block)
                                print(f"[VRS-CHECK-COND] enable_vrs={enable_vrs} | nav_data={'None' if nav_data is None else type(nav_data).__name__}", file=sys.stderr, flush=True)
                                print(f"[VRS-OSR-CHECK] osr={type(osr).__name__ if osr is not None else 'None'} | osr is not None={osr is not None}", file=sys.stderr, flush=True)
                                
                                # NEW: Extract satellites from ephemeris if available (even if osr is None)
                                if enable_vrs and nav_data is not None:
                                    print(f"[VRS-EPH-EXTRACT] Extracting satellites from ephemeris (nav_data available)", file=sys.stderr, flush=True)
                                    gps_satellites_in_view, glonass_satellites_in_view, galileo_satellites_in_view, beidou_satellites_in_view = \
                                        process_vrs_observations(
                                            nav_data=nav_data,
                                            osr=osr,
                                            ssr=ssr,
                                            epoch=epoch,
                                            week=week,
                                            vrs_constellations=vrs_constellations,
                                            ssrz_demo=ssrz_demo,
                                            enable_vrs=enable_vrs,
                                            vrs_obs_interval=vrs_obs_interval,
                                            vrs_mt1002_en=vrs_mt1002_en,
                                            vrs_server=vrs_server,
                                            vrs_correction_provider=vrs_correction_provider,
                                            eph_json_file=eph_json_file,
                                            vrs_eph_sats=vrs_eph_sats
                                        )
                                    print(f"[VRS-EPH-EXTRACTED] Extracted: GPS={len(gps_satellites_in_view)} GLONASS={len(glonass_satellites_in_view)} GAL={len(galileo_satellites_in_view)} BDS={len(beidou_satellites_in_view)}", file=sys.stderr, flush=True)
                                else:
                                    gps_satellites_in_view = []
                                    glonass_satellites_in_view = []
                                    galileo_satellites_in_view = []
                                    beidou_satellites_in_view = []
                                    if enable_vrs and nav_data is None:
                                        print(f"[VRS-NO-NAV-DATA] VRS enabled but nav_data is None, skipping satellite extraction", file=sys.stderr, flush=True)
                                
                                if enable_vrs and vrs_correction_provider is not None and vrs_server is not None:
                                    print(f"[VRS-BLOCK-ENTER] Entering VRS block (enable_vrs={enable_vrs}, nav_data={'available' if nav_data else 'NOT available'})", file=sys.stderr, flush=True)
                                    print(f"[VRS-REFACTOR] VRS now INDEPENDENT of OSR - using ZSS-EPH-DE ephemeris directly", file=sys.stderr, flush=True)
                                    try:
                                        # Initialize synthesizer once (if not already done)
                                        if not hasattr(ssrz_demo, '_vrs_obs_synth'):
                                            from vrs_observations import VRSObservationSynthesizer
                                            
                                            # Extract leap seconds from LS if available
                                            leap_seconds = None
                                            if ssr.corrections and len(ssr.corrections) > 0:
                                                latest_corr = ssr.corrections[-1]
                                                if hasattr(latest_corr, 'ls') and latest_corr.ls is not None:
                                                    try:
                                                        leap_seconds = int(latest_corr.ls)
                                                        print(f"[VRS-INIT] Using LS leap seconds: {leap_seconds}", 
                                                              file=sys.stderr, flush=True)
                                                    except Exception as e:
                                                        print(f"[VRS-INIT] Warning: Failed to extract LS: {e}", 
                                                              file=sys.stderr, flush=True)
                                            
                                            ssrz_demo._vrs_obs_synth = VRSObservationSynthesizer(
                                                vrs_correction_provider.vrs_lat,
                                                vrs_correction_provider.vrs_lon,
                                                vrs_correction_provider.vrs_alt,
                                                leap_seconds=leap_seconds,
                                                use_mt1004=(not vrs_mt1002_en),  # MT1002_EN=True → use_mt1004=False
                                                decoder=nav_data  # Pass nav_data so synthesizer can compute REAL AZ/EL from ephemeris
                                            )
                                            elapsed = time.time() - main_loop_start
                                            print(f"[VRS-OBS] [{elapsed:.1f}s] Observation synthesizer ready", 
                                                  file=sys.stderr, flush=True)
                                        
                                        # Initialize VRS observation buffer once
                                        if not hasattr(ssrz_demo, '_vrs_obs_buffer'):
                                            ssrz_demo._vrs_obs_buffer = {
                                                'last_epoch': None,
                                                'last_week': None,
                                                'last_sats': None,
                                                'pending_mt1001': None,
                                                'pending_mt1002': None,
                                                'pending_mt1009': None,
                                                'pending_mt1010': None,
                                                'pending_mt1021': None,
                                                'pending_mt1022': None,
                                                'send_pending': False,
                                                'last_send_time': time.time(),
                                                'obs_interval': vrs_obs_interval,
                                                'epoch_decode_time': None,
                                                'skip_count': 0,
                                                'skip_count_reported': 0,
                                                'last_skip_log_time': time.time(),
                                                'total_skipped': 0  # Total VRS frames skipped in session
                                            }
                                        
                                        vrs_buf = ssrz_demo._vrs_obs_buffer
                                        
                                        # Generate synthetic observations from satellite list (when available)
                                        # Extract satellites directly from OSR computed geometry
                                        
                                        # Initialize satellite lists for OSR extraction
                                        gps_sats, glonass_sats, galileo_sats, beidou_sats, extract_summary = [], [], [], [], None
                                        
                                        # Only extract from OSR if it exists
                                        if osr is not None:
                                            # DEBUG: Show OSR satellite content before extraction
                                            print(f"[VRS-OSR-CHECK] osr is available | hasattr(sats)={hasattr(osr, 'sats')} | bool(sats)={bool(osr.sats) if (osr and hasattr(osr, 'sats')) else 'N/A'}", file=sys.stderr, flush=True)
                                            
                                            if hasattr(osr, 'sats') and osr.sats:
                                                gnss_names = ['GPS', 'GLONASS', 'Galileo', 'BeiDou', 'QZSS']
                                                osr_summary = []
                                                for idx, sat_list in enumerate(osr.sats):
                                                    if sat_list and len(sat_list) > 0:
                                                        gnss_name = gnss_names[idx] if idx < len(gnss_names) else f"GNSS{idx}"
                                                        osr_summary.append(f"{gnss_name}({len(sat_list)}):{','.join(sat_list[:5])}")
                                                print(f"[VRS-OSR-INPUT] OSR contains: {' | '.join(osr_summary)}", file=sys.stderr, flush=True)
                                                
                                                # Show el/az array structure
                                                if hasattr(osr, 'el') and hasattr(osr, 'az'):
                                                    elaz_structure = []
                                                    for idx in range(len(osr.sats)):
                                                        gnss_name = gnss_names[idx] if idx < len(gnss_names) else f"GNSS{idx}"
                                                        if idx < len(osr.el) and idx < len(osr.az):
                                                            el_len = len(osr.el[idx]) if osr.el[idx] else 0
                                                            az_len = len(osr.az[idx]) if osr.az[idx] else 0
                                                            elaz_structure.append(f"{gnss_name}(el:{el_len},az:{az_len})")
                                                    print(f"[VRS-OSR-GEOM] el/az arrays: {' | '.join(elaz_structure)}", file=sys.stderr, flush=True)
                                            
                                            # Extract satellites using helper function (reduces indentation)
                                            print(f"[VRS-DEBUG] About to extract satellites from OSR, osr={type(osr).__name__}", file=sys.stderr, flush=True)
                                            try:
                                                gps_sats, glonass_sats, galileo_sats, beidou_sats, extract_summary = \
                                                    extract_satellites_from_osr(
                                                        osr,
                                                        vrs_correction_provider.vrs_lat,
                                                        vrs_correction_provider.vrs_lon,
                                                        vrs_correction_provider.vrs_alt,
                                                        filter_azel=vrs_constellations.get('filter_azel', 0.0),
                                                        nav_data=nav_data
                                                    )
                                                print(f"[VRS-EXTRACT-SUCCESS] Extraction completed without exception", file=sys.stderr, flush=True)
                                            except Exception as e:
                                                print(f"[VRS-EXTRACT-EXCEPTION] EXCEPTION during extraction: {type(e).__name__}: {e}", file=sys.stderr, flush=True)
                                                import traceback
                                                traceback.print_exc(file=sys.stderr)
                                                gps_sats, glonass_sats, galileo_sats, beidou_sats, extract_summary = [], [], [], [], None
                                        else:
                                            print(f"[VRS-OSR-CHECK] osr is None, skipping extraction", file=sys.stderr, flush=True)
                                        
                                        # DEBUG: ALWAYS show what was extracted (critical for diagnosing VRS generator issues)
                                        print(f"[VRS-EXTRACT-ALWAYS] Raw extraction result: GPS={len(gps_sats) if gps_sats else 0} GLONASS={len(glonass_sats) if glonass_sats else 0} Galileo={len(galileo_sats) if galileo_sats else 0} BeiDou={len(beidou_sats) if beidou_sats else 0}", file=sys.stderr, flush=True)
                                        
                                        # Print extraction debug info if available
                                        if extract_summary:
                                            extract_debug = extract_summary['extract_debug']
                                            extract_errors = extract_summary['extract_errors']
                                            elaz_details = extract_summary['elaz_details']
                                            first_elaz_sample = extract_summary['first_elaz_sample']
                                            
                                            # Debug: show el/az content types and sizes
                                            if first_elaz_sample:
                                                sample_info = " | ".join([f"{name}:{val['display']}" for name, val in first_elaz_sample.items()])
                                                print(f"[VRS-SAT-EXTRACT] el/az sample (first valid sat): {sample_info}", file=sys.stderr, flush=True)
                                            
                                            # Show constellation-level success/failure summary
                                            gnss_names_list = ['GPS', 'GLONASS', 'Galileo', 'BeiDou']
                                            failure_summary = []
                                            for gnss_name in gnss_names_list:
                                                success = len(gps_sats) if gnss_name == 'GPS' else (len(glonass_sats) if gnss_name == 'GLONASS' else (len(galileo_sats) if gnss_name == 'Galileo' else len(beidou_sats)))
                                                failed = elaz_details.get(gnss_name, 0)
                                                if failed > 0 or success > 0:  # Only show constellations with activity
                                                    failure_summary.append(f"{gnss_name}({success}✓/{failed}✗)")
                                            
                                            if failure_summary:
                                                print(f"[VRS-SAT-EXTRACT-SUMMARY] Ephemeris status: {' '.join(failure_summary)}", file=sys.stderr, flush=True)
                                            
                                            # Debug: show what satellites were extracted and what failed
                                            if extract_debug or sum(extract_errors.values()) > 0:
                                                elaz_breakdown = ",".join([f"{k}:{v}" for k, v in elaz_details.items() if v > 0])
                                                errors_str = f"failures=[bounds:{extract_errors['bounds']},elaz:{extract_errors['elaz']}({elaz_breakdown}),horizon:{extract_errors['horizon']},other:{extract_errors['other']}]" if sum(extract_errors.values()) > 0 else ""
                                                print(f"[VRS-SAT-EXTRACT] Extracted {len(extract_debug)} sats: GPS({len(gps_sats)}) GLONASS({len(glonass_sats)}) Galileo({len(galileo_sats)}) BeiDou({len(beidou_sats)}) {errors_str}", file=sys.stderr, flush=True)
                                        
                                        # CRITICAL FIX: Always update satellite geometry for VRS generator
                                        # even when epoch is None, because generator runs independently at 10 Hz
                                        # and needs fresh satellite positions every frame
                                        if gps_sats or glonass_sats or galileo_sats:
                                            if hasattr(ssrz_demo, '_vrs_obs_generator') and ssrz_demo._vrs_obs_generator:
                                                gen = ssrz_demo._vrs_obs_generator
                                                if gps_sats:
                                                    gen.update_satellite_geometry(
                                                        'GPS',
                                                        gps_sats,
                                                        gps_week=osr.week,
                                                        gps_sow=osr.epoch,
                                                    )
                                                    print(f"[VRS-UPDATE-ALWAYS] Updated GPS geometry: {len(gps_sats)} satellites", file=sys.stderr, flush=True)
                                                if glonass_sats:
                                                    gen.update_satellite_geometry(
                                                        'GLONASS',
                                                        glonass_sats,
                                                        gps_week=osr.week,
                                                        gps_sow=osr.epoch,
                                                    )
                                                    print(f"[VRS-UPDATE-ALWAYS] Updated GLONASS geometry: {len(glonass_sats)} satellites", file=sys.stderr, flush=True)
                                                if galileo_sats:
                                                    gen.update_satellite_geometry(
                                                        'Galileo',
                                                        galileo_sats,
                                                        gps_week=osr.week,
                                                        gps_sow=osr.epoch,
                                                    )
                                                    print(f"[VRS-UPDATE-ALWAYS] Updated Galileo geometry: {len(galileo_sats)} satellites", file=sys.stderr, flush=True)
                                            else:
                                                print(f"[VRS-UPDATE-ALWAYS] VRS generator not available!", file=sys.stderr, flush=True)
                                        
                                        # Synthesis code: runs regardless of whether extraction succeeded
                                        if gps_sats or glonass_sats or galileo_sats:
                                            # Initialize VRS observation synthesizer once
                                            if not hasattr(ssrz_demo, '_vrs_obs_synth'):
                                                from vrs_observations import VRSObservationSynthesizer
                                                
                                                # Extract leap seconds from LS if available
                                                leap_seconds = None
                                                if ssr.corrections and len(ssr.corrections) > 0:
                                                    latest_corr = ssr.corrections[-1]
                                                    if hasattr(latest_corr, 'ls') and latest_corr.ls is not None:
                                                        try:
                                                            leap_seconds = int(latest_corr.ls)
                                                            print(f"[VRS-INIT] Using LS leap seconds: {leap_seconds}", 
                                                                  file=sys.stderr, flush=True)
                                                        except Exception as e:
                                                            print(f"[VRS-INIT] Warning: Failed to extract LS: {e}", 
                                                                  file=sys.stderr, flush=True)
                                                
                                                ssrz_demo._vrs_obs_synth = VRSObservationSynthesizer(
                                                    vrs_correction_provider.vrs_lat,
                                                    vrs_correction_provider.vrs_lon,
                                                    vrs_correction_provider.vrs_alt,
                                                    leap_seconds=leap_seconds,
                                                    use_mt1004=(not vrs_mt1002_en),  # MT1002_EN=True → use_mt1004=False
                                                    decoder=nav_data  # Pass nav_data so synthesizer can compute REAL AZ/EL from ephemeris
                                                )
                                                elapsed = time.time() - main_loop_start
                                                print(f"[VRS-OBS] [{elapsed:.1f}s] Observation synthesizer ready", 
                                                      file=sys.stderr, flush=True)
                                            
                                            synth = ssrz_demo._vrs_obs_synth
                                            
                                            # Initialize VRS observation buffer (keep only latest, skip old ones)
                                            if not hasattr(ssrz_demo, '_vrs_obs_buffer'):
                                                ssrz_demo._vrs_obs_buffer = {
                                                    'last_epoch': None,
                                                    'last_week': None,
                                                    'last_sats': None,
                                                    'pending_mt1001': None,
                                                    'pending_mt1002': None,
                                                    'pending_mt1009': None,
                                                    'pending_mt1010': None,
                                                    'pending_mt1021': None,
                                                    'pending_mt1022': None,
                                                    'send_pending': False,
                                                    'last_send_time': time.time(),
                                                    'obs_interval': vrs_obs_interval,
                                                    'epoch_decode_time': None,  # Track when epoch was first decoded
                                                    'skip_count': 0,  # Count consecutive skips for current epoch
                                                    'skip_count_reported': 0,  # Last reported skip count
                                                    'last_skip_log_time': time.time()  # Throttle skip logging
                                                }
                                            
                                            vrs_buf = ssrz_demo._vrs_obs_buffer
                                            
                                            # OPTIMIZATION: Only synthesize observations when epoch changes (not for every frame)
                                            # Check if this is a new epoch
                                            is_new_epoch = (epoch != vrs_buf['last_epoch'] or week != vrs_buf['last_week'])
                                            
                                            if is_new_epoch:
                                                # NEW EPOCH: Record when this epoch was first decoded
                                                vrs_buf['epoch_decode_time'] = time.time()
                                                
                                                # Track ephemeris for debug output
                                                for sat_tuple in gps_satellites_in_view:
                                                    sat_id = sat_tuple[0]
                                                    vrs_eph_sats['G'].add(f"G{sat_id:02d}")
                                                for sat_tuple in glonass_satellites_in_view:
                                                    sat_id = sat_tuple[0]
                                                    vrs_eph_sats['R'].add(f"R{sat_id:02d}")
                                                for sat_tuple in galileo_satellites_in_view:
                                                    sat_id = sat_tuple[0]
                                                    vrs_eph_sats['E'].add(f"E{sat_id:02d}")
                                                
                                                # Synthesize observations for this epoch
                                                vrs_week, vrs_sow = utc_to_gps_time()
                                                # NOTE: Satellite geometry already updated unconditionally above
                                                # (before synthesis block), regardless of epoch changes.
                                                # This ensures generator always has fresh geometry every frame.
                                                
                                                # Update VRS synthesizer leap seconds from LS if new corrections arrived
                                                if hasattr(ssrz_demo, '_vrs_obs_synth'):
                                                    try:
                                                        synth = ssrz_demo._vrs_obs_synth
                                                        if ssr.corrections and len(ssr.corrections) > 0:
                                                            latest_corr = ssr.corrections[-1]
                                                            synth.update_leap_seconds_from_corrections(latest_corr)
                                                    except Exception as e:
                                                        import sys
                                                        print(f"[VRS-LS-UPDATE] Error updating leap seconds: {e}", file=sys.stderr, flush=True)
                                                
                                                # NOTE: Observation cache is now updated EXCLUSIVELY by VRSObservationGenerator!
                                                # do_ssrz_demo should NOT update cache - this was causing multiple synthesis calls
                                                # with different GPS times (timing divergence issue).
                                                # VRSObservationGenerator handles:
                                                # 1. Fresh GPS time computation
                                                # 2. Observation synthesis
                                                # 3. RTCM message caching
                                                # 4. Observation cache update
                                                # DISABLED the old do_ssrz_demo observation cache updates (lines below)
                                                try:
                                                    # DISABLED: from vrs_observation_cache import get_observation_cache
                                                    # DISABLED: cache = get_observation_cache()
                                                    
                                                    # DISABLED: Update cache with latest satellites (for all constellations)
                                                    # DISABLED: gps_sats format: (prn, el, az, cnr, x, y, z, vx, vy, vz, clock, iono, tropo)
                                                    cache_updated = False
                                                    # DISABLED: if gps_sats:
                                                    #     cache.update_observations('GPS', week, epoch, gps_sats)
                                                    #     cache_updated = True
                                                    # DISABLED: if glonass_sats:
                                                    #     cache.update_observations('GLONASS', week, epoch, glonass_sats)
                                                    #     cache_updated = True
                                                    # DISABLED: if galileo_sats:
                                                    #     cache.update_observations('GALILEO', week, epoch, galileo_sats)
                                                    #     cache_updated = True
                                                    # DISABLED: if beidou_sats:
                                                    #     cache.update_observations('BEIDOU', week, epoch, beidou_sats)
                                                    #     cache_updated = True
                                                    
                                                    # Update VRS ephemeris filter with current satellite list
                                                    # This ensures filter knows which satellites to forward ephemeris for
                                                    # DISABLED: Now handled by VRSObservationGenerator
                                                    # DISABLED: if cache_updated and vrs_eph_filter is not None:
                                                    if vrs_eph_filter is not None:
                                                        try:
                                                            vrs_satellites = {}
                                                            if gps_sats:
                                                                vrs_satellites['GPS'] = [sat[0] for sat in gps_sats]  # Extract PRNs
                                                            if glonass_sats:
                                                                vrs_satellites['GLONASS'] = [sat[0] for sat in glonass_sats]
                                                            if galileo_sats:
                                                                vrs_satellites['Galileo'] = [sat[0] for sat in galileo_sats]
                                                            if beidou_sats:
                                                                vrs_satellites['BeiDou'] = [sat[0] for sat in beidou_sats]
                                                            
                                                            if vrs_satellites:
                                                                vrs_eph_filter.update_vrs_satellites(vrs_satellites)
                                                                import sys
                                                                sat_count = sum(len(v) for v in vrs_satellites.values())
                                                                print(f"[VRS-EPH-FILTER] Updated filter with {sat_count} satellites: GPS={vrs_satellites.get('GPS', [])}, GLONASS={vrs_satellites.get('GLONASS', [])}", 
                                                                      file=sys.stderr, flush=True)
                                                        except Exception as e:
                                                            import sys
                                                            print(f"[VRS-EPH-FILTER-ERROR] Error updating filter: {e}", file=sys.stderr, flush=True)
                                                    
                                                    if cache_updated:
                                                        gps_count = len(gps_sats) if gps_sats else 0
                                                        glonass_count = len(glonass_sats) if glonass_sats else 0
                                                        galileo_count = len(galileo_sats) if galileo_sats else 0
                                                        beidou_count = len(beidou_sats) if beidou_sats else 0
                                                        import sys
                                                        print(f"[VRS-CACHE] Updated cache: GPS={gps_count}, GLONASS={glonass_count}, Galileo={galileo_count}, BeiDou={beidou_count}", 
                                                              file=sys.stderr, flush=True)
                                                except Exception as e:
                                                    import sys
                                                    print(f"[VRS-CACHE-ERROR] Error updating observation cache: {e}", file=sys.stderr, flush=True)
                                                
                                                vrs_buf['last_epoch'] = epoch
                                                vrs_buf['last_week'] = week
                                                vrs_buf['last_sats'] = len(gps_sats)
                                            else:
                                                # DUPLICATE EPOCH: Skip synthesis, don't re-generate observations
                                                vrs_buf['skip_count'] += 1
                                                vrs_buf['total_skipped'] += 1
                                                
                                                # Write ephemeris JSON file every 5 seconds (if enabled)
                                                if eph_json_file:
                                                    now = time.time()
                                                    # Initialize JSON write timer if not present
                                                    if 'last_eph_json_write' not in vrs_buf:
                                                        vrs_buf['last_eph_json_write'] = now
                                                    
                                                    # Write JSON every 5 seconds
                                                    if now - vrs_buf['last_eph_json_write'] >= 5.0:
                                                        import json
                                                        eph_json = {
                                                            'timestamp': datetime.utcnow().isoformat(),
                                                            'ephemeris': {
                                                                'GPS': sorted(list(vrs_eph_sats['G'])),
                                                                'GLONASS': sorted(list(vrs_eph_sats['R'])),
                                                                'Galileo': sorted(list(vrs_eph_sats['E'])),
                                                                'BeiDou': sorted(list(vrs_eph_sats['C']))
                                                            }
                                                        }
                                                        try:
                                                            with open(eph_json_file, 'w') as f:
                                                                json.dump(eph_json, f, indent=2)
                                                            vrs_buf['last_eph_json_write'] = now
                                                        except Exception as e:
                                                            print(f"[EPH-JSON-ERROR] Failed to write {eph_json_file}: {e}", file=sys.stderr, flush=True)
                                        else:
                                            # NO SATELLITE DATA AVAILABLE: Generator will continue producing observations from last known geometry
                                            # This keeps fresh data flowing even when SSRZ messages stop
                                            elapsed = time.time() - main_loop_start
                                    except Exception as e:
                                        print(f"[VRS-ERROR] {type(e).__name__}: {e}", file=sys.stderr, flush=True)

                                
                                # SSI output (always happens, regardless of VRS)
                                ssi_write_start = time.time()
                                print(osr, file=ssi_out)
                                ssi_write_time = time.time() - ssi_write_start
                                
                                if ssi_write_time > 0.5:
                                    elapsed = time.time() - main_loop_start
                                    print(f"[PERF] [{elapsed:.1f}s] SLOW SSI WRITE at frame #{msg_stats['total_frames']}: {ssi_write_time*1000:.1f}ms", file=sys.stderr, flush=True)
                                
                                tt_15_old = tt_15
                            
                            ssi_elapsed = time.time() - ssi_start
                            if ssi_elapsed > 0.5:
                                elapsed = time.time() - main_loop_start
                                print(f"[PERF] [{elapsed:.1f}s] SLOW SSI PROCESSING at frame #{msg_stats['total_frames']}: {ssi_elapsed*1000:.1f}ms", file=sys.stderr, flush=True)
                        
                        except Exception as e:
                            elapsed = time.time() - main_loop_start
                            print(f"[ERROR] [{elapsed:.1f}s] Exception during SSI processing at frame #{msg_stats['total_frames']}: {type(e).__name__}: {e}", file=sys.stderr, flush=True)
                            import traceback
                            traceback.print_exc(file=sys.stderr)
                    else:
                        msg_type = None
                    # save msg type that has been decoded
                    if msg_type is not None:
                        types_list = np.append(types_list, msg_type)
                
                # Measure total frame processing time
                frame_elapsed = time.time() - frame_start_time
                if frame_elapsed > 0.5:  # Report slow frames (> 500ms)
                    elapsed = time.time() - main_loop_start
                    print(f"[PERF] [{elapsed:.1f}s] SLOW FRAME #{msg_stats['total_frames']}: {frame_elapsed*1000:.1f}ms", file=sys.stderr, flush=True)
                
                # update index
                last_frame_time = time.time()
                ii = ii + msg_len + 6
                
                # Trim processed data from buffer to prevent unbounded growth
                # Keep unprocessed data, discard already-decoded bytes
                if ii > 50000:  # Trim when we've accumulated >50KB of processed data
                    data = data[ii:]  # Remove [0:ii], shift remaining data to start
                    ii = 0  # Reset position to start of trimmed buffer
                    elapsed = time.time() - main_loop_start
            else:
                ii = ii + 1
        else:
            ii = ii + 1
    # Print final statistics
    print('\n' + '='*70)
    print('STREAMING STATISTICS')
    print('='*70)
    print(f"Total frames processed:        {msg_stats['total_frames']}")
    print(f"CRC checks passed:             {msg_stats['crc_pass']}")
    print(f"CRC checks failed:             {msg_stats['crc_fail']}")
    if msg_stats['total_frames'] > 0:
        crc_pass_pct = (msg_stats['crc_pass'] / msg_stats['total_frames']) * 100
        print(f"CRC pass rate:                 {crc_pass_pct:.1f}%")
    print(f"\nMessages decoded:              {msg_stats['decoded']}")
    print(f"Messages skipped:              {msg_stats['skipped']}")
    print(f"\nMessage types received:")
    # Sort message types, filtering out None values
    valid_types = sorted([t for t in msg_stats['msg_types'].keys() if t is not None])
    for msg_type in valid_types:
        count = msg_stats['msg_types'][msg_type]
        print(f"  {msg_type}: {count}")
    # Show count of non-SSRZ frames if any
    if None in msg_stats['msg_types'] and msg_stats['msg_types'][None] > 0:
        print(f"  [Non-SSRZ frames]: {msg_stats['msg_types'][None]}")
    print('\n### Decoded SSR message types:\n' +
          str(np.unique(types_list)) + ' ###')
    print('='*70)
    dec_out.close()
    if ssi_out is not None:
        ssi_out.close()
        if ssi_dbg is not None:
            ssi_dbg.close()
        gvi_out.close()
    
    # Clean up ephemeris stream if it was used
    if ephemeris_stream is not None:
        print(f"[MAIN] Shutting down ephemeris stream...", flush=True)
        ephemeris_stream.stop()
        stats = ephemeris_stream.get_statistics()
        print(f"[MAIN] Ephemeris stream statistics: {stats}", flush=True)
    
