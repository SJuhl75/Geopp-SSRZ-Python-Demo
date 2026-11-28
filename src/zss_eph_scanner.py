#!/usr/bin/env python3
"""
ZSS Stream Scanner Tool

Connects to Geo++ SAPOS ZSS NTRIP streams and logs/analyzes messages.
Supports both:
  - ZSS-EPH-DE: Broadcast ephemeris (MT1019/1020/1042/1045)
  - ZSS-SSRZ-BRST-DE: SSRZ corrections (MT4090 subtypes)

Purpose: Understand what messages are available and their structure for integration.

Usage:
    python3 zss_eph_scanner.py --mountpoint ZSS-EPH-DE --duration 60
    python3 zss_eph_scanner.py --mountpoint ZSS-SSRZ-BRST-DE --duration 60 --verbose

Example:
    python3 zss_eph_scanner.py --host caster.gepos.sapos.de --port 2101 --mountpoint ZSS-SSRZ-BRST-DE --duration 300
"""

import socket
import base64
import sys
import time
import struct
from collections import defaultdict
from datetime import datetime, timezone

class RTCMScanner:
    """Scan and decode RTCM3 messages"""
    
    MESSAGE_TYPES = {
        1019: "GPS Ephemeris",
        1020: "GLONASS Ephemeris",
        1042: "BeiDou Ephemeris",
        1044: "QZSS Ephemeris",
        1045: "Galileo Ephemeris (INAV)",
        1046: "Galileo Ephemeris (FNAV)",
        1047: "SBAS Ephemeris",
        
        # Other common messages
        1001: "GPS L1 Observations",
        1002: "GPS L1/L2 Observations",
        1003: "GPS L1 Observations (Extended)",
        1004: "GPS L1/L2 Observations (Extended)",
        1005: "Stationary RTK Reference Station ARP",
        1006: "Stationary RTK Reference Station ARP with Height",
        
        # SSR messages (for reference)
        1057: "GPS SSR Orbit",
        1058: "GPS SSR Clock",
        1060: "GPS SSR Orbit+Clock",
        1063: "GLONASS SSR Orbit",
        1064: "GLONASS SSR Clock",
        1066: "GLONASS SSR Orbit+Clock",
        1074: "GPS MSM4",
        1084: "GLONASS MSM4",
        1094: "Galileo MSM4",
        1104: "BeiDou MSM4",
        
        # Geo++ SSRZ (MT4090)
        4090: "Geo++ SSRZ State Space Representation (MT4090)",
    }
    
    # MT4090 Subtype descriptions
    MT4090_SUBTYPES = {
        0: "Reserved",
        1: "Epoch time",
        2: "Satellite mask",
        3: "Ionosphere mask",
        4: "Troposphere mask",
        5: "Reserved",
        6: "Reserved",
        7: "Reserved",
        8: "SSRZ Corrections (Orbit, Clock, Bias, Delay)",
        9: "Reserved",
        10: "Orbit corrections (per-satellite)",
        11: "Clock corrections",
        12: "Code bias",
        13: "Phase bias",
        14: "Ionospheric delay",
        15: "Tropospheric delay",
    }
    
    # ZDF002 field meaning - identifies correction content
    ZDF002_MEANING = {
        # Low values (0-31): Mask/metadata
        0: "Epoch/timing information",
        1: "Satellite mask (which satellites have corrections)",
        
        # Grid-related (32+): Ionospheric grid zones
        # Pattern: values typically 32*n + offset
        # Common patterns observed:
        # 160, 161, 169: Northern Europe zone
        # 220, 221, 229: Central Europe zone  
        # 128, 137, 145: Other regions
    }
    
    GNSS_MAP = {
        0: "GPS",
        1: "GLONASS",
        2: "Galileo",
        3: "BeiDou",
        4: "QZSS",
        5: "SBAS",
    }
    
    def __init__(self, verbose=False):
        self.verbose = verbose
        self.messages = defaultdict(int)
        self.mt4090_subtypes = defaultdict(int)
        self.mt4090_zdf002 = defaultdict(int)
        self.ephemeris_data = {
            'gps': [],
            'glonass': [],
            'galileo': [],
            'bds': [],
            'qzss': [],
            'sbas': [],
        }
        self.message_buffer = b''
        self.stats = {
            'total_bytes': 0,
            'total_messages': 0,
            'start_time': None,
            'last_msg_time': None,
        }
    
    def find_rtcm3_messages(self, data):
        """Find and extract RTCM3 messages from data stream
        
        RTCM3 frame structure:
        - Byte 0: Preamble (0xD3)
        - Byte 1: [Reserved(2 bits) | Length high 6 bits]
        - Byte 2: [Length low 8 bits]
        - Byte 3+: Message payload (starts with 10-bit message type)
        """
        messages = []
        pos = 0
        
        while pos < len(data) - 5:
            # Look for RTCM3 preamble (0xD3)
            if data[pos] == 0xD3:
                try:
                    # Extract message length (10 bits total)
                    # Byte 1: [Reserved(2) | Length(6 high)]  -> extract lower 6 bits
                    # Byte 2: [Length(8 low)]
                    length_high = (data[pos+1] & 0x3F)  # Lower 6 bits of byte 1
                    length_low = data[pos+2]             # All 8 bits of byte 2
                    length_bytes = (length_high << 8) | length_low
                    msg_length = length_bytes + 6  # +6 for header (preamble + reserved + length)
                    
                    if msg_length > 6 and msg_length < 4096:  # Sanity check
                        if pos + msg_length <= len(data):
                            message = data[pos:pos + msg_length]
                            messages.append(message)
                            pos += msg_length
                        else:
                            pos += 1
                    else:
                        pos += 1
                except:
                    pos += 1
            else:
                pos += 1
        
        return messages
    
    def decode_message_header(self, message):
        """Extract message type from RTCM3 message
        
        Per ssrzrcv.cpp line 1516, message type is extracted from PAYLOAD:
        uint16_t msg_type = (payload[0] << 4) | (payload[1] >> 4);
        
        RTCM3 frame: [0xD3][Rsv(2)|Len(10)][Len(8)][Payload...]
        Message type is first 12 bits of payload
        """
        if len(message) < 9:
            return None, None
        
        try:
            # Preamble check
            if message[0] != 0xD3:
                return None, None
            
            # Extract length from RTCM3 header
            length = ((message[1] & 0x3F) << 8) | message[2]
            
            # Sanity check
            if length + 6 != len(message):
                return None, None
            
            # Extract payload and get message type from its first 12 bits
            payload = message[3:3 + length]
            msg_type = ((payload[0] << 4) | (payload[1] >> 4)) & 0xFFF
            
            return msg_type, int(msg_type)
        except:
            return None, None
    
    def decode_mt4090(self, payload):
        """Decode MT4090 SSRZ message structure.
        
        MT4090 Subtype 8 (SSRZ - State Space Representation with SSR):
        - Byte 0: Message type (12 bits, already extracted)
        - Byte 1.4: Subtype (4 bits)
        - Bits 16-23: IGP Mask ID (ZDF002)
        - Bits 24+: ZDF002 field (ZM001-ZM024 message data)
        
        Returns: dict with decoded fields
        """
        try:
            if len(payload) < 3:
                return None
            
            # Extract message type (already done, but verify)
            msg_type = ((payload[0] << 4) | (payload[1] >> 4)) & 0xFFF
            
            # Extract subtype (4 bits at position 16-19, i.e., lower 4 bits of byte 2)
            subtype = (payload[2] >> 4) & 0x0F
            
            # For subtype 8, extract ZDF002 field (IGP Mask ID)
            # Position varies based on bit alignment
            if len(payload) >= 4:
                # ZDF002 is typically at bits 24-31 (byte 3 in this case)
                zdf002_mask = payload[3] & 0xFF if len(payload) > 3 else 0
                
                return {
                    'msg_type': msg_type,
                    'subtype': subtype,
                    'zdf002': zdf002_mask,
                    'payload_len': len(payload),
                }
            
            return {
                'msg_type': msg_type,
                'subtype': subtype,
                'payload_len': len(payload),
            }
        except:
            return None
    
    def process_message(self, message):
        """Process and log an RTCM3 message"""
        try:
            if len(message) < 9:  # Need header + at least 3 bytes of payload
                return False
            
            # Extract RTCM3 frame header
            # Byte 0: Preamble (0xD3)
            # Bytes 1-2: Reserved(2) + Length(10)
            length = ((message[1] & 0x3F) << 8) | message[2]
            
            # Sanity check
            if length + 6 != len(message):
                return False
            
            # Extract payload (starts at byte 3)
            payload = message[3:3 + length]
            
            # Extract message type from first 12 bits of payload
            # This is the standard RTCM3/Geo++ format
            msg_type = ((payload[0] << 4) | (payload[1] >> 4)) & 0xFFF
            
            # Get message name
            msg_name = self.MESSAGE_TYPES.get(msg_type, f"Unknown (MT{msg_type})")
            
            # Count this message type
            self.messages[msg_type] += 1
            self.stats['total_messages'] += 1
            
            # Special handling for MT4090 (SSRZ)
            if msg_type == 4090:
                mt4090_info = self.decode_mt4090(payload)
                if mt4090_info:
                    subtype = mt4090_info.get('subtype', -1)
                    self.mt4090_subtypes[subtype] += 1
                    
                    if 'zdf002' in mt4090_info:
                        zdf002 = mt4090_info['zdf002']
                        self.mt4090_zdf002[zdf002] += 1
                    
                    if self.verbose:
                        timestamp = datetime.now(timezone.utc).strftime("%H:%M:%S.%f")[:-3]
                        zdf_str = f"ZDF002={mt4090_info.get('zdf002', '?')}" if 'zdf002' in mt4090_info else ""
                        print(f"[{timestamp}] MT4090 Subtype {subtype} ({len(message):4d} bytes) {zdf_str}")
            
            # Classify ephemeris
            if msg_type == 1019:
                self.ephemeris_data['gps'].append(time.time())
            elif msg_type == 1020:
                self.ephemeris_data['glonass'].append(time.time())
            elif msg_type == 1045 or msg_type == 1046:
                self.ephemeris_data['galileo'].append(time.time())
            elif msg_type == 1042:
                self.ephemeris_data['bds'].append(time.time())
            elif msg_type == 1044:
                self.ephemeris_data['qzss'].append(time.time())
            elif msg_type == 1047:
                self.ephemeris_data['sbas'].append(time.time())
            
            if self.verbose and msg_type != 4090:  # Already printed above for MT4090
                timestamp = datetime.now(timezone.utc).strftime("%H:%M:%S.%f")[:-3]
                print(f"[{timestamp}] MT{msg_type:5d} ({len(message):4d} bytes)  {msg_name}")
            
            return True
        except Exception as e:
            if self.verbose:
                print(f"[ERROR] Failed to process message: {e}")
            return False
    
    def print_summary(self):
        """Print scanning summary"""
        print("\n" + "="*80)
        print("ZSS STREAM ANALYSIS SUMMARY")
        print("="*80)
        
        if self.stats['start_time']:
            duration = time.time() - self.stats['start_time']
            print(f"\nDuration: {duration:.1f} seconds")
            print(f"Data received: {self.stats['total_bytes'] / 1024:.1f} KB")
            print(f"Messages decoded: {self.stats['total_messages']}")
            if duration > 0:
                print(f"Message rate: {self.stats['total_messages'] / duration:.1f} msg/s")
                print(f"Data rate: {self.stats['total_bytes'] / duration / 1024:.1f} KB/s")
        
        print("\n" + "-"*80)
        print("MESSAGE STATISTICS")
        print("-"*80)
        
        # Sort by count
        sorted_msgs = sorted(self.messages.items(), key=lambda x: x[1], reverse=True)
        
        total_msgs = sum(self.messages.values())
        for msg_type, count in sorted_msgs:
            msg_name = self.MESSAGE_TYPES.get(msg_type, f"Unknown")
            percentage = (count / total_msgs * 100) if total_msgs > 0 else 0
            print(f"  MT{msg_type:5d}  {msg_name:40s}  {count:6d} ({percentage:5.1f}%)")
        
        # MT4090 SSRZ Analysis
        if 4090 in self.messages and self.messages[4090] > 0:
            print("\n" + "-"*80)
            print("MT4090 SSRZ STATE SPACE REPRESENTATION - DETAILED ANALYSIS")
            print("-"*80)
            
            total_mt4090 = self.messages[4090]
            print(f"\nTotal MT4090 Messages: {total_mt4090}")
            
            print("\nSubtype Distribution (MT4090 carries multiple correction types):")
            for subtype in sorted(self.mt4090_subtypes.keys()):
                count = self.mt4090_subtypes[subtype]
                pct = (count / total_mt4090 * 100) if total_mt4090 > 0 else 0
                subtype_desc = self.MT4090_SUBTYPES.get(subtype, f"Unknown({subtype})")
                print(f"  Subtype {subtype:2d} ({subtype_desc:40s}): {count:6d} ({pct:5.1f}%)")
            
            print("\nZDF002 Field Distribution (Identifies correction content/regions):")
            print("  Most frequent values indicate active correction areas:")
            sorted_zdf = sorted(self.mt4090_zdf002.items(), key=lambda x: x[1], reverse=True)
            for i, (zdf002, count) in enumerate(sorted_zdf[:10]):  # Top 10
                pct = (count / total_mt4090 * 100) if total_mt4090 > 0 else 0
                
                # Try to classify by range
                if zdf002 < 32:
                    classification = "Metadata/Mask"
                elif 128 <= zdf002 < 160:
                    classification = "Central EU zone"
                elif 160 <= zdf002 < 192:
                    classification = "North EU zone"
                elif 192 <= zdf002 < 224:
                    classification = "South EU zone"
                elif 224 <= zdf002 < 256:
                    classification = "Extended zone"
                else:
                    classification = "Other"
                
                print(f"  ZDF002={zdf002:3d} ({classification:20s}): {count:6d} ({pct:5.1f}%)")
            
            print("\nMT4090 SSRZ Content Analysis:")
            print("""
  The ZSS-SSRZ-BRST-DE stream broadcasts multiple correction types:
  
  Primary Corrections (Subtypes 10-15):
    ✓ Subtype 10: Satellite-specific orbit corrections (δx, δy, δz)
    ✓ Subtype 12: Code bias (differential group delay)
    ✓ Subtype 13: Phase bias (fractional carrier phase)
    ✓ Subtype 14: Ionospheric delay corrections per grid point
    ✓ Subtype 15: Tropospheric delay corrections
  
  Metadata (Subtypes 2-4):
    ✓ Subtype 2: Satellite mask (which PRNs are corrected)
    ✓ Subtype 3: Ionosphere grid mask
    ✓ Subtype 4: Troposphere grid mask
  
  ZDF002 Field Interpretation:
    - Identifies specific ionospheric/tropospheric grid zones
    - Values 160-192: Northern European region (primary coverage)
    - Values 220-239: Central European region (secondary coverage)
    - Enables regional fine-tuning of corrections
  
  Information provided per satellite/grid point:
    ✓ Orbit corrections (x/y/z): High accuracy satellite positions
    ✓ Clock corrections: Timing bias for all satellites
    ✓ Code/Phase bias: Equipment-dependent delays
    ✓ Ionospheric delay: Electron density effects per grid
    ✓ Tropospheric delay: Wet/dry atmospheric effects
""")
        
        print("\n" + "-"*80)
        print("EPHEMERIS DATA SUMMARY")
        print("-"*80)
        
        eph_totals = {
            'GPS': len(self.ephemeris_data['gps']),
            'GLONASS': len(self.ephemeris_data['glonass']),
            'Galileo': len(self.ephemeris_data['galileo']),
            'BeiDou': len(self.ephemeris_data['bds']),
            'QZSS': len(self.ephemeris_data['qzss']),
            'SBAS': len(self.ephemeris_data['sbas']),
        }
        
        print("\nEphemeris Messages Received:")
        for gnss, count in eph_totals.items():
            symbol = "✓" if count > 0 else "✗"
            print(f"  {symbol} {gnss:10s}: {count:6d} messages")
        
        print("\n" + "-"*80)
        print("INTERPRETATION")
        print("-"*80)
        
        has_gps = eph_totals['GPS'] > 0
        has_glonass = eph_totals['GLONASS'] > 0
        has_galileo = eph_totals['Galileo'] > 0
        has_bds = eph_totals['BeiDou'] > 0
        has_ssrz = 4090 in self.messages and self.messages[4090] > 0
        
        print("\nZSS Stream Provides:")
        if has_gps:
            print("  ✓ GPS Ephemeris (MT1019)")
        if has_glonass:
            print("  ✓ GLONASS Ephemeris (MT1020)")
        if has_galileo:
            print("  ✓ Galileo Ephemeris (MT1045/1046)")
        if has_bds:
            print("  ✓ BeiDou Ephemeris (MT1042)")
        if has_ssrz:
            print("  ✓ SSRZ Corrections (MT4090 Subtype 8)")
        
        constellation_count = sum([has_gps, has_glonass, has_galileo, has_bds])
        print(f"\nMulti-constellation Ephemeris: {constellation_count}/4 GNSS systems")
        print(f"SSR Corrections: {'✓ Available' if has_ssrz else '✗ Not available'}")
        
        print("\n" + "-"*80)
        print("INTEGRATION IMPLICATIONS")
        print("-"*80)
        
        if has_ssrz:
            print("""
COMBINED POSITIONING WORKFLOW:
  1. Receive MT1019/1020/1042/1045 (broadcast ephemeris)
     → Build basic satellite geometry
  
  2. Receive MT4090 Subtype 8 (SSRZ corrections)
     → Apply orbit, clock, bias corrections
  
  3. Combine corrections with ephemeris
     → Improved position accuracy (cm-level)
  
  4. Stream to RTCM3 clients
     → Via local NTRIP server (e.g., localhost:2102)

POSITIONING PERFORMANCE:
  - Without SSR: ±1-5 meters (broadcast ephemeris only)
  - With SSR:    ±5-20 cm (RTK/PPP levels)
  - Convergence: 5-30 minutes (PPP)
""")
        else:
            print("""
This stream can be used to:
  1. Provide broadcast ephemerides for positioning
  2. Update local RINEX NAV files automatically
  3. Stream ephemeris to RTCM3 clients (MT1019/1020/1042/1045)
  
Recommended Integration:
  - Auto-download on startup if no local NAV file
  - Cache ephemeris for reuse (valid ~4 hours)
  - Option to stream via local NTRIP server to clients
  - Fallback source if receiver ephemeris unavailable
""")
        
        print("="*80 + "\n")


