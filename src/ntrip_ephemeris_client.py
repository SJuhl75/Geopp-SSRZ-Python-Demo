#!/usr/bin/env python3
"""
NTRIP Ephemeris Client
Downloads RTCM3 Ephemeris data from IGS MGEX and exports to RINEX format
Supports:  GPS, GLONASS, Galileo, BeiDou, QZSS, SBAS
"""

import socket
import base64
import time
import sys
import struct
import math
from datetime import datetime, timedelta, timezone
from collections import defaultdict
from io import BytesIO

# RTCM3 Constants (matching RTKLIB definitions)
# Semi-circle to radian conversion (IS-GPS standard)
SC2RAD = math.pi  # 3.1415926535898

# Global debug flag for ephemeris decoding messages
# Set to False to suppress [DECODE-*] messages
DEBUG_EPHEMERIS_DECODE = False

class BitStreamReader:
    """Read bits from byte stream"""
    def __init__(self, data, bit_offset=0):
        self.data = data
        self.bit_pos = bit_offset  # Start from bit_offset instead of 0
    
    def read_bits(self, n):
        """Read n bits (unsigned)"""
        if n == 0:
            return 0
        result = 0
        for _ in range(n):
            byte_idx = self.bit_pos // 8
            bit_in_byte = 7 - (self.bit_pos % 8)
            if byte_idx >= len(self.data):
                raise IndexError("Not enough data")
            bit = (self.data[byte_idx] >> bit_in_byte) & 1
            result = (result << 1) | bit
            self.bit_pos += 1
        return result
    
    def read_bits_signed(self, n):
        """Read n bits (signed, two's complement)"""
        value = self.read_bits(n)
        if value & (1 << (n - 1)):
            value -= (1 << n)
        return value
    
    def byte_align(self):
        """Align to next byte boundary"""
        if self.bit_pos % 8 != 0:
            self.bit_pos = ((self.bit_pos // 8) + 1) * 8
    
    def bytes_read(self):
        return (self.bit_pos + 7) // 8


class RTCM3EphemerisParser:
    """Parse RTCM3 Ephemeris Messages"""
    
    MESSAGE_IDS = {
        1019: ("GPS", "GPS Ephemeris"),
        1020: ("GLONASS", "GLONASS Ephemeris"),
        1042: ("BDS", "BeiDou Ephemeris"),
        1043: ("SBAS", "SBAS Ephemeris"),
        1044: ("QZS", "QZSS Ephemeris"),
        1045: ("GAL", "Galileo Ephemeris"),
        1046: ("GAL", "Galileo Ephemeris Extended"),
    }
    
    def __init__(self, current_week=None):
        self.gps_ephs = {}
        self.glonass_ephs = {}
        self.galileo_ephs = {}
        self.bds_ephs = {}
        self.qzss_ephs = {}
        self.sbas_ephs = {}
        self.message_count = defaultdict(int)
        self.current_week = current_week  # For week number reconstruction
    
    def reconstruct_full_week(self, week_nbit, nbits=10):
        """Reconstruct full GPS/Galileo week from n-bit RTCM encoding.
        
        RTCM3 messages encode GPS week in n bits:
        - GPS (MT1019): 10 bits (0-1023, ~19.7 years)
        - Galileo (MT1045): 12 bits (0-4095, ~78.6 years)
        
        To get the full week number:
            full_week = (current_week // 2^nbits) * 2^nbits + week_nbit
        
        If current_week is known, find the closest multiple of 2^nbits.
        """
        max_week = 2 ** nbits
        
        if self.current_week is not None:
            # Find closest epoch boundary
            epoch = (self.current_week // max_week) * max_week
            full_week = epoch + week_nbit
            
            # Check if we need adjacent epoch
            if abs(full_week - self.current_week) > (max_week // 2):
                full_week = epoch + max_week + week_nbit if full_week < self.current_week else epoch - max_week + week_nbit
            
            return full_week
        else:
            # No current week available - assume modern era
            if nbits == 10:  # GPS week
                if week_nbit < 512:
                    return 1024 + week_nbit  # Likely newer epoch
                else:
                    return week_nbit  # Could be recent
            elif nbits == 12:  # Galileo week
                if week_nbit < 2048:
                    return 2048 + week_nbit  # Likely newer epoch
                else:
                    return week_nbit
    
    def get_available_satellites(self, constellation='GPS'):
        """Get list of satellites that have current ephemeris data.
        
        This is used by VRS to know which satellites it can synthesize observations for.
        
        Args:
            constellation: 'GPS', 'GLONASS', 'Galileo', 'BeiDou', 'QZSS', 'SBAS'
        
        Returns:
            List of satellite PRN numbers (1-32 for GPS, etc.)
        """
        if constellation == 'GPS':
            return sorted(list(self.gps_ephs.keys()))
        elif constellation == 'GLONASS':
            return sorted(list(self.glonass_ephs.keys()))
        elif constellation == 'Galileo':
            return sorted(list(self.galileo_ephs.keys()))
        elif constellation == 'BeiDou':
            return sorted(list(self.bds_ephs.keys()))
        elif constellation == 'QZSS':
            return sorted(list(self.qzss_ephs.keys()))
        elif constellation == 'SBAS':
            return sorted(list(self.sbas_ephs.keys()))
        else:
            return []
    
    def get_ephemeris(self, constellation, sat_id):
        """Get ephemeris data for a specific satellite.
        
        Args:
            constellation: 'GPS', 'GLONASS', 'Galileo', 'BeiDou', 'QZSS', 'SBAS'
            sat_id: Satellite PRN number
        
        Returns:
            Ephemeris dictionary or None if not available
        """
        if constellation == 'GPS':
            return self.gps_ephs.get(sat_id)
        elif constellation == 'GLONASS':
            return self.glonass_ephs.get(sat_id)
        elif constellation == 'Galileo':
            return self.galileo_ephs.get(sat_id)
        elif constellation == 'BeiDou':
            return self.bds_ephs.get(sat_id)
        elif constellation == 'QZSS':
            return self.qzss_ephs.get(sat_id)
        elif constellation == 'SBAS':
            return self.sbas_ephs.get(sat_id)
        else:
            return None
        
    def parse_rtcm3_payload(self, msg_type, payload, bit_offset=0):
        """Route to appropriate parser
        
        Args:
            msg_type: RTCM3 message type (1019, 1020, etc.)
            payload: Raw payload bytes (may include message type at start)
            bit_offset: Number of bits to skip from start (default 0, usually 12 for message type)
        """
        if msg_type == 1019:
            return self.parse_gps_1019(payload, bit_offset=bit_offset)
        elif msg_type == 1020:
            return self.parse_glonass_1020(payload, bit_offset=bit_offset)
        elif msg_type == 1045:
            return self.parse_galileo_1045(payload, bit_offset=bit_offset)
        elif msg_type == 1046:
            return self.parse_galileo_1046(payload, bit_offset=bit_offset)
        elif msg_type == 1042:
            return self.parse_bds_1042(payload, bit_offset=bit_offset)
        elif msg_type == 1044:
            return self.parse_qzss_1044(payload, bit_offset=bit_offset)
        return None
    
    def parse_gps_1019(self, payload, bit_offset=0):
        """Parse RTCM3 Message Type 1019 - GPS Ephemeris"""
        import sys
        try:
            bs = BitStreamReader(payload, bit_offset=bit_offset)
            
            # DEBUG: Verify bit_offset is being applied
            if DEBUG_EPHEMERIS_DECODE:
                sat_id_first = bs.read_bits(6)
                print(f"[GPS-1019-DEBUG] bit_offset={bit_offset}, sat_id={sat_id_first}, payload[0:4]={payload[0:4].hex()}", file=sys.stderr, flush=True)
                # Skip back to re-read properly
                bs.bit_pos = bit_offset
            else:
                # Skip back to re-read properly
                bs.bit_pos = bit_offset
            
            # Message Type (12 bits) - skipped via bit_offset
            # Satellite ID (6 bits)
            sat_id = bs.read_bits(6)
            
            # GPS Week (10 bits) - RTCM3 only sends lower 10 bits
            week_10bit = bs.read_bits(10)
            
            # Reconstruct full GPS week from 10-bit encoding
            week = self.reconstruct_full_week(week_10bit, nbits=10)
            
            # SV Accuracy (4 bits)
            sva = bs.read_bits(4)
            
            # Code on L2 (2 bits)
            code_l2 = bs.read_bits(2)
            
            # IDOT (14 bits) - semi-circles/second, convert to radians
            idot = bs.read_bits_signed(14) * (2**-43) * SC2RAD
            
            # IODE (8 bits)
            iode = bs.read_bits(8)
            
            # Toc (16 bits)
            toc = bs.read_bits(16) * 16
            
            # af2 (8 bits)
            af2 = bs.read_bits_signed(8) * (2**-55)
            
            # af1 (16 bits)
            af1 = bs.read_bits_signed(16) * (2**-43)
            
            # af0 (22 bits)
            af0 = bs.read_bits_signed(22) * (2**-31)
            
            # IODC (10 bits)
            iodc = bs.read_bits(10)
            
            # Crs (16 bits)
            crs = bs.read_bits_signed(16) * (2**-5)
            
            # Δn (16 bits) - semi-circles/second, convert to radians
            delta_n = bs.read_bits_signed(16) * (2**-43) * SC2RAD
            
            # M0 (32 bits) - mean anomaly in semi-circles, convert to radians
            m0 = bs.read_bits_signed(32) * (2**-31) * SC2RAD
            
            # Cuc (16 bits)
            cuc = bs.read_bits_signed(16) * (2**-29)
            
            # e (32 bits)
            e = bs.read_bits(32) * (2**-33)
            
            # Cus (16 bits)
            cus = bs.read_bits_signed(16) * (2**-29)
            
            # sqrt(A) (32 bits)
            sqrt_a = bs.read_bits(32) * (2**-19)
            
            # Toe (16 bits)
            toe = bs.read_bits(16) * 16
            
            # Cic (16 bits)
            cic = bs.read_bits_signed(16) * (2**-29)
            
            # Ω0 (32 bits) - longitude of ascending node in semi-circles, convert to radians
            omega0 = bs.read_bits_signed(32) * (2**-31) * SC2RAD
            
            # Cis (16 bits)
            cis = bs.read_bits_signed(16) * (2**-29)
            
            # DEBUG: Check bit position before reading i0
            # print(f"[GPS-PARSE-DEBUG] Sat{sat_id+1}: Before reading i0, bit_pos={bs.bit_pos}", file=sys.stderr, flush=True)
            
            # i0 (32 bits) - inclination in semi-circles, convert to radians
            i0_raw = bs.read_bits_signed(32)
            i0 = i0_raw * (2**-31) * SC2RAD
            
            # print(f"[GPS-PARSE-DEBUG] Sat{sat_id+1}: i0_raw={i0_raw} (0x{i0_raw:08X}), i0={i0:.10f} rad ({i0*180/3.14159:.1f}°)", file=sys.stderr, flush=True)
            
            # Crc (16 bits)
            crc = bs.read_bits_signed(16) * (2**-5)
            
            # ω (32 bits) - argument of perigee in semi-circles, convert to radians
            omega = bs.read_bits_signed(32) * (2**-31) * SC2RAD
            
            # Ω̇ (24 bits) - rate of node's right ascension in semi-circles/second, convert to radians
            omegadot = bs.read_bits_signed(24) * (2**-43) * SC2RAD
            
            # tgd (8 bits)
            tgd = bs.read_bits_signed(8) * (2**-31)
            
            # SV Health (6 bits)
            health = bs.read_bits(6)
            
            # L2P flag (1 bit)
            l2p = bs.read_bits(1)
            
            # Fit Interval (1 bit)
            fit = bs.read_bits(1)
            
            # ✅ DEBUG: Log all extracted parameters for verification
            if DEBUG_EPHEMERIS_DECODE:
                print(f"[DECODE-1019-GPS] G{sat_id:02d}: sqrt_a={sqrt_a:.2e} e={e:.8f} m0={m0:.8f} omega={omega:.8f} omega0={omega0:.8f} i0={i0:.8f} delta_n={delta_n:.8e}", file=sys.stderr, flush=True)
            
            eph = {
                'system': 'G',
                'prn': sat_id,  # FIXED: RTCM3 DF009 encodes PRN directly (1-32), don't add 1!
                'week':  week,
                'toc': toc,
                'toe': toe,
                'af0': af0,
                'af1': af1,
                'af2': af2,
                'iodc': iodc,
                'iode': iode,
                'crs': crs,
                'delta_n': delta_n,
                'm0': m0,
                'cuc': cuc,
                'e': e,
                'cus': cus,
                'sqrt_a': sqrt_a,
                'cic': cic,
                'omega0': omega0,
                'cis': cis,
                'i0': i0,
                'crc': crc,
                'omega': omega,
                'omegadot':  omegadot,
                'idot': idot,
                'tgd': tgd,
                'sva':  sva,
                'health': health,
            }
            
            self.gps_ephs[sat_id] = eph  # FIXED: Store with PRN as key directly
            self.message_count[1019] += 1
            return eph
            
        except Exception as e:
            print(f"❌ Error parsing 1019: {e}", file=sys.stderr, flush=True)
            import traceback
            traceback.print_exc(file=sys.stderr)
            return None
    
    def parse_glonass_1020(self, payload, bit_offset=0):
        """Parse RTCM3 Message Type 1020 - GLONASS Ephemeris
        
        CRITICAL BUG FIXES:
        1. Channel field is 5 bits (NOT 4) - RTCM3-2020 spec section 3.1.43
           This caused all subsequent fields to be shifted by 1 bit, corrupting coordinates
        2. GLONASS X,Y,Z coordinates use scale P2_11 * 1E3 following RTKLIB
           Formula: pos_meters = raw_value * (1/2048) * 1000
        """
        try: 
            bs = BitStreamReader(payload, bit_offset=bit_offset)
            
            sat_id = bs.read_bits(6)
            channel = bs.read_bits(5)  # FIXED: Was 4 bits, should be 5 bits
            t = bs.read_bits(27)  # Time of epoch (tk)
            
            # Read velocities/positions with CORRECT scale factors matching RTKLIB
            dx = bs.read_bits_signed(24) * (1.0 / 1048576.0) * 1000  # dX/dt: P2_20 * 1E3
            x_raw = bs.read_bits_signed(27)
            x = x_raw * (1.0 / 2048.0) * 1000  # X position: P2_11 * 1E3
            ddx = bs.read_bits_signed(5) * (1.0 / 1073741824.0) * 1000  # ddX: P2_30 * 1E3
            
            dy = bs.read_bits_signed(24) * (1.0 / 1048576.0) * 1000
            y_raw = bs.read_bits_signed(27)
            y = y_raw * (1.0 / 2048.0) * 1000
            ddy = bs.read_bits_signed(5) * (1.0 / 1073741824.0) * 1000
            
            dz = bs.read_bits_signed(24) * (1.0 / 1048576.0) * 1000
            z_raw = bs.read_bits_signed(27)
            z = z_raw * (1.0 / 2048.0) * 1000
            ddz = bs.read_bits_signed(5) * (1.0 / 1073741824.0) * 1000
            
            health = bs.read_bits(1)
            freq_num = bs.read_bits_signed(4)
            age_op_info = bs.read_bits(5)
            
            eph = {
                'system':  'R',
                'prn': sat_id,  # FIXED: RTCM3 DF038 encodes slot number directly (1-24)
                'channel': channel,
                'time':  t,
                'x': x, 'dx': dx, 'ddx': ddx,
                'y': y, 'dy': dy, 'ddy': ddy,
                'z': z, 'dz': dz, 'ddz': ddz,
                'health': health,
                'freq':  freq_num,
            }
            
            self.glonass_ephs[sat_id] = eph  # FIXED: Store with slot number as key directly
            self.message_count[1020] += 1
            return eph
            
        except Exception as e:
            print(f"❌ Error parsing 1020: {e}")
            return None
            return None
    
    def parse_galileo_1045(self, payload, bit_offset=0):
        """Parse RTCM3 Message Type 1045 - Galileo Ephemeris"""
        try: 
            bs = BitStreamReader(payload, bit_offset=bit_offset)
            
            sat_id = bs.read_bits(6)
            week_12bit = bs.read_bits(12)
            
            # Reconstruct full Galileo week from 12-bit encoding
            week = self.reconstruct_full_week(week_12bit, nbits=12)
            
            iode = bs.read_bits(10)
            sisa = bs.read_bits(8)
            # IDOT (14 bits) - semi-circles/second, convert to radians
            idot = bs.read_bits_signed(14) * (2**-43) * SC2RAD
            toc = bs.read_bits(14) * 60
            af2 = bs.read_bits_signed(6) * (2**-59)
            af1 = bs.read_bits_signed(21) * (2**-46)
            af0 = bs.read_bits_signed(31) * (2**-34)
            crs = bs.read_bits_signed(16) * (2**-5)
            # Δn (16 bits) - semi-circles/second, convert to radians
            delta_n = bs.read_bits_signed(16) * (2**-43) * SC2RAD
            # M0 (32 bits) - mean anomaly in semi-circles, convert to radians
            m0 = bs.read_bits_signed(32) * (2**-31) * SC2RAD
            cuc = bs.read_bits_signed(16) * (2**-29)
            e = bs.read_bits(32) * (2**-33)
            cus = bs. read_bits_signed(16) * (2**-29)
            sqrt_a = bs.read_bits(32) * (2**-19)
            toe = bs.read_bits(14) * 60
            cic = bs.read_bits_signed(16) * (2**-29)
            # Ω0 (32 bits) - longitude of ascending node in semi-circles, convert to radians
            omega0 = bs.read_bits_signed(32) * (2**-31) * SC2RAD
            cis = bs.read_bits_signed(16) * (2**-29)
            # i0 (32 bits) - inclination in semi-circles, convert to radians
            i0 = bs.read_bits_signed(32) * (2**-31) * SC2RAD
            crc = bs.read_bits_signed(16) * (2**-5)
            # ω (32 bits) - argument of perigee in semi-circles, convert to radians
            omega = bs.read_bits_signed(32) * (2**-31) * SC2RAD
            # Ω̇ (24 bits) - rate of node's right ascension in semi-circles/second, convert to radians
            omegadot = bs.read_bits_signed(24) * (2**-43) * SC2RAD
            
            eph = {
                'system': 'E',
                'prn': sat_id,  # FIXED: RTCM3 DF252 encodes satellite ID directly (1-36)
                'week':  week,
                'toc': toc,
                'toe': toe,
                'iode': iode,
                'af0': af0,
                'af1': af1,
                'af2': af2,
                'crs': crs,
                'delta_n': delta_n,
                'm0': m0,
                'cuc':  cuc,
                'e':  e,
                'cus':  cus,
                'sqrt_a': sqrt_a,
                'cic': cic,
                'omega0': omega0,
                'cis': cis,
                'i0': i0,
                'crc':  crc,
                'omega':  omega,
                'omegadot': omegadot,
                'idot': idot,
            }
            
            self.galileo_ephs[sat_id] = eph  # FIXED: Store with satellite ID as key directly
            self.message_count[1045] += 1
            return eph
            
        except Exception as e:
            print(f"❌ Error parsing 1045: {e}")
            return None
    
    def parse_galileo_1046(self, payload, bit_offset=0):
        """Parse RTCM3 Message Type 1046 - Galileo I/NAV Ephemeris (Extended)
        
        Similar to MT1045 (F/NAV) but with additional health/status fields for E5b and E1 signals.
        Total length: 492 bits. Includes clock, orbit, and time group delay parameters.
        """
        try:
            bs = BitStreamReader(payload, bit_offset=bit_offset)
            
            sat_id = bs.read_bits(6)
            week_12bit = bs.read_bits(12)
            
            # Reconstruct full Galileo week
            week = self.reconstruct_full_week(week_12bit, nbits=12)
            
            iode = bs.read_bits(10)
            sisa = bs.read_bits(8)
            idot = bs.read_bits_signed(14) * (2**-43) * SC2RAD
            
            # Transmission time of Clock Epoch (t_oc) - 14 bits, scale 60 seconds
            toc = bs.read_bits(14) * 60.0
            
            # Clock corrections
            af2 = bs.read_bits_signed(6) * (2**-59)
            af1 = bs.read_bits_signed(21) * (2**-46)
            af0 = bs.read_bits_signed(31) * (2**-34)
            
            # Amplitude corrections
            crs = bs.read_bits_signed(16) * (2**-5)
            delta_n = bs.read_bits_signed(16) * (2**-43) * SC2RAD
            m0 = bs.read_bits_signed(32) * (2**-31) * SC2RAD
            
            cuc = bs.read_bits_signed(16) * (2**-29)
            e = bs.read_bits(32) * (2**-33)  # Eccentricity
            cus = bs.read_bits_signed(16) * (2**-29)
            
            sqrt_a = bs.read_bits(32) * (2**-19)  # Square root of semi-major axis
            toes = bs.read_bits(14) * 60.0  # Time of Ephemeris
            
            cic = bs.read_bits_signed(16) * (2**-29)
            omega0 = bs.read_bits_signed(32) * (2**-31) * SC2RAD
            cis = bs.read_bits_signed(16) * (2**-29)
            i0 = bs.read_bits_signed(32) * (2**-31) * SC2RAD
            
            crc = bs.read_bits_signed(16) * (2**-5)
            omega = bs.read_bits_signed(32) * (2**-31) * SC2RAD
            omegadot = bs.read_bits_signed(24) * (2**-43) * SC2RAD
            
            # Time Group Delay corrections
            bgd_e5a_e1 = bs.read_bits_signed(10) * (2**-32)  # E5a/E1
            bgd_e5b_e1 = bs.read_bits_signed(10) * (2**-32)  # E5b/E1
            
            # Signal health and status
            e5b_health = bs.read_bits(2)
            e5b_dvs = bs.read_bits(1)
            e1_health = bs.read_bits(2)
            e1_dvs = bs.read_bits(1)
            
            eph = {
                'system': 'E',
                'prn': sat_id,  # FIXED: RTCM3 DF252 encodes satellite ID directly (1-36)
                'week': week,
                'iode': iode,
                'sisa': sisa,
                'idot': idot,
                'toc': toc,
                'af2': af2,
                'af1': af1,
                'af0': af0,
                'crs': crs,
                'delta_n': delta_n,
                'm0': m0,
                'cuc': cuc,
                'e': e,
                'cus': cus,
                'sqrt_a': sqrt_a,
                'toes': toes,
                'cic': cic,
                'omega0': omega0,
                'cis': cis,
                'i0': i0,
                'crc': crc,
                'omega': omega,
                'omegadot': omegadot,
                'bgd_e5a_e1': bgd_e5a_e1,
                'bgd_e5b_e1': bgd_e5b_e1,
                'e5b_health': e5b_health,
                'e5b_dvs': e5b_dvs,
                'e1_health': e1_health,
                'e1_dvs': e1_dvs,
            }
            
            self.galileo_ephs[sat_id] = eph  # FIXED: Store with satellite ID as key directly
            self.message_count[1046] += 1
            return eph
            
        except Exception as e:
            print(f"❌ Error parsing 1046: {e}")
            return None
    
    def parse_bds_1042(self, payload, bit_offset=0):
        """Parse RTCM3 Message Type 1042 - BeiDou Ephemeris"""
        # Similar structure to GPS but with BDS-specific fields
        try:
            bs = BitStreamReader(payload, bit_offset=bit_offset)
            sat_id = bs.read_bits(8)
            week = bs.read_bits(13)
            sisa = bs.read_bits(4)
            # ...  (continue with BDS-specific fields)
            
            eph = {
                'system': 'C',
                'prn': sat_id,
                'week': week,
            }
            self.bds_ephs[sat_id] = eph
            self.message_count[1042] += 1
            return eph
        except: 
            return None
    
    def parse_qzss_1044(self, payload, bit_offset=0):
        """Parse RTCM3 Message Type 1044 - QZSS Ephemeris"""
        # Similar to GPS (1019)
        try:
            eph = self.parse_gps_1019(payload, bit_offset=bit_offset)
            if eph:
                eph['system'] = 'J'  # QZSS
                self.qzss_ephs[eph['prn']] = eph
                self. message_count[1044] += 1
            return eph
        except: 
            return None
    
    def export_rinex_nav(self, output_file="combined_nav.rnx"):
        """Export all ephemerides to RINEX Navigation file"""
        
        # Collect all ephemerides
        all_ephs = []
        all_ephs.extend([(1019, prn, eph) for prn, eph in self.gps_ephs.items()])
        all_ephs.extend([(1020, prn, eph) for prn, eph in self.glonass_ephs.items()])
        all_ephs.extend([(1045, prn, eph) for prn, eph in self.galileo_ephs.items()])
        all_ephs.extend([(1042, prn, eph) for prn, eph in self.bds_ephs.items()])
        
        if not all_ephs:
            print("❌ No ephemerides to export")
            return
        
        with open(output_file, 'w') as f:
            # RINEX 3.04 Header
            f.write("     3.04           N:  GNSS NAV DATA    M: Mixed            RINEX VERSION / TYPE\n")
            f.write(f"NTRIP Client                 {datetime.now(timezone.utc).strftime('%Y%m%d %H%M%S')} UTC PGM / RUN BY / DATE\n")
            f.write("IGS MGEX Ephemeris Stream converted to RINEX format\n")
            f.write("COMMENT\n")
            f.write("     8    G  2   E  2   C  2   J  2   R  4            SYS / # / OBS TYPES\n")
            f.write("20260113     0     0     0     0     0               TIME SYSTEM CORR\n")
            f.write("END OF HEADER\n")
            
            # Write ephemerides
            for msg_type, prn, eph in sorted(all_ephs):
                if msg_type == 1019 or msg_type == 1044:
                    self._write_gps_eph_rinex(f, eph)
                elif msg_type == 1045:
                    self._write_gal_eph_rinex(f, eph)
                elif msg_type == 1020:
                    self._write_glo_eph_rinex(f, eph)
        
        print(f"✅ Exported {len(all_ephs)} ephemerides to {output_file}")
        self._print_summary()
    
    def _write_gps_eph_rinex(self, f, eph):
        """Write GPS/QZSS ephemeris in RINEX format"""
        gps_epoch = datetime(1980, 1, 6, tzinfo=timezone.utc)
        epoch = gps_epoch + timedelta(weeks=eph['week'], seconds=eph['toc'])
        
        sys = eph['system']
        f.write(f"{sys}{eph['prn']:02d} {epoch.strftime('%y %m %d %H %M %S')} "
              f"{eph['af0']:19.12e} {eph['af1']:19.12e} {eph['af2']:19.12e}\n")
        f.write(f"    {eph['iode']:19.12e} {eph['crs']:19.12e} {eph['delta_n']:19.12e} {eph['m0']:19.12e}\n")
        f.write(f"    {eph['cuc']:19.12e} {eph['e']:19.12e} {eph['cus']:19.12e} {eph['sqrt_a']:19.12e}\n")
        f.write(f"    {eph['toe']:19.12e} {eph['cic']:19.12e} {eph['omega0']:19.12e} {eph['cis']:19.12e}\n")
        f.write(f"    {eph['i0']:19.12e} {eph['crc']:19.12e} {eph['omega']:19.12e} {eph['omegadot']: 19.12e}\n")
        f.write(f"    {eph['idot']:19.12e} 0.000000000000e+00 {eph['week']:19.12e} 0.000000000000e+00\n")
        f.write(f"    0.000000000000e+00 {eph['sva']:19.12e} {eph['health']:19.12e} {eph['tgd']:19.12e}\n")
        f.write(f"    {eph['iodc']:19.12e} 0.000000000000e+00 0.000000000000e+00 0.000000000000e+00\n")
        
        # Debugging output
        print("🔍 Debugging GPS Ephemeris:")
        print(f"System: {sys}, PRN: {eph['prn']}, Epoch: {epoch}")
        print(f"af0: {eph['af0']}, af1: {eph['af1']}, af2: {eph['af2']}")
        print(f"iode: {eph['iode']}, crs: {eph['crs']}, delta_n: {eph['delta_n']}, m0: {eph['m0']}")
        print(f"cuc: {eph['cuc']}, e: {eph['e']}, cus: {eph['cus']}, sqrt_a: {eph['sqrt_a']}")
        print(f"toe: {eph['toe']}, cic: {eph['cic']}, omega0: {eph['omega0']}, cis: {eph['cis']}")
        print(f"i0: {eph['i0']}, crc: {eph['crc']}, omega: {eph['omega']}, omegadot: {eph['omegadot']}")
        print(f"idot: {eph['idot']}, week: {eph['week']}, sva: {eph['sva']}, health: {eph['health']}")
        print(f"tgd: {eph['tgd']}, iodc: {eph['iodc']}")
    
    def _write_gal_eph_rinex(self, f, eph):
        """Write Galileo ephemeris in RINEX format"""
        gal_epoch = datetime(1999, 8, 22, tzinfo=timezone.utc)
        epoch = gal_epoch + timedelta(weeks=eph['week'], seconds=eph['toc'])
        
        f.write(f"E{eph['prn']:02d} {epoch.strftime('%y %m %d %H %M %S')} "
              f"{eph['af0']:19.12e} {eph['af1']:19.12e} {eph['af2']:19.12e}\n")
        f.write(f"    {eph['iode']:19.12e} {eph['crs']:19.12e} {eph['delta_n']:19.12e} {eph['m0']:19.12e}\n")
        f.write(f"    {eph['cuc']:19.12e} {eph['e']:19.12e} {eph['cus']:19.12e} {eph['sqrt_a']:19.12e}\n")
        f.write(f"    {eph['toe']:19.12e} {eph['cic']:19.12e} {eph['omega0']:19.12e} {eph['cis']:19.12e}\n")
        f.write(f"    {eph['i0']:19.12e} {eph['crc']:19.12e} {eph['omega']:19.12e} {eph['omegadot']:19.12e}\n")
        f.write(f"    {eph['idot']:19.12e} 0.000000000000e+00 {eph['week']:19.12e} 0.000000000000e+00\n")
        
        # Debugging output
        print("🔍 Debugging Galileo Ephemeris:")
        print(f"PRN: {eph['prn']}, Epoch: {epoch}")
        print(f"af0: {eph['af0']}, af1: {eph['af1']}, af2: {eph['af2']}")
        print(f"iode: {eph['iode']}, crs: {eph['crs']}, delta_n: {eph['delta_n']}, m0: {eph['m0']}")
        print(f"cuc: {eph['cuc']}, e: {eph['e']}, cus: {eph['cus']}, sqrt_a: {eph['sqrt_a']}")
        print(f"toe: {eph['toe']}, cic: {eph['cic']}, omega0: {eph['omega0']}, cis: {eph['cis']}")
        print(f"i0: {eph['i0']}, crc: {eph['crc']}, omega: {eph['omega']}, omegadot: {eph['omegadot']}")
        print(f"idot: {eph['idot']}, week: {eph['week']}")
    
    def hexdump(data, length=16):
        for i in range(0, len(data), length):
            chunk = data[i:i+length]
            hexstr = ' '.join(f"{b:02x}" for b in chunk)
            ascii_str = ''.join(chr(b) if 32 <= b < 127 else '.' for b in chunk)
            print(f"{i:08x}  {hexstr:<{length*3}}  {ascii_str}")

    def _write_glo_eph_rinex(self, f, eph):
        """Write GLONASS ephemeris in RINEX format"""
        # GLONASS uses different epoch system (UTC)
        epoch = datetime. utcnow()
        
        f.write(f"R{eph['prn']:02d} {epoch.strftime('%y %m %d %H %M %S')} "
                f"0.000000000000e+00 0.000000000000e+00 0.000000000000e+00\n")
        f.write(f"    {eph['x']:19.12e} {eph['dx']:19.12e} 0.000000000000e+00 {eph['y']:19.12e}\n")
        f.write(f"    {eph['dy']:19.12e} 0.000000000000e+00 {eph['z']:19.12e} {eph['dz']:19.12e}\n")
    
    def _print_summary(self):
        """Print summary"""
        print(f"\n📊 Ephemeris Summary:")
        print(f"   GPS:      {len(self.gps_ephs):3d}")
        print(f"   GLONASS: {len(self.glonass_ephs):3d}")
        print(f"   Galileo: {len(self.galileo_ephs):3d}")
        print(f"   BeiDou:   {len(self.bds_ephs):3d}")
        print(f"   QZSS:    {len(self.qzss_ephs):3d}")
        
        print(f"\n📡 Messages received:")
        for msg_type, count in sorted(self.message_count.items()):
            name = self.MESSAGE_IDS. get(msg_type, ("? ", "Unknown"))[1]
            print(f"   Type {msg_type} ({name}): {count}")


class NTRIPEphemerisClient:
    """NTRIP Client für Ephemeris-Streams"""
    
    def __init__(self, host, port, mountpoint, username=None, password=None):
        self.host = host
        self.port = port
        self. mountpoint = mountpoint
        self.username = username
        self. password = password
        self.socket = None
        self.connected = False
        self.parser = RTCM3EphemerisParser()
        self.rtcm_buffer = bytearray()
    
    def connect(self):
        """Connect to NTRIP caster"""
        try:
            print(f"🔗 Connecting to {self.host}:{self.port}...")
            self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.socket. settimeout(10)
            self.socket.connect((self.host, self.port))
            
            request = f"GET /{self.mountpoint} HTTP/1.1\r\n"
            request += f"Host:  {self.host}\r\n"
            request += "Ntrip-Version:  Ntrip/2.0\r\n"
            request += "User-Agent: NTRIP-EphClient/1.0\r\n"
            
            if self.username and self.password:
                credentials = f"{self.username}:{self.password}"
                encoded = base64.b64encode(credentials. encode()).decode()
                request += f"Authorization: Basic {encoded}\r\n"
            
            request += "\r\n"
            
            print(f"📡 Requesting: {self.mountpoint}")
            self.socket.sendall(request.encode())
            
            response = b""
            while b"\r\n\r\n" not in response: 
                chunk = self.socket.recv(1)
                if not chunk:
                    raise ConnectionError("Server closed connection")
                response += chunk
            
            response_text = response.decode('utf-8', errors='ignore')
            if "200 OK" in response_text or "ICY 200 OK" in response_text:
                print("✅ Connected!\n")
                self.connected = True
                self.socket.settimeout(None)
                return True
            else:
                print("❌ Connection failed!")
                return False
        
        except Exception as e:
            print(f"❌ Error:  {e}")
            return False
    
    def receive_ephemeris(self, duration=60, output_file="ephemeris.rnx"):
        """Receive ephemeris data for specified duration"""
        if not self. connected:
            return
        
        print(f"⏱️  Collecting ephemeris for {duration} seconds.. .\n")
        
        start_time = time.time()
        total_bytes = 0
        
        try:
            while (time.time() - start_time) < duration:
                data = self.socket.recv(4096)
                # Print received data in hexdump format
                print("\n🔍 Received Data (Hexdump):")
                RTCM3EphemerisParser.hexdump(data)
                if not data: 
                    break
                
                total_bytes += len(data)
                self.rtcm_buffer.extend(data)
                
                # Parse RTCM3 frames
                self._parse_rtcm3_buffer()
                
                # Progress
                elapsed = time.time() - start_time
                rate = total_bytes / elapsed if elapsed > 0 else 0
                print(f"\r⬇️  {total_bytes:,} bytes | {rate:. 1f} B/s | "
                      f"{len(self.parser.gps_ephs)} GPS | "
                      f"{len(self.parser.galileo_ephs)} GAL | "
                      f"{len(self.parser.glonass_ephs)} GLO", end='', flush=True)
        
        except KeyboardInterrupt:
            print("\n\n⏹️  Stopped by user")
        except Exception as e:
            print(f"\n❌ Error:  {e}")
        
        finally:
            elapsed = time.time() - start_time
            print(f"\n\n✅ Collection complete ({elapsed:.1f}s)")
            
            # Export RINEX
            self.parser.export_rinex_nav(output_file)
            self.close()
    
    def _parse_rtcm3_buffer(self):
        """Parse RTCM3 frames from buffer"""
        while len(self.rtcm_buffer) >= 6:
            # Find D3 sync
            sync_idx = self.rtcm_buffer. find(0xD3)
            if sync_idx == -1:
                if len(self.rtcm_buffer) > 5:
                    self.rtcm_buffer = self.rtcm_buffer[-5:]
                break
            
            if sync_idx > 0:
                self.rtcm_buffer = self.rtcm_buffer[sync_idx:]
            
            # Parse header
            if len(self.rtcm_buffer) < 6:
                break
            
            length = ((self.rtcm_buffer[1] & 0x03) << 8) | self.rtcm_buffer[2]
            msg_type = (self.rtcm_buffer[3] << 4) | (self.rtcm_buffer[4] >> 4)
            total_len = length + 6
            
            if len(self.rtcm_buffer) < total_len:
                break
            
            # Extract and parse payload
            msg_data = bytes(self.rtcm_buffer[: total_len])
            payload = msg_data[3:-3]  # Skip header and CRC
            
            # Parse ephemeris if recognized message type
            if msg_type in self.parser.MESSAGE_IDS: 
                self.parser.parse_rtcm3_payload(msg_type, payload)
            
            self.rtcm_buffer = self.rtcm_buffer[total_len:]
            print("🔍 Debugging RTCM3 Buffer:")
            print(f"Buffer Length: {len(self.rtcm_buffer)}")
            print(f"Buffer Content (Hex): {self.rtcm_buffer.hex()[:128]}...")
    
    def close(self):
        """Close connection"""
        if self.socket:
            self.socket.close()
            print("🔌 Disconnected")


def main():
    print("="*70)
    print("  NTRIP Ephemeris Client - IGS MGEX")
    print("="*70)
    
    # Available streams
    streams = {
        '1':  ('RTCM3EPH-MGEX-GPS', 'GPS only'),
        '2': ('RTCM3EPH-MGEX-GAL', 'Galileo only'),
        '3': ('RTCM3EPH-MGEX-GLO', 'GLONASS only'),
        '4': ('RTCM3EPH-MGEX', 'All systems (combined)'),
    }
    
    print("\n📡 Available streams:")
    for key, (stream, desc) in streams.items():
        print(f"   {key}:  {stream: <25s} {desc}")
    
    choice = input("\nSelect stream (1-4) [default: 4]: ").strip() or '4'
    mountpoint = streams. get(choice, streams['4'])[0]
    
    print(f"\nConnecting to:  {mountpoint}")
    
    duration = input("Duration in seconds [default: 120]: ").strip() or '120'
    duration = int(duration)
    
    # Connect to IGS MGEX
    #clienta = NTRIPEphemerisClient(
    #    host='mgex.igs-ip.net',
    #    port=2101,
    #    mountpoint=mountpoint
    #) */

    # Ändere in main():

    # Statt IGS MGEX:
    #client = NTRIPEphemerisClient(
    #    host='ntrip.data.gnss.inrs.ca',  # Natural Resources Canada (kostenlos!)
    #    port=2101,
    #    mountpoint='EMP1',  # GPS Ephemeris
    #    username=None,
    #    password=None
    #)
    
    #--server euref-ip.net --port 2101 --mountpoint BCEP00BKG0 --verbosity 3 --user sjuhl --password 070475
    # Statt IGS MGEX:
    #client = NTRIPEphemerisClient(
    #    host='euref-ip.net',  # Natural Resources Canada (kostenlos!)
    #    port=2101,
    #    mountpoint='BCEP00BKG0',  # GPS Ephemeris
    #    username='sjuhl',
    #    password='070475'
    #)

    client = NTRIPEphemerisClient(
        host='caster.gepos.sapos.de',  # Natural Resources Canada (kostenlos!)
        port=2101,
        mountpoint='ZSS-EPH-DE'  # GPS Ephemeris
        #username='sjuhl',
        #password='070475'
    )

    if client.connect():
        client.receive_ephemeris(duration=duration, output_file='ephemeris. rnx')
    
    return 0


if __name__ == "__main__":
    sys.exit(main())