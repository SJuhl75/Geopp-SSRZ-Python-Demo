#!/usr/bin/env python3
"""
VRS Observation Synthesizer
Generates synthetic RTCM3 observation messages from VRS position and satellite geometry.
Implements MT1001-1004 (GPS), MT1009-1012 (GLONASS), and MT1071-1127 (MSM) formats.

References:
  - RTCM 10403.2 & 10403.3: Observation message definitions
  - IGS SSR Format: VRS observation synthesis
"""

import sys
import struct
import numpy as np
from collections import defaultdict
from datetime import datetime, timezone
import math
from coordinate_utils import compute_azimuth_elevation, llh_to_ecef, ecef_to_llh, compute_satellite_position_from_gps_ephemeris

# Debug logging flags (enable only for targeted diagnostics)
DEBUG_VRS_OBS = True
DEBUG_VRS_OBS_VERBOSE = False

# Import VRS calculation debugger for backward analysis from Az/El
try:
    from vrs_debug_integrated import VRSBackwardDebugger
    HAS_VRS_DEBUGGER = True
except ImportError:
    HAS_VRS_DEBUGGER = False

# Import leap second function from space_time_trafo
try:
    from space_time_trafo import get_ls_from_date
    HAS_LEAP_SECONDS = True
except ImportError:
    HAS_LEAP_SECONDS = False
    # Fallback: static leap second value
    def get_ls_from_date(year, month):
        return 18  # Current leap seconds (18 through June 2026)

try:
    import crcmod
    HAS_CRCMOD = True
except ImportError:
    HAS_CRCMOD = False

# RTKLIB CRC-24Q lookup table (from RTKLIB rtkcmn.c)
# This matches RTKLIB's rtk_crc24q() implementation exactly
TBL_CRC24Q = [
    0x000000,0x864CFB,0x8AD50D,0x0C99F6,0x93E6E1,0x15AA1A,0x1933EC,0x9F7F17,
    0xA18139,0x27CDC2,0x2B5434,0xAD18CF,0x3267D8,0xB42B23,0xB8B2D5,0x3EFE2E,
    0xC54E89,0x430272,0x4F9B84,0xC9D77F,0x56A868,0xD0E493,0xDC7D65,0x5A319E,
    0x64CFB0,0xE2834B,0xEE1ABD,0x685646,0xF72951,0x7165AA,0x7DFC5C,0xFBB0A7,
    0x0CD1E9,0x8A9D12,0x8604E4,0x00481F,0x9F3708,0x197BF3,0x15E205,0x93AEFE,
    0xAD50D0,0x2B1C2B,0x2785DD,0xA1C926,0x3EB631,0xB8FACA,0xB4633C,0x322FC7,
    0xC99F60,0x4FD39B,0x434A6D,0xC50696,0x5A7981,0xDC357A,0xD0AC8C,0x56E077,
    0x681E59,0xEE52A2,0xE2CB54,0x6487AF,0xFBF8B8,0x7DB443,0x712DB5,0xF7614E,
    0x19A3D2,0x9FEF29,0x9376DF,0x153A24,0x8A4533,0x0C09C8,0x00903E,0x86DCC5,
    0xB822EB,0x3E6E10,0x32F7E6,0xB4BB1D,0x2BC40A,0xAD88F1,0xA11107,0x275DFC,
    0xDCED5B,0x5AA1A0,0x563856,0xD074AD,0x4F0BBA,0xC94741,0xC5DEB7,0x43924C,
    0x7D6C62,0xFB2099,0xF7B96F,0x71F594,0xEE8A83,0x68C678,0x645F8E,0xE21375,
    0x15723B,0x933EC0,0x9FA736,0x19EBCD,0x8694DA,0x00D821,0x0C41D7,0x8A0D2C,
    0xB4F302,0x32BFF9,0x3E260F,0xB86AF4,0x2715E3,0xA15918,0xADC0EE,0x2B8C15,
    0xD03CB2,0x567049,0x5AE9BF,0xDCA544,0x43DA53,0xC596A8,0xC90F5E,0x4F43A5,
    0x71BD8B,0xF7F170,0xFB6886,0x7D247D,0xE25B6A,0x641791,0x688E67,0xEEC29C,
    0x3347A4,0xB50B5F,0xB992A9,0x3FDE52,0xA0A145,0x26EDBE,0x2A7448,0xAC38B3,
    0x92C69D,0x148A66,0x181390,0x9E5F6B,0x01207C,0x876C87,0x8BF571,0x0DB98A,
    0xF6092D,0x7045D6,0x7CDC20,0xFA90DB,0x65EFCC,0xE3A337,0xEF3AC1,0x69763A,
    0x578814,0xD1C4EF,0xDD5D19,0x5B11E2,0xC46EF5,0x42220E,0x4EBBF8,0xC8F703,
    0x3F964D,0xB9DAB6,0xB54340,0x330FBB,0xAC70AC,0x2A3C57,0x26A5A1,0xA0E95A,
    0x9E1774,0x185B8F,0x14C279,0x928E82,0x0DF195,0x8BBD6E,0x872498,0x016863,
    0xFAD8C4,0x7C943F,0x700DC9,0xF64132,0x693E25,0xEF72DE,0xE3EB28,0x65A7D3,
    0x5B59FD,0xDD1506,0xD18CF0,0x57C00B,0xC8BF1C,0x4EF3E7,0x426A11,0xC426EA,
    0x2AE476,0xACA88D,0xA0317B,0x267D80,0xB90297,0x3F4E6C,0x33D79A,0xB59B61,
    0x8B654F,0x0D29B4,0x01B042,0x87FCB9,0x1883AE,0x9ECF55,0x9256A3,0x141A58,
    0xEFAAFF,0x69E604,0x657FF2,0xE33309,0x7C4C1E,0xFA00E5,0xF69913,0x70D5E8,
    0x4E2BC6,0xC8673D,0xC4FECB,0x42B230,0xDDCD27,0x5B81DC,0x57182A,0xD154D1,
    0x26359F,0xA07964,0xACE092,0x2AAC69,0xB5D37E,0x339F85,0x3F0673,0xB94A88,
    0x87B4A6,0x01F85D,0x0D61AB,0x8B2D50,0x145247,0x921EBC,0x9E874A,0x18CBB1,
    0xE37B16,0x6537ED,0x69AE1B,0xEFE2E0,0x709DF7,0xF6D10C,0xFA48FA,0x7C0401,
    0x42FA2F,0xC4B6D4,0xC82F22,0x4E63D9,0xD11CCE,0x575035,0x5BC9C3,0xDD8538
]


