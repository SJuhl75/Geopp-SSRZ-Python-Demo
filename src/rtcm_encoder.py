#!/usr/bin/env python3
"""
RTCM3 SSR Message Encoder
Converts SSRZ corrections to RTCM3 format (MT1057-1069, MT1240-1263)
for consumption by RTKLIB and other GNSS receivers.

References:
  - RTCM 10403.2: SSR message definitions
  - RTCM 10403.3: Extended SSR for Galileo, QZSS, BeiDou
  - IGS SSR Format v1.00
"""

import struct
import numpy as np
from collections import defaultdict
import time

class RTCMEncoder:
    """Encode SSRZ corrections as RTCM3 messages"""
    
    # Message type constants
    MT_GPS_ORBIT = 1057
    MT_GPS_CLOCK = 1058
    MT_GPS_CODE_BIAS = 1059
    MT_GPS_OBT_CLK = 1060
    MT_GPS_URA = 1061
    MT_GPS_HR_CLOCK = 1062
    
    MT_GLO_ORBIT = 1063
    MT_GLO_CLOCK = 1064
    MT_GLO_CODE_BIAS = 1065
    MT_GLO_OBT_CLK = 1066
    MT_GLO_URA = 1067
    MT_GLO_HR_CLOCK = 1068
    
    MT_GAL_ORBIT = 1240
    MT_GAL_CLOCK = 1241
    MT_GAL_CODE_BIAS = 1242
    MT_GAL_OBT_CLK = 1243
    MT_GAL_URA = 1244
    MT_GAL_HR_CLOCK = 1245
    
    MT_QZSS_ORBIT = 1246
    MT_QZSS_CLOCK = 1247
    MT_QZSS_CODE_BIAS = 1248
    MT_QZSS_OBT_CLK = 1249
    MT_QZSS_URA = 1250
    MT_QZSS_HR_CLOCK = 1251
    
    MT_BDS_ORBIT = 1258
    MT_BDS_CLOCK = 1259
    MT_BDS_CODE_BIAS = 1260
    MT_BDS_OBT_CLK = 1261
    MT_BDS_URA = 1262
    MT_BDS_HR_CLOCK = 1263
    
    MT_TROPO_GPS = 1268      # Tropospheric corrections (all constellations use 1268)
    MT_TROPO_GLONASS = 1268
    MT_TROPO_GAL = 1268
    MT_TROPO_BDS = 1268
    
    def __init__(self):
        """Initialize encoder"""
        self.buffer = bytearray()
        self.bits = 0  # Current bit position in buffer
    
    def _setbitu(self, buff, pos, length, value):
        """Set unsigned integer to bit buffer"""
        for i in range(length):
            if (value >> (length - i - 1)) & 1:
                buff[pos // 8] |= (1 << (7 - (pos % 8)))
            else:
                buff[pos // 8] &= ~(1 << (7 - (pos % 8)))
            pos += 1
    
    def _getbitu(self, buff, pos, length):
        """Get unsigned integer from bit buffer"""
        value = 0
        for i in range(length):
            value = (value << 1) | ((buff[pos // 8] >> (7 - (pos % 8))) & 1)
            pos += 1
        return value
    
    def _addfield(self, value, length):
        """Add a field to the message buffer"""
        if (self.bits // 8) + ((self.bits % 8 + length - 1) // 8) >= len(self.buffer):
            self.buffer.extend(bytearray(256))
        
        for i in range(length):
            if (value >> (length - i - 1)) & 1:
                self.buffer[self.bits // 8] |= (1 << (7 - (self.bits % 8)))
            else:
                self.buffer[self.bits // 8] &= ~(1 << (7 - (self.bits % 8)))
            self.bits += 1
    
    def _encode_field(self, value, length, scale=1.0, is_signed=True):
        """Encode a field with scaling"""
        scaled = int(round(value / scale)) if scale != 1.0 else int(value)
        
        if is_signed:
            # Two's complement for signed values
            if scaled < 0:
                scaled = (1 << length) + scaled
        
        # Clamp to valid range
        max_val = (1 << length) - 1
        scaled = max(0, min(scaled, max_val))
        
        self._addfield(scaled, length)
        return scaled
    
    def _crc24q(self, buff, length):
        """Calculate CRC-24Q checksum (RTCM3 standard)
        
        This implements the RTCM3 polynomial-based CRC calculation.
        Matches RTKLIB's rtk_crc24q() function exactly.
        """
        crc = 0
        poly = 0x864CFB
        
        for i in range(length):
            crc ^= (buff[i] << 16)  # XOR byte into high bits of CRC
            
            for _ in range(8):  # Process 8 bits from this byte
                crc <<= 1  # Shift left
                if crc & 0x1000000:  # If overflow bit set
                    crc ^= poly  # XOR with polynomial
                crc &= 0xFFFFFF  # Mask to 24 bits
        
        return crc
    
    def start_message(self, msg_type):
        """Start encoding a new message"""
        self.buffer = bytearray(256)
        self.bits = 0
        
        # Preamble
        self._addfield(0xD3, 8)
        
        # Reserved + Length (placeholder, will be set later)
        self._addfield(0, 6)  # Reserved
        self._addfield(0, 10) # Length (to be filled)
        
        # Message type (12 bits for SSR messages like MT1057, MT1240, etc.)
        self._addfield(msg_type, 12)
    
    def finish_message(self):
        """Finalize message with length and CRC"""
        # Calculate length (in bytes, excluding 3-byte header and 3-byte CRC)
        msg_length = (self.bits + 7) // 8 - 3
        
        # Set length field (bytes 1-2, bits 6-15)
        length_val = (msg_length & 0x3FF)
        self._setbitu(self.buffer, 14, 10, length_val)
        
        # Pad to byte boundary
        while self.bits % 8:
            self._addfield(0, 1)
        
        # Calculate CRC on message data (including header, excluding CRC bytes)
        msg_len_bytes = (self.bits + 7) // 8
        crc = self._crc24q(self.buffer, msg_len_bytes)
        
        # Add CRC (24 bits)
        for i in range(24):
            if (crc >> (23 - i)) & 1:
                self.buffer[msg_len_bytes + (i // 8)] |= (1 << (7 - (i % 8)))
            else:
                self.buffer[msg_len_bytes + (i // 8)] &= ~(1 << (7 - (i % 8)))
        
        # Return message bytes
        total_bytes = msg_len_bytes + 3
        return bytes(self.buffer[:total_bytes])
    
    def encode_gps_orbit(self, epoch_time, corrections, update_interval=0):
        """
        Encode GPS Orbit Correction (MT1057)
        
        Args:
            epoch_time: GNSS epoch time (seconds)
            corrections: Dict mapping PRN -> {
                'orb': OrbCorr object or None,
                'gnss': GNSS system name,
                'epoch': GPS TOW,
                'week': GPS week,
                ... other fields
            }
            update_interval: SSR update interval code
        
        Returns:
            RTCM3 message bytes
        """
        self.start_message(self.MT_GPS_ORBIT)
        
        # Filter only GPS satellites
        gps_corrections = {prn: corr for prn, corr in corrections.items() 
                          if corr.get('gnss') == 'GPS' and corr.get('orb') is not None}
        
        if not gps_corrections:
            # Return empty message if no GPS corrections
            return self.finish_message()
        
        # SSR epoch time (modulo 3600 seconds for GPS)
        epoch_mod = epoch_time % 3600
        self._encode_field(epoch_mod, 20, scale=1.0, is_signed=False)
        
        # SSR update interval
        self._encode_field(update_interval, 4, scale=1.0, is_signed=False)
        
        # Multiple signal mask (all signals)
        self._addfield(0xFF, 8)
        
        # IOD SSR (issue of data)
        self._addfield(0, 4)
        
        # Number of satellites
        num_sats = min(len(gps_corrections), 64)
        self._encode_field(num_sats, 6, scale=1.0, is_signed=False)
        
        # Satellite corrections
        for prn, corr in list(gps_corrections.items())[:num_sats]:
            # Satellite ID (GPS: 1-32)
            self._encode_field(prn, 6, scale=1.0, is_signed=False)
            
            # IODE (issue of data, ephemeris)
            iode = corr.get('iode', 0)
            self._encode_field(iode, 8, scale=1.0, is_signed=False)
            
            # OSR object contains 'orb' which is a scalar radial correction along line-of-sight
            # For simplicity, map this to radial component
            orb_corr = corr.get('orb', 0)
            
            # Handle case where orb_corr is list/tuple (extract radial component)
            if isinstance(orb_corr, (list, tuple)) and len(orb_corr) > 0:
                orb_value = float(orb_corr[0])
            else:
                orb_value = float(orb_corr) if orb_corr is not None else 0.0
            
            # Orbit corrections (meters)
            # Map OSR radial correction to RTCM orbit components
            self._encode_field(orb_value, 22, scale=0.001, is_signed=True)
            self._encode_field(0, 20, scale=0.001, is_signed=True)  # Along-track (not available)
            self._encode_field(0, 20, scale=0.001, is_signed=True)  # Cross-track (not available)
            
            # Dot terms (velocity) - not available from OSR
            self._encode_field(0, 21, scale=0.00001, is_signed=True)
            self._encode_field(0, 19, scale=0.00001, is_signed=True)
            self._encode_field(0, 19, scale=0.00001, is_signed=True)
        
        return self.finish_message()
    
    
    def encode_gps_clock(self, epoch_time, corrections, update_interval=0):
        """
        Encode GPS Clock Correction (MT1058)
        
        Args:
            epoch_time: GNSS epoch time (seconds)
            corrections: Dict mapping PRN -> {'clk', 'clk_hr', ...}
        """
        self.start_message(self.MT_GPS_CLOCK)
        
        # Filter only GPS satellites with clock corrections
        gps_corrections = {prn: corr for prn, corr in corrections.items() 
                          if corr.get('gnss') == 'GPS' and corr.get('clk') is not None}
        
        if not gps_corrections:
            return self.finish_message()
        
        # SSR epoch time
        epoch_mod = epoch_time % 3600
        self._encode_field(epoch_mod, 20, scale=1.0, is_signed=False)
        
        # SSR update interval
        self._encode_field(update_interval, 4, scale=1.0, is_signed=False)
        
        # Multiple signal mask
        self._addfield(0xFF, 8)
        
        # IOD SSR
        self._addfield(0, 4)
        
        # Number of satellites
        num_sats = min(len(gps_corrections), 64)
        self._encode_field(num_sats, 6, scale=1.0, is_signed=False)
        
        # Satellite corrections
        for prn, corr in list(gps_corrections.items())[:num_sats]:
            # Satellite ID
            self._encode_field(prn, 6, scale=1.0, is_signed=False)
            
            # Clock corrections (meter values from OSR.clk)
            clk_value = float(corr.get('clk', 0)) if corr.get('clk') is not None else 0.0
            clk_hr_value = float(corr.get('clk_hr', 0)) if corr.get('clk_hr') is not None else 0.0
            
            # dC0 (clock bias)
            self._encode_field(clk_value, 22, scale=0.001, is_signed=True)
            # dC1 (clock drift)
            self._encode_field(clk_hr_value, 21, scale=0.00001, is_signed=True)
            # dC2 (clock acceleration) - not available
            self._encode_field(0, 27, scale=0.000001, is_signed=True)

        
        return self.finish_message()
    
    def encode_gps_code_bias(self, epoch_time, corrections, update_interval=0):
        """
        Encode GPS Code Bias (MT1059)
        """
        self.start_message(self.MT_GPS_CODE_BIAS)
        
        # Filter GPS corrections with code bias data
        gps_corrections = {prn: corr for prn, corr in corrections.items() 
                          if corr.get('gnss') == 'GPS' and corr.get('cbias') is not None}
        
        # SSR epoch time
        epoch_mod = epoch_time % 3600
        self._encode_field(epoch_mod, 20, scale=1.0, is_signed=False)
        
        # SSR update interval
        self._encode_field(update_interval, 4, scale=1.0, is_signed=False)
        
        # Multiple signal mask
        self._addfield(0xFF, 8)
        
        # IOD SSR
        self._addfield(0, 4)
        
        # Number of satellites
        num_sats = min(len(gps_corrections), 64)
        self._encode_field(num_sats, 6, scale=1.0, is_signed=False)
        
        # Satellite corrections
        for prn, corr in list(gps_corrections.items())[:num_sats]:
            # Satellite ID
            self._encode_field(prn, 6, scale=1.0, is_signed=False)
            
            # Number of code biases (simplified: 0 if not available)
            self._encode_field(0, 5, scale=1.0, is_signed=False)
        
        return self.finish_message()
    
    def encode_gps_obt_clk(self, epoch_time, corrections, update_interval=0):
        """
        Encode GPS Combined Orbit+Clock (MT1060)
        Combines MT1057 and MT1058 data
        """
        self.start_message(self.MT_GPS_OBT_CLK)
        
        # Filter GPS corrections with both orbit and clock
        gps_corrections = {prn: corr for prn, corr in corrections.items() 
                          if corr.get('gnss') == 'GPS' and (corr.get('orb') is not None or corr.get('clk') is not None)}
        
        # SSR epoch time
        epoch_mod = epoch_time % 3600
        self._encode_field(epoch_mod, 20, scale=1.0, is_signed=False)
        
        # SSR update interval
        self._encode_field(update_interval, 4, scale=1.0, is_signed=False)
        
        # Multiple signal mask
        self._addfield(0xFF, 8)
        
        # IOD SSR
        self._addfield(0, 4)
        
        # Number of satellites
        num_sats = min(len(gps_corrections), 64)
        self._encode_field(num_sats, 6, scale=1.0, is_signed=False)
        
        # Combined satellite corrections
        for prn, corr in list(gps_corrections.items())[:num_sats]:
            # Satellite ID
            self._encode_field(prn, 6, scale=1.0, is_signed=False)
            
            # IODE
            iode = corr.get('iode', 0)
            self._encode_field(iode, 8, scale=1.0, is_signed=False)
            
            # Orbit corrections
            orb_corr = corr.get('orb', 0)
            if isinstance(orb_corr, (list, tuple)) and len(orb_corr) > 0:
                orb_value = float(orb_corr[0])
            else:
                orb_value = float(orb_corr) if orb_corr is not None else 0.0
            self._encode_field(orb_value, 22, scale=0.001, is_signed=True)
            self._encode_field(0, 20, scale=0.001, is_signed=True)
            self._encode_field(0, 20, scale=0.001, is_signed=True)
            
            # Clock corrections
            clk_value = float(corr.get('clk', 0)) if corr.get('clk') is not None else 0.0
            self._encode_field(clk_value, 22, scale=0.001, is_signed=True)
            self._encode_field(0, 21, scale=0.00001, is_signed=True)
        
        return self.finish_message()
    
    def encode_gps_ura(self, epoch_time, corrections, update_interval=0):
        """
        Encode GPS URA (User Range Accuracy) (MT1061)
        """
        self.start_message(self.MT_GPS_URA)
        
        # Filter GPS corrections
        gps_corrections = {prn: corr for prn, corr in corrections.items() 
                          if corr.get('gnss') == 'GPS'}
        
        # SSR epoch time
        epoch_mod = epoch_time % 3600
        self._encode_field(epoch_mod, 20, scale=1.0, is_signed=False)
        
        # SSR update interval
        self._encode_field(update_interval, 4, scale=1.0, is_signed=False)
        
        # Multiple signal mask
        self._addfield(0xFF, 8)
        
        # IOD SSR
        self._addfield(0, 4)
        
        # Number of satellites
        num_sats = min(len(gps_corrections), 64)
        self._encode_field(num_sats, 6, scale=1.0, is_signed=False)
        
        # URA values
        for prn, corr in list(gps_corrections.items())[:num_sats]:
            # Satellite ID
            self._encode_field(prn, 6, scale=1.0, is_signed=False)
            
            # URA value (SISA-like, 0-255)
            ura = corr.get('ura', 0)
            self._encode_field(ura, 6, scale=1.0, is_signed=False)
        
        return self.finish_message()
    
    def encode_gps_hr_clock(self, epoch_time, corrections, update_interval=0):
        """
        Encode GPS High-Rate Clock (MT1062)
        """
        self.start_message(self.MT_GPS_HR_CLOCK)
        
        # Filter GPS corrections with HR clock
        gps_corrections = {prn: corr for prn, corr in corrections.items() 
                          if corr.get('gnss') == 'GPS' and corr.get('clk_hr') is not None}
        
        # SSR epoch time
        epoch_mod = epoch_time % 3600
        self._encode_field(epoch_mod, 20, scale=1.0, is_signed=False)
        
        # SSR update interval
        self._encode_field(update_interval, 4, scale=1.0, is_signed=False)
        
        # Multiple signal mask
        self._addfield(0xFF, 8)
        
        # IOD SSR
        self._addfield(0, 4)
        
        # Number of satellites
        num_sats = min(len(gps_corrections), 64)
        self._encode_field(num_sats, 6, scale=1.0, is_signed=False)
        
        # HR Clock corrections
        for prn, corr in list(gps_corrections.items())[:num_sats]:
            # Satellite ID
            self._encode_field(prn, 6, scale=1.0, is_signed=False)
            
            # High-resolution clock correction
            clk_hr = float(corr.get('clk_hr', 0)) if corr.get('clk_hr') is not None else 0.0
            self._encode_field(clk_hr, 29, scale=0.0001, is_signed=True)
        
        return self.finish_message()
    
    # Similar methods for GLONASS (MT1063-1068), Galileo (MT1240-1245), 
    # QZSS (MT1246-1251), BeiDou (MT1258-1263)
    
    def encode_glonass_orbit(self, epoch_time, corrections, update_interval=0):
        """Encode GLONASS Orbit Correction (MT1063)"""
        self.start_message(self.MT_GLO_ORBIT)
        
        # Filter GLONASS corrections
        glo_corrections = {prn: corr for prn, corr in corrections.items() 
                          if corr.get('gnss') == 'GLONASS' and corr.get('orb') is not None}
        
        if not glo_corrections:
            return self.finish_message()
        
        # SSR epoch time (GLONASS uses different time scale)
        epoch_mod = epoch_time % 3600
        self._encode_field(epoch_mod, 17, scale=1.0, is_signed=False)
        
        # SSR update interval
        self._encode_field(update_interval, 4, scale=1.0, is_signed=False)
        
        # Multiple signal mask
        self._addfield(0xFF, 8)
        
        # IOD SSR
        self._addfield(0, 4)
        
        # Number of satellites (GLONASS: up to 27)
        num_sats = min(len(glo_corrections), 27)
        self._encode_field(num_sats, 5, scale=1.0, is_signed=False)
        
        # Satellite corrections
        for prn, corr in list(glo_corrections.items())[:num_sats]:
            # Satellite ID (GLONASS: 1-27)
            self._encode_field(prn, 5, scale=1.0, is_signed=False)
            
            # IOD (GLONASS uses tb, time of day)
            iod = corr.get('tb', 0)
            self._encode_field(iod, 4, scale=1.0, is_signed=False)
            
            # Orbit corrections from OSR
            orb_corr = corr.get('orb', 0)
            orb_value = float(orb_corr) if orb_corr is not None else 0.0
            self._encode_field(orb_value, 22, scale=0.001, is_signed=True)
            self._encode_field(0, 20, scale=0.001, is_signed=True)
            self._encode_field(0, 20, scale=0.001, is_signed=True)
            
            # Velocity corrections (not available)
            self._encode_field(0, 21, scale=0.00001, is_signed=True)
            self._encode_field(0, 19, scale=0.00001, is_signed=True)
            self._encode_field(0, 19, scale=0.00001, is_signed=True)
        
        return self.finish_message()
    
    def encode_glonass_clock(self, epoch_time, corrections, update_interval=0):
        """Encode GLONASS Clock Correction (MT1064)"""
        self.start_message(self.MT_GLO_CLOCK)
        
        # Filter GLONASS corrections with clock
        glo_corrections = {prn: corr for prn, corr in corrections.items() 
                          if corr.get('gnss') == 'GLONASS' and corr.get('clk') is not None}
        
        if not glo_corrections:
            return self.finish_message()
        
        epoch_mod = epoch_time % 3600
        self._encode_field(epoch_mod, 17, scale=1.0, is_signed=False)
        self._encode_field(update_interval, 4, scale=1.0, is_signed=False)
        self._addfield(0xFF, 8)
        self._addfield(0, 4)
        
        num_sats = min(len(glo_corrections), 27)
        self._encode_field(num_sats, 5, scale=1.0, is_signed=False)
        
        for prn, corr in list(glo_corrections.items())[:num_sats]:
            self._encode_field(prn, 5, scale=1.0, is_signed=False)
            clk_value = float(corr.get('clk', 0)) if corr.get('clk') is not None else 0.0
            self._encode_field(clk_value, 22, scale=0.001, is_signed=True)
            self._encode_field(0, 21, scale=0.00001, is_signed=True)
            self._encode_field(0, 27, scale=0.000001, is_signed=True)
        
        return self.finish_message()
    
    # Additional GLONASS, Galileo, QZSS, BeiDou methods follow similar patterns
    # Stubbed for now to allow streaming basic GPS/GLONASS corrections
    
    def encode_glonass_code_bias(self, epoch_time, corrections, update_interval=0):
        """Encode GLONASS Code Bias (MT1065)"""
        self.start_message(self.MT_GLO_CODE_BIAS)
        return self.finish_message()
    
    def encode_glonass_obt_clk(self, epoch_time, corrections, update_interval=0):
        """Encode GLONASS Combined Orbit+Clock (MT1066)"""
        self.start_message(self.MT_GLO_OBT_CLK)
        
        # Filter GLONASS corrections
        glo_corrections = {prn: corr for prn, corr in corrections.items() 
                          if corr.get('gnss') == 'GLONASS' and (corr.get('orb') is not None or corr.get('clk') is not None)}
        
        if not glo_corrections:
            return self.finish_message()
        
        epoch_mod = epoch_time % 3600
        self._encode_field(epoch_mod, 17, scale=1.0, is_signed=False)
        self._encode_field(update_interval, 4, scale=1.0, is_signed=False)
        self._addfield(0xFF, 8)
        self._addfield(0, 4)
        
        num_sats = min(len(glo_corrections), 27)
        self._encode_field(num_sats, 5, scale=1.0, is_signed=False)
        
        for prn, corr in list(glo_corrections.items())[:num_sats]:
            self._encode_field(prn, 5, scale=1.0, is_signed=False)
            iod = corr.get('tb', 0)
            self._encode_field(iod, 4, scale=1.0, is_signed=False)
            orb_value = float(corr.get('orb', 0)) if corr.get('orb') is not None else 0.0
            self._encode_field(orb_value, 22, scale=0.001, is_signed=True)
            self._encode_field(0, 20, scale=0.001, is_signed=True)
            self._encode_field(0, 20, scale=0.001, is_signed=True)
            clk_value = float(corr.get('clk', 0)) if corr.get('clk') is not None else 0.0
            self._encode_field(clk_value, 22, scale=0.001, is_signed=True)
            self._encode_field(0, 21, scale=0.00001, is_signed=True)
        
        return self.finish_message()
    
    def encode_glonass_ura(self, epoch_time, corrections, update_interval=0):
        """Encode GLONASS URA (MT1067)"""
        self.start_message(self.MT_GLO_URA)
        return self.finish_message()
    
    def encode_glonass_hr_clock(self, epoch_time, corrections, update_interval=0):
        """Encode GLONASS High-Rate Clock (MT1068)"""
        self.start_message(self.MT_GLO_HR_CLOCK)
        return self.finish_message()    
    # =========================================================================
    # GLONASS SSR Messages (MT1063-1068) - Same structure as GPS
    # =========================================================================
    
    def encode_glonass_orbit(self, epoch_time, corrections, update_interval=0):
        """Encode GLONASS Orbit Correction (MT1063)"""
        self.start_message(self.MT_GLO_ORBIT)
        glo_corrections = {prn: corr for prn, corr in corrections.items() 
                          if corr.get('gnss') == 'GLONASS' and corr.get('orb') is not None}
        if not glo_corrections:
            return self.finish_message()
        epoch_mod = epoch_time % 3600
        self._encode_field(epoch_mod, 20, scale=1.0, is_signed=False)
        self._encode_field(update_interval, 4, scale=1.0, is_signed=False)
        self._addfield(0xFF, 8)
        self._addfield(0, 4)
        num_sats = min(len(glo_corrections), 64)
        self._encode_field(num_sats, 6, scale=1.0, is_signed=False)
        for prn, corr in list(glo_corrections.items())[:num_sats]:
            self._encode_field(prn, 6, scale=1.0, is_signed=False)
            self._encode_field(0, 8)  # IODE
            orb_corr = corr.get('orb', 0)
            if isinstance(orb_corr, (list, tuple)) and len(orb_corr) > 0:
                orb_value = float(orb_corr[0])
            else:
                orb_value = float(orb_corr) if orb_corr is not None else 0.0
            self._encode_field(orb_value, 22, scale=0.001, is_signed=True)
            self._encode_field(0, 20, scale=0.001, is_signed=True)
            self._encode_field(0, 20, scale=0.001, is_signed=True)
            self._encode_field(0, 21, scale=0.00001, is_signed=True)
            self._encode_field(0, 19, scale=0.00001, is_signed=True)
            self._encode_field(0, 19, scale=0.00001, is_signed=True)
        return self.finish_message()
    
    def encode_glonass_clock(self, epoch_time, corrections, update_interval=0):
        """Encode GLONASS Clock Correction (MT1064)"""
        self.start_message(self.MT_GLO_CLOCK)
        glo_corrections = {prn: corr for prn, corr in corrections.items() 
                          if corr.get('gnss') == 'GLONASS' and corr.get('clk') is not None}
        if not glo_corrections:
            return self.finish_message()
        epoch_mod = epoch_time % 3600
        self._encode_field(epoch_mod, 20, scale=1.0, is_signed=False)
        self._encode_field(update_interval, 4, scale=1.0, is_signed=False)
        self._addfield(0xFF, 8)
        self._addfield(0, 4)
        num_sats = min(len(glo_corrections), 64)
        self._encode_field(num_sats, 6, scale=1.0, is_signed=False)
        for prn, corr in list(glo_corrections.items())[:num_sats]:
            self._encode_field(prn, 6, scale=1.0, is_signed=False)
            clk_corr = corr.get('clk', 0)
            if isinstance(clk_corr, (list, tuple)) and len(clk_corr) > 0:
                clk_value = float(clk_corr[0])
            else:
                clk_value = float(clk_corr) if clk_corr is not None else 0.0
            self._encode_field(clk_value, 22, scale=0.0001, is_signed=True)
            self._encode_field(0, 21, scale=0.000001, is_signed=True)
        return self.finish_message()
    
    def encode_glonass_code_bias(self, epoch_time, corrections, update_interval=0):
        """Encode GLONASS Code Bias (MT1065)"""
        self.start_message(self.MT_GLO_CODE_BIAS)
        glo_corrections = {prn: corr for prn, corr in corrections.items() 
                          if corr.get('gnss') == 'GLONASS' and corr.get('cbias') is not None}
        if not glo_corrections:
            return self.finish_message()
        epoch_mod = epoch_time % 3600
        self._encode_field(epoch_mod, 20, scale=1.0, is_signed=False)
        self._encode_field(update_interval, 4, scale=1.0, is_signed=False)
        self._addfield(0xFF, 8)
        self._addfield(0, 4)
        num_sats = min(len(glo_corrections), 64)
        self._encode_field(num_sats, 6, scale=1.0, is_signed=False)
        for prn, corr in list(glo_corrections.items())[:num_sats]:
            self._encode_field(prn, 6, scale=1.0, is_signed=False)
            cbias_corr = corr.get('cbias', 0)
            if isinstance(cbias_corr, (list, tuple)) and len(cbias_corr) > 0:
                cbias_value = float(cbias_corr[0])
            else:
                cbias_value = float(cbias_corr) if cbias_corr is not None else 0.0
            self._encode_field(cbias_value, 11, scale=0.01, is_signed=True)
        return self.finish_message()
    
    def encode_glonass_obt_clk(self, epoch_time, corrections, update_interval=0):
        """Encode GLONASS Orbit+Clock (MT1066)"""
        self.start_message(self.MT_GLO_OBT_CLK)
        glo_corrections = {prn: corr for prn, corr in corrections.items() 
                          if corr.get('gnss') == 'GLONASS' and (corr.get('orb') is not None or corr.get('clk') is not None)}
        if not glo_corrections:
            return self.finish_message()
        epoch_mod = epoch_time % 3600
        self._encode_field(epoch_mod, 20, scale=1.0, is_signed=False)
        self._encode_field(update_interval, 4, scale=1.0, is_signed=False)
        self._addfield(0xFF, 8)
        self._addfield(0, 4)
        num_sats = min(len(glo_corrections), 64)
        self._encode_field(num_sats, 6, scale=1.0, is_signed=False)
        for prn, corr in list(glo_corrections.items())[:num_sats]:
            self._encode_field(prn, 6, scale=1.0, is_signed=False)
            self._encode_field(0, 8)
            orb_corr = corr.get('orb', 0)
            if isinstance(orb_corr, (list, tuple)) and len(orb_corr) > 0:
                orb_value = float(orb_corr[0])
            else:
                orb_value = float(orb_corr) if orb_corr is not None else 0.0
            self._encode_field(orb_value, 22, scale=0.001, is_signed=True)
            self._encode_field(0, 20, scale=0.001, is_signed=True)
            self._encode_field(0, 20, scale=0.001, is_signed=True)
            self._encode_field(0, 21, scale=0.00001, is_signed=True)
            self._encode_field(0, 19, scale=0.00001, is_signed=True)
            self._encode_field(0, 19, scale=0.00001, is_signed=True)
            clk_corr = corr.get('clk', 0)
            if isinstance(clk_corr, (list, tuple)) and len(clk_corr) > 0:
                clk_value = float(clk_corr[0])
            else:
                clk_value = float(clk_corr) if clk_corr is not None else 0.0
            self._encode_field(clk_value, 22, scale=0.0001, is_signed=True)
            self._encode_field(0, 21, scale=0.000001, is_signed=True)
        return self.finish_message()
    
    def encode_glonass_ura(self, epoch_time, corrections, update_interval=0):
        """Encode GLONASS URA (MT1067)"""
        self.start_message(self.MT_GLO_URA)
        glo_corrections = {prn: corr for prn, corr in corrections.items() 
                          if corr.get('gnss') == 'GLONASS'}
        if not glo_corrections:
            return self.finish_message()
        epoch_mod = epoch_time % 3600
        self._encode_field(epoch_mod, 20, scale=1.0, is_signed=False)
        self._encode_field(update_interval, 4, scale=1.0, is_signed=False)
        self._addfield(0xFF, 8)
        self._addfield(0, 4)
        num_sats = min(len(glo_corrections), 64)
        self._encode_field(num_sats, 6, scale=1.0, is_signed=False)
        for prn, corr in list(glo_corrections.items())[:num_sats]:
            self._encode_field(prn, 6, scale=1.0, is_signed=False)
            self._encode_field(0, 6)  # URA value
        return self.finish_message()
    
    def encode_glonass_hr_clock(self, epoch_time, corrections, update_interval=0):
        """Encode GLONASS HR-Clock (MT1068)"""
        self.start_message(self.MT_GLO_HR_CLOCK)
        glo_corrections = {prn: corr for prn, corr in corrections.items() 
                          if corr.get('gnss') == 'GLONASS' and corr.get('clk_hr') is not None}
        if not glo_corrections:
            return self.finish_message()
        epoch_mod = epoch_time % 3600
        self._encode_field(epoch_mod, 20, scale=1.0, is_signed=False)
        self._encode_field(update_interval, 4, scale=1.0, is_signed=False)
        self._addfield(0xFF, 8)
        self._addfield(0, 4)
        num_sats = min(len(glo_corrections), 64)
        self._encode_field(num_sats, 6, scale=1.0, is_signed=False)
        for prn, corr in list(glo_corrections.items())[:num_sats]:
            self._encode_field(prn, 6, scale=1.0, is_signed=False)
            clk_hr = corr.get('clk_hr', 0)
            if isinstance(clk_hr, (list, tuple)) and len(clk_hr) > 0:
                clk_hr_value = float(clk_hr[0])
            else:
                clk_hr_value = float(clk_hr) if clk_hr is not None else 0.0
            self._encode_field(clk_hr_value, 21, scale=0.00001, is_signed=True)
        return self.finish_message()
    
    # =========================================================================
    # Galileo SSR Messages (MT1240-1245) - Same structure as GPS
    # =========================================================================
    
    def encode_galileo_orbit(self, epoch_time, corrections, update_interval=0):
        """Encode Galileo Orbit Correction (MT1240)"""
        self.start_message(self.MT_GAL_ORBIT)
        gal_corrections = {prn: corr for prn, corr in corrections.items() 
                          if corr.get('gnss') == 'Galileo' and corr.get('orb') is not None}
        if not gal_corrections:
            return self.finish_message()
        epoch_mod = epoch_time % 3600
        self._encode_field(epoch_mod, 20, scale=1.0, is_signed=False)
        self._encode_field(update_interval, 4, scale=1.0, is_signed=False)
        self._addfield(0xFF, 8)
        self._addfield(0, 4)
        num_sats = min(len(gal_corrections), 64)
        self._encode_field(num_sats, 6, scale=1.0, is_signed=False)
        for prn, corr in list(gal_corrections.items())[:num_sats]:
            self._encode_field(prn, 6, scale=1.0, is_signed=False)
            self._encode_field(0, 8)
            orb_corr = corr.get('orb', 0)
            if isinstance(orb_corr, (list, tuple)) and len(orb_corr) > 0:
                orb_value = float(orb_corr[0])
            else:
                orb_value = float(orb_corr) if orb_corr is not None else 0.0
            self._encode_field(orb_value, 22, scale=0.001, is_signed=True)
            self._encode_field(0, 20, scale=0.001, is_signed=True)
            self._encode_field(0, 20, scale=0.001, is_signed=True)
            self._encode_field(0, 21, scale=0.00001, is_signed=True)
            self._encode_field(0, 19, scale=0.00001, is_signed=True)
            self._encode_field(0, 19, scale=0.00001, is_signed=True)
        return self.finish_message()
    
    def encode_galileo_clock(self, epoch_time, corrections, update_interval=0):
        """Encode Galileo Clock Correction (MT1241)"""
        self.start_message(self.MT_GAL_CLOCK)
        gal_corrections = {prn: corr for prn, corr in corrections.items() 
                          if corr.get('gnss') == 'Galileo' and corr.get('clk') is not None}
        if not gal_corrections:
            return self.finish_message()
        epoch_mod = epoch_time % 3600
        self._encode_field(epoch_mod, 20, scale=1.0, is_signed=False)
        self._encode_field(update_interval, 4, scale=1.0, is_signed=False)
        self._addfield(0xFF, 8)
        self._addfield(0, 4)
        num_sats = min(len(gal_corrections), 64)
        self._encode_field(num_sats, 6, scale=1.0, is_signed=False)
        for prn, corr in list(gal_corrections.items())[:num_sats]:
            self._encode_field(prn, 6, scale=1.0, is_signed=False)
            clk_corr = corr.get('clk', 0)
            if isinstance(clk_corr, (list, tuple)) and len(clk_corr) > 0:
                clk_value = float(clk_corr[0])
            else:
                clk_value = float(clk_corr) if clk_corr is not None else 0.0
            self._encode_field(clk_value, 22, scale=0.0001, is_signed=True)
            self._encode_field(0, 21, scale=0.000001, is_signed=True)
        return self.finish_message()
    
    def encode_galileo_code_bias(self, epoch_time, corrections, update_interval=0):
        """Encode Galileo Code Bias (MT1242)"""
        self.start_message(self.MT_GAL_CODE_BIAS)
        gal_corrections = {prn: corr for prn, corr in corrections.items() 
                          if corr.get('gnss') == 'Galileo' and corr.get('cbias') is not None}
        if not gal_corrections:
            return self.finish_message()
        epoch_mod = epoch_time % 3600
        self._encode_field(epoch_mod, 20, scale=1.0, is_signed=False)
        self._encode_field(update_interval, 4, scale=1.0, is_signed=False)
        self._addfield(0xFF, 8)
        self._addfield(0, 4)
        num_sats = min(len(gal_corrections), 64)
        self._encode_field(num_sats, 6, scale=1.0, is_signed=False)
        for prn, corr in list(gal_corrections.items())[:num_sats]:
            self._encode_field(prn, 6, scale=1.0, is_signed=False)
            cbias_corr = corr.get('cbias', 0)
            if isinstance(cbias_corr, (list, tuple)) and len(cbias_corr) > 0:
                cbias_value = float(cbias_corr[0])
            else:
                cbias_value = float(cbias_corr) if cbias_corr is not None else 0.0
            self._encode_field(cbias_value, 11, scale=0.01, is_signed=True)
        return self.finish_message()
    
    def encode_galileo_obt_clk(self, epoch_time, corrections, update_interval=0):
        """Encode Galileo Orbit+Clock (MT1243)"""
        self.start_message(self.MT_GAL_OBT_CLK)
        gal_corrections = {prn: corr for prn, corr in corrections.items() 
                          if corr.get('gnss') == 'Galileo' and (corr.get('orb') is not None or corr.get('clk') is not None)}
        if not gal_corrections:
            return self.finish_message()
        epoch_mod = epoch_time % 3600
        self._encode_field(epoch_mod, 20, scale=1.0, is_signed=False)
        self._encode_field(update_interval, 4, scale=1.0, is_signed=False)
        self._addfield(0xFF, 8)
        self._addfield(0, 4)
        num_sats = min(len(gal_corrections), 64)
        self._encode_field(num_sats, 6, scale=1.0, is_signed=False)
        for prn, corr in list(gal_corrections.items())[:num_sats]:
            self._encode_field(prn, 6, scale=1.0, is_signed=False)
            self._encode_field(0, 8)
            orb_corr = corr.get('orb', 0)
            if isinstance(orb_corr, (list, tuple)) and len(orb_corr) > 0:
                orb_value = float(orb_corr[0])
            else:
                orb_value = float(orb_corr) if orb_corr is not None else 0.0
            self._encode_field(orb_value, 22, scale=0.001, is_signed=True)
            self._encode_field(0, 20, scale=0.001, is_signed=True)
            self._encode_field(0, 20, scale=0.001, is_signed=True)
            self._encode_field(0, 21, scale=0.00001, is_signed=True)
            self._encode_field(0, 19, scale=0.00001, is_signed=True)
            self._encode_field(0, 19, scale=0.00001, is_signed=True)
            clk_corr = corr.get('clk', 0)
            if isinstance(clk_corr, (list, tuple)) and len(clk_corr) > 0:
                clk_value = float(clk_corr[0])
            else:
                clk_value = float(clk_corr) if clk_corr is not None else 0.0
            self._encode_field(clk_value, 22, scale=0.0001, is_signed=True)
            self._encode_field(0, 21, scale=0.000001, is_signed=True)
        return self.finish_message()
    
    def encode_galileo_ura(self, epoch_time, corrections, update_interval=0):
        """Encode Galileo URA (MT1244)"""
        self.start_message(self.MT_GAL_URA)
        gal_corrections = {prn: corr for prn, corr in corrections.items() 
                          if corr.get('gnss') == 'Galileo'}
        if not gal_corrections:
            return self.finish_message()
        epoch_mod = epoch_time % 3600
        self._encode_field(epoch_mod, 20, scale=1.0, is_signed=False)
        self._encode_field(update_interval, 4, scale=1.0, is_signed=False)
        self._addfield(0xFF, 8)
        self._addfield(0, 4)
        num_sats = min(len(gal_corrections), 64)
        self._encode_field(num_sats, 6, scale=1.0, is_signed=False)
        for prn, corr in list(gal_corrections.items())[:num_sats]:
            self._encode_field(prn, 6, scale=1.0, is_signed=False)
            self._encode_field(0, 6)
        return self.finish_message()
    
    def encode_galileo_hr_clock(self, epoch_time, corrections, update_interval=0):
        """Encode Galileo HR-Clock (MT1245)"""
        self.start_message(self.MT_GAL_HR_CLOCK)
        gal_corrections = {prn: corr for prn, corr in corrections.items() 
                          if corr.get('gnss') == 'Galileo' and corr.get('clk_hr') is not None}
        if not gal_corrections:
            return self.finish_message()
        epoch_mod = epoch_time % 3600
        self._encode_field(epoch_mod, 20, scale=1.0, is_signed=False)
        self._encode_field(update_interval, 4, scale=1.0, is_signed=False)
        self._addfield(0xFF, 8)
        self._addfield(0, 4)
        num_sats = min(len(gal_corrections), 64)
        self._encode_field(num_sats, 6, scale=1.0, is_signed=False)
        for prn, corr in list(gal_corrections.items())[:num_sats]:
            self._encode_field(prn, 6, scale=1.0, is_signed=False)
            clk_hr = corr.get('clk_hr', 0)
            if isinstance(clk_hr, (list, tuple)) and len(clk_hr) > 0:
                clk_hr_value = float(clk_hr[0])
            else:
                clk_hr_value = float(clk_hr) if clk_hr is not None else 0.0
            self._encode_field(clk_hr_value, 21, scale=0.00001, is_signed=True)
        return self.finish_message()
    
    # =========================================================================
    # BeiDou SSR Messages (MT1258-1263) - Same structure as GPS
    # =========================================================================
    
    def encode_bds_orbit(self, epoch_time, corrections, update_interval=0):
        """Encode BeiDou Orbit Correction (MT1258)"""
        self.start_message(self.MT_BDS_ORBIT)
        bds_corrections = {prn: corr for prn, corr in corrections.items() 
                          if corr.get('gnss') == 'BeiDou' and corr.get('orb') is not None}
        if not bds_corrections:
            return self.finish_message()
        epoch_mod = epoch_time % 3600
        self._encode_field(epoch_mod, 20, scale=1.0, is_signed=False)
        self._encode_field(update_interval, 4, scale=1.0, is_signed=False)
        self._addfield(0xFF, 8)
        self._addfield(0, 4)
        num_sats = min(len(bds_corrections), 64)
        self._encode_field(num_sats, 6, scale=1.0, is_signed=False)
        for prn, corr in list(bds_corrections.items())[:num_sats]:
            self._encode_field(prn, 6, scale=1.0, is_signed=False)
            self._encode_field(0, 8)
            orb_corr = corr.get('orb', 0)
            if isinstance(orb_corr, (list, tuple)) and len(orb_corr) > 0:
                orb_value = float(orb_corr[0])
            else:
                orb_value = float(orb_corr) if orb_corr is not None else 0.0
            self._encode_field(orb_value, 22, scale=0.001, is_signed=True)
            self._encode_field(0, 20, scale=0.001, is_signed=True)
            self._encode_field(0, 20, scale=0.001, is_signed=True)
            self._encode_field(0, 21, scale=0.00001, is_signed=True)
            self._encode_field(0, 19, scale=0.00001, is_signed=True)
            self._encode_field(0, 19, scale=0.00001, is_signed=True)
        return self.finish_message()
    
    def encode_bds_clock(self, epoch_time, corrections, update_interval=0):
        """Encode BeiDou Clock Correction (MT1259)"""
        self.start_message(self.MT_BDS_CLOCK)
        bds_corrections = {prn: corr for prn, corr in corrections.items() 
                          if corr.get('gnss') == 'BeiDou' and corr.get('clk') is not None}
        if not bds_corrections:
            return self.finish_message()
        epoch_mod = epoch_time % 3600
        self._encode_field(epoch_mod, 20, scale=1.0, is_signed=False)
        self._encode_field(update_interval, 4, scale=1.0, is_signed=False)
        self._addfield(0xFF, 8)
        self._addfield(0, 4)
        num_sats = min(len(bds_corrections), 64)
        self._encode_field(num_sats, 6, scale=1.0, is_signed=False)
        for prn, corr in list(bds_corrections.items())[:num_sats]:
            self._encode_field(prn, 6, scale=1.0, is_signed=False)
            clk_corr = corr.get('clk', 0)
            if isinstance(clk_corr, (list, tuple)) and len(clk_corr) > 0:
                clk_value = float(clk_corr[0])
            else:
                clk_value = float(clk_corr) if clk_corr is not None else 0.0
            self._encode_field(clk_value, 22, scale=0.0001, is_signed=True)
            self._encode_field(0, 21, scale=0.000001, is_signed=True)
        return self.finish_message()
    
    def encode_bds_code_bias(self, epoch_time, corrections, update_interval=0):
        """Encode BeiDou Code Bias (MT1260)"""
        self.start_message(self.MT_BDS_CODE_BIAS)
        bds_corrections = {prn: corr for prn, corr in corrections.items() 
                          if corr.get('gnss') == 'BeiDou' and corr.get('cbias') is not None}
        if not bds_corrections:
            return self.finish_message()
        epoch_mod = epoch_time % 3600
        self._encode_field(epoch_mod, 20, scale=1.0, is_signed=False)
        self._encode_field(update_interval, 4, scale=1.0, is_signed=False)
        self._addfield(0xFF, 8)
        self._addfield(0, 4)
        num_sats = min(len(bds_corrections), 64)
        self._encode_field(num_sats, 6, scale=1.0, is_signed=False)
        for prn, corr in list(bds_corrections.items())[:num_sats]:
            self._encode_field(prn, 6, scale=1.0, is_signed=False)
            cbias_corr = corr.get('cbias', 0)
            if isinstance(cbias_corr, (list, tuple)) and len(cbias_corr) > 0:
                cbias_value = float(cbias_corr[0])
            else:
                cbias_value = float(cbias_corr) if cbias_corr is not None else 0.0
            self._encode_field(cbias_value, 11, scale=0.01, is_signed=True)
        return self.finish_message()
    
    def encode_bds_obt_clk(self, epoch_time, corrections, update_interval=0):
        """Encode BeiDou Orbit+Clock (MT1261)"""
        self.start_message(self.MT_BDS_OBT_CLK)
        bds_corrections = {prn: corr for prn, corr in corrections.items() 
                          if corr.get('gnss') == 'BeiDou' and (corr.get('orb') is not None or corr.get('clk') is not None)}
        if not bds_corrections:
            return self.finish_message()
        epoch_mod = epoch_time % 3600
        self._encode_field(epoch_mod, 20, scale=1.0, is_signed=False)
        self._encode_field(update_interval, 4, scale=1.0, is_signed=False)
        self._addfield(0xFF, 8)
        self._addfield(0, 4)
        num_sats = min(len(bds_corrections), 64)
        self._encode_field(num_sats, 6, scale=1.0, is_signed=False)
        for prn, corr in list(bds_corrections.items())[:num_sats]:
            self._encode_field(prn, 6, scale=1.0, is_signed=False)
            self._encode_field(0, 8)
            orb_corr = corr.get('orb', 0)
            if isinstance(orb_corr, (list, tuple)) and len(orb_corr) > 0:
                orb_value = float(orb_corr[0])
            else:
                orb_value = float(orb_corr) if orb_corr is not None else 0.0
            self._encode_field(orb_value, 22, scale=0.001, is_signed=True)
            self._encode_field(0, 20, scale=0.001, is_signed=True)
            self._encode_field(0, 20, scale=0.001, is_signed=True)
            self._encode_field(0, 21, scale=0.00001, is_signed=True)
            self._encode_field(0, 19, scale=0.00001, is_signed=True)
            self._encode_field(0, 19, scale=0.00001, is_signed=True)
            clk_corr = corr.get('clk', 0)
            if isinstance(clk_corr, (list, tuple)) and len(clk_corr) > 0:
                clk_value = float(clk_corr[0])
            else:
                clk_value = float(clk_corr) if clk_corr is not None else 0.0
            self._encode_field(clk_value, 22, scale=0.0001, is_signed=True)
            self._encode_field(0, 21, scale=0.000001, is_signed=True)
        return self.finish_message()
    
    def encode_bds_ura(self, epoch_time, corrections, update_interval=0):
        """Encode BeiDou URA (MT1262)"""
        self.start_message(self.MT_BDS_URA)
        bds_corrections = {prn: corr for prn, corr in corrections.items() 
                          if corr.get('gnss') == 'BeiDou'}
        if not bds_corrections:
            return self.finish_message()
        epoch_mod = epoch_time % 3600
        self._encode_field(epoch_mod, 20, scale=1.0, is_signed=False)
        self._encode_field(update_interval, 4, scale=1.0, is_signed=False)
        self._addfield(0xFF, 8)
        self._addfield(0, 4)
        num_sats = min(len(bds_corrections), 64)
        self._encode_field(num_sats, 6, scale=1.0, is_signed=False)
        for prn, corr in list(bds_corrections.items())[:num_sats]:
            self._encode_field(prn, 6, scale=1.0, is_signed=False)
            self._encode_field(0, 6)
        return self.finish_message()
    
    def encode_bds_hr_clock(self, epoch_time, corrections, update_interval=0):
        """Encode BeiDou HR-Clock (MT1263)"""
        self.start_message(self.MT_BDS_HR_CLOCK)
        bds_corrections = {prn: corr for prn, corr in corrections.items() 
                          if corr.get('gnss') == 'BeiDou' and corr.get('clk_hr') is not None}
        if not bds_corrections:
            return self.finish_message()
        epoch_mod = epoch_time % 3600
        self._encode_field(epoch_mod, 20, scale=1.0, is_signed=False)
        self._encode_field(update_interval, 4, scale=1.0, is_signed=False)
        self._addfield(0xFF, 8)
        self._addfield(0, 4)
        num_sats = min(len(bds_corrections), 64)
        self._encode_field(num_sats, 6, scale=1.0, is_signed=False)
        for prn, corr in list(bds_corrections.items())[:num_sats]:
            self._encode_field(prn, 6, scale=1.0, is_signed=False)
            clk_hr = corr.get('clk_hr', 0)
            if isinstance(clk_hr, (list, tuple)) and len(clk_hr) > 0:
                clk_hr_value = float(clk_hr[0])
            else:
                clk_hr_value = float(clk_hr) if clk_hr is not None else 0.0
            self._encode_field(clk_hr_value, 21, scale=0.00001, is_signed=True)
        return self.finish_message()
    
    # =========================================================================
    # Phase Bias Messages (MT11, MT12, MT14)
    # =========================================================================
    
    def encode_gps_phase_bias(self, epoch_time, corrections, update_interval=0):
        """Encode GPS Phase Bias (MT11)"""
        self.start_message(11)
        gps_pbias = {prn: corr for prn, corr in corrections.items() 
                     if corr.get('gnss') == 'GPS' and corr.get('pbias') is not None}
        if not gps_pbias:
            return self.finish_message()
        epoch_mod = epoch_time % 3600
        self._encode_field(epoch_mod, 20, scale=1.0, is_signed=False)
        self._encode_field(update_interval, 4, scale=1.0, is_signed=False)
        self._addfield(0xFF, 8)
        self._addfield(0, 4)
        num_sats = min(len(gps_pbias), 64)
        self._encode_field(num_sats, 6, scale=1.0, is_signed=False)
        for prn, corr in list(gps_pbias.items())[:num_sats]:
            self._encode_field(prn, 6, scale=1.0, is_signed=False)
            pbias_val = corr.get('pbias', 0)
            if isinstance(pbias_val, (list, tuple)) and len(pbias_val) > 0:
                pbias_value = float(pbias_val[0])
            else:
                pbias_value = float(pbias_val) if pbias_val is not None else 0.0
            self._encode_field(pbias_value, 11, scale=0.01, is_signed=True)
        return self.finish_message()
    
    def encode_galileo_phase_bias(self, epoch_time, corrections, update_interval=0):
        """Encode Galileo Phase Bias (MT12)"""
        self.start_message(12)
        gal_pbias = {prn: corr for prn, corr in corrections.items() 
                     if corr.get('gnss') == 'Galileo' and corr.get('pbias') is not None}
        if not gal_pbias:
            return self.finish_message()
        epoch_mod = epoch_time % 3600
        self._encode_field(epoch_mod, 20, scale=1.0, is_signed=False)
        self._encode_field(update_interval, 4, scale=1.0, is_signed=False)
        self._addfield(0xFF, 8)
        self._addfield(0, 4)
        num_sats = min(len(gal_pbias), 64)
        self._encode_field(num_sats, 6, scale=1.0, is_signed=False)
        for prn, corr in list(gal_pbias.items())[:num_sats]:
            self._encode_field(prn, 6, scale=1.0, is_signed=False)
            pbias_val = corr.get('pbias', 0)
            if isinstance(pbias_val, (list, tuple)) and len(pbias_val) > 0:
                pbias_value = float(pbias_val[0])
            else:
                pbias_value = float(pbias_val) if pbias_val is not None else 0.0
            self._encode_field(pbias_value, 11, scale=0.01, is_signed=True)
        return self.finish_message()
    
    def encode_bds_phase_bias(self, epoch_time, corrections, update_interval=0):
        """Encode BeiDou Phase Bias (MT14)"""
        self.start_message(14)
        bds_pbias = {prn: corr for prn, corr in corrections.items() 
                     if corr.get('gnss') == 'BeiDou' and corr.get('pbias') is not None}
        if not bds_pbias:
            return self.finish_message()
        epoch_mod = epoch_time % 3600
        self._encode_field(epoch_mod, 20, scale=1.0, is_signed=False)
        self._encode_field(update_interval, 4, scale=1.0, is_signed=False)
        self._addfield(0xFF, 8)
        self._addfield(0, 4)
        num_sats = min(len(bds_pbias), 64)
        self._encode_field(num_sats, 6, scale=1.0, is_signed=False)
        for prn, corr in list(bds_pbias.items())[:num_sats]:
            self._encode_field(prn, 6, scale=1.0, is_signed=False)
            pbias_val = corr.get('pbias', 0)
            if isinstance(pbias_val, (list, tuple)) and len(pbias_val) > 0:
                pbias_value = float(pbias_val[0])
            else:
                pbias_value = float(pbias_val) if pbias_val is not None else 0.0
            self._encode_field(pbias_value, 11, scale=0.01, is_signed=True)
        return self.finish_message()

    # Tropospheric Slant Range (MT1268) - Multi-constellation
    def encode_gps_tropo(self, epoch_time, corrections, update_interval=0):
        """Encode GPS Tropospheric Slant Range (MT1268)"""
        self.start_message(1268)
        gps_tropo = {prn: corr for prn, corr in corrections.items() 
                     if corr.get('gnss') == 'GPS' and 'tropo' in corr}
        if not gps_tropo:
            return self.finish_message()
        epoch_mod = epoch_time % 3600
        self._encode_field(epoch_mod, 20, scale=1.0, is_signed=False)
        self._encode_field(update_interval, 4, scale=1.0, is_signed=False)
        num_sats = min(len(gps_tropo), 64)
        self._encode_field(num_sats, 6, scale=1.0, is_signed=False)
        for prn, corr in list(gps_tropo.items())[:num_sats]:
            self._encode_field(prn, 6, scale=1.0, is_signed=False)
            tropo_val = corr.get('tropo', 0)
            if isinstance(tropo_val, (list, tuple)) and len(tropo_val) > 0:
                tropo_value = float(tropo_val[0])
            else:
                tropo_value = float(tropo_val) if tropo_val is not None else 0.0
            self._encode_field(tropo_value, 16, scale=0.004, is_signed=True)
        return self.finish_message()

    def encode_glonass_tropo(self, epoch_time, corrections, update_interval=0):
        """Encode GLONASS Tropospheric Slant Range (MT1268)"""
        self.start_message(1268)
        glo_tropo = {prn: corr for prn, corr in corrections.items() 
                     if corr.get('gnss') == 'GLONASS' and 'tropo' in corr}
        if not glo_tropo:
            return self.finish_message()
        epoch_mod = epoch_time % 3600
        self._encode_field(epoch_mod, 20, scale=1.0, is_signed=False)
        self._encode_field(update_interval, 4, scale=1.0, is_signed=False)
        num_sats = min(len(glo_tropo), 64)
        self._encode_field(num_sats, 6, scale=1.0, is_signed=False)
        for prn, corr in list(glo_tropo.items())[:num_sats]:
            self._encode_field(prn, 6, scale=1.0, is_signed=False)
            tropo_val = corr.get('tropo', 0)
            if isinstance(tropo_val, (list, tuple)) and len(tropo_val) > 0:
                tropo_value = float(tropo_val[0])
            else:
                tropo_value = float(tropo_val) if tropo_val is not None else 0.0
            self._encode_field(tropo_value, 16, scale=0.004, is_signed=True)
        return self.finish_message()

    def encode_galileo_tropo(self, epoch_time, corrections, update_interval=0):
        """Encode Galileo Tropospheric Slant Range (MT1268)"""
        self.start_message(1268)
        gal_tropo = {prn: corr for prn, corr in corrections.items() 
                     if corr.get('gnss') == 'Galileo' and 'tropo' in corr}
        if not gal_tropo:
            return self.finish_message()
        epoch_mod = epoch_time % 3600
        self._encode_field(epoch_mod, 20, scale=1.0, is_signed=False)
        self._encode_field(update_interval, 4, scale=1.0, is_signed=False)
        num_sats = min(len(gal_tropo), 64)
        self._encode_field(num_sats, 6, scale=1.0, is_signed=False)
        for prn, corr in list(gal_tropo.items())[:num_sats]:
            self._encode_field(prn, 6, scale=1.0, is_signed=False)
            tropo_val = corr.get('tropo', 0)
            if isinstance(tropo_val, (list, tuple)) and len(tropo_val) > 0:
                tropo_value = float(tropo_val[0])
            else:
                tropo_value = float(tropo_val) if tropo_val is not None else 0.0
            self._encode_field(tropo_value, 16, scale=0.004, is_signed=True)
        return self.finish_message()

    def encode_bds_tropo(self, epoch_time, corrections, update_interval=0):
        """Encode BeiDou Tropospheric Slant Range (MT1268)"""
        self.start_message(1268)
        bds_tropo = {prn: corr for prn, corr in corrections.items() 
                     if corr.get('gnss') == 'BeiDou' and 'tropo' in corr}
        if not bds_tropo:
            return self.finish_message()
        epoch_mod = epoch_time % 3600
        self._encode_field(epoch_mod, 20, scale=1.0, is_signed=False)
        self._encode_field(update_interval, 4, scale=1.0, is_signed=False)
        num_sats = min(len(bds_tropo), 64)
        self._encode_field(num_sats, 6, scale=1.0, is_signed=False)
        for prn, corr in list(bds_tropo.items())[:num_sats]:
            self._encode_field(prn, 6, scale=1.0, is_signed=False)
            tropo_val = corr.get('tropo', 0)
            if isinstance(tropo_val, (list, tuple)) and len(tropo_val) > 0:
                tropo_value = float(tropo_val[0])
            else:
                tropo_value = float(tropo_val) if tropo_val is not None else 0.0
            self._encode_field(tropo_value, 16, scale=0.004, is_signed=True)
        return self.finish_message()

if __name__ == '__main__':
    # Test encoder
    encoder = RTCMEncoder()
    
    # Create sample GPS orbit corrections
    gps_orbits = {
        1: {'dRadial': 0.05, 'dAlongTrack': -0.03, 'dCrossTrack': 0.02, 'iode': 42},
        2: {'dRadial': -0.04, 'dAlongTrack': 0.02, 'dCrossTrack': -0.01, 'iode': 42},
        3: {'dRadial': 0.02, 'dAlongTrack': 0.01, 'dCrossTrack': 0.03, 'iode': 42},
    }
    
    msg = encoder.encode_gps_orbit(epoch_time=8160, corrections=gps_orbits)
    print(f"MT1057 message: {len(msg)} bytes")
    print(f"Hex: {msg.hex()}")
    
    # Create sample GPS clock corrections
    gps_clocks = {
        1: {'dC0': 0.05, 'dC1': 0.0001, 'dC2': 0.000001},
        2: {'dC0': -0.04, 'dC1': -0.0001, 'dC2': -0.000001},
        3: {'dC0': 0.02, 'dC1': 0.00005, 'dC2': 0.0000005},
    }
    
    msg = encoder.encode_gps_clock(epoch_time=8160, corrections=gps_clocks)
    print(f"MT1058 message: {len(msg)} bytes")
    print(f"Hex: {msg.hex()}")