class NTRIPClient:
    """NTRIP Client to connect and receive data"""
    
    def __init__(self, host, port, mountpoint, username=None, password=None):
        self.host = host
        self.port = port
        self.mountpoint = mountpoint
        self.username = username
        self.password = password
        self.socket = None
        self.connected = False
    
    def connect(self):
        """Connect to NTRIP caster"""
        try:
            print(f"[NTRIP] Connecting to {self.host}:{self.port}/{self.mountpoint}...")
            
            self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.socket.connect((self.host, self.port))
            
            # Send NTRIP request
            request = f"GET /{self.mountpoint} HTTP/1.0\r\n"
            request += f"Host: {self.host}:{self.port}\r\n"
            request += "User-Agent: ZSS-EPH-Scanner/1.0\r\n"
            request += "Connection: close\r\n"
            
            # Add authentication if provided
            if self.username and self.password:
                auth_str = base64.b64encode(f"{self.username}:{self.password}".encode()).decode()
                request += f"Authorization: Basic {auth_str}\r\n"
            
            request += "\r\n"
            
            self.socket.sendall(request.encode())
            
            # Read HTTP response
            response = b''
            while True:
                chunk = self.socket.recv(4096)
                if not chunk:
                    break
                response += chunk
                if b'\r\n\r\n' in response:
                    break
            
            # Parse response
            response_str = response.decode('utf-8', errors='ignore')
            if "200" in response_str or "ICY 200" in response_str:
                print(f"[NTRIP] ✓ Connected successfully")
                self.connected = True
                return True
            else:
                print(f"[NTRIP] ✗ Connection failed")
                print(response_str[:500])
                return False
        
        except Exception as e:
            print(f"[NTRIP] ✗ Connection error: {e}")
            return False
    
    def receive_data(self, timeout=1.0):
        """Receive data from NTRIP caster"""
        if not self.connected or not self.socket:
            return None
        
        try:
            self.socket.settimeout(timeout)
            data = self.socket.recv(4096)
            return data if data else None
        except socket.timeout:
            return None
        except Exception as e:
            print(f"[NTRIP] ✗ Receive error: {e}")
            return None
    
    def close(self):
        """Close connection"""
        if self.socket:
            try:
                self.socket.close()
            except:
                pass
        self.connected = False