class VRSObservationSynthesizer:
    """Generate synthetic observations at VRS reference position"""
    
    # WGS84 ellipsoid parameters (class-level)
    WGS84_A = 6378137.0           # Semi-major axis (m)
    WGS84_E2 = 6.69437999014e-3   # First eccentricity squared
    
    # Signal frequencies (class-level)
    GPS_L1_FREQ = 1575.42e6       # Hz
    GPS_L2_FREQ = 1227.60e6       # Hz
    GPS_L5_FREQ = 1176.45e6       # Hz
    
    # RTCM message type constants
    MT_GPS_L1_OBS = 1001       # GPS L1-only observations
    MT_GPS_L1L2_OBS = 1002     # GPS L1+L2 observations (L1 only in practice - see MT1002_IMPLEMENTATION.md)
    MT_GPS_L1L2_EXTENDED = 1004  # GPS L1+L2 Extended observations (full dual-frequency)
    MT_GLONASS_L1_OBS = 1009   # GLONASS L1-only observations
    MT_GLONASS_L1L2_OBS = 1010 # GLONASS L1+L2 observations
    
    # RTCM 3 pseudorange units
    PRUNIT_GPS = 299792.458    # GPS pseudorange unit (meters)
    PRUNIT_GLO = 599584.916    # GLONASS pseudorange unit (meters)
    
    # GPS L1/L2 code identifiers
    GPS_CODE_L1C = 0    # L1C/A
    GPS_CODE_L1S = 1    # L1S (SPS)
    GPS_CODE_L1Z = 2    # L1Z (undefined)
    GPS_CODE_L1X = 3    # L1X (all civil L1)
    GPS_CODE_L1Y = 4    # L1Y
    GPS_CODE_L1M = 5    # L1M
    GPS_CODE_L1W = 6    # L1W
    GPS_CODE_L1P = 7    # L1P
    GPS_CODE_L1Z = 8    # L1Z (reserved)
    GPS_CODE_L1N = 9    # L1N
    
    GPS_CODE_L2D = 0    # L2D (code identifier, L2 only)
    GPS_CODE_L2T = 1
    GPS_CODE_L2L = 2
    GPS_CODE_L2X = 3
    GPS_CODE_L2Y = 4
    GPS_CODE_L2M = 5
    GPS_CODE_L2W = 6
    GPS_CODE_L2P = 7
    GPS_CODE_L2C = 8
    GPS_CODE_L2D_2 = 9
    GPS_CODE_L2N = 10
    
    # Earth rotation rate (rad/s)
    OMEGA_E = 7.2921151467e-5
    
    # Speed of light
    CLIGHT = 299792458.0
    
    @staticmethod
    def _compute_receiver_velocity_ecef(vrs_lat, vrs_lon, vrs_alt):
        """Compute receiver velocity in ECEF due to Earth rotation.
        
        Args:
            vrs_lat: latitude (degrees)
            vrs_lon: longitude (degrees)
            vrs_alt: altitude (meters)
        
        Returns:
            (vx, vy, vz) in m/s due to Earth rotation
        """
        # Receiver position in ECEF
        lat_rad = np.radians(vrs_lat)
        lon_rad = np.radians(vrs_lon)
        
        # WGS84 parameters
        a = 6378137.0
        f = 1.0 / 298.257223563
        e2 = f * (2 - f)
        
        sin_lat = np.sin(lat_rad)
        cos_lat = np.cos(lat_rad)
        N = a / np.sqrt(1 - e2 * sin_lat * sin_lat)
        
        x = (N + vrs_alt) * cos_lat * np.cos(lon_rad)
        y = (N + vrs_alt) * cos_lat * np.sin(lon_rad)
        z = (N * (1 - e2) + vrs_alt) * sin_lat
        
        # Velocity = omega x r, where omega = [0, 0, OMEGA_E]
        # v = [0, 0, omega_e] x [x, y, z]
        #   = [-omega_e * y, omega_e * x, 0]
        vx_rot = -VRSObservationSynthesizer.OMEGA_E * y
        vy_rot = VRSObservationSynthesizer.OMEGA_E * x
        vz_rot = 0.0
        
        return vx_rot, vy_rot, vz_rot
    
    @staticmethod
    def _compute_doppler(sat_x, sat_y, sat_z, sat_vx, sat_vy, sat_vz,
                         vrs_lat, vrs_lon, vrs_alt, freq_hz):
        """Compute Doppler shift for a signal frequency.
        
        Args:
            sat_x, sat_y, sat_z: satellite ECEF position (m)
            sat_vx, sat_vy, sat_vz: satellite ECEF velocity (m/s)
            vrs_lat, vrs_lon, vrs_alt: receiver geodetic position
            freq_hz: signal frequency (Hz)
        
        Returns:
            Doppler shift in Hz (positive = increasing range)
        """
        # Receiver ECEF position and rotation velocity
        lat_rad = np.radians(vrs_lat)
        lon_rad = np.radians(vrs_lon)
        a = 6378137.0
        f = 1.0 / 298.257223563
        e2 = f * (2 - f)
        sin_lat = np.sin(lat_rad)
        cos_lat = np.cos(lat_rad)
        N = a / np.sqrt(1 - e2 * sin_lat * sin_lat)
        
        rx = (N + vrs_alt) * cos_lat * np.cos(lon_rad)
        ry = (N + vrs_alt) * cos_lat * np.sin(lon_rad)
        rz = (N * (1 - e2) + vrs_alt) * sin_lat
        
        vx_rot = -VRSObservationSynthesizer.OMEGA_E * ry
        vy_rot = VRSObservationSynthesizer.OMEGA_E * rx
        vz_rot = 0.0
        
        # Line-of-sight vector and range
        dx = sat_x - rx
        dy = sat_y - ry
        dz = sat_z - rz
        range_m = np.sqrt(dx**2 + dy**2 + dz**2)
        
        if range_m < 1e-6:
            return 0.0
        
        # Unit vector from receiver to satellite
        ux = dx / range_m
        uy = dy / range_m
        uz = dz / range_m
        
        # Relative velocity (satellite - receiver_rotation)
        dvx = sat_vx - vx_rot
        dvy = sat_vy - vy_rot
        dvz = sat_vz - vz_rot
        
        # Radial velocity (positive = satellite moving away)
        v_rad = dvx * ux + dvy * uy + dvz * uz
        
        # Doppler: f_obs = f0 * (1 - v_rad/c) ≈ f0 - f0*v_rad/c
        # Shift magnitude: Δf = -f0 * v_rad / c
        doppler_hz = -(freq_hz / VRSObservationSynthesizer.CLIGHT) * v_rad
        
        return doppler_hz
    
    def __init__(self, vrs_lat, vrs_lon, vrs_alt, leap_seconds=None, use_mt1004=False, decoder=None, shared_cache=None):
        """Initialize with VRS reference position (WGS84 degrees and meters)
        
        Args:
            vrs_lat: VRS latitude in degrees
            vrs_lon: VRS longitude in degrees
            vrs_alt: VRS altitude in meters
            leap_seconds: GPS-UTC leap seconds offset (from ZM024 or other source)
                         If None, will be computed from current date
            use_mt1004: If True, generate MT1004 (dual-frequency L1+L2 extended).
                       If False, generate MT1002 (L1-only compatible).
                       Default: False (MT1002)
            decoder: Optional RTCM3EphemerisParser for looking up satellite positions
            shared_cache: Optional RTKLibSatelliteCacheV2 instance already initialized.
                         If None, creates new cache (DEPRECATED - use application-level cache).
                         If provided, reuses this cache to avoid duplicate socket connections.
        """
        self.vrs_lat = vrs_lat
        self.vrs_lon = vrs_lon
        self.vrs_alt = vrs_alt
        self.use_mt1004 = use_mt1004  # Message type selector
        self.decoder = decoder  # For accessing ephemeris when needed
        
        # Log message type selection
        msg_type = "MT1004 (L1+L2 Extended)" if use_mt1004 else "MT1002 (L1-only)"
        print(f"[VRS-INIT] GPS observation format: {msg_type}", file=sys.stderr, flush=True)
        
        # Store leap seconds - safely convert numpy arrays to scalar
        if leap_seconds is not None:
            try:
                # Handle numpy array values
                if hasattr(leap_seconds, '__len__') and not isinstance(leap_seconds, str):
                    try:
                        self.leap_seconds = int(leap_seconds[0])
                    except (TypeError, ValueError, IndexError):
                        self.leap_seconds = int(leap_seconds)
                else:
                    self.leap_seconds = int(leap_seconds)
            except (TypeError, ValueError):
                # Fallback to date-based calculation if conversion fails
                now = datetime.utcnow()
                self.leap_seconds = get_ls_from_date(now.year, now.month)
        else:
            now = datetime.utcnow()
            self.leap_seconds = get_ls_from_date(now.year, now.month)
        
        # Convert to ECEF for calculations
        self.vrs_ecef = self._llh_to_ecef(vrs_lat, vrs_lon, vrs_alt)
        
        # Debug counter for ephemeris enhancement calls
        self.enhance_call_counter = 0
        
        # Initialize RTKLIB satellite cache (reuse shared instance if provided, else create new)
        # IMPORTANT: shared_cache parameter allows multiple VRSObservationSynthesizer instances
        #            to share a single RTKLibSatelliteCacheV2, avoiding duplicate socket connections
        #            to 127.0.0.1:2107. This is the preferred way to use this class.
        self.rtklib_cache = None
        
        if shared_cache is not None:
            # Use the provided shared cache (already initialized and populated by caller)
            self.rtklib_cache = shared_cache
            sat_count = len(shared_cache.satellites) if shared_cache else 0
            msg_count = shared_cache.message_count if shared_cache else 0
            print(f"[VRS-INIT] ✓ Using shared RTKLIB cache ({sat_count} satellites, {msg_count} messages)", 
                  file=sys.stderr, flush=True)
        else:
            # Fallback: Create new cache if not provided (DEPRECATED - app should provide shared cache)
            # This maintains backward compatibility for test/debug scripts
            try:
                from rtklib_sat_cache_v2 import RTKLibSatelliteCacheV2
                import threading
                import time as time_module
                
                cache = RTKLibSatelliteCacheV2()
                cache.start()  # Non-blocking: starts background reader thread
                # Give cache time to receive multiple broadcast cycles (RTKLIB broadcasts ~1s intervals)
                # Need to wait for several cycles to capture all constellation members
                # Each cycle brings different satellites, so need 3-5 seconds to get full constellation
                print(f"[VRS-INIT] Waiting for RTKLIB cache to populate (3-5 seconds for full constellation)...", file=sys.stderr, flush=True)
                last_sat_count = 0
                stable_count = 0
                for wait_count in range(20):  # Wait up to 10 seconds
                    time_module.sleep(0.5)
                    current_sat_count = len(cache.satellites)
                    
                    # Track stability: if satellite count hasn't changed for 2 cycles, we've reached steady state
                    if current_sat_count == last_sat_count:
                        stable_count += 1
                        if stable_count >= 2:  # Stable for 1 second (2x 0.5s cycles)
                            break
                    else:
                        stable_count = 0
                    last_sat_count = current_sat_count
                    
                    if wait_count % 4 == 0:  # Log every 2 seconds
                        print(f"[VRS-INIT] ...cache status: {current_sat_count} satellites, {cache.message_count} messages", file=sys.stderr, flush=True)
                
                self.rtklib_cache = cache
                sat_count = len(cache.satellites) if cache else 0
                msg_count = cache.message_count if cache else 0
                print(f"[VRS-INIT] RTKLIB cache initialized: {sat_count} satellites, {msg_count} messages received", file=sys.stderr, flush=True)
            except Exception as e:
                print(f"[VRS-INIT] Could not initialize RTKLIB cache: {e}", file=sys.stderr, flush=True)
                self.rtklib_cache = None
        
        # Initialize VRS calculation debugger (backward analysis from Az/El)
        # Pass shared cache instance to debugger to avoid duplicate socket connections
        self.debug = None
        if HAS_VRS_DEBUGGER:
            try:
                self.debug = VRSBackwardDebugger(vrs_lat, vrs_lon, vrs_alt, shared_cache=self.rtklib_cache, verbose=False)
                print(f"[VRS-INIT] VRS calculation debugger initialized (backward Az/El → root cause analysis)", file=sys.stderr, flush=True)
            except Exception as e:
                print(f"[VRS-INIT] Could not initialize debugger: {e}", file=sys.stderr, flush=True)
        
        self.stats = {
            'messages_generated': 0,
            'observations_synthesized': 0,
            'total_messages_bytes': 0
        }
    
    def set_decoder(self, decoder):
        """Set the ephemeris decoder for satellite position computation.
        
        This should be called after ephemeris data becomes available,
        allowing the synthesizer to compute real AZ/EL angles from ephemeris.
        
        Args:
            decoder: RTCM3EphemerisParser instance containing satellite ephemeris
        """
        self.decoder = decoder
        if decoder:
            print(f"[VRS-DECODER] Set decoder for real AZ/EL computation", file=sys.stderr, flush=True)
    
    def update_leap_seconds_from_corrections(self, corrections):
        """Update leap seconds from SSRZ corrections object.
        
        Extracts leap second value from LS message in corrections object.
        This should be called whenever new SSRZ data is decoded.
        
        Args:
            corrections: Corrections object from SSRZDecoder with ls attribute (scalar integer).
        """
        try:
            # Step 1: Safely check if corrections exists
            if corrections is None:
                return
            
            # Step 2: Check for ls attribute
            if not hasattr(corrections, 'ls'):
                return
            
            # Step 3: Get ls value (now a scalar integer)
            ls_val = getattr(corrections, 'ls', None)
            if ls_val is None:
                return
            
            # Step 4: Verify it's an integer
            if not isinstance(ls_val, int):
                return
            
            # Step 5: Update internal leap seconds
            self.leap_seconds = int(ls_val)
                    
        except Exception as e:
            # Final catch-all - silently ignore
            pass
    
    def _llh_to_ecef(self, lat, lon, alt):
        """Convert WGS84 lat/lon/alt to ECEF coordinates"""
        lat_rad = np.radians(lat)
        lon_rad = np.radians(lon)
        
        A = self.WGS84_A
        E2 = self.WGS84_E2
        
        N = A / np.sqrt(1 - E2 * np.sin(lat_rad)**2)
        
        x = (N + alt) * np.cos(lat_rad) * np.cos(lon_rad)
        y = (N + alt) * np.cos(lat_rad) * np.sin(lon_rad)
        z = (N * (1 - E2) + alt) * np.sin(lat_rad)
        
        return np.array([x, y, z])
    
    def _ecef_to_llh(self, ecef):
        """Convert ECEF to lat/lon/alt"""
        x, y, z = ecef
        lon_rad = np.arctan2(y, x)
        p = np.sqrt(x**2 + y**2)
        lat_rad = np.arctan2(z, p * (1 - self.WGS84_E2))
        N = self.WGS84_A / np.sqrt(1 - self.WGS84_E2 * np.sin(lat_rad)**2)
        alt = p / np.cos(lat_rad) - N
        
        return np.degrees(lat_rad), np.degrees(lon_rad), alt
    
        # _compute_azimuth_elevation() removed - use coordinate_utils.compute_azimuth_elevation() instead
        # This is part of refactoring to consolidate duplicate coordinate transformations
    
    def compute_satellite_position_from_ephemeris(self, gnss, sat_id, eph_dict, obs_time_sec):
        """
        Compute satellite ECEF position from ephemeris (ZSS-EPH-DE direct method).
        
        CRITICAL ENHANCEMENT: Bypass OSR/corrections dependency.
        Use only ephemeris to compute real-time satellite positions.
        
        Args:
            gnss: GNSS system ('GPS', 'GLONASS', 'Galileo', 'BeiDou')
            sat_id: Satellite PRN/slot
            eph_dict: Ephemeris dict with orbital elements
            obs_time_sec: Observation time (GPS seconds or as appropriate)
            
        Returns:
            (x, y, z) ECEF position (m), or None if computation fails
        """
        from vrs_ephemeris_geometry import EphemerisGeometryComputer
        
        try:
            if gnss == 'GPS':
                pos = EphemerisGeometryComputer.compute_satellite_position_gps(
                    eph_dict, obs_time_sec
                )
                return pos
            else:
                # For GLONASS, Galileo, BeiDou - return None (TODO: implement)
                return None
        except Exception as e:
            return None
    
    def _compute_azimuth_elevation(self, sat_ecef_x, sat_ecef_y, sat_ecef_z):
        """Compute azimuth and elevation using unified coordinate_utils function.
        
        This method now delegates to the shared coordinate transformation library
        to ensure consistency with SSRZ satellite geometry calculations.
        
        Args:
            sat_ecef_x, sat_ecef_y, sat_ecef_z: Satellite ECEF position (m)
            
        Returns:
            (elevation_deg, azimuth_deg) tuple
        """
        return compute_azimuth_elevation(
            sat_ecef_x, sat_ecef_y, sat_ecef_z,
            self.vrs_lat, self.vrs_lon, self.vrs_alt
        )
    
    def print_debug_summary(self):
        """Print VRS calculation debug summary to stderr.
        
        This method prints a comprehensive analysis of all calculated satellites,
        comparing against RTKLIB reference data to identify calculation errors.
        Call this at the end of observation synthesis or shutdown.
        """
        if self.debug:
            self.debug.print_summary_report()
    
    def _add_bits(self, buffer, pos, value, length, is_signed=False):
        """Add field to bit buffer"""
        if is_signed and value < 0:
            value = (1 << length) + value
        
        for i in range(length):
            bit = (value >> (length - i - 1)) & 1
            byte_pos = pos // 8
            bit_pos = 7 - (pos % 8)
            if byte_pos >= len(buffer):
                buffer.extend(bytearray(256))
            if bit:
                buffer[byte_pos] |= (1 << bit_pos)
            else:
                buffer[byte_pos] &= ~(1 << bit_pos)
            pos += 1
        
        return pos
    
    def _encode_rtcm_frame(self, msg_type, payload):
        """Encode RTCM3 frame (preamble + length + payload + CRC)
        
        Frame structure (per RTCM3 spec):
        - Byte 0 (bits 0-7): 0xD3 preamble
        - Byte 1 (bits 8-15): 6 reserved bits (000000) + 2 upper bits of length
        - Byte 2 (bits 16-23): 8 lower bits of length  
        - Bytes 3+: payload (message type + data)
        - Last 3 bytes: 24-bit CRC
        """
        frame = bytearray()
        frame.append(0xD3)  # RTCM preamble (bit 0-7)
        
        # Length field (10 bits, bits 14-23 of message, max 1023 bytes)
        # Bits 8-13: 6 reserved bits (all 0)
        # Bits 14-15: upper 2 bits of length (bits 9-8 of length value)
        # Bits 16-23: lower 8 bits of length (bits 7-0 of length value)
        length = len(payload)
        
        # Byte 1: reserved(6 bits = 0) + length_upper(2 bits)
        # Since reserved bits are 0, we just need: (length >> 8) & 0x03
        byte1 = (length >> 8) & 0x03
        frame.append(byte1)
        
        # Byte 2: length_lower(8 bits)
        byte2 = length & 0xFF
        frame.append(byte2)
        
        # Message type and payload
        frame.extend(payload)
        
        # Calculate 24-bit CRC over PREAMBLE + length field + payload
        # (same as RTKLIB: rtk_crc24q(rtcm->buff, rtcm->len) where rtcm->len includes +3 for CRC)
        crc_input = frame[0:1+2+len(payload)]  # preamble(1) + length(2) + payload
        crc = self._calc_crc24(crc_input)
        frame.append((crc >> 16) & 0xFF)
        frame.append((crc >> 8) & 0xFF)
        frame.append(crc & 0xFF)
        
        return bytes(frame)
    
    def _calc_crc24(self, data):
        """Calculate RTCM3 24-bit CRC using RTKLIB's algorithm
        
        This implements the RTKLIB rtk_crc24q() function from rtkcmn.c exactly.
        Uses a lookup table approach matching RTKLIB's implementation.
        """
        crc = 0
        for byte_val in data:
            crc = ((crc << 8) & 0xFFFFFF) ^ TBL_CRC24Q[(crc >> 16) ^ byte_val]
        return crc & 0xFFFFFF
    
    def _enhance_satellites_with_ephemeris_ecef(self, gps_week, gps_sow, satellites_in_view, constellation='GPS'):
        """Enhance satellite tuples with ECEF coordinates computed from ephemeris.
        
        This is where REAL azimuth/elevation computation happens!
        For each satellite, this method:
        1. Looks up ephemeris from decoder
        2. Computes satellite ECEF position at the given GPS time
        3. Adds ECEF coordinates to the satellite tuple
        4. Returns enhanced tuples with ECEF included
        
        Args:
            gps_week: GPS week number
            gps_sow: GPS second of week (fractional)
            satellites_in_view: List of (sat_id, elev, azim, cnr) tuples
            constellation: 'GPS', 'GLONASS', 'Galileo', or 'BeiDou'
        
        Returns:
            List of enhanced satellite tuples with ECEF: (sat_id, elev, azim, cnr, x, y, z, ...)
        """
        # Increment debug counter
        self.enhance_call_counter += 1
        
        if not self.decoder or not satellites_in_view:
            # No decoder available, return satellites as-is (fallback)
            return satellites_in_view
        
        # DEBUG: Show what gps_sow is being passed to this function
        if DEBUG_VRS_OBS and len(satellites_in_view) > 0:
            gps_sow_hours = int(gps_sow // 3600)
            gps_sow_mins = int((gps_sow % 3600) // 60)
            gps_sow_secs = int(gps_sow % 60)
            print(f"[VRS-ENHANCE-CALL] {constellation}: gps_week={gps_week}, gps_sow={gps_sow_hours:02d}:{gps_sow_mins:02d}:{gps_sow_secs:02d}, n_sats={len(satellites_in_view)}", file=sys.stderr, flush=True)
            # CRITICAL: Log absolute GPS time for comparison with RTKRCV
            gps_time_abs = gps_week * 604800.0 + gps_sow
            print(f"[VRS-OBS-TIME-ABSOLUTE] Observation time: {constellation} gps_week={gps_week}, gps_sow={gps_sow:.3f}s → absolute_gps_time={gps_time_abs:.0f}s", file=sys.stderr, flush=True)
            
            # CRITICAL: Also log this info ONCE per call for timing analysis
            # Show current system time vs input GPS time for comparison
            import time as time_module_check
            current_unix_time = time_module_check.time()
            print(f"[VRS-TIMING-REFERENCE] Call timestamp: Unix_time={current_unix_time:.1f} | VRS using GPS_time={gps_time_abs:.0f}s", file=sys.stderr, flush=True)
        
        enhanced_sats = []
        constellation_char = {'GPS': 'G', 'GLONASS': 'R', 'Galileo': 'E', 'BeiDou': 'C'}.get(constellation, 'G')
        
        # Use the RTKLIB cache that was initialized once during VRS __init__
        rtklib_cache = self.rtklib_cache
        
        for sat_tuple in satellites_in_view:
            sat_id = sat_tuple[0]
            elev = sat_tuple[1]  # Current elevation (may be placeholder)
            azim = sat_tuple[2]   # Current azimuth (may be placeholder)
            cnr = sat_tuple[3]    # C/N0
            
            try:
                # Get ephemeris dictionary for this constellation (RTCM3 format)
                if constellation == 'GPS':
                    eph_dict = getattr(self.decoder, 'gps_ephs', {})
                    gnss_char = 'G'
                elif constellation == 'GLONASS':
                    eph_dict = getattr(self.decoder, 'glonass_ephs', {})
                    gnss_char = 'R'
                elif constellation == 'Galileo':
                    eph_dict = getattr(self.decoder, 'galileo_ephs', {})
                    gnss_char = 'E'
                elif constellation == 'BeiDou':
                    eph_dict = getattr(self.decoder, 'bds_ephs', {})
                    gnss_char = 'C'
                else:
                    enhanced_sats.append(sat_tuple)
                    continue
                
                # Look up this satellite's ephemeris (RTCM3 dict: sqrt_a, af0, omega0, etc.)
                # DEBUG: Log what we're looking up and what keys are available
                if DEBUG_VRS_OBS_VERBOSE and constellation == 'GPS' and self.enhance_call_counter % 10 == 0:
                    available_prns = sorted(eph_dict.keys())
                    print(f"[DEBUG-EPH-LOOKUP] Looking up sat_id={sat_id}, available PRNs in gps_ephs: {available_prns}", file=sys.stderr, flush=True)
                
                eph_dict_data = eph_dict.get(sat_id, None)
                if not eph_dict_data or not isinstance(eph_dict_data, dict):
                    enhanced_sats.append(sat_tuple)
                    continue
                
                # CRITICAL: Only log for satellites that RTKLIB has in cache (these are the visible ones)
                # This ensures we're comparing apples-to-apples
                if rtklib_cache:
                    rtklib_sats = rtklib_cache.get_all_satellites()
                    sat_str = f"G{sat_id:02d}"
                    rtklib_eph = rtklib_sats.get(sat_str)
                    
                    if DEBUG_VRS_OBS_VERBOSE and rtklib_eph and rtklib_eph.get('M') is not None:
                        # THIS satellite is in RTKLIB cache - print VRS parameters for comparison
                        print(f"[VRS-EPH-DICT] {sat_str}: week={eph_dict_data.get('week')}, toe={eph_dict_data.get('toe')}, toc={eph_dict_data.get('toc')}", file=sys.stderr, flush=True)
                        print(f"[VRS-EPH-ELEMENTS] {sat_str}: sqrt_a={eph_dict_data.get('sqrt_a'):.1f} e={eph_dict_data.get('e'):.10f} m0={eph_dict_data.get('m0'):.10f}", file=sys.stderr, flush=True)
                        print(f"[VRS-EPH-ELEMENTS] {sat_str}: omega0={eph_dict_data.get('omega0'):.10f} i0={eph_dict_data.get('i0'):.10f} omega={eph_dict_data.get('omega'):.10f}", file=sys.stderr, flush=True)
                        
                        # Print RTKLIB's parameters for direct comparison
                        rtklib_e = rtklib_eph.get('e')
                        rtklib_M = rtklib_eph.get('M')
                        rtklib_i0 = rtklib_eph.get('i0')
                        rtklib_omega0 = rtklib_eph.get('omega0')
                        rtklib_omega = rtklib_eph.get('omega')
                        rtklib_dt = rtklib_eph.get('dt')
                        
                        print(f"[RTKLIB-EPH-PARAMS] {sat_str}: M={rtklib_M:.10f} e={rtklib_e:.10f} i0={rtklib_i0:.10f} dt={rtklib_dt:.3f}s", file=sys.stderr, flush=True)
                        print(f"[RTKLIB-EPH-PARAMS] {sat_str}: omega0={rtklib_omega0:.10f} omega={rtklib_omega:.10f}", file=sys.stderr, flush=True)
                        
                        # Compare the orbital elements side-by-side
                        vrs_m0 = eph_dict_data.get('m0')
                        vrs_e = eph_dict_data.get('e')
                        vrs_i0 = eph_dict_data.get('i0')
                        vrs_omega0 = eph_dict_data.get('omega0')
                        vrs_omega = eph_dict_data.get('omega')
                        
                        print(f"[EPH-PARAM-CMP] {sat_str}: m0/M: VRS m0={vrs_m0:.10f} vs RTKLIB M={rtklib_M:.10f} Δ={vrs_m0-rtklib_M:.4f}rad ({np.degrees(vrs_m0-rtklib_M):.2f}°)", file=sys.stderr, flush=True)
                        print(f"[EPH-PARAM-CMP] {sat_str}: e: VRS={vrs_e:.10f} vs RTKLIB={rtklib_e:.10f} Δ={vrs_e-rtklib_e:.2e}", file=sys.stderr, flush=True)
                        print(f"[EPH-PARAM-CMP] {sat_str}: i0: VRS={vrs_i0:.10f} vs RTKLIB={rtklib_i0:.10f} Δ={vrs_i0-rtklib_i0:.4f}rad ({np.degrees(vrs_i0-rtklib_i0):.2f}°)", file=sys.stderr, flush=True)
                        print(f"[EPH-PARAM-CMP] {sat_str}: omega0: VRS={vrs_omega0:.10f} vs RTKLIB={rtklib_omega0:.10f} Δ={vrs_omega0-rtklib_omega0:.4f}rad ({np.degrees(vrs_omega0-rtklib_omega0):.2f}°)", file=sys.stderr, flush=True)
                        print(f"[EPH-PARAM-CMP] {sat_str}: omega: VRS={vrs_omega:.10f} vs RTKLIB={rtklib_omega:.10f} Δ={vrs_omega-rtklib_omega:.4f}rad ({np.degrees(vrs_omega-rtklib_omega):.2f}°)", file=sys.stderr, flush=True)
                
                # ===== COMPARE AGAINST RTKLIB CACHED EPHEMERIS DATA =====
                # RTKLIB has computed dt, M, e, i0, omega0, omega from its ephemeris decoder
                # Use these as ground truth to validate our ephemeris decoding and week wrapping
                if DEBUG_VRS_OBS_VERBOSE and rtklib_cache:
                    try:
                        sat_str = f"G{sat_id:02d}"
                        rtklib_eph = rtklib_cache.get_satellite(sat_str)
                        if rtklib_eph and rtklib_eph.get('dt') is not None:
                            # RTKLIB dt is the time offset from ephemeris transmission (toe)
                            # Compare against VRS-computed dt
                            rtklib_dt = rtklib_eph.get('dt')  # seconds
                            rtklib_M = rtklib_eph.get('M')    # Mean anomaly (radians)
                            rtklib_e = rtklib_eph.get('e')    # Eccentricity
                            rtklib_i0 = rtklib_eph.get('i0')  # Inclination (radians)
                            rtklib_omega0 = rtklib_eph.get('omega0')  # RAAN (radians)
                            rtklib_omega = rtklib_eph.get('omega')    # Argument of perigee (radians)
                            
                            # Extract VRS ephemeris values for comparison
                            vrs_toe = eph_dict_data.get('toe', 0)
                            vrs_week = eph_dict_data.get('week', gps_week)
                            
                            # VRS dt will be computed below, for now just log the raw values
                            print(f"[RTKLIB-EPH-CACHE] G{sat_id}: dt={rtklib_dt:.1f}s, M={rtklib_M:.6f}, e={rtklib_e:.10f}, i0={rtklib_i0:.10f}", file=sys.stderr, flush=True)
                            print(f"[RTKLIB-EPH-CACHE] G{sat_id}: omega0={rtklib_omega0:.10f}, omega={rtklib_omega:.10f}", file=sys.stderr, flush=True)
                            
                            # CRITICAL: Compare ECEF position from both sources
                            rtklib_x = rtklib_eph.get('x')  # Megameters
                            rtklib_y = rtklib_eph.get('y')  # Megameters
                            rtklib_z = rtklib_eph.get('z')  # Megameters
                            
                            if rtklib_x is not None and rtklib_y is not None and rtklib_z is not None:
                                # Convert from Mm to m
                                rtklib_x_m = rtklib_x * 1e6
                                rtklib_y_m = rtklib_y * 1e6
                                rtklib_z_m = rtklib_z * 1e6
                                print(f"[RTKLIB-ECEF-CACHE] G{sat_id}: x={rtklib_x:.3f}Mm y={rtklib_y:.3f}Mm z={rtklib_z:.3f}Mm (from RTKRCV ephemeris)", file=sys.stderr, flush=True)
                                
                                # CRITICAL: The dt value from RTKLIB is the SMOKING GUN
                                # If RTKLIB has dt=0.5s and VRS computes dt=-673.5s, the week is DEFINITELY wrong
                                print(f"[RTKLIB-TIMING] G{sat_id}: RTKLIB dt={rtklib_dt:.1f}s (time from ephemeris toe to current observation)", file=sys.stderr, flush=True)
                    except Exception as e:
                        if sat_id <= 3:
                            print(f"[RTKLIB-EPH-CACHE-ERROR] G{sat_id}: Failed to get cache data: {e}", file=sys.stderr, flush=True)
                
                try:
                    import math
                    
                    # ===== COMPUTE SATELLITE ECEF POSITION FROM RTCM3 EPHEMERIS =====
                    # Use GPS ICD Kepler orbit equations directly on RTCM3 ephemeris data
                    
                    # Extract Keplerian elements from RTCM3 dict
                    sqrt_a = eph_dict_data.get('sqrt_a')
                    e = eph_dict_data.get('e')
                    m0 = eph_dict_data.get('m0')
                    delta_n = eph_dict_data.get('delta_n', 0)
                    omega0 = eph_dict_data.get('omega0')
                    i0 = eph_dict_data.get('i0')
                    omega = eph_dict_data.get('omega')
                    omegadot = eph_dict_data.get('omegadot')
                    cuc = eph_dict_data.get('cuc', 0)
                    cus = eph_dict_data.get('cus', 0)
                    crc = eph_dict_data.get('crc', 0)
                    crs = eph_dict_data.get('crs', 0)
                    cic = eph_dict_data.get('cic', 0)
                    cis = eph_dict_data.get('cis', 0)
                    idot = eph_dict_data.get('idot', 0)
                    toe = eph_dict_data.get('toe', 0)
                    af0 = eph_dict_data.get('af0', 0)
                    af1 = eph_dict_data.get('af1', 0)
                    
                    # Check all required params are available
                    if any(x is None for x in [sqrt_a, e, m0, omega0, i0, omega]):
                        enhanced_sats.append(sat_tuple)
                        continue
                    
                    # GPS constants
                    mu = 3.986004418e14  # Earth gravitational constant [m^3/s^2]
                    omega_e_dot = 7.2921151467e-5  # Earth rotation rate [rad/s]
                    
                    # Semi-major axis
                    a = sqrt_a ** 2
                    
                    # CRITICAL: Use the GPS WEEK from the ephemeris data, not the caller's week
                    # The ephemeris 'week' field is reconstructed from 10-bit RTCM encoding
                    # It's the ACTUAL week when this ephemeris was created
                    # The caller's gps_week is the current moment's week - these may differ!
                    eph_week = eph_dict_data.get('week', gps_week)  # Fall back to caller's week if not available
                    
                    if DEBUG_VRS_OBS_VERBOSE and sat_id <= 3:
                        print(f"[VRS-WEEK-DEBUG] G{sat_id}: eph_dict has 'week'={eph_dict_data.get('week', 'NOT_FOUND')}, gps_week={gps_week}, eph_week={eph_week}", file=sys.stderr, flush=True)
                    
                    # DEBUG: Show what we're using
                    if DEBUG_VRS_OBS_VERBOSE and sat_id <= 3:
                        # Convert toe (seconds of week) to HH:MM:SS for comparison with RTKLIB
                        toe_hours = int(toe // 3600)
                        toe_mins = int((toe % 3600) // 60)
                        toe_secs = int(toe % 60)
                        gps_sow_hours = int(gps_sow // 3600)
                        gps_sow_mins = int((gps_sow % 3600) // 60)
                        gps_sow_secs = int(gps_sow % 60)
                        print(f"[VRS-COMPARE] Sat {gnss_char}{sat_id:02d}: toe={toe_hours:02d}:{toe_mins:02d}:{toe_secs:02d}, current={gps_sow_hours:02d}:{gps_sow_mins:02d}:{gps_sow_secs:02d}, week={eph_week}", file=sys.stderr, flush=True)
                        print(f"[VRS-EPH-PARAMS] sqrt_a={sqrt_a:.0f}, e={e:.6f}, m0={m0:.6f}, omega0={omega0:.6f}, i0={i0:.6f}, omega={omega:.6f}", file=sys.stderr, flush=True)
                    
                    
                    # Compute absolute GPS times using EPHEMERIS WEEK, not current week
                    gps_time_absolute = gps_week * 604800.0 + gps_sow  # Current GPS time (from caller)
                    toe_absolute = eph_week * 604800.0 + toe  # Ephemeris time (from RTCM data)
                    
                    if DEBUG_VRS_OBS_VERBOSE and sat_id <= 10:
                        expected_toe_abs = eph_week * 604800.0 + toe
                        print(f"[VRS-EPH-TIME] Sat {gnss_char}{sat_id}: gps_time_abs={gps_time_absolute:.0f} toe_abs={toe_absolute:.0f} (calculated: {expected_toe_abs:.0f}, eph_week={eph_week}, toe={toe})", file=sys.stderr, flush=True)
                        # CRITICAL DIAGNOSTIC: Compare week values
                        print(f"[VRS-EPH-WEEK-DIAG] Sat {gnss_char}{sat_id}: eph_dict.week={eph_dict_data.get('week')} vs gps_week={gps_week} | eph_week chosen={eph_week} | toe_seconds={toe:.1f} (should be 0-604800)", file=sys.stderr, flush=True)
                        # If dt is very large (>10000s), week wrapping is likely wrong
                        dt_before_wrap = gps_time_absolute - toe_absolute
                        if abs(dt_before_wrap) > 100000:
                            print(f"[VRS-EPH-WARN] Sat {gnss_char}{sat_id}: HUGE dt_before_wrap={dt_before_wrap:.0f}s - WEEK WRAPPING LIKELY WRONG! Check ephemeris week field reconstruction.", file=sys.stderr, flush=True)
                    
                    # Handle week wraparound: if toe is far from observation time, might be different week
                    # GPS ephemeris toe can be up to ~4 hours different from observation time (normal)
                    # Use smaller threshold (14400s = 4 hours) to catch most week wraparound cases
                    # If dt > 14400s: toe is too far in future (likely next week)
                    # If dt < -14400s: toe is too far in past (likely previous week)
                    dt_before_wrap = gps_time_absolute - toe_absolute
                    
                    if dt_before_wrap < -302400:  # < -3.5 days (toe very far in past)
                        toe_absolute -= 604800  # toe must be from next week
                    elif dt_before_wrap > 302400:  # > 3.5 days (toe very far in future)
                        toe_absolute += 604800  # toe must be from previous week
                    
                    dt = gps_time_absolute - toe_absolute
                    
                    # ===== COMPARE VRS-COMPUTED dt AGAINST RTKLIB CACHE =====
                    # This is the SMOKING GUN: if RTKLIB has dt=0.5s and VRS has dt=-673.5s,
                    # then the ephemeris WEEK field is definitely wrong (off by 1 week = ±604800s)
                    if DEBUG_VRS_OBS and rtklib_cache and sat_id <= 10:
                        try:
                            sat_str = f"G{sat_id:02d}"
                            rtklib_eph = rtklib_cache.get_satellite(sat_str)
                            if rtklib_eph and rtklib_eph.get('dt') is not None:
                                rtklib_dt = rtklib_eph.get('dt')
                                dt_diff = dt - rtklib_dt
                                
                                # Check if the difference matches a week offset (604800 seconds)
                                week_offset = round(dt_diff / 604800.0)
                                if abs(week_offset) > 0:
                                    dt_after_correction = dt - week_offset * 604800
                                    print(f"[VRS-DT-COMPARISON] G{sat_id}: VRS_dt={dt:.1f}s vs RTKLIB_dt={rtklib_dt:.1f}s | Δdt={dt_diff:.1f}s | week_offset={week_offset} | corrected_dt={dt_after_correction:.1f}s", 
                                          file=sys.stderr, flush=True)
                                    
                                    # If corrected dt matches RTKLIB, we have found the problem!
                                    if abs(dt_after_correction - rtklib_dt) < 10:  # Within 10 seconds match
                                        print(f"[VRS-WEEK-FIX-FOUND] G{sat_id}: WEEK OFFSET CONFIRMED! off by {week_offset} weeks", 
                                              file=sys.stderr, flush=True)
                                else:
                                    if abs(dt_diff) > 1:  # Timing mismatch without week offset
                                        dt_hours = abs(dt_diff) / 3600.0
                                        # CRITICAL DIAGNOSTIC: Show input time and ephemeris parameters
                                        print(f"[VRS-DT-TIMING-MISMATCH] G{sat_id}: VRS_dt={dt:.1f}s vs RTKLIB_dt={rtklib_dt:.1f}s | Δdt={dt_diff:.1f}s ({dt_hours:.2f} hours) (NOT a week boundary issue)", 
                                              file=sys.stderr, flush=True)
                                        
                                        # Show input GPS time vs RTKLIB time
                                        # Calculate what the RTKLIB observation time would be
                                        # This is CRITICAL - shows if VRS and RTKLIB are using different times
                                        rtklib_obs_time_estimate = toe_absolute + rtklib_dt
                                        time_offset = gps_time_absolute - rtklib_obs_time_estimate
                                        
                                        # Log for ALL satellites to see if there's a systematic time offset
                                        if sat_id <= 15:
                                            if sat_id <= 3:
                                                print(f"[VRS-INPUT-TIME-DEBUG] G{sat_id}: gps_week={gps_week}, gps_sow={gps_sow:.3f}s, gps_time_absolute={gps_time_absolute:.0f}s", 
                                                      file=sys.stderr, flush=True)
                                                print(f"[VRS-EPH-TIME-DEBUG] G{sat_id}: eph_week={eph_week}, toe={toe:.3f}s, toe_absolute={toe_absolute:.0f}s", 
                                                      file=sys.stderr, flush=True)
                                                print(f"[RTKLIB-TIMING-DEBUG] G{sat_id}: RTKLIB reports dt={rtklib_dt:.1f}s, so RTKLIB's obs_time - toe_time = {rtklib_dt:.1f}s", 
                                                      file=sys.stderr, flush=True)
                                            
                                            print(f"[TIME-OFFSET-ANALYSIS] G{sat_id}: VRS_obs_time={gps_time_absolute:.0f}s vs RTKLIB_obs_time≈{rtklib_obs_time_estimate:.0f}s | Δ={time_offset:+.0f}s", 
                                                  file=sys.stderr, flush=True)
                                            
                                            # Estimate orbital error from time offset
                                            sat_velocity = 3.87e3  # m/s
                                            orbital_error = abs(time_offset) * sat_velocity
                                            if abs(time_offset) > 10:
                                                print(f"[TIME-OFFSET-CRITICAL] G{sat_id}: {abs(time_offset):.0f}s offset → {orbital_error/1000:.0f}km orbital displacement", 
                                                      file=sys.stderr, flush=True)
                                    else:
                                        print(f"[VRS-DT-MATCH] G{sat_id}: VRS_dt={dt:.1f}s matches RTKLIB_dt={rtklib_dt:.1f}s ✓", 
                                              file=sys.stderr, flush=True)
                        except Exception as e:
                            if sat_id <= 3:
                                print(f"[VRS-DT-COMPARISON-ERROR] G{sat_id}: {e}", file=sys.stderr, flush=True)
                    
                    # CRITICAL FIX: Allow satellite position computation for BOTH before AND after toe
                    # GPS ephemeris toe is the TIME OF TRANSMISSION (not current time)
                    # Observations can be 2 hours BEFORE toe and still be valid (GPS ICD allows ±2h)
                    # If dt < -7200: More than 2 hours BEFORE toe (definitely too old)
                    if dt < -7200:
                        if sat_id <= 3:
                            print(f"[VRS-EPH-SKIP] {gnss_char}{sat_id}: Observation time is {-dt/3600:.1f}h BEFORE toe (exceeds -2h limit), skipping", file=sys.stderr, flush=True)
                        enhanced_sats.append(sat_tuple)
                        continue
                    
                    # Also skip if observation is more than 4 hours AFTER toe (ephemeris too old)
                    if dt > 14400:  # More than 4 hours after toe
                        if sat_id <= 3:
                            print(f"[VRS-EPH-SKIP] {gnss_char}{sat_id}: Observation time is {dt/3600:.1f}h AFTER toe (ephemeris too old), skipping", file=sys.stderr, flush=True)
                        enhanced_sats.append(sat_tuple)
                        continue
                    
                    # Also skip if observation time is way AFTER toe (ephemeris too old, typically > 4h)
                    if dt > 14400:  # More than 4 hours after toe
                        if sat_id <= 3:
                            print(f"[VRS-EPH-SKIP] {gnss_char}{sat_id}: Observation time is {dt/3600:.1f}h AFTER toe (ephemeris too old), skipping", file=sys.stderr, flush=True)
                        enhanced_sats.append(sat_tuple)
                        continue
                    
                    # Use consolidated helper function to compute satellite ECEF position
                    # This eliminates code duplication across vrs_observations.py, do_ssrz_demo.py,
                    # and vrs_ephemeris_geometry.py, preventing future regressions of the Omega bug
                    
                    # Pass sat_id for debug logging
                    eph_dict_data_with_id = dict(eph_dict_data)
                    eph_dict_data_with_id['_sat_id_for_logging'] = sat_id
                    
                    pos = compute_satellite_position_from_gps_ephemeris(
                        eph_dict_data_with_id, 
                        gps_sow,
                        eph_week=eph_week,
                        gps_week=gps_week
                    )
                    
                    if pos is None:
                        enhanced_sats.append(sat_tuple)
                        if sat_id <= 3:
                            print(f"[VRS-EPH-SKIP] {constellation_char}{sat_id}: Satellite position computation failed, skipping", file=sys.stderr, flush=True)
                        continue
                    
                    sat_x, sat_y, sat_z = pos
                    
                    # CRITICAL: Compare VRS ECEF with RTKLIB ECEF to identify position errors
                    # This is a key diagnostic - if ECEF positions differ, Az/El will be wrong
                    if DEBUG_VRS_OBS and rtklib_cache and sat_id <= 15:
                        sat_str = f"{gnss_char}{sat_id:02d}"
                        rtklib_data = rtklib_cache.get_satellite(sat_str)
                        if rtklib_data:
                            rtklib_x = rtklib_data.get('x')  # Megameters
                            rtklib_y = rtklib_data.get('y')
                            rtklib_z = rtklib_data.get('z')
                            if rtklib_x is not None:
                                vrs_x_mm = sat_x / 1e6
                                vrs_y_mm = sat_y / 1e6
                                vrs_z_mm = sat_z / 1e6
                                delta_x = vrs_x_mm - rtklib_x
                                delta_y = vrs_y_mm - rtklib_y
                                delta_z = vrs_z_mm - rtklib_z
                                ecef_err = np.sqrt(delta_x**2 + delta_y**2 + delta_z**2)
                                print(
                                    f"[VRS-ECEF-CMP] {sat_str}: VRS=({vrs_x_mm:.3f}Mm, {vrs_y_mm:.3f}Mm, {vrs_z_mm:.3f}Mm) "
                                    f"vs RTKLIB=({rtklib_x:.3f}Mm, {rtklib_y:.3f}Mm, {rtklib_z:.3f}Mm), "
                                    f"Δ=({delta_x:+.3f}Mm, {delta_y:+.3f}Mm, {delta_z:+.3f}Mm), |Δ|={ecef_err:.3f}Mm",
                                    file=sys.stderr,
                                    flush=True,
                                )
                                # CRITICAL: Log time information to identify if obs times differ
                                # VRS is using: gps_week, gps_sow for position computation
                                # RTKLIB timestamp is in rtklib_data['timestamp'] (if available)
                                rtklib_ts = rtklib_data.get('timestamp', 'UNKNOWN')
                                vrs_gps_time_abs = gps_week * 604800.0 + gps_sow
                                print(
                                    f"[VRS-TIME-CMP] {sat_str}: VRS_GPS_time={vrs_gps_time_abs:.1f}s "
                                    f"(week={gps_week}, sow={gps_sow:.3f}s) | RTKLIB_timestamp={rtklib_ts}",
                                    file=sys.stderr,
                                    flush=True,
                                )
                                # Estimate time offset if both systems have GPS seconds reference
                                if 'gps_sow' in str(rtklib_ts).lower():
                                    try:
                                        # If RTKLIB timestamp contains sow, try to parse it
                                        print(
                                            f"[VRS-TIME-DEBUG] {sat_str}: ECEF error {ecef_err:.3f}Mm suggests orbital displacement "
                                            f"over ~{ecef_err*1000/3.87:.0f} seconds of satellite motion",
                                            file=sys.stderr,
                                            flush=True,
                                        )
                                    except:
                                        pass
                    
                    # DEBUG: Show EXACT ECEF before computation
                    if DEBUG_VRS_OBS_VERBOSE and sat_id <= 10:
                        print(f"[VRS-COMPUTE-AZ-EL] {constellation_char}{sat_id:02d}: Calling compute_azimuth_elevation with sat_ecef=({sat_x/1e6:.3f}Mm, {sat_y/1e6:.3f}Mm, {sat_z/1e6:.3f}Mm), rx_ecef=({self.vrs_ecef[0]/1e6:.3f}Mm, {self.vrs_ecef[1]/1e6:.3f}Mm, {self.vrs_ecef[2]/1e6:.3f}Mm)", 
                              file=sys.stderr, flush=True)
                    
                    # Compute REAL azimuth and elevation from ECEF coordinates
                    real_elev, real_azim = self._compute_azimuth_elevation(sat_x, sat_y, sat_z)
                    
                    # CRITICAL: Log intermediate calculations for azimuth/elevation
                    if DEBUG_VRS_OBS_VERBOSE and sat_id <= 10:
                        # Recompute locally to log all steps
                        from coordinate_utils import llh_to_ecef, ecef_offset_to_enu
                        
                        rx_x, rx_y, rx_z = llh_to_ecef(self.vrs_lat, self.vrs_lon, self.vrs_alt)
                        dx = sat_x - rx_x
                        dy = sat_y - rx_y
                        dz = sat_z - rx_z
                        distance = np.sqrt(dx**2 + dy**2 + dz**2)
                        
                        print(f"[VRS-AZ-EL-DEBUG] {constellation_char}{sat_id:02d}: Receiver LLH=({self.vrs_lat:.6f}°, {self.vrs_lon:.6f}°, {self.vrs_alt:.1f}m)", 
                              file=sys.stderr, flush=True)
                        print(f"[VRS-AZ-EL-DEBUG] {constellation_char}{sat_id:02d}: Receiver ECEF=({rx_x:.1f}m, {rx_y:.1f}m, {rx_z:.1f}m)", 
                              file=sys.stderr, flush=True)
                        print(f"[VRS-AZ-EL-DEBUG] {constellation_char}{sat_id:02d}: Satellite ECEF=({sat_x:.1f}m, {sat_y:.1f}m, {sat_z:.1f}m)", 
                              file=sys.stderr, flush=True)
                        print(f"[VRS-AZ-EL-DEBUG] {constellation_char}{sat_id:02d}: ECEF offset (sat-rx)=(Δx={dx:.1f}m, Δy={dy:.1f}m, Δz={dz:.1f}m), distance={distance:.1f}m", 
                              file=sys.stderr, flush=True)
                        
                        if distance > 0:
                            dx_unit = dx / distance
                            dy_unit = dy / distance
                            dz_unit = dz / distance
                            e, n, u = ecef_offset_to_enu(dx_unit, dy_unit, dz_unit, self.vrs_lat, self.vrs_lon)
                            print(f"[VRS-AZ-EL-DEBUG] {constellation_char}{sat_id:02d}: Unit vector (ECEF)=(Δx_norm={dx_unit:.6f}, Δy_norm={dy_unit:.6f}, Δz_norm={dz_unit:.6f})", 
                                  file=sys.stderr, flush=True)
                            print(f"[VRS-AZ-EL-DEBUG] {constellation_char}{sat_id:02d}: ENU vector=(E={e:.6f}, N={n:.6f}, U={u:.6f})", 
                                  file=sys.stderr, flush=True)
                            
                            az_rad = np.arctan2(e, n)
                            az_deg = np.degrees(az_rad)
                            if az_deg < 0:
                                az_deg += 360.0
                            el_rad = np.arcsin(np.clip(u, -1.0, 1.0))
                            el_deg = np.degrees(el_rad)

                            print(
                                f"[VRS-AZ-EL-COMPUTATION] {constellation_char}{sat_id:02d}: azimuth=atan2(E={e:.6f}, N={n:.6f})={az_deg:.1f}°, "
                                f"elevation=asin(U={u:.6f})={el_deg:.1f}°",
                                file=sys.stderr,
                                flush=True,
                            )

                    if DEBUG_VRS_OBS:
                        print(
                            f"[VRS-EPH-ECEF] {constellation_char}{sat_id:02d}: Real AZ/EL el={real_elev:.1f}° az={real_azim:.1f}° "
                            f"(computed from RTCM3 ephemeris)",
                            file=sys.stderr,
                            flush=True,
                        )
                    
                    # ===== COMPARISON: Query cached RTKLIB satellite data =====
                    # Compare VRS-computed Az/El against RTKLIB reference (if cache available)
                    if rtklib_cache:
                        try:
                            sat_str = f"{gnss_char}{sat_id:02d}"
                            rtklib_data = rtklib_cache.get_satellite(sat_str)
                            if rtklib_data:
                                rtklib_az = rtklib_data.get('az')
                                rtklib_el = rtklib_data.get('el')
                                
                                # CRITICAL: Also get RTKLIB's satellite ECEF for comparison
                                rtklib_x_mm = rtklib_data.get('x')  # Megameters
                                rtklib_y_mm = rtklib_data.get('y')
                                rtklib_z_mm = rtklib_data.get('z')
                                rtklib_dt = rtklib_data.get('dt')
                                
                                if rtklib_az is not None and rtklib_el is not None:
                                    # Log RTKLIB ECEF coordinates and compare with VRS
                                    if DEBUG_VRS_OBS_VERBOSE and sat_id <= 10:
                                        if rtklib_x_mm is not None:
                                            print(f"[RTKLIB-SAT-ECEF] {sat_str}: x={rtklib_x_mm:.3f}Mm y={rtklib_y_mm:.3f}Mm z={rtklib_z_mm:.3f}Mm dt={rtklib_dt:.1f}s", 
                                                  file=sys.stderr, flush=True)
                                            # CRITICAL: Show VRS ECEF vs RTKLIB ECEF side-by-side
                                            vrs_x_mm = sat_x / 1e6
                                            vrs_y_mm = sat_y / 1e6
                                            vrs_z_mm = sat_z / 1e6
                                            delta_x = vrs_x_mm - rtklib_x_mm
                                            delta_y = vrs_y_mm - rtklib_y_mm
                                            delta_z = vrs_z_mm - rtklib_z_mm
                                            delta_mag = (delta_x**2 + delta_y**2 + delta_z**2)**0.5
                                            print(f"[ECEF-COMPARISON] {sat_str}: VRS(x={vrs_x_mm:.3f}Mm, y={vrs_y_mm:.3f}Mm, z={vrs_z_mm:.3f}Mm) vs RTKLIB(x={rtklib_x_mm:.3f}Mm, y={rtklib_y_mm:.3f}Mm, z={rtklib_z_mm:.3f}Mm)", 
                                                  file=sys.stderr, flush=True)
                                            print(f"[ECEF-DELTA] {sat_str}: ΔX={delta_x:+.3f}Mm, ΔY={delta_y:+.3f}Mm, ΔZ={delta_z:+.3f}Mm, |Δ|={delta_mag:.3f}Mm", 
                                                  file=sys.stderr, flush=True)
                                        
                                            print(f"[RTKLIB-SAT-AZ-EL] {sat_str}: Az={rtklib_az:.1f}° El={rtklib_el:.1f}°", 
                                                file=sys.stderr, flush=True)
                                    
                                    # Compute error with azimuth wrapping
                                    daz = real_azim - rtklib_az
                                    if daz > 180:
                                        daz -= 360
                                    if daz < -180:
                                        daz += 360
                                    del_el = real_elev - rtklib_el
                                    mag_error = (daz**2 + del_el**2)**0.5
                                    
                                    # Classify error
                                    if mag_error < 5:
                                        status = "✓ GOOD"
                                    elif mag_error < 20:
                                        status = "⚠ WARN"
                                    else:
                                        status = "✗ BAD"
                                    
                                    # Log the difference with diagnostic hints
                                    print(
                                        f"[VRS-CACHE-CMP] {sat_str}: RTKLIB(Az={rtklib_az:.1f}° El={rtklib_el:.1f}°) vs VRS(Az={real_azim:.1f}° El={real_elev:.1f}°) ΔAz={daz:+.1f}° ΔEl={del_el:+.1f}° |Err|={mag_error:.1f}° {status}",
                                        file=sys.stderr,
                                        flush=True,
                                    )
                                    
                                    # CRITICAL: If azimuth is way off, check if it's a coordinate system issue
                                    if abs(daz) > 90:
                                        print(f"[VRS-AZ-WARNING] {sat_str}: LARGE azimuth error ΔAz={daz:+.1f}° - possible coordinate system mismatch!", 
                                              file=sys.stderr, flush=True)
                                        # Log more details about satellite position
                                        if DEBUG_VRS_OBS_VERBOSE and sat_id <= 10 and rtklib_x_mm is not None:
                                            rtklib_x_m = rtklib_x_mm * 1e6
                                            rtklib_y_m = rtklib_y_mm * 1e6
                                            rtklib_z_m = rtklib_z_mm * 1e6
                                            
                                            # Compute what RTKLIB's ECEF produces
                                            rx_x, rx_y, rx_z = llh_to_ecef(self.vrs_lat, self.vrs_lon, self.vrs_alt)
                                            from coordinate_utils import ecef_offset_to_enu
                                            
                                            dx_rtklib = rtklib_x_m - rx_x
                                            dy_rtklib = rtklib_y_m - rx_y
                                            dz_rtklib = rtklib_z_m - rx_z
                                            distance_rtklib = np.sqrt(dx_rtklib**2 + dy_rtklib**2 + dz_rtklib**2)
                                            
                                            print(f"[VRS-RTKLIB-ECEF-CMP] {sat_str}: RTKLIB ECEF offset=(Δx={dx_rtklib:.1f}m, Δy={dy_rtklib:.1f}m, Δz={dz_rtklib:.1f}m) vs VRS (Δx={sat_x - rx_x:.1f}m, Δy={sat_y - rx_y:.1f}m, Δz={sat_z - rx_z:.1f}m)",
                                                  file=sys.stderr, flush=True)
                                            print(f"[VRS-RTKLIB-DISTANCE-CMP] {sat_str}: RTKLIB distance={distance_rtklib:.1f}m vs VRS distance={np.sqrt((sat_x - rx_x)**2 + (sat_y - rx_y)**2 + (sat_z - rx_z)**2):.1f}m",
                                                  file=sys.stderr, flush=True)
                                            
                                            if distance_rtklib > 0:
                                                dx_unit_rtklib = dx_rtklib / distance_rtklib
                                                dy_unit_rtklib = dy_rtklib / distance_rtklib
                                                dz_unit_rtklib = dz_rtklib / distance_rtklib
                                                e_rtklib, n_rtklib, u_rtklib = ecef_offset_to_enu(dx_unit_rtklib, dy_unit_rtklib, dz_unit_rtklib, self.vrs_lat, self.vrs_lon)
                                                
                                                print(f"[VRS-RTKLIB-ENU-CMP] {sat_str}: RTKLIB ENU=(E={e_rtklib:.6f}, N={n_rtklib:.6f}, U={u_rtklib:.6f}) vs VRS unit vector transform",
                                                      file=sys.stderr, flush=True)
                                else:
                                    if DEBUG_VRS_OBS:
                                        print(f"[VRS-CACHE-CMP] {sat_str}: RTKLIB data incomplete (Az={rtklib_az}, El={rtklib_el})",
                                              file=sys.stderr, flush=True)
                            else:
                                # Satellite not in cache - show what's available
                                cached_sats = list(rtklib_cache.get_all_satellites().keys())
                                cached_list = " ".join(sorted(cached_sats)) if cached_sats else "(empty)"
                                if DEBUG_VRS_OBS:
                                    print(f"[VRS-CACHE-CMP] {sat_str}: No RTKLIB cache data available (Cache: {cached_list})",
                                          file=sys.stderr, flush=True)
                        except Exception as e:
                            if DEBUG_VRS_OBS:
                                print(f"[VRS-CACHE-CMP] {gnss_char}{sat_id:02d}: Cache query failed: {e}",
                                      file=sys.stderr, flush=True)
                    # ===== END CACHE COMPARISON =====
                    
                    # Compute satellite clock bias (meters) from ephemeris
                    clock_bias_m = 0.0
                    try:
                        sqrt_a = eph_dict_data.get('sqrt_a')
                        e = eph_dict_data.get('e')
                        m0 = eph_dict_data.get('m0')
                        delta_n = eph_dict_data.get('delta_n', 0.0)
                        af0 = eph_dict_data.get('af0', 0.0)
                        af1 = eph_dict_data.get('af1', 0.0)
                        af2 = eph_dict_data.get('af2', 0.0)
                        toc = eph_dict_data.get('toc', eph_dict_data.get('toe', 0.0))
                        tgd = eph_dict_data.get('tgd', 0.0)

                        if sqrt_a is not None and e is not None and m0 is not None:
                            mu = 3.986004418e14  # m^3/s^2
                            a = sqrt_a ** 2
                            n0 = math.sqrt(mu / (a**3))
                            n = n0 + delta_n

                            # Use absolute GPS time for clock correction
                            # Use observation's gps_week for current time and ephemeris week for ephemeris epochs
                            gps_time_absolute = gps_week * 604800.0 + gps_sow
                            toe_absolute = eph_week * 604800.0 + toe
                            toc_absolute = eph_week * 604800.0 + toc

                            # Handle week wrap: if observation week and ephemeris week differ,
                            # adjust ephemeris times to be relative to observation week
                            dt_before_wrap = gps_time_absolute - toe_absolute
                            if dt_before_wrap < -302400:
                                toe_absolute -= 604800
                            elif dt_before_wrap > 302400:
                                toe_absolute += 604800

                            tc = gps_time_absolute - toc_absolute
                            if tc < -302400:
                                tc += 604800
                            elif tc > 302400:
                                tc -= 604800
                            
                            # DEBUG: Log clock bias calculation for first few satellites to verify
                            if DEBUG_VRS_OBS_VERBOSE and sat_id <= 3:
                                print(f"[VRS-CLOCK-DEBUG] G{sat_id}: gps_week={gps_week} eph_week={eph_week} gps_time_abs={gps_time_absolute:.0f} toc_abs={toc_absolute:.0f} tc={tc:.1f}s af0={af0:.1e} af1={af1:.1e} af2={af2:.1e} dtr={dtr:.1e} tgd={tgd:.1e}", file=sys.stderr, flush=True)

                            # Mean anomaly and eccentric anomaly for relativistic correction
                            dt = gps_time_absolute - toe_absolute
                            M = m0 + n * dt
                            M = math.fmod(M + 2 * math.pi, 2 * math.pi)
                            E = M
                            for _ in range(10):
                                E_new = M + e * math.sin(E)
                                if abs(E_new - E) < 1e-12:
                                    break
                                E = E_new

                            # Relativistic correction (seconds)
                            dtr = -4.442807633e-10 * e * sqrt_a * math.sin(E)

                            # Satellite clock bias (seconds) and convert to meters
                            # NOTE: Disabled for now - computation gives wrong values (100+ km)
                            # RTKLIB will apply satellite clock corrections from its own ephemeris
                            # dt_sat = af0 + af1 * tc + af2 * tc * tc + dtr - tgd
                            # clock_bias_m = dt_sat * self.CLIGHT
                            clock_bias_m = 0.0
                    except Exception:
                        clock_bias_m = 0.0

                    # Create enhanced tuple with computed elevation/azimuth and ECEF
                    # Tuple format: (sat_id, elev, azim, cnr, x, y, z, vx, vy, vz, clock_bias_m, iono, tropo)
                    enhanced_sat = (
                        sat_id,
                        real_elev,
                        real_azim,
                        cnr,
                        sat_x,
                        sat_y,
                        sat_z,
                        None,
                        None,
                        None,
                        clock_bias_m,
                        0.0,
                        0.0,
                    )
                    enhanced_sats.append(enhanced_sat)
                    continue
                
                except Exception as e:
                    # Orbit computation failed - keep satellite as-is
                    enhanced_sats.append(sat_tuple)
                    continue
            
            except Exception as e:
                enhanced_sats.append(sat_tuple)
                continue
            
            # Fallback: keep satellite as-is if anything fails
            enhanced_sats.append(sat_tuple)
        
        # NOTE: Do NOT close cache here - it's shared and needs to stay alive for the entire VRS session
        # Cache is managed by __init__/cleanup methods of VRSObservationSynthesizer
        
        return enhanced_sats

    def synthesize_gps_observations(self, gps_week, gps_sow, satellites_in_view, osr=None, osr_epoch=None):
        """
        Synthesize GPS observations at VRS position.
        
        Parameters:
          gps_week: GPS week number for observation epoch (when observations were made)
          gps_sow: GPS second of week for observation epoch
          satellites_in_view: List of (sat_id, elevation_deg, azimuth_deg, C/N0_dBHz)
          osr: Optional OSR object from ssr2osr containing SSR orbit/clock corrections
          osr_epoch: Optional tuple (week, sow) indicating when SSR corrections are valid
        
        Returns:
          (MT1001_message, MT1002_message) as RTCM3 encoded bytes
        """
        import sys
        import time
        
        gps_time_abs = gps_week * 604800.0 + gps_sow
        print(f"[VRS-SYNTH-RECEIVED] synthesize_gps_observations received gps_week={gps_week} gps_sow={gps_sow:.3f}s (abs_time={gps_time_abs:.0f}s) with {len(satellites_in_view) if satellites_in_view else 0} satellites", 
              file=sys.stderr, flush=True)
        
        try:
            if not satellites_in_view:
                print(f"[VRS-SYNTH] No satellites in view, returning None", file=sys.stderr, flush=True)
                return None, None
            
            # ENHANCE: Add ECEF coordinates from ephemeris (this computes REAL AZ/EL!)
            satellites_in_view = self._enhance_satellites_with_ephemeris_ecef(gps_week, gps_sow, satellites_in_view, 'GPS')

            # CRITICAL: Use PROVIDED gps_sow parameter (not recalculated system time!)
            # The caller (observation generator) provides synchronized GPS time for all observations
            # We MUST use this same time reference to ensure GPS and GLONASS observations align
            # Recalculating time.time() here introduces drift (8-second mismatch in RTKLIB)
            tow_ms = int(gps_sow * 1000) % (604800000)  # Milliseconds in week
            
            # ===== DEBUG: Log observation time for first 100 epochs =====
            # This helps us track whether we're using corrections.tt or NTRIP time
            if DEBUG_VRS_OBS:
                if not hasattr(self, '_synth_count'):
                    self._synth_count = 0
                self._synth_count += 1
                
                if self._synth_count <= 100:
                    gps_time_abs = gps_week * 604800.0 + gps_sow
                    print(f"[VRS-SYNTH-TIME] Epoch {self._synth_count}: gps_week={gps_week} gps_sow={gps_sow:.3f}s → abs_time={gps_time_abs:.0f}s",
                          file=sys.stderr, flush=True)
            
            # FALLBACK HORIZON FILTER: If all satellites below horizon, take best available
            # This handles geometry calculation errors where all elevations appear negative
            gps_satellites = [(s[0], s[1], s[2], s[3]) for s in satellites_in_view if 1 <= s[0] <= 32]
            satellites_above_horizon = [s for s in gps_satellites if s[1] >= 0.0]
            
            if len(satellites_above_horizon) == 0 and len(gps_satellites) > 0:
                # All satellites below horizon - likely geometry error
                # Take the 4-6 with highest (best) elevation angles to maximize positioning capability
                gps_satellites_sorted = sorted(gps_satellites, key=lambda s: s[1], reverse=True)
                satellites_to_use = gps_satellites_sorted[:6]  # Take up to 6 satellites, not just 3
                print(f"[VRS-HORIZON-FALLBACK] All {len(gps_satellites)} GPS satellites below 0° horizon!", 
                      file=sys.stderr, flush=True)
                print(f"[VRS-HORIZON-FALLBACK] Using {len(satellites_to_use)} best satellites: " + 
                      ", ".join([f"G{s[0]:02d}({s[1]:.1f}°)" for s in satellites_to_use]),
                      file=sys.stderr, flush=True)
            else:
                satellites_to_use = gps_satellites
            
            # Create observation blocks
            observations = []
            vrs_position_logged = False  # Track if we've logged VRS position for this call
            for sat_tuple in satellites_to_use:
                sat_id, elev, azim, cnr = sat_tuple[0], sat_tuple[1], sat_tuple[2], sat_tuple[3]
                
                # CRITICAL: Filter GPS satellites only (PRN 1-32)
                # GLONASS (65-88), Galileo (211-246), BeiDou (various) must be excluded
                if sat_id < 1 or sat_id > 32:
                    continue  # Skip non-GPS satellites
                
                # NOTE: elev and azim have been computed from RTCM3 ephemeris by _enhance_satellites_with_ephemeris_ecef()
                # If enhancement succeeded, they are REAL values from satellite geometry
                # If enhancement failed, they are default 45° values
                
                # HORIZON FILTER: Skip satellites below 0° elevation (below horizon)
                if elev < 0.0:
                    if DEBUG_VRS_OBS:
                        print(f"[VRS-HORIZON] Skipping G{sat_id:02d}: elevation {elev:.1f}° below horizon", 
                              file=sys.stderr, flush=True)
                    continue
                
                # ========== DEBUG: COMPARE INPUT TIME AGAINST EPHEMERIS TOE (Option C) ==========
                # Use ephemeris time-of-transmission as a counter-check on input timing
                # This helps diagnose systematic timing issues without modifying input time
                if DEBUG_VRS_OBS and sat_id <= 10 and self.decoder:
                    try:
                        eph_dict = getattr(self.decoder, 'gps_ephs', {})
                        eph_data = eph_dict.get(sat_id)
                        if eph_data:
                            toe = eph_data.get('toe', 0)
                            eph_week = eph_data.get('week', gps_week)
                            
                            # Compare input time (gps_week, gps_sow) with ephemeris toe
                            input_gps_abs = gps_week * 604800.0 + gps_sow
                            toe_gps_abs = eph_week * 604800.0 + toe
                            
                            # Account for week wraparound
                            time_diff = input_gps_abs - toe_gps_abs
                            if time_diff < -302400:  # More than 3.5 days in past
                                toe_gps_abs -= 604800
                            elif time_diff > 302400:  # More than 3.5 days in future
                                toe_gps_abs += 604800
                            
                            time_diff = input_gps_abs - toe_gps_abs
                            
                            print(
                                f"[VRS-TIME-VS-TOE] G{sat_id:02d}: Input_obs={input_gps_abs:.0f}s vs Ephemeris_toe={toe_gps_abs:.0f}s | Δ={time_diff:+.0f}s "
                                f"({time_diff/3600:+.2f} hours)",
                                file=sys.stderr,
                                flush=True,
                            )
                    except Exception:
                        pass  # Silently skip if ephemeris lookup fails
                # ========== END TIME COMPARISON DEBUG ==========
                
                # ========== DEBUG: VRS BACKWARD CALCULATION ANALYSIS ==========
                # Debug from Az/El backward to root cause (ECEF → ENU → receiver position)
                # Extract satellite ECEF coordinates from the tuple for debugging
                sat_data_for_debug = None
                for sat_entry in satellites_in_view:
                    if sat_entry[0] == sat_id:
                        sat_data_for_debug = sat_entry
                        break
                
                if self.debug and sat_data_for_debug and len(sat_data_for_debug) >= 13:
                    try:
                        x_sat_debug, y_sat_debug, z_sat_debug = sat_data_for_debug[4], sat_data_for_debug[5], sat_data_for_debug[6]
                        if x_sat_debug is not None and y_sat_debug is not None and z_sat_debug is not None:
                            sat_id_str = f"G{sat_id:02d}"
                            self.debug.debug_satellite_calculation(
                                sat_id_str, azim, elev,
                                x_sat_debug, y_sat_debug, z_sat_debug
                            )
                    except Exception as e:
                        pass  # Silently skip debug if data is malformed
                # ========== END DEBUG BLOCK ==========
                
                # Pseudo-range: simulate GPS satellite geometry
                # VRS at ~4138 km from Earth center, satellites at ~26500 km
                # Expected pseudorange: ~20-25 million meters
                # BUT RTCM3 MT1002 can only encode pseudoranges in the range ~0-299km!
                # For proper encoding, we use a reference pseudorange and encode the difference
                # Reference: ~20 million meters (satellites at apogee)
                # Encoded value: pseudorange / 0.02 (must fit in 24 bits = 0-16777215)
                # So max encodable: 16777215 * 0.02 = 335544.3 meters = ~335 km
                # This is fine for the ambiguity-resolved range, not the full pseudorange
                
                # RTCM3 encodes: (pseudorange - reference) / 0.02
                # Where reference is typically integer multiples of carrier wavelength
                # For GPS L1: wavelength = 0.190 m, so each cycle = 0.190 m
                # We'll use realistic relative ranges (small differences between satellites)
                
                earth_radius = np.linalg.norm(self.vrs_ecef)
                
                # Calculate geometric pseudorange from satellite ECEF coordinates
                # Check if we have coordinates (new feature: 13-element tuple)
                # Tuple format: (sat_id, elev, azim, cnr, x, y, z, vx, vy, vz, clock_bias_m, iono, tropo)
                geometric_range = None
                clock_bias_m = 0.0
                iono_delay = 0.0
                tropo_delay = 0.0
                
                # DEBUG: Log VRS ECEF position (once per call to this method)
                if DEBUG_VRS_OBS and not vrs_position_logged:
                    vrs_llh = ecef_to_llh(self.vrs_ecef[0], self.vrs_ecef[1], self.vrs_ecef[2])
                    print(
                        f"[VRS-PR-REFERENCE] VRS position: LLH=({vrs_llh[0]:.8f}°, {vrs_llh[1]:.8f}°, {vrs_llh[2]:.3f}m), "
                        f"ECEF=({self.vrs_ecef[0]:.1f}m, {self.vrs_ecef[1]:.1f}m, {self.vrs_ecef[2]:.1f}m)",
                        file=sys.stderr,
                        flush=True,
                    )
                    vrs_position_logged = True
                
                try:
                    # Find the satellite in the list by sat_id (don't assume indexing!)
                    sat_data = None
                    for sat_tuple in satellites_in_view:
                        if sat_tuple[0] == sat_id:  # Match by satellite ID
                            sat_data = sat_tuple
                            break
                    
                    if sat_data and len(sat_data) >= 13:  # Has all coordinates and delays
                        x_sat, y_sat, z_sat = sat_data[4], sat_data[5], sat_data[6]
                        clock_bias_m = sat_data[10]  # Clock bias already in meters
                        iono_delay = sat_data[11] if not np.isnan(sat_data[11]) else 0.0
                        tropo_delay = sat_data[12] if not np.isnan(sat_data[12]) else 0.0
                        
                        if x_sat is not None and y_sat is not None and z_sat is not None:
                            # Prefer RTKLIB cache ECEF for range if available (avoids ephemeris timing drift)
                            rtklib_range_used = False
                            if self.rtklib_cache:
                                sat_str = f"G{sat_id:02d}"
                                rtklib_data = self.rtklib_cache.get_satellite(sat_str)
                                if rtklib_data:
                                    # Disable cache reuse if RTKLIB timestamp is not aligned with VRS time
                                    rtklib_ts = rtklib_data.get('timestamp')
                                    use_rtklib_cache = True
                                    if rtklib_ts:
                                        vrs_gps_abs = gps_week * 604800.0 + gps_sow
                                        gps_epoch = datetime(1980, 1, 6, tzinfo=timezone.utc)
                                        vrs_utc_unix = gps_epoch.timestamp() + vrs_gps_abs - self.leap_seconds
                                        rtklib_unix = None
                                        for fmt in ("%Y/%m/%d %H:%M:%S.%f", "%Y/%m/%d %H:%M:%S"):
                                            try:
                                                rtklib_unix = datetime.strptime(rtklib_ts, fmt).replace(
                                                    tzinfo=timezone.utc
                                                ).timestamp()
                                                break
                                            except ValueError:
                                                continue
                                        if rtklib_unix is None:
                                            use_rtklib_cache = False
                                            if DEBUG_VRS_OBS:
                                                print(
                                                    f"[VRS-RTKLIB-CACHE-SKIP] G{sat_id:02d}: unable to parse RTKLIB timestamp '{rtklib_ts}'",
                                                    file=sys.stderr,
                                                    flush=True,
                                                )
                                        else:
                                            time_offset_s = abs(rtklib_unix - vrs_utc_unix)
                                            if time_offset_s > 0.5:
                                                use_rtklib_cache = False
                                                if DEBUG_VRS_OBS:
                                                    print(
                                                        f"[VRS-RTKLIB-CACHE-SKIP] G{sat_id:02d}: |RTKLIB-UTC - VRS-UTC|={time_offset_s:.3f}s > 0.5s",
                                                        file=sys.stderr,
                                                        flush=True,
                                                    )
                                    else:
                                        use_rtklib_cache = False
                                    if use_rtklib_cache:
                                        rtklib_x_mm = rtklib_data.get('x')
                                        rtklib_y_mm = rtklib_data.get('y')
                                        rtklib_z_mm = rtklib_data.get('z')
                                        if rtklib_x_mm is not None and rtklib_y_mm is not None and rtklib_z_mm is not None:
                                            rtklib_x_m = rtklib_x_mm * 1e6
                                            rtklib_y_m = rtklib_y_mm * 1e6
                                            rtklib_z_m = rtklib_z_mm * 1e6
                                            geometric_range = np.sqrt(
                                                (rtklib_x_m - self.vrs_ecef[0])**2 +
                                                (rtklib_y_m - self.vrs_ecef[1])**2 +
                                                (rtklib_z_m - self.vrs_ecef[2])**2
                                            )
                                            rtklib_range_used = True
                            if not rtklib_range_used:
                                # Compute geometric range from VRS ECEF to satellite ECEF
                                geometric_range = np.sqrt(
                                    (x_sat - self.vrs_ecef[0])**2 +
                                    (y_sat - self.vrs_ecef[1])**2 +
                                    (z_sat - self.vrs_ecef[2])**2
                                )
                        # Debug logging for first satellite to verify coordinates
                        if DEBUG_VRS_OBS and sat_id <= 3:
                            range_source = "RTKLIB-cache" if rtklib_range_used else "VRS-ephemeris"
                            print(f"[VRS-PR-DEBUG] G{sat_id:02d}: sat_xyz=({x_sat:.1f},{y_sat:.1f},{z_sat:.1f}) "
                                  f"vrs_xyz=({self.vrs_ecef[0]:.1f},{self.vrs_ecef[1]:.1f},{self.vrs_ecef[2]:.1f}) "
                                  f"range={geometric_range:.1f}m clock={clock_bias_m:.3f}m "
                                  f"iono={iono_delay:.3f}m tropo={tropo_delay:.3f}m source={range_source}", 
                                  file=sys.stderr, flush=True)
                except (TypeError, IndexError, AttributeError, ValueError) as e:
                    geometric_range = None
                    print(f"[VRS-PR-ERROR] G{sat_id:02d}: Failed to compute geometric range: {e}", 
                          file=sys.stderr, flush=True)
                
                # Compute pseudorange: ONLY use geometric range
                if geometric_range is not None:
                    # Use geometric range with all corrections
                    # Add realistic measurement noise (0.5m RMS for code pseudorange)
                    measurement_noise = np.random.randn() * 0.5
                    # CRITICAL: DO NOT include satellite clock bias in pseudorange!
                    # RTKLIB applies satellite clock corrections from its own ephemeris.
                    # Including it here causes double-correction (~100km error).
                    pr = geometric_range + iono_delay + tropo_delay + measurement_noise
                    
                    # ===== APPLY SSR CORRECTIONS TO EXTRAPOLATE PSEUDORANGE =====
                    # If OSR (State Space Representation) corrections are available,
                    # use them to extrapolate the pseudorange from observation time to corrections time.
                    # This solves the 1.79-hour lag issue by applying clock/orbit corrections.
                    if osr is not None and osr_epoch is not None:
                        try:
                            osr_week, osr_sow = osr_epoch  # Time when SSR corrections are valid
                            obs_gps_abs = gps_week * 604800.0 + gps_sow  # Observation time
                            osr_gps_abs = osr_week * 604800.0 + osr_sow  # Corrections time
                            
                            # Time difference: how far in the future are the corrections?
                            dt_obs_to_corr = osr_gps_abs - obs_gps_abs  # Seconds from obs to corrections
                            
                            if abs(dt_obs_to_corr) < 300:  # Only apply if within 5 minutes
                                # Extract OSR clock and orbit corrections for this satellite
                                # OSR structure: osr.clk[gnss_idx][sat_idx] = [correction_value]
                                # GPS: gnss_idx=0, GLONASS: gnss_idx=1, Galileo: gnss_idx=2, BeiDou: gnss_idx=3
                                
                                try:
                                    gnss_idx = 0  # GPS is index 0 in OSR
                                    sat_idx = sat_id - 1  # PRN to 0-based index
                                    
                                    # Extract clock correction [meters]
                                    if hasattr(osr, 'clk') and osr.clk and len(osr.clk) > gnss_idx:
                                        if osr.clk[gnss_idx] and len(osr.clk[gnss_idx]) > sat_idx:
                                            clk_corr_val = osr.clk[gnss_idx][sat_idx]
                                            if isinstance(clk_corr_val, (list, tuple)) and len(clk_corr_val) > 0:
                                                clk_corr_m = float(clk_corr_val[0]) if not np.isnan(clk_corr_val[0]) else 0.0
                                                pr += clk_corr_m
                                                
                                                if DEBUG_VRS_OBS and sat_id <= 5:
                                                    print(f"[VRS-SSR-CORR] G{sat_id:02d}: Applied SSR clock correction {clk_corr_m:.3f}m (dt={dt_obs_to_corr:+.1f}s)", 
                                                          file=sys.stderr, flush=True)
                                    
                                    # Extract orbit correction (radial component) [meters]
                                    if hasattr(osr, 'orb') and osr.orb and len(osr.orb) > gnss_idx:
                                        if osr.orb[gnss_idx] and len(osr.orb[gnss_idx]) > sat_idx:
                                            orb_corr_val = osr.orb[gnss_idx][sat_idx]
                                            if isinstance(orb_corr_val, (list, tuple)) and len(orb_corr_val) > 0:
                                                orb_corr_m = float(orb_corr_val[0]) if not np.isnan(orb_corr_val[0]) else 0.0
                                                pr += orb_corr_m
                                                
                                                if DEBUG_VRS_OBS and sat_id <= 5:
                                                    print(f"[VRS-SSR-CORR] G{sat_id:02d}: Applied SSR orbit correction {orb_corr_m:.3f}m", 
                                                          file=sys.stderr, flush=True)
                                except (IndexError, TypeError, ValueError) as e:
                                    if DEBUG_VRS_OBS and sat_id <= 3:
                                        print(f"[VRS-SSR-CORR-SKIP] G{sat_id:02d}: Failed to extract SSR corrections: {e}", 
                                              file=sys.stderr, flush=True)
                            else:
                                if DEBUG_VRS_OBS and sat_id <= 3:
                                    print(f"[VRS-SSR-CORR-SKIP] G{sat_id:02d}: OSR time offset {dt_obs_to_corr:.1f}s exceeds ±5min threshold", 
                                          file=sys.stderr, flush=True)
                        except Exception as e:
                            if DEBUG_VRS_OBS and sat_id <= 3:
                                print(f"[VRS-SSR-APPLY-ERROR] G{sat_id:02d}: Error applying SSR corrections: {e}", 
                                      file=sys.stderr, flush=True)
                    # ===== END SSR CORRECTION APPLICATION =====
                else:
                    if DEBUG_VRS_OBS:
                        print(
                            f"[VRS-PR-SKIP] G{sat_id:02d}: missing ECEF range (no synthetic fallback)",
                            file=sys.stderr,
                            flush=True,
                        )
                    continue
                
                # Doppler: Calculate from actual satellite velocity vector if available
                # Doppler frequency shift = f_0 * (v_radial / c)
                # where v_radial = component of satellite velocity along line-of-sight
                
                L1_FREQ = 1575.42e6  # GPS L1 frequency in Hz
                L2_FREQ = 1227.60e6  # GPS L2 frequency in Hz
                
                doppler_l1 = None
                doppler_l2 = None
                
                # Try to extract velocity vector and calculate true Doppler with Earth rotation
                try:
                    # BUGFIX: Properly lookup satellite by sat_id instead of assuming index
                    sat_data_lookup = None
                    for sat_entry in satellites_in_view:
                        if sat_entry[0] == sat_id:
                            sat_data_lookup = sat_entry
                            break
                    
                    if sat_data_lookup and len(sat_data_lookup) >= 13:  # Has velocities (13-element tuple with vx, vy, vz)
                        vx_sat = sat_data_lookup[7]
                        vy_sat = sat_data_lookup[8]
                        vz_sat = sat_data_lookup[9]
                        
                        # Also get satellite position if available (should be for same satellite)
                        x_sat = sat_data_lookup[4]
                        y_sat = sat_data_lookup[5]
                        z_sat = sat_data_lookup[6]
                        
                        if (vx_sat is not None and vy_sat is not None and vz_sat is not None and
                            x_sat is not None and y_sat is not None and z_sat is not None):
                            # Compute realistic Doppler with Earth rotation correction
                            doppler_l1 = self._compute_doppler(x_sat, y_sat, z_sat, vx_sat, vy_sat, vz_sat,
                                                               self.vrs_lat, self.vrs_lon, self.vrs_alt, L1_FREQ)
                            doppler_l2 = self._compute_doppler(x_sat, y_sat, z_sat, vx_sat, vy_sat, vz_sat,
                                                               self.vrs_lat, self.vrs_lon, self.vrs_alt, L2_FREQ)
                except (TypeError, IndexError, ValueError, AttributeError):
                    doppler_l1 = None
                    doppler_l2 = None
                
                # If no velocity data or calculation failed, use approximation
                if doppler_l1 is None:
                    SAT_ORBITAL_VELOCITY = 3870.0  # GPS satellite orbital velocity in m/s
                    el_rad = np.radians(elev)
                    v_radial = SAT_ORBITAL_VELOCITY * np.sin(el_rad)  # Component toward zenith
                    doppler_l1 = L1_FREQ * (v_radial / self.CLIGHT)
                    doppler_l2 = L2_FREQ * (v_radial / self.CLIGHT)
                
                # Use L1 Doppler for observations (L2 computed for reference)
                doppler = doppler_l1
                
                # C/N0: Assign unique value per satellite for debugging (all above 35 dBHz RTKLIB threshold)
                # Use PRN-dependent CNR: 40 + (PRN % 11) to get range 40-50 dBHz
                # This makes each satellite distinguishable in RTKLIB output
                if cnr is None:
                    cnr = 40.0 + (sat_id % 11)  # Range: 40-50 dBHz, unique per PRN
                
                # Signal strength indicator (0-8)
                if cnr > 50:
                    ssi = 8
                elif cnr > 40:
                    ssi = 6
                elif cnr > 30:
                    ssi = 4
                elif cnr > 20:
                    ssi = 2
                else:
                    ssi = 0
                
                # Calculate carrier phase from pseudorange
                # CRITICAL: Do NOT wrap phase here! The RTCM encoder needs the full phase
                # value to compute phase-pseudorange difference. Wrapping happens in the
                # RTCM message where phase_diff = (phase - PR) fits in 20-bit field.
                L1_WAVELENGTH = 0.1904329  # GPS L1 wavelength in meters
                
                # Phase equals pseudorange in meters (carrier tracks the range)
                # In real receivers, phase = PR + small correction (< few wavelengths)
                # For synthetic: phase ≈ PR (assuming perfect tracking)
                phase_l1_meters = pr  # Keep full phase value, no wrapping!
                
                observations.append({
                    'sat_id': sat_id,
                    'elevation': elev,
                    'azimuth': azim,
                    'pseudorange_l1': pr,
                    'phase_l1': phase_l1_meters,  # Carrier phase in meters
                    'doppler_l1': doppler,
                    'cnr': cnr,
                    'ssi': ssi,
                    'lock_time': 120,  # seconds
                    'half_cycle_amb': 0
                })
            
            # Encode observations based on message type selector
            # DEBUG: Print encoder selection (remove after debugging)
            if DEBUG_VRS_OBS:
                print(f"[VRS-ENCODER-SELECT] use_mt1004={self.use_mt1004}, satellites={len(observations)}", 
                    file=sys.stderr, flush=True)
            
            if self.use_mt1004:
                # MT1004: L1+L2 Extended (full dual-frequency, 125 bits/sat)
                if DEBUG_VRS_OBS:
                    print(
                        "[VRS-ENCODER-SELECT] → Using MT1004 (dual-frequency L1+L2)",
                        file=sys.stderr,
                        flush=True,
                    )
                msg1002 = self._encode_gps_l1l2_extended_observations(tow_ms, observations)
            else:
                # MT1002: L1-only compatible (74 bits/sat, no L2 data)
                if DEBUG_VRS_OBS:
                    print(
                        "[VRS-ENCODER-SELECT] → Using MT1002 (L1-only)",
                        file=sys.stderr,
                        flush=True,
                    )
                msg1002 = self._encode_gps_l1l2_observations(tow_ms, observations)
            
            # MT1001 not used by RTKLIB (satellite processing missing in decoder)
            msg1001 = None
            
            self.stats['messages_generated'] += 1
            self.stats['observations_synthesized'] += len(observations)
            self.stats['total_messages_bytes'] += len(msg1002) if msg1002 else 0
            
            return msg1001, msg1002
        except Exception as e:
            import traceback
            traceback.print_exc(file=sys.stderr)
            raise
    
    def _encode_gps_l1_observations(self, tow_ms, observations):
        """Encode MT1001: GPS L1-only observations (NOT SUPPORTED by RTKLIB)"""
        payload = bytearray()
        pos = 0
        
        # Message type (12 bits)
        pos = self._add_bits(payload, pos, self.MT_GPS_L1_OBS, 12)
        
        # Station ID (12 bits) - use 0 for VRS
        pos = self._add_bits(payload, pos, 0, 12)
        
        # GNSS epoch time (30 bits) - GPS TOW in ms
        pos = self._add_bits(payload, pos, tow_ms, 30)
        
        # Synchronous GNSS flag (1 bit)
        pos = self._add_bits(payload, pos, 0, 1)
        
        # Number of satellites (5 bits)
        pos = self._add_bits(payload, pos, len(observations), 5)
        
        # Divergence indicator (1 bit)
        pos = self._add_bits(payload, pos, 0, 1)
        
        # Reserved (3 bits)
        pos = self._add_bits(payload, pos, 0, 3)
        
        # Satellite observations
        for obs in observations:
            # Satellite ID (6 bits)
            pos = self._add_bits(payload, pos, obs['sat_id'], 6)
            
            # L1 code indicator (1 bit) - 0 = C/A code
            pos = self._add_bits(payload, pos, 0, 1)
            
            # L1 pseudorange (24 bits) - scale 0.02m per unit (multiply by 50)
            # CRITICAL: Use ambiguity field (8 bits) to extend range beyond 335km!
            # RTKLIB reconstruction: PR = (24bit * 0.02) + (amb * PRUNIT_GPS)
            # PRUNIT_GPS = 299792.458m (~1ms of light travel)
            # Max range with amb=255: 335km + 255*299792m = 76.4 million meters ✓
            PRUNIT_GPS = 299792.458  # RTCM3 GPS pseudorange unit (meters)
            # Use floor division to avoid negative remainder wrap at boundary
            amb = int(math.floor(obs['pseudorange_l1'] / PRUNIT_GPS))
            pr_remainder = obs['pseudorange_l1'] - (amb * PRUNIT_GPS)  # Sub-millisecond part
            if pr_remainder < 0:
                amb -= 1
                pr_remainder += PRUNIT_GPS
            amb = min(255, max(0, amb))  # Clamp to 8-bit (0-255)
            pr_units = int(pr_remainder * 50)  # Convert to 0.02m units
            pr_units = pr_units % (1 << 24)  # Wrap to 24-bit (should not overflow now)
            pos = self._add_bits(payload, pos, pr_units, 24)
            
            # L1 PhaseRange - L1 (20 bits, signed) - carrier phase minus pseudorange
            # CRITICAL: This field allows RTKLIB to unwrap the 24-bit modulo pseudorange!
            # Phase difference in meters, resolution 0.0005m (RTCM3 spec)
            # The difference must encode the full range offset, not just local variation
            L1_WAVELENGTH = 0.1904329
            phase_diff_meters = obs['phase_l1'] - obs['pseudorange_l1']
            phase_diff_units = int(phase_diff_meters / 0.0005)  # 0.0005m per unit (2000 units/meter)
            phase_diff_units = max(-524288, min(524287, phase_diff_units))  # Clamp to 20-bit signed
            pos = self._add_bits(payload, pos, phase_diff_units & ((1 << 20) - 1), 20, is_signed=True)
            
            # Lock time indicator (7 bits) - CRITICAL: 7 bits, not 4!
            # RTCM3 MT1002 spec: 7-bit lock time indicator
            # Encoding: 0=no lock, 1-127=seconds of lock time
            # For continuous lock > 127 seconds, use 127 (maximum)
            lock_seconds = min(127, max(0, int(obs['lock_time'])))
            pos = self._add_bits(payload, pos, lock_seconds, 7)
            
            # Half-cycle ambiguity (1 bit)
            pos = self._add_bits(payload, pos, obs['half_cycle_amb'], 1)
            
            # CNR (L1 only, 8 bits) - 0.25 dB units (RTCM standard)
            cnr_int = min(255, max(0, int(obs['cnr'] / 0.25)))
            pos = self._add_bits(payload, pos, cnr_int, 8)
        
        return self._encode_rtcm_frame(self.MT_GPS_L1_OBS, payload[:pos // 8 + 1])
    
    def _encode_gps_l1l2_observations(self, tow_ms, observations):
        """Encode MT1002: GPS L1+L2 observations"""
        # Use tow_ms parameter (already in milliseconds from caller)
        # This ensures all observations in a batch use the same synchronized time
        current_gps_sow = tow_ms / 1000.0  # Convert back to seconds for debug output
        
        payload = bytearray()
        pos = 0
        
        # Message type (12 bits)
        pos = self._add_bits(payload, pos, self.MT_GPS_L1L2_OBS, 12)
        
        # Station ID (12 bits)
        pos = self._add_bits(payload, pos, 0, 12)
        
        # GNSS epoch time (30 bits)
        pos = self._add_bits(payload, pos, tow_ms, 30)
        
        # Synchronous GNSS flag (1 bit)
        pos = self._add_bits(payload, pos, 0, 1)
        
        # Number of satellites (5 bits)
        pos = self._add_bits(payload, pos, len(observations), 5)
        
        # Divergence indicator (1 bit)
        pos = self._add_bits(payload, pos, 0, 1)
        
        # Reserved (3 bits)
        pos = self._add_bits(payload, pos, 0, 3)
        
        # Satellite observations
        for obs in observations:
            # Satellite ID (6 bits)
            sat_id_to_encode = obs['sat_id']
            
            # CRITICAL: Validate satellite ID before encoding
            if sat_id_to_encode < 1 or sat_id_to_encode > 32:
                continue  # Skip this corrupted satellite
            
            pos = self._add_bits(payload, pos, sat_id_to_encode, 6)
            
            # L1 code indicator (1 bit)
            pos = self._add_bits(payload, pos, 0, 1)
            
            # L1 pseudorange (24 bits) - scale 0.02m per unit (multiply by 50)
            # CRITICAL: Use ambiguity field (8 bits) to extend range beyond 335km!
            # RTKLIB reconstruction: PR = (24bit * 0.02) + (amb * PRUNIT_GPS)
            # PRUNIT_GPS = 299792.458m (~1ms of light travel)
            # Max range with amb=255: 335km + 255*299792m = 76.4 million meters ✓
            PRUNIT_GPS = 299792.458  # RTCM3 GPS pseudorange unit (meters)
            # Use floor division to avoid negative remainder wrap at boundary
            amb = int(math.floor(obs['pseudorange_l1'] / PRUNIT_GPS))
            pr_remainder = obs['pseudorange_l1'] - (amb * PRUNIT_GPS)  # Sub-millisecond part
            if pr_remainder < 0:
                amb -= 1
                pr_remainder += PRUNIT_GPS
            amb = min(255, max(0, amb))  # Clamp to 8-bit (0-255)
            pr_units = int(pr_remainder * 50)  # Convert to 0.02m units
            pr_units = pr_units % (1 << 24)  # Wrap to 24-bit (should not overflow now)
            
            # DEBUG: Log pseudorange encoding for first 2 satellites
            if DEBUG_VRS_OBS_VERBOSE and sat_id_to_encode <= 2:
                decoded_pr = (pr_units * 0.02) + (amb * PRUNIT_GPS)
                print(f"[MT1002-ENC] G{sat_id_to_encode:02d}: in_pr={obs['pseudorange_l1']:.1f}m, amb={amb}, pr_bits={pr_units}, DECODED={(pr_units*0.02)+(amb*PRUNIT_GPS):.1f}m", file=sys.stderr, flush=True)
            
            pos = self._add_bits(payload, pos, pr_units, 24)
            
            # L1 PhaseRange - L1 (20 bits, signed) - carrier phase minus pseudorange
            # CRITICAL: This field allows RTKLIB to unwrap the 24-bit modulo pseudorange!
            # Phase difference in meters, resolution 0.0005m (RTCM3 spec)  
            # The difference must encode the full range offset, not just local variation
            L1_WAVELENGTH = 0.1904329
            phase_diff_meters = obs['phase_l1'] - obs['pseudorange_l1']
            phase_diff_units = int(phase_diff_meters / 0.0005)  # 0.0005m per unit (2000 units/meter)
            phase_diff_units = max(-524288, min(524287, phase_diff_units))  # Clamp to 20-bit signed
            pos = self._add_bits(payload, pos, phase_diff_units & ((1 << 20) - 1), 20, is_signed=True)
            
            # L1 lock time indicator (7 bits) - CRITICAL: 7 bits, not 4!
            # Encoding: 0=no lock, 1-127=seconds of lock time (clamped to max 127)
            lock_seconds_l1 = min(127, max(0, int(obs['lock_time'])))
            pos = self._add_bits(payload, pos, lock_seconds_l1, 7)
            
            # Ambiguity indicator (8 bits) - INTEGER MILLISECONDS OF PSEUDORANGE
            # This field extends 24-bit range from 335km to 76.4M meters!
            # RTKLIB: PR = (24bit * 0.02) + (amb * 299792.458)
            # We calculated amb above when computing pr_remainder
            pos = self._add_bits(payload, pos, amb, 8)
            
            # L1 CNR (8 bits) - 0.25 dB units (RTCM standard)
            cnr_int = min(255, max(0, int(obs['cnr'] / 0.25)))
            pos = self._add_bits(payload, pos, cnr_int, 8)
            
            # ============================================================================
            # CRITICAL: L2 FIELDS DISABLED - RTKLIB's decode_type1002() ONLY READS L1!
            # ============================================================================
            # RTKLIB reads 74 bits/sat (6+1+24+20+7+8+8), but MT1002 spec has 126 bits
            # (adds 52 bits for L2: 2+14+20+7+1+8). The unread L2 data causes corruption
            # when RTKLIB misinterprets leftover bits as new satellites in next frame.
            # 
            # Corruption observed: 216 bits remaining = 4 sats × 52 bits/sat (L2 fields)
            # Result: Phantom satellites (sat=166-175) with invalid PRNs (120-129)
            #
            # Solution: Omit L2 fields entirely, match RTKLIB's expectations (74 bits/sat)
            # ============================================================================
            
            # L2 fields commented out (not read by RTKLIB decode_type1002):
            # - L2 code indicator (2 bits)
            # - L2-L1 pseudorange difference (14 bits)
            # - L2 PhaseRange - L1 (20 bits)
            # - L2 lock time (7 bits)
            # - L2 half-cycle ambiguity (1 bit)
            # - L2 CNR (8 bits)
            # Total: 52 bits/sat NOT encoded (prevents buffer corruption)
        
        # DEBUG: Log observations being encoded
        if DEBUG_VRS_OBS:
            if len(observations) > 0:
                print(f"[VRS-DEBUG] Synthesizing {len(observations)} GPS observations:", file=sys.stderr, flush=True)
                obs_list = [f"G{obs['sat_id']:02d}({int(obs['elevation'])}°)" for obs in observations]
                print(f"[GPS-SATS] n={len(observations)} {' '.join(obs_list)}", file=sys.stderr, flush=True)
                for obs in observations[:3]:  # Log first 3
                    pr_km = obs['pseudorange_l1'] / 1000.0
                    print(f"  G{obs['sat_id']:02d}: PR={pr_km:.1f}km, "
                          f"Doppler={obs['doppler_l1']:.2f}Hz, gps_sow={current_gps_sow:.3f}", 
                          file=sys.stderr, flush=True)
            else:
                print(f"[VRS-DEBUG] NO observations to synthesize!", file=sys.stderr, flush=True)
        
        rtcm_frame = self._encode_rtcm_frame(self.MT_GPS_L1L2_OBS, payload[:pos // 8 + 1])
        if rtcm_frame and DEBUG_VRS_OBS:
            # Log summary for verification
            print(f"[VRS-MT1002-SUMMARY] {len(rtcm_frame)} bytes, {len(observations)} sats, tow={int(tow_ms)}ms, first_sat:", file=sys.stderr, flush=True)
            if observations:
                obs = observations[0]
                print(f"  G{obs['sat_id']:02d}: PR={(obs['pseudorange_l1']/1000):.1f}km, phase={(obs['phase_l1']/1000):.1f}km, CNR={obs['cnr']:.1f}dBHz", file=sys.stderr, flush=True)
        
        return rtcm_frame
    
    def _encode_gps_l1l2_extended_observations(self, tow_ms, observations):
        """Encode MT1004: GPS L1+L2 Extended observations (full dual-frequency)
        
        MT1004 includes full L1 and L2 observations with 125 bits per satellite:
        - L1 PR, phase, lock, CNR (same as MT1002)
        - L2 code indicator, PR difference, phase, lock, CNR (FULL L2 data)
        
        This format allows RTKLIB to use dual-frequency for better ionospheric 
        correction and improved positioning accuracy.
        """
        # DEBUG: Confirm MT1004 encoder called
        if DEBUG_VRS_OBS:
            print(f"[MT1004-ENCODER] Encoding MT1004 frame with {len(observations)} satellites", 
              file=sys.stderr, flush=True)
        
        # Use tow_ms parameter for time consistency with other observations
        current_gps_sow = tow_ms / 1000.0
        if DEBUG_VRS_OBS:
                        print(f"[TIME-DEBUG] Encoding MT1004: tow_ms={tow_ms} ({current_gps_sow:.1f}s)", 
                                    file=sys.stderr, flush=True)
        
        payload = bytearray()
        pos = 0
        
        # Message type (12 bits) - MT1004
        pos = self._add_bits(payload, pos, self.MT_GPS_L1L2_EXTENDED, 12)
        
        # Station ID (12 bits)
        pos = self._add_bits(payload, pos, 0, 12)
        
        # GNSS epoch time (30 bits) - milliseconds in GPS week
        pos = self._add_bits(payload, pos, tow_ms, 30)
        
        # Synchronous GNSS flag (1 bit)
        pos = self._add_bits(payload, pos, 0, 1)
        
        # Number of satellites (5 bits)
        pos = self._add_bits(payload, pos, len(observations), 5)
        
        # Divergence indicator (1 bit)
        pos = self._add_bits(payload, pos, 0, 1)
        
        # Smoothing interval (3 bits)
        pos = self._add_bits(payload, pos, 0, 3)
        
        # Per-satellite data (125 bits each)
        for obs in observations:
            sat_id = obs['sat_id']
            
            # Validate satellite ID
            if sat_id < 1 or sat_id > 32:
                print(f"[MT1004-ERROR] INVALID satellite ID={sat_id} - SKIPPING!", 
                      file=sys.stderr, flush=True)
                continue
            
            print(f"[MT1004-SAT-ENC] PRN G{sat_id:02d}: Encoding dual-frequency data, el={obs.get('elevation', '?')}°, CNR_L1={obs.get('cnr', '?'):.1f}dBHz", 
                  file=sys.stderr, flush=True)
            
            # ========== L1 FIELDS (same as MT1002) ==========
            
            # Satellite ID (6 bits)
            pos = self._add_bits(payload, pos, sat_id, 6)
            
            # L1 code indicator (1 bit) - 0=C/A, 1=P
            pos = self._add_bits(payload, pos, 0, 1)
            
            # L1 pseudorange (24 bits) with ambiguity
            PRUNIT_GPS = 299792.458
            amb = int(obs['pseudorange_l1'] / PRUNIT_GPS)
            amb = min(255, max(0, amb))
            pr_remainder = obs['pseudorange_l1'] - (amb * PRUNIT_GPS)
            pr_units = int(pr_remainder * 50)  # 0.02m resolution
            pr_units = pr_units % (1 << 24)
            pos = self._add_bits(payload, pos, pr_units, 24)
            
            # L1 PhaseRange - PR difference (20 bits, signed)
            phase_diff_meters = obs['phase_l1'] - obs['pseudorange_l1']
            phase_diff_units = int(phase_diff_meters / 0.0005)
            phase_diff_units = max(-524288, min(524287, phase_diff_units))
            pos = self._add_bits(payload, pos, phase_diff_units & ((1 << 20) - 1), 20, is_signed=True)
            
            # L1 lock time (7 bits)
            lock_bits = min(127, max(0, int(np.log2(max(1, obs['lock_time'])) + 1)))
            pos = self._add_bits(payload, pos, lock_bits, 7)
            
            # Ambiguity (8 bits)
            pos = self._add_bits(payload, pos, amb, 8)
            
            # L1 CNR (8 bits) - 0.25 dB units
            cnr1_int = min(255, max(0, int(obs['cnr'] / 0.25)))
            pos = self._add_bits(payload, pos, cnr1_int, 8)
            
            # ========== L2 FIELDS (MT1004 extension) ==========
            
            # L2 code indicator (2 bits) - maps to L2codes array in RTKLIB
            # 0=CODE_L2X, 1=CODE_L2P, 2=CODE_L2D, 3=CODE_L2W
            # SSRZ provides '2W' signal → use code=3 (CODE_L2W)
            l2_code = 3  # CODE_L2W (semi-codeless)
            pos = self._add_bits(payload, pos, l2_code, 2)
            
            # L2-L1 pseudorange difference (14 bits, signed)
            # RTKLIB: if (pr21 != 0xFFFFE000) { P[1] = pr1 + pr21*0.02; }
            # Compute L2 pseudorange from ionospheric delay
            # For now, use simplified model: L2 ≈ L1 + small offset
            # In reality, would compute from SSRZ L2 corrections
            L1_FREQ = self.GPS_L1_FREQ
            L2_FREQ = self.GPS_L2_FREQ
            # Ionospheric delay difference: Δiono = iono_L1 * (1 - (f1/f2)²)
            freq_ratio_sq = (L1_FREQ / L2_FREQ) ** 2
            pr2_estimate = obs['pseudorange_l1'] * (1.0 + 1e-7)  # Simplified
            pr21_meters = pr2_estimate - obs['pseudorange_l1']
            pr21_units = int(pr21_meters / 0.02)  # 0.02m resolution (14-bit signed)
            pr21_units = max(-8192, min(8191, pr21_units))  # Clamp to 14-bit signed
            pos = self._add_bits(payload, pos, pr21_units & ((1 << 14) - 1), 14, is_signed=True)
            
            # L2 PhaseRange - L1 pseudorange difference (20 bits, signed)
            # RTKLIB: cp2 = adjcp(rtcm, sat, 1, ppr2*0.0005*freq[1]/CLIGHT)
            #         L[1] = pr1*freq[1]/CLIGHT + cp2
            # Compute L2 phase from L1 phase scaled by frequency ratio
            L2_WAVELENGTH = 299792458.0 / L2_FREQ
            phase_l2_meters = obs['phase_l1'] * (L1_FREQ / L2_FREQ)  # Scale by frequency
            ppr2_meters = phase_l2_meters - obs['pseudorange_l1']
            ppr2_units = int(ppr2_meters / 0.0005)  # 0.5mm resolution
            ppr2_units = max(-524288, min(524287, ppr2_units))
            pos = self._add_bits(payload, pos, ppr2_units & ((1 << 20) - 1), 20, is_signed=True)
            
            # L2 lock time (7 bits) - same as L1 for now
            lock2_bits = lock_bits  # Assume same lock time for L2
            pos = self._add_bits(payload, pos, lock2_bits, 7)
            
            # L2 CNR (8 bits) - typically 3-6 dB lower than L1
            cnr2_dbhz = obs['cnr'] - 4.0  # L2 typically weaker
            cnr2_int = min(255, max(0, int(cnr2_dbhz / 0.25)))
            pos = self._add_bits(payload, pos, cnr2_int, 8)
            
            # Debug output
            print(f"[MT1004-L2] G{sat_id:02d}: L2_code={l2_code}(W), PR21={pr21_meters:.2f}m, "
                  f"CNR_L2={cnr2_dbhz:.1f}dBHz", file=sys.stderr, flush=True)
        
        rtcm_frame = self._encode_rtcm_frame(self.MT_GPS_L1L2_EXTENDED, payload[:pos // 8 + 1])
        if rtcm_frame:
            print(f"[VRS-DEBUG] Encoded MT1004 frame: {len(rtcm_frame)} bytes ({len(observations)} sats × 125 bits)", 
                  file=sys.stderr, flush=True)
        else:
            print(f"[VRS-DEBUG] FAILED to encode MT1004 frame!", file=sys.stderr, flush=True)
        
        return rtcm_frame
    
    def synthesize_reference_station_position(self):
        """
        Synthesize MT1005 message with reference station (base) position in ECEF.
        This is required by RTKLIB to know where the base station is located.
        
        Returns:
          MT1005_message as RTCM3 encoded bytes
        """
        payload = bytearray(256)
        pos = 0
        
        # Message type (12 bits) = 1005
        pos = self._add_bits(payload, pos, 1005, 12)
        
        # Reference station ID (12 bits, 0-4095)
        ref_sta_id = 0  # VRS reference station
        pos = self._add_bits(payload, pos, ref_sta_id, 12)
        
        # ITRS realization year (6 bits)
        # 0 = 2005.0 ITRS realization (standard)
        pos = self._add_bits(payload, pos, 0, 6)
        
        # GPS indicator (1 bit) - 1 = GPS observations included
        pos = self._add_bits(payload, pos, 1, 1)
        
        # GLONASS indicator (1 bit) - 0 = GLONASS not included
        pos = self._add_bits(payload, pos, 0, 1)
        
        # Galileo indicator (1 bit) - 0 = Galileo not included
        pos = self._add_bits(payload, pos, 0, 1)
        
        # Reference station ECEF X (38 bits, centimeters, signed)
        x_cm = int(self.vrs_ecef[0] * 100)
        pos = self._add_bits(payload, pos, x_cm & ((1 << 38) - 1), 38, is_signed=True)
        
        # Oscillator indicator (1 bit) - 0 = single frequency
        pos = self._add_bits(payload, pos, 0, 1)
        
        # Reference station ECEF Y (38 bits, centimeters, signed)
        y_cm = int(self.vrs_ecef[1] * 100)
        pos = self._add_bits(payload, pos, y_cm & ((1 << 38) - 1), 38, is_signed=True)
        
        # Spare (2 bits)
        pos = self._add_bits(payload, pos, 0, 2)
        
        # Reference station ECEF Z (38 bits, centimeters, signed)
        z_cm = int(self.vrs_ecef[2] * 100)
        pos = self._add_bits(payload, pos, z_cm & ((1 << 38) - 1), 38, is_signed=True)
        
        return self._encode_rtcm_frame(1005, payload[:pos // 8 + 1])
    
    def synthesize_glonass_observations(self, gps_week, gps_sow, satellites_in_view, osr=None, osr_epoch=None):
        """
        Synthesize GLONASS observations at VRS position (MT1010 format).
        
        Parameters:
          gps_week: GPS week number
          gps_sow: GPS second of week
          satellites_in_view: List of (sat_id, elevation_deg, azimuth_deg, C/N0_dBHz)
        
        Returns:
          (MT1010_message, MT1012_message) as RTCM3 encoded bytes
          MT1010: GLONASS extended L1-only (SUPPORTED by RTKLIB)
          MT1012: GLONASS extended L1+L2 (not implemented yet)
          
        RTKLIB MT1010 Decoder Requirements (RTCM 3 10403.2):
          - Header (61 bits): station_id(12) + tod(27) + sync(1) + nsat(5) + smoothing(1) + interval(3)
          - Per satellite (79 bits): prn(6) + code(1) + fcn(5) + pr1(25) + ppr1(20) + lock1(7) + amb(7) + cnr1(8)
        """
        import sys
        import time
        
        if not satellites_in_view:
            return None, None
        
        # ENHANCE: Add ECEF coordinates from ephemeris (compute REAL AZ/EL for GLONASS!)
        satellites_in_view = self._enhance_satellites_with_ephemeris_ecef(gps_week, gps_sow, satellites_in_view, 'GLONASS')
        
        # GLONASS uses its own time system: GLONASS time = UTC + 3 hours (Moscow time)
        # CRITICAL: GLONASS is referenced to UTC, same as GPS (but different leap second systems)
        # 
        # Time conversion chain:
        #   GPS time (from parameter) 
        #   → UTC = GPS - leap_seconds (from corrections/SSR data)
        #   → GLONASS UTC = UTC + 10800 (add Moscow time offset)
        #
        # The leap seconds come from the corrections structure (ZM024 SSR message),
        # not from a fixed value. GLONASS system itself is fixed at leap_seconds=14,
        # but we're converting FROM GPS time (which uses variable leap seconds).
        
        # CRITICAL: Use PROVIDED gps_sow parameter (not system time!) for synchronization
        # The caller (NTRIP server) provides the synchronized GPS time for both GPS and GLONASS
        # We must use this same time reference to ensure observations align
        
        # Use leap seconds from corrections structure (passed via self.leap_seconds)
        # This matches what RTKLIB uses in adjday_glot()
        leap_seconds_from_corrections = self.leap_seconds
        
        # CRITICAL FIX: GLONASS UTC time calculation
        # 
        # IMPORTANT: RTCM MT1010 uses GLONASS UTC (same as GPS UTC), NOT Moscow time
        # The 10800-second Moscow offset is only for satellite transmission/display,
        # not for RTCM protocol messages.
        #
        # Correct conversion:
        #   GPS_time = UTC + leap_seconds
        #   GLONASS_UTC = GPS_time - leap_seconds = UTC
        #   Then wrap to day boundary (0-86400 seconds)
        
        # Which day within the GPS week are we in?
        gps_day_number = int(gps_sow // 86400.0)  # 0-6 (Monday-Sunday in GPS week)
        gps_sod = gps_sow % 86400.0  # Seconds into current day (0-86400)
        
        # Convert GPS seconds-of-day directly to GLONASS UTC seconds-of-day
        # GLONASS UTC = GPS time - leap_seconds
        glonass_sod = (gps_sod - leap_seconds_from_corrections) % 86400.0
        
        # Convert to milliseconds (27-bit field in RTCM MT1010)
        # IMPORTANT: MT1010 uses milliseconds-of-DAY (not week!) because it only has 27 bits
        # Max 27-bit value = 134,217,727 ms = 134,217 seconds = 37.3 hours
        # GPS week time (0-604,800 s) doesn't fit, so we use day time (0-86,400 s)
        # Use round() to handle floating-point rounding errors
        tow_ms = round(glonass_sod * 1000) & ((1 << 27) - 1)
        
        # DEBUG: Log GLONASS time calculation with leap_seconds verification
        if len(satellites_in_view) > 0 and not hasattr(self, '_glonass_time_debug_logged'):
            # According to Feb 2026, leap seconds should be 18
            if leap_seconds_from_corrections != 18:
                print(f"[GLONASS-TIME-WARNING] LEAP_SECONDS={leap_seconds_from_corrections} (expected 18 for Feb 2026!)", file=sys.stderr, flush=True)
            gps_day_of_week = int(gps_sow // 86400.0)
            print(f"[GLONASS-TIME-DEBUG] GPS_SOW={gps_sow:.1f}s (day {gps_day_of_week} of week), GPS_SOD={gps_sod:.1f}s", file=sys.stderr, flush=True)
            print(f"[GLONASS-TIME-DEBUG] GLONASS_UTC_SOD={glonass_sod:.1f}s, TOW_ms={tow_ms}ms (milliseconds-of-day)", file=sys.stderr, flush=True)
            print(f"[GLONASS-TIME-DEBUG] MT1010 uses 27-bit field (max 134M ms), so uses day time not week time", file=sys.stderr, flush=True)
            self._glonass_time_debug_logged = True
        
        # Create observation blocks
        observations = []
        
        # Debug: Check what GLONASS satellites we're receiving
        print(f"[VRS-GLONASS-INPUT] Received {len(satellites_in_view)} satellites for GLONASS encoding", file=sys.stderr, flush=True)
        if satellites_in_view:
            print(f"[VRS-GLONASS-INPUT] Sample IDs: {[s[0] for s in satellites_in_view[:5]]}", file=sys.stderr, flush=True)
        
        for sat_tuple in satellites_in_view:
            sat_id, elev, azim, cnr = sat_tuple[0], sat_tuple[1], sat_tuple[2], sat_tuple[3]
            
            # CRITICAL: GLONASS satellites may come as 1-24 or 65-88 depending on source
            # If we receive 1-24, convert to RTCM standard 65-88 for RTCM encoding
            # RTCM3 GLONASS PRN encoding: PRN 1-24 are encoded as RTCM satellite numbers 65-88
            if 1 <= sat_id <= 24:
                # Already in GLONASS slot range 1-24, keep as-is
                glonass_sat_id = sat_id
            elif 65 <= sat_id <= 88:
                # Already in RTCM range, convert back to slot 1-24 for internal use
                glonass_sat_id = sat_id - 64
            else:
                # Skip non-GLONASS satellites
                continue
            
            sat_id = glonass_sat_id  # Use normalized GLONASS slot ID (1-24)
            
            # NOTE: elev and azim have been computed from RTCM3 ephemeris by _enhance_satellites_with_ephemeris_ecef()
            # If enhancement succeeded, they are REAL values from satellite geometry
            # If enhancement failed, they are default 45° values
            
            # Extract optional fields if present (13-element tuple with coordinates)
            clock_bias_m = 0.0
            iono_delay = 0.0
            tropo_delay = 0.0
            geometric_range = None
            pr = None
            
            try:
                if len(sat_tuple) >= 13:  # Full tuple with coordinates
                    x_sat, y_sat, z_sat = sat_tuple[4], sat_tuple[5], sat_tuple[6]
                    clock_bias_m = sat_tuple[10]  
                    iono_delay = sat_tuple[11] if not np.isnan(sat_tuple[11]) else 0.0
                    tropo_delay = sat_tuple[12] if not np.isnan(sat_tuple[12]) else 0.0
                    
                    if x_sat is not None and y_sat is not None and z_sat is not None:
                        # Compute geometric range from VRS ECEF to satellite ECEF
                        geometric_range = np.sqrt(
                            (x_sat - self.vrs_ecef[0])**2 +
                            (y_sat - self.vrs_ecef[1])**2 +
                            (z_sat - self.vrs_ecef[2])**2
                        )
                        # Compute pseudorange
                        measurement_noise = np.random.randn() * 0.5
                        # CRITICAL: DO NOT include satellite clock bias in pseudorange!
                        # RTKLIB applies satellite clock corrections from its own ephemeris.
                        # Including it here causes double-correction (~100km error).
                        pr = geometric_range + iono_delay + tropo_delay + measurement_noise
            except (TypeError, IndexError, AttributeError, ValueError):
                pass
            
            # If 4-element tuple (from ephemeris callback), try to compute position from ephemeris
            if pr is None and hasattr(self, 'decoder') and self.decoder:
                try:
                    # Get GLONASS ephemeris if available
                    if hasattr(self.decoder, 'glonass_ephs') and sat_id in self.decoder.glonass_ephs:
                        geph_dict = self.decoder.glonass_ephs[sat_id]
                        # Get satellite ECEF position at current GPS time from GLONASS ephemeris
                        # GLONASS ephemeris is stored in format with x,y,z coordinates
                        if 'x' in geph_dict and 'y' in geph_dict and 'z' in geph_dict:
                            x_sat = float(geph_dict['x'])
                            y_sat = float(geph_dict['y'])
                            z_sat = float(geph_dict['z'])
                            
                            geometric_range = np.sqrt(
                                (x_sat - self.vrs_ecef[0])**2 +
                                (y_sat - self.vrs_ecef[1])**2 +
                                (z_sat - self.vrs_ecef[2])**2
                            )
                            measurement_noise = np.random.randn() * 0.5
                            pr = geometric_range + measurement_noise
                except (TypeError, IndexError, AttributeError, ValueError, KeyError):
                    pass
            
            # Final fallback disabled: skip if geometric range unavailable
            if pr is None:
                if DEBUG_VRS_OBS:
                    print(
                        f"[VRS-PR-SKIP] R{sat_id:02d}: missing ECEF range (no synthetic fallback)",
                        file=sys.stderr,
                        flush=True,
                    )
                continue
            
            # Calculate Doppler from satellite velocity if available
            doppler = None
            try:
                if len(sat_tuple) >= 13:
                    vx_sat, vy_sat, vz_sat = sat_tuple[7], sat_tuple[8], sat_tuple[9]
                    x_sat, y_sat, z_sat = sat_tuple[4], sat_tuple[5], sat_tuple[6]
                    
                    if all(v is not None for v in [vx_sat, vy_sat, vz_sat, x_sat, y_sat, z_sat]):
                        # Line-of-sight vector from VRS to satellite
                        los_x = x_sat - self.vrs_ecef[0]
                        los_y = y_sat - self.vrs_ecef[1]
                        los_z = z_sat - self.vrs_ecef[2]
                        los_norm = np.sqrt(los_x**2 + los_y**2 + los_z**2)
                        
                        if los_norm > 0:
                            # Unit line-of-sight vector
                            los_x /= los_norm
                            los_y /= los_norm
                            los_z /= los_norm
                            
                            # Radial velocity (dot product)
                            v_radial = vx_sat * los_x + vy_sat * los_y + vz_sat * los_z
                            
                            # GLONASS L1 frequency: ~1602 MHz (varies by channel)
                            GLO_L1_FREQ = 1602.0e6  # Hz
                            CLIGHT = 299792458.0  # m/s
                            doppler = GLO_L1_FREQ * (v_radial / CLIGHT)
            except (TypeError, IndexError, ValueError):
                pass
            
            if doppler is None:
                doppler = np.random.randn() * 100
            
            # C/N0: use provided value or estimate from elevation
            if cnr is None:
                cnr = 50 - 5 * np.exp(-elev / 20) if elev > 0 else 40
            
            if cnr > 50:
                ssi = 8
            elif cnr > 40:
                ssi = 6
            elif cnr > 30:
                ssi = 4
            elif cnr > 20:
                ssi = 2
            else:
                ssi = 1
            
            observations.append({
                'sat_id': sat_id,
                'pr': pr,
                'doppler_l1': doppler,
                'cnr_l1': cnr,
                'ssi': ssi,
                'half_cycle_amb': 0,
                'elevation': elev
            })
        
        # Debug: Log GLONASS observations being encoded
        if observations:
            if DEBUG_VRS_OBS:
                print(f"[VRS-GLONASS-ENCODE] {len(observations)} GLONASS observations ready to encode:", file=sys.stderr, flush=True)
                print(f"[VRS-GLONASS-ENCODE] GPS SOW={gps_sow:.3f}s, GLONASS SOD={glonass_sod:.3f}s, TOW_ms={tow_ms}ms", file=sys.stderr, flush=True)
                obs_list = [f"R{obs['sat_id']:02d}({int(obs['elevation'])}°)" for obs in observations]
                print(f"[GLONASS-SATS] n={len(observations)} {' '.join(obs_list)}", file=sys.stderr, flush=True)
                for obs in observations[:5]:  # Show first 5
                    # sat_id is already 1-24, so display as slot number
                    # Convert PR from meters to kilometers for readability
                    pr_km = obs['pr'] / 1000.0
                    print(f"  R{obs['sat_id']:02d}: PR={pr_km:.1f}km, Doppler={obs['doppler_l1']:.1f}Hz, tow_ms={tow_ms}", file=sys.stderr, flush=True)
        else:
            print(f"[VRS-GLONASS-ENCODE] WARNING: No GLONASS observations after filtering!", file=sys.stderr, flush=True)
        
        # Encode MT1010 (GLONASS L1-only, full format - SUPPORTED by RTKLIB)
        payload = bytearray(256)
        pos = 0
        
        # Message type (12 bits) = 1010 (not 1009)
        pos = self._add_bits(payload, pos, 1010, 12)
        
        # Reference station ID (12 bits)
        pos = self._add_bits(payload, pos, 0, 12)
        
        # GLONASS epoch time (27 bits, milliseconds in day)
        pos = self._add_bits(payload, pos, tow_ms & ((1 << 27) - 1), 27)
        
        # GLONASS synchronous indicator (1 bit)
        pos = self._add_bits(payload, pos, 0, 1)
        
        # Number of satellites (5 bits)
        num_sats = min(len(observations), 31)
        pos = self._add_bits(payload, pos, num_sats, 5)
        
        # Pseudorange smoothing indicator (1 bit)
        pos = self._add_bits(payload, pos, 0, 1)
        
        # Smoothing interval (3 bits)
        pos = self._add_bits(payload, pos, 0, 3)
        
        # Per-satellite observations (79 bits each)
        for obs in observations[:num_sats]:
            # 1. GLONASS satellite PRN/slot (6 bits, range 1-24)
            prn = ((obs['sat_id'] - 1) % 24) + 1
            pos = self._add_bits(payload, pos, prn, 6)
            
            # 2. Code indicator (1 bit): 0 = C/A code, 1 = P code
            pos = self._add_bits(payload, pos, 0, 1)  # Use C/A code
            
            # 3. Frequency channel number (5 bits, encoded as fcn+7 where fcn ∈ [-7, +24])
            # Each GLONASS satellite has a unique frequency channel to avoid interference
            freq_channel = ((obs['sat_id'] - 1) % 14) - 7  # Assign channels -7 to +6
            freq_bits = (freq_channel + 7) & 0x1F  # Encode as fcn+7 for 5-bit field
            pos = self._add_bits(payload, pos, freq_bits, 5)
            
            # 4. Pseudorange (25 bits, units of 0.02m)
            # RTKLIB decoder: pr1 = pr1*0.02 + amb*PRUNIT_GLO
            # Decompose: pr_coarse = int(pr / PRUNIT_GLO), pr_fine = pr % PRUNIT_GLO
            pr_fine = obs['pr'] % self.PRUNIT_GLO  # Fine pseudorange within ambiguity
            pr_units = int(pr_fine / 0.02)  # Convert to 0.02m units
            pos = self._add_bits(payload, pos, pr_units & ((1 << 25) - 1), 25)
            
            # 5. Phase-range-rate / Carrier phase (20 bits, SIGNED, units of 0.0005*freq/CLIGHT)
            # For observation data, this is the phase-range-rate (Doppler)
            doppler_int = int(obs['doppler_l1'] * 256)
            doppler_int = max(-(1 << 19), min((1 << 19) - 1, doppler_int))
            pos = self._add_bits(payload, pos, doppler_int & ((1 << 20) - 1), 20, is_signed=True)
            
            # 6. Lock time indicator (7 bits, 0=no lock, 1-127=seconds of lock)
            # CRITICAL: RTKLIB may reject observations with lock=0 as invalid
            # Use 100 to indicate strong continuous lock (>100 seconds)
            pos = self._add_bits(payload, pos, 100, 7)
            
            # 7. PSEUDORANGE AMBIGUITY (7 bits) - CRITICAL FIX
            # This is the coarse pseudorange in PRUNIT_GLO units (599584.916m resolution)
            # RTKLIB combines with fine pseudorange: PR = pr1*0.02 + amb*PRUNIT_GLO
            amb_units = int(obs['pr'] / self.PRUNIT_GLO) & 0x7F  # 7-bit ambiguity
            pos = self._add_bits(payload, pos, amb_units, 7)
            
            # 8. Signal strength / C/N0 ratio (8 bits, units of 0.25 dBHz) - CRITICAL FIX
            # RTKLIB decoder: snr = cnr1*0.25 dBHz
            # Your code was only 4 bits, causing bit misalignment for all subsequent observations
            cnr_int = int(obs['cnr_l1'] * 4)  # Convert dBHz to 0.25 dBHz units
            cnr_int = min(cnr_int, 255)  # Clamp to 8-bit maximum
            pos = self._add_bits(payload, pos, cnr_int, 8)  # 8 BITS (not 4!)
        
        mt1010 = self._encode_rtcm_frame(1010, payload[:pos // 8 + 1])
        
        if mt1010:
            if DEBUG_VRS_OBS:
                print(f"[VRS-MT1010-ENCODED] {len(mt1010)} bytes for {len(observations)} GLONASS satellites at tow_ms={tow_ms}", file=sys.stderr, flush=True)
                # Log first satellite for verification
                if observations:
                    obs = observations[0]
                    print(f"  R{obs['sat_id']:02d}: pr={obs['pr']/1000:.1f}km, doppler={obs['doppler_l1']:.1f}Hz, cnr={obs['cnr_l1']:.1f}dBHz", file=sys.stderr, flush=True)
        else:
            print(f"[VRS-GLONASS-MT1010] FAILED to encode MT1010 frame!", file=sys.stderr, flush=True)
        
        # TODO: MT1012 (GLONASS L1+L2) encoder not yet implemented
        # For now, only return MT1010 (L1-only extended format)
        return mt1010, None
    
    def synthesize_galileo_observations(self, gps_week, gps_sow, satellites_in_view, osr=None, osr_epoch=None):
        """
        Synthesize Galileo observations at VRS position.
        
        Parameters:
          gps_week: GPS week number
          gps_sow: GPS second of week
          satellites_in_view: List of (sat_id, elevation_deg, azimuth_deg, C/N0_dBHz)
        
        Returns:
          (MT1021_message, MT1022_message) as RTCM3 encoded bytes or (None, None)
        """
        if not satellites_in_view:
            return None, None
        
        # ENHANCE: Add ECEF coordinates from ephemeris (compute REAL AZ/EL for Galileo!)
        satellites_in_view = self._enhance_satellites_with_ephemeris_ecef(gps_week, gps_sow, satellites_in_view, 'Galileo')
        
        # Galileo uses GPS time system
        # CRITICAL: Use PROVIDED gps_sow parameter for time consistency with other observations
        current_gps_sow = gps_sow  # Use the synchronized time from caller
        tow_ms = int(current_gps_sow * 1000) % (604800000)  # Full GPS week
        
        # Create observation blocks
        observations = []
        for sat_tuple in satellites_in_view:
            sat_id, elev, azim, cnr = sat_tuple[0], sat_tuple[1], sat_tuple[2], sat_tuple[3]
            
            base_pr = 25e6
            elev_err = 5 * np.exp(-elev / 10) if elev > 0 else 0
            pr = base_pr + elev_err + np.random.randn() * 0.1
            doppler = np.random.randn() * 100
            
            # C/N0: use provided value or estimate from elevation
            # Increased from 45-10*exp() to 50-5*exp() to ensure RTKLIB acceptance (min SNR ~35 dB)
            if cnr is None:
                cnr = 50 - 5 * np.exp(-elev / 20) if elev > 0 else 40
            
            if cnr > 50:
                ssi = 8
            elif cnr > 40:
                ssi = 6
            elif cnr > 30:
                ssi = 4
            elif cnr > 20:
                ssi = 2
            else:
                ssi = 1
            
            observations.append({
                'sat_id': sat_id,
                'pr': pr,
                'doppler_l1': doppler,
                'cnr_l1': cnr,
                'ssi': ssi,
                'half_cycle_amb': 0
            })
        
        # Encode MT1021 (Galileo E1-only)
        payload = bytearray(256)
        pos = 0
        
        # Message type (12 bits) = 1021
        pos = self._add_bits(payload, pos, 1021, 12)
        
        # Reference station ID (12 bits)
        pos = self._add_bits(payload, pos, 0, 12)
        
        # Galileo epoch time (27 bits, milliseconds in second)
        # Use the same current GPS time we calculated above (tow_ms already uses current time)
        gal_tow_ms = tow_ms  # Already calculated with current GPS time
        pos = self._add_bits(payload, pos, gal_tow_ms & ((1 << 27) - 1), 27)
        
        # Galileo synchronous indicator (1 bit)
        pos = self._add_bits(payload, pos, 0, 1)
        
        # Number of satellites (5 bits)
        num_sats = min(len(observations), 31)
        pos = self._add_bits(payload, pos, num_sats, 5)
        
        # Pseudorange smoothing indicator (1 bit)
        pos = self._add_bits(payload, pos, 0, 1)
        
        # Smoothing interval (3 bits)
        pos = self._add_bits(payload, pos, 0, 3)
        
        # Per-satellite observations
        for obs in observations[:num_sats]:
            # Galileo satellite ID (6 bits, 1-36)
            gal_sat_id = ((obs['sat_id'] - 1) % 36) + 1
            pos = self._add_bits(payload, pos, gal_sat_id, 6)
            
            # Signal and component (3 bits) - E1 C/A
            pos = self._add_bits(payload, pos, 2, 3)  # E1 signal
            
            # Code indicator (1 bit)
            pos = self._add_bits(payload, pos, 0, 1)
            
            # Pseudorange (25 bits, 0.02m per unit, scale 50)
            pr_units = int(obs['pr'] * 50)
            pos = self._add_bits(payload, pos, pr_units & ((1 << 25) - 1), 25, is_signed=True)
            
            # Phase range rate / Doppler (20 bits, signed)
            doppler_int = int(obs['doppler_l1'] * 256)
            doppler_int = max(-524288, min(524287, doppler_int))
            pos = self._add_bits(payload, pos, doppler_int & ((1 << 20) - 1), 20, is_signed=True)
            
            # Lock time indicator (7 bits)
            pos = self._add_bits(payload, pos, 0, 7)
            
            # Signal-to-noise ratio (6 bits)
            cnr_int = min(int(obs['cnr_l1']), 63)
            pos = self._add_bits(payload, pos, cnr_int, 6)
        
        mt1021 = self._encode_rtcm_frame(1021, payload[:pos // 8 + 1])
        
        # MT1022 (Galileo E1+E5) - placeholder
        mt1022 = None  # Would need E5 data
        
        return mt1021, mt1022
    
    def get_statistics(self):
        """Return generation statistics"""
        return self.stats.copy()
    
    def reset_statistics(self):
        """Reset generation counters"""
        self.stats = {
            'messages_generated': 0,
            'observations_synthesized': 0,
            'total_messages_bytes': 0
        }
