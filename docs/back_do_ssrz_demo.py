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
import ntrip_ephemeris_stream
from datetime import datetime, timedelta

# ============================================================================
# DEBUG/VERBOSITY FLAGS - Tune these to control output messages
# ============================================================================
DEBUG_NTRIP = False      # Set to True to show [NTRIP-RD] debug messages
DEBUG_EPHEMERIS = False  # Set to True to show [EPHEMERIS] loading messages
ELEVATION_DEBUG = True   # Elevation/azimuth debug flag

# =============================================================================
#           GPS Time Utilities
# =============================================================================
def utc_to_gps_time():
    """
    Convert current UTC time to GPS week and seconds of week.
    GPS epoch started Jan 6, 1980 at 00:00:00 UTC.
    Returns: (gps_week, gps_sow) where sow is seconds of week (0-604800)
    """
    gps_epoch = datetime(1980, 1, 6, 0, 0, 0)
    utc_now = datetime.utcnow()
    delta = utc_now - gps_epoch
    
    # Total seconds since GPS epoch
    total_seconds = delta.total_seconds()
    
    # GPS week: 604800 seconds per week (7 days * 86400 sec/day)
    gps_week = int(total_seconds // 604800)
    
    # Seconds of week (0-604800)
    gps_sow = total_seconds % 604800
    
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
        x = osr.x[ii][jj][0] if hasattr(osr, 'x') and ii < len(osr.x) and jj < len(osr.x[ii]) and len(osr.x[ii][jj]) > 0 else None
        y = osr.y[ii][jj][0] if hasattr(osr, 'y') and ii < len(osr.y) and jj < len(osr.y[ii]) and len(osr.y[ii][jj]) > 0 else None
        z = osr.z[ii][jj][0] if hasattr(osr, 'z') and ii < len(osr.z) and jj < len(osr.z[ii]) and len(osr.z[ii][jj]) > 0 else None
        vx = osr.vx[ii][jj][0] if hasattr(osr, 'vx') and ii < len(osr.vx) and jj < len(osr.vx[ii]) and len(osr.vx[ii][jj]) > 0 else None
        vy = osr.vy[ii][jj][0] if hasattr(osr, 'vy') and ii < len(osr.vy) and jj < len(osr.vy[ii]) and len(osr.vy[ii][jj]) > 0 else None
        vz = osr.vz[ii][jj][0] if hasattr(osr, 'vz') and ii < len(osr.vz) and jj < len(osr.vz[ii]) and len(osr.vz[ii][jj]) > 0 else None
        return x, y, z, vx, vy, vz
    except (IndexError, TypeError, AttributeError):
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
    """Create satellite observation tuple.
    
    Format: (prn, el, az, cnr, x, y, z, vx, vy, vz, clock_bias_m, iono_delay, tropo_delay)
    """
    has_coords = all(v is not None for v in [x, y, z, vx, vy, vz])
    if has_coords:
        return (prn, el_deg, az_deg, cnr, x, y, z, vx, vy, vz, clock_bias, iono, tropo)
    else:
        return (prn, el_deg, az_deg, cnr, None, None, None, None, None, None, 0.0, iono, tropo)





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


def _enu_from_ecef(dx: float, dy: float, dz: float, lat_deg: float, lon_deg: float):
    """Rotate ECEF delta vector into local ENU frame at (lat,lon)."""
    lat = np.radians(lat_deg)
    lon = np.radians(lon_deg)
    sin_lat = np.sin(lat)
    cos_lat = np.cos(lat)
    sin_lon = np.sin(lon)
    cos_lon = np.cos(lon)
    # Rotation matrix rows for ENU
    e = -sin_lon * dx + cos_lon * dy
    n = -sin_lat * cos_lon * dx - sin_lat * sin_lon * dy + cos_lat * dz
    u =  cos_lat * cos_lon * dx + cos_lat * sin_lon * dy + sin_lat * dz
    return e, n, u


def _el_az_from_positions(vrs_lat: float, vrs_lon: float, vrs_h: float, sat_x: float, sat_y: float, sat_z: float):
    """Compute elevation/azimuth (deg) from VRS geodetic and satellite ECEF."""
    rx, ry, rz = _geodetic_to_ecef(vrs_lat, vrs_lon, vrs_h)
    dx, dy, dz = sat_x - rx, sat_y - ry, sat_z - rz
    e, n, u = _enu_from_ecef(dx, dy, dz, vrs_lat, vrs_lon)
    # Azimuth from north, clockwise; elevation above horizon
    az = np.degrees(np.arctan2(e, n))
    if az < 0:
        az += 360.0
    el = np.degrees(np.arctan2(u, np.hypot(e, n)))
    return el, az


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
    if not ELEVATION_DEBUG:
        return
    
    if x is None or y is None or z is None:
        return
    
    try:
        rx, ry, rz = _geodetic_to_ecef(vrs_lat, vrs_lon, vrs_alt)
        dx, dy, dz = x - rx, y - ry, z - rz
        e, n, u = _enu_from_ecef(dx, dy, dz, vrs_lat, vrs_lon)
        rng = float(np.sqrt(dx * dx + dy * dy + dz * dz))
        comp_el, comp_az = _el_az_from_positions(vrs_lat, vrs_lon, vrs_alt, x, y, z)
        
        # Sanity check for coordinate scale (expect ~2.6e7 m magnitude)
        scale_ok = (abs(x) < 4e7 and abs(y) < 4e7 and abs(z) < 4e7)
        
        print(
            f"[ELEV-DEBUG] {gnss_name}{prn:02d} OSR el={el_deg:.1f}°,az={az_deg:.1f}° | "
            f"comp el={comp_el:.1f}°,az={comp_az:.1f}° | range={rng/1e6:.2f} Mm | "
            f"ENU=({e:.1f},{n:.1f},{u:.1f}) | scale_ok={scale_ok}"
        )
    except Exception:
        pass


def extract_satellites_from_osr(osr, vrs_lat, vrs_lon, vrs_alt):
    """Extract satellite data from OSR for VRS synthesis.
    
    Args:
        osr: OSR object containing satellite geometry and corrections
        vrs_lat, vrs_lon, vrs_alt: VRS receiver position
        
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
    
    if not (hasattr(osr, 'sats') and osr.sats):
        return gps_sats, glonass_sats, galileo_sats, beidou_sats, None
    
    gnss_names = ['GPS', 'GLONASS', 'Galileo', 'BeiDou', 'QZSS']
    
    try:
        for ii, sat_list in enumerate(osr.sats):
            if not sat_list:
                continue
            
            gnss_name = gnss_names[ii] if ii < len(gnss_names) else f"GNSS{ii}"
            
            for jj, sat_id in enumerate(sat_list):
                try:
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
                    
                    # Check if arrays are empty (failed ephemeris lookup)
                    if not el_sig_list or not az_sig_list or len(el_sig_list) == 0:
                        elaz_details[gnss_name] += 1
                        extract_errors['elaz'] += 1
                        continue
                    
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
                    
                    el_deg = float(np.rad2deg(el_sig_list[0]))
                    az_deg = float(np.rad2deg(az_sig_list[0]))
                    
                    # Estimate CNR from elevation (42-50 dB range for RTKLIB acceptance)
                    cnr = max(42, min(50, 42 + (el_deg / 90.0) * 8))
                    
                    # Extract satellite coordinates, velocities, delays, and clock
                    x, y, z, vx, vy, vz = extract_sat_coordinates(osr, ii, jj)
                    iono_delay, tropo_delay = extract_sat_delays(osr, ii, jj, el_deg)
                    clock_bias = extract_sat_clock(osr, ii, jj)
                    
                    # Elevation debugging
                    debug_satellite_elevation(gnss_name, prn, el_deg, az_deg, x, y, z, 
                                             vrs_lat, vrs_lon, vrs_alt)
                    
                    # Create satellite tuple
                    sat_tuple = create_sat_tuple(gnss_char, prn, el_deg, az_deg, cnr, 
                                                 x, y, z, vx, vy, vz, clock_bias, 
                                                 iono_delay, tropo_delay)
                    
                    # Add to appropriate constellation list
                    if gnss_char == 'G':
                        gps_sats.append(sat_tuple)
                        extract_debug.append(f"G{prn}")
                    elif gnss_char == 'R':
                        glonass_sats.append(sat_tuple)
                        extract_debug.append(f"R{prn}")
                    elif gnss_char == 'E':
                        galileo_sats.append(sat_tuple)
                        extract_debug.append(f"E{prn}")
                    elif gnss_char == 'C':
                        beidou_sats.append(sat_tuple)
                        extract_debug.append(f"C{prn}")
                        
                except (ValueError, IndexError, TypeError) as e:
                    extract_errors['other'] += 1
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
    
    return f" max={max_decode:.2f}ms avg={avg_decode:.2f}ms min={min_decode:.2f}ms"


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
              eph_debug:bool=False, eph_json_file:str=None):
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
    # Set default VRS constellation options if not provided
    if vrs_constellations is None:
        vrs_constellations = {
            'gps': True,      # Always enable GPS
            'glonass': False, # GLONASS disabled by default (can be enabled)
            'galileo': False  # Galileo disabled by default (can be enabled)
        }
    
    # Store VRS observation generator for access by observation synthesis code
    ssrz_demo._vrs_obs_generator = vrs_obs_generator
    if vrs_obs_generator:
        print(f"[SSRZ-INIT] VRS observation generator stored: {type(vrs_obs_generator).__name__}")
    else:
        print(f"[SSRZ-INIT] VRS observation generator is None!")
    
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
            # Start NTRIP ephemeris collection in background (MONITORING ONLY)
            try:
                stream = ntrip_ephemeris_stream.NTRIPEphemerisStream(nav_file, timeout=60)
                stream.start()
                ephemeris_stream = stream
                print(f"[MAIN] Ephemeris stream initialized (monitoring): {nav_file}", flush=True)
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
    # Description of the preamble
    preamble = b'\xd3'
    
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
        if ntrip_server is not None:
            try:
                if ntrip_server.rover_position_updated:
                    # Get the updated position
                    new_pos = ntrip_server.get_rover_position()
                    if new_pos and new_pos[0] is not None:
                        new_lat, new_lon, new_alt = new_pos
                        # Check if position actually changed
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
                        
                        # Reset the update flag
                        ntrip_server.set_rover_position_updated(False)
            except Exception as e:
                print(f"[ROVER-UPDATE] Error processing position update: {e}", file=sys.stderr, flush=True)
        
        # Check if we can process more messages
        # We need at least 3 bytes for header (preamble, reserved, length) before we can even determine frame size
        if ii + 3 > len(data):  # Need at least 3 bytes for header
            # Boundary condition hit - try to fetch more data from queue
            if data_queue is not None and not queue_exhausted:
                elapsed_before_queue = time.time()
                try:
                    import sys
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
                    break
                # Still waiting for data from reader thread
                time.sleep(0.01)
                continue
        
        # For streaming mode: get more data from queue if buffer is getting small (proactive fetch)
        if data_queue is not None and len(data) < 100000 and not queue_exhausted:
            elapsed_before_queue = time.time()
            try:
                import sys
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
        
        # Processing frame at current position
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
                if current_time - last_stats_report >= stats_interval:
                    # Calculate CRC error rate in ppm (parts per million)
                    crc_error_ppm = 0
                    if msg_stats['total_frames'] > 0:
                        crc_error_ppm = (msg_stats['crc_fail'] / msg_stats['total_frames']) * 1_000_000
                    
                    # Get current gridpoint count
                    msg_stats['gridpoints'] = ssrz_decoder.get_gridpoint_count()
                    
                    # Build statistics summary with gridpoints first
                    gp_summary = f"GP[{msg_stats['gridpoints']}]" if msg_stats['gridpoints'] > 0 else ""
                    
                    # Build metadata status indicator based on ZM012 availability
                    # Check if metadata message (ZM012) has been received by checking md_gr
                    metadata_status = "✓" if (dec_md is not None and dec_md.md_gr is not None) else "✗"
                    metadata_summary = f" Metadata:{metadata_status}"
                    
                    # Build LRM status indicator based on Low Rate Message reception
                    lrm_status = "✓" if rec_lrm else "✗"
                    lrm_summary = f" lrm:{lrm_status}"
                    
                    # Build message type summary
                    msg_type_summary = ""
                    # Get valid SSRZ message types (exclude None entries)
                    valid_types = sorted([t for t in msg_stats['msg_types'].keys() if t is not None])
                    for msg_type in valid_types:
                        count = msg_stats['msg_types'][msg_type]
                        msg_type_summary += f" {msg_type}[{count}]"
                    
                    # Print compact statistics with gridpoints, metadata status, and LRM status
                    # Also include ephemeris status (loaded, downloading, or failed)
                    eph_status = ""
                    if nav_file_loaded and nav_data is not None:
                        # Ephemeris is loaded - show cache statistics if available
                        cache_stats = nav_data.get_cache_stats() if hasattr(nav_data, 'get_cache_stats') else None
                        if cache_stats is not None and cache_stats['ratio'] > 0:
                            cache_pct = int(cache_stats['ratio'] * 100)
                            eph_status = f" eph:✓ cache:{cache_pct}%"
                        else:
                            eph_status = " eph:✓"
                    elif brdc_download_state is not None:
                        # Check download state
                        if brdc_download_state['done']:
                            # Download finished but not loaded (failed or not needed)
                            if not nav_file_loaded:
                                eph_status = " eph:✗"
                        else:
                            # Still downloading
                            att = brdc_download_state.get('attempt', 0)
                            max_att = brdc_download_state.get('max_attempts', 5)
                            if att > 0:  # Only show attempt counter if actually attempting
                                eph_status = f" eph:{att}/{max_att}"
                            elif nav_file is None:
                                # No file to load
                                pass
                            else:
                                # Waiting for file to become available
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
                    last_stats_report = current_time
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
                    import sys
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
                # update decoded metadata
                dec_md = read_msg.metadata
                # update decoded corrections
                dec_corr = read_msg.corrections
                # extract the decoded message
                dec_msg = read_msg.dec_msg
                if dec_msg is not None:
                    msg_stats['decoded'] += 1
                    # update decoded metadata
                    dec_md = read_msg.metadata
                    # update decoded corrections
                    dec_corr = read_msg.corrections
                    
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
                    import sys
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
                            
                            if ((nav_file is not None) and
                                (dec_corr is not None) and
                                (np.any(dec_corr.hr)) and
                               (dec_only != 1)):
                                
                                p_ssi = True  # Process SSI flag
                                p_ssi = check_print_ssi_after_msg(
                                    dec_msg, print_ssi_after_msg
                                )
                                
                                if (not rec_lrm):
                                    p_ssi = False
                                    break
                                if week_start > 0 and week_end > 0:
                                    dt_start = trafo.diff_time_s(week_start,
                                                                 sow_start,
                                                                 week, epoch)
                                    dt_end = trafo.diff_time_s(week_end,
                                                               sow_end,
                                                               week, epoch)
                                    if dt_start < 0:
                                        p_ssi = False
                                    if dt_end > 0:
                                        p_ssi = False
                                        break
                                if p_ssi:
                                    ssr2osr_start = time.time()
                                    
                                    # Debug: Show OSR input with DETAILED GNSS system inspection
                                    elapsed = time.time() - main_loop_start
                                    
                                    # Count available satellites by GNSS system from corrections
                                    gnss_sats = {'G': [], 'R': [], 'E': [], 'C': [], 'J': []}
                                    corr_details = []
                                    
                                    if ssr.corrections is not None and len(ssr.corrections) > 0:
                                        latest_corr = ssr.corrections[-1]
                                        
                                        corr_details.append(f"type={type(latest_corr).__name__}")
                                        
                                        # Check what correction data is present
                                        corr_types_present = []
                                        for attr in ['orb', 'clk', 'clk_hr', 'cbias', 'pbias', 'gsi', 'rsi', 'gri', 'grt', 'rt']:
                                            if hasattr(latest_corr, attr):
                                                val = getattr(latest_corr, attr)
                                                if val is not None:
                                                    if isinstance(val, dict):
                                                        corr_types_present.append(f"{attr}(dict[{len(val)}])")
                                                    elif isinstance(val, (list, tuple)):
                                                        corr_types_present.append(f"{attr}(list[{len(val)}])")
                                                    else:
                                                        corr_types_present.append(attr)
                                        
                                        if corr_types_present:
                                            corr_details.append(f"corrections=[{','.join(corr_types_present[:5])}]")
                                        
                                        # DETAILED: Check EVERY attribute for satellite info
                                        sat_attr_sources = []
                                        all_attrs = [a for a in dir(latest_corr) if not a.startswith('_')]
                                        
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
                                    
                                    print(f"[OSR-IN] [{elapsed:.1f}s] Epoch 2402/{epoch:.0f}s | GNSS: {sat_info} | Corr: {' | '.join(corr_details)}", file=sys.stderr, flush=True)
                                    
                                    # Show ephemeris age for NTRIP streams (once per 10 epochs to avoid spam)
                                    if ephemeris_stream and hasattr(ephemeris_stream, 'get_statistics'):
                                        if not hasattr(ssrz_demo, '_eph_age_counter'):
                                            ssrz_demo._eph_age_counter = 0
                                        ssrz_demo._eph_age_counter += 1
                                        if ssrz_demo._eph_age_counter % 10 == 1:
                                            stats = ephemeris_stream.get_statistics()
                                            total_frames = stats.get('total_frames', 0)
                                            age_info = []
                                            for const in ['GPS', 'GLONASS', 'Galileo', 'BeiDou']:
                                                count = stats['satellites'].get(const, 0)
                                                if count > 0:
                                                    age_info.append(f"{const}:{count}sats")
                                            if age_info and total_frames > 0:
                                                print(f"[EPH-STATUS] Frames received: {total_frames}, Available: {', '.join(age_info)}", file=sys.stderr, flush=True)
                                    
                                    # DEBUG: Log satellites that will be requested from ephemeris
                                    if ssr.corrections is not None and len(ssr.corrections) > 0:
                                        latest_corr = ssr.corrections[-1]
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
                                    if ssr.corrections is not None and len(ssr.corrections) > 0:
                                        latest_corr = ssr.corrections[-1]
                                        if hasattr(latest_corr, 'gri') and latest_corr.gri:
                                            try:
                                                gri_data = latest_corr.gri
                                                print(f"[GRI-DEBUG] GRI data type: {type(gri_data)}", file=sys.stderr, flush=True)
                                                
                                                if isinstance(gri_data, list) and len(gri_data) > 0:
                                                    gri_obj = gri_data[0]
                                                    print(f"[GRI-DEBUG] GRI[0] type: {type(gri_obj)}", file=sys.stderr, flush=True)
                                                    
                                                    # Show all attributes of GRI object
                                                    gri_attrs = [a for a in dir(gri_obj) if not a.startswith('_')]
                                                    print(f"[GRI-DEBUG] GRI attributes: {', '.join(gri_attrs[:20])}", file=sys.stderr, flush=True)
                                                    
                                                    # Check for grid-related attributes
                                                    for attr in ['grid', 'lat', 'lon', 'vtec', 'values', 'points', 'shape']:
                                                        if hasattr(gri_obj, attr):
                                                            val = getattr(gri_obj, attr)
                                                            if val is not None:
                                                                if hasattr(val, 'shape'):
                                                                    print(f"[GRI-DEBUG] gri.{attr}.shape = {val.shape}", file=sys.stderr, flush=True)
                                                                elif isinstance(val, (list, tuple)):
                                                                    print(f"[GRI-DEBUG] gri.{attr} = list[{len(val)}]", file=sys.stderr, flush=True)
                                                                elif isinstance(val, dict):
                                                                    print(f"[GRI-DEBUG] gri.{attr} = dict[{len(val)}] keys={list(val.keys())[:5]}", file=sys.stderr, flush=True)
                                                                else:
                                                                    print(f"[GRI-DEBUG] gri.{attr} = {type(val).__name__}", file=sys.stderr, flush=True)
                                                elif isinstance(gri_data, dict):
                                                    print(f"[GRI-DEBUG] GRI dict keys: {list(gri_data.keys())}", file=sys.stderr, flush=True)
                                                    for key, val in list(gri_data.items())[:3]:
                                                        if hasattr(val, 'shape'):
                                                            print(f"[GRI-DEBUG] gri[{key}].shape = {val.shape}", file=sys.stderr, flush=True)
                                            except Exception as e:
                                                print(f"[GRI-DEBUG] Error inspecting GRI: {e}", file=sys.stderr, flush=True)
                                    
                                    osr = ssrz_ssr2osr.ssr2osr(
                                        ssr.corrections[-1], dec_md, week,
                                        epoch, nav_data, receiver,
                                        gvi_out, ssi_dbg, do_not_use_gnss,
                                        csv_out, do_sed, zero_tide
                                    )
                                    
                                    # DETAILED: Show what's in OSR object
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
                                        gnss_names_short = ['GPS', 'GLONASS', 'Galileo', 'BeiDou', 'QZSS']
                                        valid_geom_count = 0
                                        if hasattr(osr, 'el') and hasattr(osr, 'az'):
                                            for idx in range(len(osr.sats)):
                                                if idx < len(osr.el) and idx < len(osr.az):
                                                    for jj in range(len(osr.el[idx])):
                                                        if osr.el[idx][jj] and len(osr.el[idx][jj]) > 0:
                                                            valid_geom_count += 1
                                        
                                        gnss_breakdown = " | ".join([f"{k}({len(v)}):{v[:3]}" for k,v in osr_gnss.items() if len(v) > 0])
                                        if gnss_breakdown:
                                            osr_details.append(f"sats={total_sats_count} (geom={valid_geom_count}): {gnss_breakdown}")
                                        else:
                                            osr_details.append(f"sats={total_sats_count} (geom={valid_geom_count}):empty_breakdown")
                                    else:
                                        osr_details.append(f"sats=NONE")
                                    
                                    print(f"[OSR-CREATE] OSR: {' | '.join(osr_details)}", file=sys.stderr, flush=True)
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
                                
                                # Virtual Reference Station (VRS) Observation Synthesis
                                if enable_vrs and vrs_correction_provider is not None and vrs_server is not None:
                                    try:
                                        # Feed latest corrections to VRS provider
                                        try:
                                            if rtcm_corrections:  # Check if populated
                                                timestamp = datetime.utcnow()
                                                vrs_correction_provider.update_corrections(1057, rtcm_corrections, timestamp)
                                        except (NameError, UnboundLocalError):
                                            pass
                                        
                                        # Initialize synthesizer once (if not already done)
                                        if not hasattr(ssrz_demo, '_vrs_obs_synth'):
                                            from vrs_observations import VRSObservationSynthesizer
                                            
                                            # Extract leap seconds from ZM024 if available
                                            leap_seconds = None
                                            if ssr.corrections and len(ssr.corrections) > 0:
                                                latest_corr = ssr.corrections[-1]
                                                if hasattr(latest_corr, 'zm024'):
                                                    try:
                                                        zm024_obj = latest_corr.zm024
                                                        if isinstance(zm024_obj, dict) and 'G' in zm024_obj:
                                                            ls_val = zm024_obj['G']
                                                            # Handle both scalar and array values
                                                            if hasattr(ls_val, '__len__') and len(ls_val) > 0:
                                                                leap_seconds = int(ls_val[0])
                                                            else:
                                                                leap_seconds = int(ls_val)
                                                            print(f"[VRS-INIT] Using ZM024 leap seconds: {leap_seconds}", 
                                                                  file=sys.stderr, flush=True)
                                                    except Exception as e:
                                                        print(f"[VRS-INIT] Warning: Failed to extract ZM024: {e}", 
                                                              file=sys.stderr, flush=True)
                                            
                                            ssrz_demo._vrs_obs_synth = VRSObservationSynthesizer(
                                                vrs_correction_provider.vrs_lat,
                                                vrs_correction_provider.vrs_lon,
                                                vrs_correction_provider.vrs_alt,
                                                leap_seconds=leap_seconds,
                                                use_mt1004=(not vrs_mt1002_en)  # MT1002_EN=True → use_mt1004=False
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
                                        
                                        # Check if osr has satellites
                                        has_osr_sats = hasattr(osr, 'sats') and len(osr.sats) > 0
                                        if not has_osr_sats:
                                            # OSR doesn't have satellites - extract from nav_data instead
                                            # This is the fallback path for populating the VRS generator
                                            try:
                                                gps_satellites_in_view = []
                                                glonass_satellites_in_view = []
                                                galileo_satellites_in_view = []
                                                
                                                # Extract satellites from navigation data (if available)
                                                if nav_data:
                                                    # GPS satellites from ephemeris
                                                    if vrs_constellations.get('gps', True):
                                                        for sat_id in range(1, 33):  # GPS PRN 1-32
                                                            if f'G{sat_id:02d}' in nav_data.eph['G']:
                                                                elev = 30 + (sat_id % 30)
                                                                azim = (sat_id * 30) % 360
                                                                cnr = 45 - (sat_id % 10)
                                                                # Format: (sat_id, elev, az, cnr, x, y, z, vx, vy, vz, clock_offset, iono_delay, tropo_delay)
                                                                gps_satellites_in_view.append((sat_id, elev, azim, cnr, None, None, None, None, None, None, 0.0, np.nan, np.nan))
                                                    
                                                    # GLONASS satellites from ephemeris
                                                    if vrs_constellations.get('glonass', False):
                                                        for sat_id in range(1, 28):  # GLONASS SLOT 1-27
                                                            if f'R{sat_id:02d}' in nav_data.eph['R']:
                                                                elev = 25 + (sat_id % 25)
                                                                azim = (sat_id * 25) % 360
                                                                cnr = 44 - (sat_id % 10)
                                                                # Format: (sat_id, elev, az, cnr, x, y, z, vx, vy, vz, clock_offset, iono_delay, tropo_delay)
                                                                glonass_satellites_in_view.append((sat_id, elev, azim, cnr, None, None, None, None, None, None, 0.0, np.nan, np.nan))
                                                    
                                                    # Galileo satellites from ephemeris
                                                    if vrs_constellations.get('galileo', False):
                                                        for sat_id in range(1, 37):  # Galileo SV 1-36
                                                            if f'E{sat_id:02d}' in nav_data.eph['E']:
                                                                elev = 28 + (sat_id % 28)
                                                                azim = (sat_id * 28) % 360
                                                                cnr = 43 - (sat_id % 10)
                                                                # Format: (sat_id, elev, az, cnr, x, y, z, vx, vy, vz, clock_offset, iono_delay, tropo_delay)
                                                                galileo_satellites_in_view.append((sat_id, elev, azim, cnr, None, None, None, None, None, None, 0.0, np.nan, np.nan))
                                                    
                                                    # Update generator with satellites from nav_data
                                                    if hasattr(ssrz_demo, '_vrs_obs_generator') and ssrz_demo._vrs_obs_generator:
                                                        gen = ssrz_demo._vrs_obs_generator
                                                        if gps_satellites_in_view:
                                                            gen.update_satellite_geometry('GPS', gps_satellites_in_view)
                                                        if glonass_satellites_in_view:
                                                            gen.update_satellite_geometry('GLONASS', glonass_satellites_in_view)
                                                        if galileo_satellites_in_view:
                                                            gen.update_satellite_geometry('Galileo', galileo_satellites_in_view)
                                            except Exception as e:
                                                pass  # Silent fallback
                                        
                                        # Generate synthetic observations from satellite list (when available)
                                        # Extract satellites directly from OSR computed geometry
                                        
                                        # DEBUG: Show OSR satellite content before extraction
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
                                        gps_sats, glonass_sats, galileo_sats, beidou_sats, extract_summary = \
                                            extract_satellites_from_osr(
                                                osr,
                                                vrs_correction_provider.vrs_lat,
                                                vrs_correction_provider.vrs_lon,
                                                vrs_correction_provider.vrs_alt
                                            )
                                        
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
                                        
                                        # Synthesis code: runs regardless of whether extraction succeeded
                                        if gps_sats or glonass_sats or galileo_sats:
                                            # Initialize VRS observation synthesizer once
                                            if not hasattr(ssrz_demo, '_vrs_obs_synth'):
                                                from vrs_observations import VRSObservationSynthesizer
                                                
                                                # Extract leap seconds from ZM024 if available
                                                leap_seconds = None
                                                if ssr.corrections and len(ssr.corrections) > 0:
                                                    latest_corr = ssr.corrections[-1]
                                                    if hasattr(latest_corr, 'zm024'):
                                                        try:
                                                            zm024_obj = latest_corr.zm024
                                                            if isinstance(zm024_obj, dict) and 'G' in zm024_obj:
                                                                ls_val = zm024_obj['G']
                                                                # Handle both scalar and array values
                                                                if hasattr(ls_val, '__len__') and len(ls_val) > 0:
                                                                    leap_seconds = int(ls_val[0])
                                                                else:
                                                                    leap_seconds = int(ls_val)
                                                                print(f"[VRS-INIT] Using ZM024 leap seconds: {leap_seconds}", 
                                                                      file=sys.stderr, flush=True)
                                                        except Exception as e:
                                                            print(f"[VRS-INIT] Warning: Failed to extract ZM024: {e}", 
                                                                  file=sys.stderr, flush=True)
                                                
                                                ssrz_demo._vrs_obs_synth = VRSObservationSynthesizer(
                                                    vrs_correction_provider.vrs_lat,
                                                    vrs_correction_provider.vrs_lon,
                                                    vrs_correction_provider.vrs_alt,
                                                    leap_seconds=leap_seconds,
                                                    use_mt1004=(not vrs_mt1002_en)  # MT1002_EN=True → use_mt1004=False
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
                                                
                                                # Extract satellites for the observation generator
                                                # Note: gps_sats, glonass_sats, galileo_sats are already (sat_id, elev, azim, cnr) tuples from OSR
                                                gps_satellites_in_view = gps_sats
                                                glonass_satellites_in_view = glonass_sats
                                                galileo_satellites_in_view = galileo_sats
                                                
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
                                                # Update observation generator with latest satellite geometry
                                                # This decouples observation generation from message decoding frequency
                                                # The generator will produce observations at fixed 10 Hz rate
                                                if hasattr(ssrz_demo, '_vrs_obs_generator') and ssrz_demo._vrs_obs_generator:
                                                    gen = ssrz_demo._vrs_obs_generator
                                                    if gps_satellites_in_view:
                                                        gen.update_satellite_geometry('GPS', gps_satellites_in_view)
                                                    if glonass_satellites_in_view:
                                                        gen.update_satellite_geometry('GLONASS', glonass_satellites_in_view)
                                                    if galileo_satellites_in_view:
                                                        gen.update_satellite_geometry('Galileo', galileo_satellites_in_view)
                                                
                                                # Update VRS synthesizer leap seconds from ZM024 if new corrections arrived
                                                if hasattr(ssrz_demo, '_vrs_obs_synth'):
                                                    try:
                                                        synth = ssrz_demo._vrs_obs_synth
                                                        if ssr.corrections and len(ssr.corrections) > 0:
                                                            latest_corr = ssr.corrections[-1]
                                                            synth.update_leap_seconds_from_corrections(latest_corr)
                                                    except Exception as e:
                                                        import sys
                                                        print(f"[VRS-LS-UPDATE] Error updating leap seconds: {e}", file=sys.stderr, flush=True)
                                                
                                                # UPDATE OBSERVATION CACHE for VRS server
                                                # The VRS NTRIP server queries this cache to get fresh observations
                                                try:
                                                    from vrs_observation_cache import get_observation_cache
                                                    cache = get_observation_cache()
                                                    
                                                    # Update cache with latest satellites (for all constellations)
                                                    # gps_sats format: (prn, el, az, cnr, x, y, z, vx, vy, vz, clock, iono, tropo)
                                                    cache_updated = False
                                                    if gps_sats:
                                                        cache.update_observations('GPS', week, epoch, gps_sats)
                                                        cache_updated = True
                                                    if glonass_sats:
                                                        cache.update_observations('GLONASS', week, epoch, glonass_sats)
                                                        cache_updated = True
                                                    if galileo_sats:
                                                        cache.update_observations('GALILEO', week, epoch, galileo_sats)
                                                        cache_updated = True
                                                    if beidou_sats:
                                                        cache.update_observations('BEIDOU', week, epoch, beidou_sats)
                                                        cache_updated = True
                                                    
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
    