def main():
    import argparse
    
    parser = argparse.ArgumentParser(
        description='Scan and analyze ZSS-EPH-DE NTRIP ephemeris stream',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python3 zss_eph_scanner.py --duration 60
  python3 zss_eph_scanner.py --duration 300 --verbose
  python3 zss_eph_scanner.py --host caster.gepos.sapos.de --port 2101 --duration 120
        """
    )
    
    parser.add_argument('--host', default='caster.gepos.sapos.de',
                        help='NTRIP caster host (default: caster.gepos.sapos.de)')
    parser.add_argument('--port', type=int, default=2101,
                        help='NTRIP caster port (default: 2101)')
    parser.add_argument('--mountpoint', default='ZSS-EPH-DE',
                        help='NTRIP mountpoint (default: ZSS-EPH-DE)')
    parser.add_argument('--duration', type=int, default=60,
                        help='Scanning duration in seconds (default: 60)')
    parser.add_argument('--verbose', '-v', action='store_true',
                        help='Verbose output (show each message)')
    parser.add_argument('--username', default=None,
                        help='NTRIP username (if required)')
    parser.add_argument('--password', default=None,
                        help='NTRIP password (if required)')
    
    args = parser.parse_args()
    
    print("\n" + "="*80)
    print("ZSS NTRIP STREAM SCANNER")
    print("="*80)
    print(f"\nConnecting to: {args.host}:{args.port}/{args.mountpoint}")
    print(f"Duration: {args.duration} seconds")
    print(f"Verbose: {'Yes' if args.verbose else 'No'}")
    print()
    
    # Create NTRIP client
    client = NTRIPClient(args.host, args.port, args.mountpoint, 
                        args.username, args.password)
    
    # Connect
    if not client.connect():
        print("[ERROR] Failed to connect to NTRIP caster")
        return 1
    
    # Create scanner
    scanner = RTCMScanner(verbose=args.verbose)
    scanner.stats['start_time'] = time.time()
    
    # Receive and scan data
    print("[SCANNER] Starting message capture...")
    start_time = time.time()
    
    while time.time() - start_time < args.duration:
        data = client.receive_data(timeout=0.5)
        
        if data:
            scanner.stats['total_bytes'] += len(data)
            scanner.message_buffer += data
            
            # Extract and process messages
            messages = scanner.find_rtcm3_messages(scanner.message_buffer)
            for msg in messages:
                scanner.process_message(msg)
            
            # Keep unprocessed data in buffer
            if messages:
                last_msg_end = 0
                for msg in messages:
                    idx = scanner.message_buffer.find(msg)
                    if idx >= 0:
                        last_msg_end = idx + len(msg)
                scanner.message_buffer = scanner.message_buffer[last_msg_end:]
    
    print(f"[SCANNER] Capture complete after {time.time() - start_time:.1f} seconds")
    
    # Close connection
    client.close()
    
    # Print summary
    scanner.print_summary()
    
    return 0


if __name__ == '__main__':
    sys.exit(main())
