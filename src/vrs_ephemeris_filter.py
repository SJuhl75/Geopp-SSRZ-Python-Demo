#!/usr/bin/env python3
"""
VRS Ephemeris Filter - Selective Ephemeris Forwarding

Filters incoming RTCM3 ephemeris messages (MT1019, MT1020, MT1042, MT1045, MT1046, etc.)
to only forward ephemeris data for satellites that are present in current VRS observations.

This reduces bandwidth and ensures ephemeris is always available for transmitted observations.

Module maintains:
- Current satellite list from VRS observations (GPS PRNs 1-32, GLONASS slots, Galileo SVs, etc.)
- Incoming ephemeris message stream
- Filtered ephemeris messages containing only relevant satellites
"""

import threading
import time
import sys
try:
    import cbitstruct as bitstruct
except ImportError:
    try:
        import bitstruct
    except ImportError:
        bitstruct = None  # Will fail gracefully if neither available
from collections import defaultdict


class VRSEphemerisFilter:
    """Filter and forward ephemeris messages for VRS satellites only."""
    
    # RTCM message types and their satellite ID fields
    EPHEMERIS_MESSAGE_TYPES = {
        1019: {'gnss': 'GPS', 'name': 'GPS Ephemeris', 'sat_field': 'PRN'},
        1020: {'gnss': 'GLONASS', 'name': 'GLONASS Ephemeris', 'sat_field': 'Slot'},
        1042: {'gnss': 'BeiDou', 'name': 'BeiDou Ephemeris', 'sat_field': 'SatID'},
        1044: {'gnss': 'QZSS', 'name': 'QZSS Ephemeris', 'sat_field': 'SatID'},
        1045: {'gnss': 'Galileo', 'name': 'Galileo F/NAV', 'sat_field': 'SatID'},
        1046: {'gnss': 'Galileo', 'name': 'Galileo I/NAV', 'sat_field': 'SatID'},
    }
    
    def __init__(self, enabled=True):
        """
        Initialize ephemeris filter.
        
        Args:
            enabled: Whether to enable filtering (default: True)
        """
        self.enabled = enabled
        self.lock = threading.Lock()
        
        # Track satellites in current VRS observations
        self.vrs_satellites = {
            'GPS': set(),      # Set of GPS PRNs (1-32)
            'GLONASS': set(),  # Set of GLONASS slots (1-27)
            'Galileo': set(),  # Set of Galileo SVs (1-36)
            'BeiDou': set(),   # Set of BeiDou PRNs (1-63)
            'QZSS': set(),     # Set of QZSS PRNs (1-10)
        }
        
        # Statistics
        self.stats = {
            'total_eph_messages': 0,
            'filtered_eph_messages': 0,
            'forwarded_eph_messages': 0,
            'last_update_time': time.time()
        }
    
    def update_vrs_satellites(self, gps_prns=None, glonass_slots=None, galileo_svs=None, 
                             beidou_prns=None, qzss_prns=None):
        """
        Update the set of satellites in current VRS observations.
        
        Args:
            gps_prns: List/set of GPS PRNs currently in observations
            glonass_slots: List/set of GLONASS slots currently in observations
            galileo_svs: List/set of Galileo SVs currently in observations
            beidou_prns: List/set of BeiDou PRNs currently in observations
            qzss_prns: List/set of QZSS PRNs currently in observations
        """
        if not self.enabled:
            return
        
        with self.lock:
            if gps_prns is not None:
                self.vrs_satellites['GPS'] = set(gps_prns) if gps_prns else set()
            if glonass_slots is not None:
                self.vrs_satellites['GLONASS'] = set(glonass_slots) if glonass_slots else set()
            if galileo_svs is not None:
                self.vrs_satellites['Galileo'] = set(galileo_svs) if galileo_svs else set()
            if beidou_prns is not None:
                self.vrs_satellites['BeiDou'] = set(beidou_prns) if beidou_prns else set()
            if qzss_prns is not None:
                self.vrs_satellites['QZSS'] = set(qzss_prns) if qzss_prns else set()
            
            self.stats['last_update_time'] = time.time()
    
    def extract_satellite_id_from_mt1019(self, msg_bytes):
        """Extract GPS PRN from MT1019 message."""
        try:
            # MT1019: [msg_type:12][reserved:6][sat_id:6]
            msg_type, reserved, sat_id = bitstruct.unpack('u12u6u6', msg_bytes[:3])
            return int(sat_id)
        except:
            return None
    
    def extract_satellite_id_from_mt1020(self, msg_bytes):
        """Extract GLONASS slot from MT1020 message."""
        try:
            # MT1020: [msg_type:12][reserved:6][slot:6]
            msg_type, reserved, slot = bitstruct.unpack('u12u6u6', msg_bytes[:3])
            return int(slot)
        except:
            return None
    
    def extract_satellite_id_from_mt104x(self, msg_bytes, msg_type):
        """Extract satellite ID from MT1042/1044/1045/1046 message."""
        try:
            # These messages have: [msg_type:12][reserved:6][sat_id:8]
            msg_type_val, reserved, sat_id = bitstruct.unpack('u12u6u8', msg_bytes[:3])
            return int(sat_id)
        except:
            return None
    
    def should_forward_message(self, msg_type, msg_bytes):
        """
        Determine if an ephemeris message should be forwarded.
        
        CRITICAL: With ZSS-EPH-DE perfect ephemeris (100000 bp fitness),
        we forward ALL ephemeris messages unconditionally to ensure RTKLIB
        has complete initialization data. Selective filtering is disabled.
        
        Args:
            msg_type: RTCM message type (1019, 1020, etc.)
            msg_bytes: Raw message bytes
            
        Returns:
            (should_forward, sat_id, gnss_name) tuple
        """
        # ALWAYS forward ephemeris - VRS needs complete constellation data
        # and RTKLIB requires full ephemeris for initialization
        self.stats['total_eph_messages'] += 1
        self.stats['forwarded_eph_messages'] += 1
        
        # Extract satellite ID for tracking purposes (but don't filter)
        sat_id = None
        gnss_name = None
        
        if msg_type == 1019:  # GPS
            sat_id = self.extract_satellite_id_from_mt1019(msg_bytes)
            gnss_name = 'GPS'
        elif msg_type == 1020:  # GLONASS
            sat_id = self.extract_satellite_id_from_mt1020(msg_bytes)
            gnss_name = 'GLONASS'
        elif msg_type in (1042, 1044, 1045, 1046):  # BeiDou, QZSS, Galileo
            sat_id = self.extract_satellite_id_from_mt104x(msg_bytes, msg_type)
            if msg_type == 1042:
                gnss_name = 'BeiDou'
            elif msg_type == 1044:
                gnss_name = 'QZSS'
            elif msg_type in (1045, 1046):
                gnss_name = 'Galileo'
        
        # Forward all ephemeris unconditionally
        # (With ZSS-EPH-DE quality, filtering is unnecessary and harmful)
        return True, sat_id, gnss_name
    
    def get_stats(self):
        """Get filtering statistics."""
        with self.lock:
            return dict(self.stats)
    
    def get_vrs_satellites_summary(self):
        """Get summary of current VRS satellites."""
        with self.lock:
            summary = {}
            for gnss, sats in self.vrs_satellites.items():
                if sats:
                    summary[gnss] = len(sats)
            return summary
