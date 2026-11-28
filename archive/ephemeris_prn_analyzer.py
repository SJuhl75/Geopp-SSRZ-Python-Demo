#!/usr/bin/env python3
"""
Ephemeris PRN (Pseudo-Random Number/Satellite ID) Analyzer
Decodes RTCM3 ephemeris messages (MT1019, MT1020, MT1042, MT1045, MT1046)
to extract satellite IDs and analyze constellation coverage from ZSS-EPH-DE stream.
"""

import socket
import sys
import time
import struct
from collections import defaultdict


class EphemerisDecoder:
    """Decode RTCM3 ephemeris messages and extract satellite information"""
    
    # Constellation info
    CONSTELLATIONS = {
        1019: {'name': 'GPS', 'min_prn': 1, 'max_prn': 32},
        1020: {'name': 'GLONASS', 'min_prn': 1, 'max_prn': 24},
        1042: {'name': 'BeiDou', 'min_prn': 1, 'max_prn': 63},
        1045: {'name': 'Galileo (I/NAV)', 'min_prn': 1, 'max_prn': 36},
        1046: {'name': 'Galileo (F/NAV)', 'min_prn': 1, 'max_prn': 36},
    }
    
    def __init__(self, verbose=False):
        self.verbose = verbose
        self.ephemeris_data = {
            1019: defaultdict(dict),  # GPS
            1020: defaultdict(dict),  # GLONASS
            1042: defaultdict(dict),  # BeiDou
            1045: defaultdict(dict),  # Galileo I/NAV
            1046: defaultdict(dict),  # Galileo F/NAV
        }
        self.stats = {
            'total_messages': 0,
            'by_type': defaultdict(int),
            'by_prn': defaultdict(lambda: defaultdict(int)),
            'unique_sats': defaultdict(set),
            'frame_sizes': [],
        }
    
    def parse_mt1019(self, payload):
        """Parse GPS Ephemeris (MT1019)
        
        Structure:
        - Message type: 12 bits = 1019
        - Satellite ID: 6 bits (1-32) at bits 12-17
        """
        try:
            if len(payload) < 3:
                return None
            
            # Extract satellite ID from bits 12-17 of payload
            # Byte 1 bits 4-7, Byte 2 bits 0-1
            sat_id = ((payload[1] & 0x0F) << 2) | ((payload[2] >> 6) & 0x03)
            
            if sat_id < 1 or sat_id > 32:
                return None
            
            return {
                'type': 1019,
                'sat_id': sat_id,
                'constellation': 'GPS',
                'payload_size': len(payload),
            }
        except:
            return None
    
    def parse_mt1020(self, payload):
        """Parse GLONASS Ephemeris (MT1020)
        
        Structure:
        - Message type: 12 bits = 1020
        - Satellite ID: 6 bits (1-24) at bits 12-17
        """
        try:
            if len(payload) < 3:
                return None
            
            # Extract satellite ID (same position as MT1019)
            sat_id = ((payload[1] & 0x0F) << 2) | ((payload[2] >> 6) & 0x03)
            
            if sat_id < 1 or sat_id > 24:
                return None
            
            return {
                'type': 1020,
                'sat_id': sat_id,
                'constellation': 'GLONASS',
                'payload_size': len(payload),
            }
        except:
            return None
    
    def parse_mt1042(self, payload):
        """Parse BeiDou Ephemeris (MT1042)
        
        Structure:
        - Message type: 12 bits = 1042
        - Satellite ID: 6 bits (1-63) at bits 12-17
        """
        try:
            if len(payload) < 3:
                return None
            
            # Extract satellite ID
            sat_id = ((payload[1] & 0x0F) << 2) | ((payload[2] >> 6) & 0x03)
            
            if sat_id < 1 or sat_id > 63:
                return None
            
            return {
                'type': 1042,
                'sat_id': sat_id,
                'constellation': 'BeiDou',
                'payload_size': len(payload),
            }
        except:
            return None
    
    def parse_mt1045(self, payload):
        """Parse Galileo I/NAV Ephemeris (MT1045)
        
        Structure:
        - Message type: 12 bits = 1045
        - Satellite ID: 6 bits (1-36) at bits 12-17
        """
        try:
            if len(payload) < 3:
                return None
            
            # Extract satellite ID
            sat_id = ((payload[1] & 0x0F) << 2) | ((payload[2] >> 6) & 0x03)
            
            if sat_id < 1 or sat_id > 36:
                return None
            
            return {
                'type': 1045,
                'sat_id': sat_id,
                'constellation': 'Galileo (I/NAV)',
                'payload_size': len(payload),
            }
        except:
            return None
    
    def parse_mt1046(self, payload):
        """Parse Galileo F/NAV Ephemeris (MT1046)
        
        Structure:
        - Message type: 12 bits = 1046
        - Satellite ID: 6 bits (1-36) at bits 12-17
        """
        try:
            if len(payload) < 3:
                return None
            
            # Extract satellite ID
            sat_id = ((payload[1] & 0x0F) << 2) | ((payload[2] >> 6) & 0x03)
            
            if sat_id < 1 or sat_id > 36:
                return None
            
            return {
                'type': 1046,
                'sat_id': sat_id,
                'constellation': 'Galileo (F/NAV)',
                'payload_size': len(payload),
            }
        except:
            return None
    
    def process_frame(self, frame):
        """Extract and process ephemeris message from RTCM3 frame"""
        if len(frame) < 9 or frame[0] != 0xD3:
            return False
        
        try:
            # Extract RTCM3 header
            length = ((frame[1] & 0x3F) << 8) | frame[2]
            
            if length + 6 != len(frame):
                return False
            
            # Extract payload
            payload = frame[3:3 + length]
            if len(payload) < 2:
                return False
            
            # Extract message type
            msg_type = ((payload[0] << 4) | (payload[1] >> 4)) & 0xFFF
            
            # Parse based on message type
            result = None
            if msg_type == 1019:
                result = self.parse_mt1019(payload)
            elif msg_type == 1020:
                result = self.parse_mt1020(payload)
            elif msg_type == 1042:
                result = self.parse_mt1042(payload)
            elif msg_type == 1045:
                result = self.parse_mt1045(payload)
            elif msg_type == 1046:
                result = self.parse_mt1046(payload)
            
            if result is None:
                return False
            
            # Update statistics
            self.stats['total_messages'] += 1
            self.stats['by_type'][msg_type] += 1
            self.stats['by_prn'][msg_type][result['sat_id']] += 1
            self.stats['unique_sats'][msg_type].add(result['sat_id'])
            self.stats['frame_sizes'].append(len(frame))
            
            # Store ephemeris data
            self.ephemeris_data[msg_type][result['sat_id']][time.time()] = result
            
            return True
        except:
            return False
    
    def find_rtcm3_frames(self, data):
        """Find RTCM3 frames in binary stream"""
        frames = []
        pos = 0
        
        while pos < len(data) - 5:
            if data[pos] == 0xD3:
                try:
                    length = ((data[pos+1] & 0x3F) << 8) | data[pos+2]
                    frame_size = length + 6
                    
                    if 6 <= frame_size <= 1500 and pos + frame_size <= len(data):
                        frames.append(data[pos:pos + frame_size])
                        pos += frame_size
                    else:
                        pos += 1
                except:
                    pos += 1
            else:
                pos += 1
        
        return frames
    
    def print_summary(self):
        """Print comprehensive analysis summary"""
        print("\n" + "="*90)
        print("EPHEMERIS PRN ANALYSIS - ZSS-EPH-DE STREAM")
        print("="*90)
        
        print(f"\nTotal ephemeris messages processed: {self.stats['total_messages']}")
        
        # Summary by constellation
        print(f"\n{'Message Type':<8} {'Constellation':<20} {'Messages':<10} {'Unique PRNs':<12} {'Coverage %':<12}")
        print("-"*90)
        
        for msg_type in sorted(self.stats['by_type'].keys()):
            constellation_info = self.CONSTELLATIONS.get(msg_type, {})
            constellation_name = constellation_info.get('name', 'Unknown')
            max_prn = constellation_info.get('max_prn', 0)
            
            count = self.stats['by_type'][msg_type]
            unique_count = len(self.stats['unique_sats'][msg_type])
            coverage = 100 * unique_count / max_prn if max_prn > 0 else 0
            
            print(f"MT{msg_type:<6} {constellation_name:<20} {count:<10} {unique_count:<12} {coverage:>10.1f}%")
        
        # Detailed PRN coverage for each constellation
        print(f"\n{'='*90}")
        print("DETAILED PRN COVERAGE BY CONSTELLATION")
        print(f"{'='*90}")
        
        for msg_type in sorted(self.CONSTELLATIONS.keys()):
            if msg_type not in self.stats['by_type']:
                continue
            
            constellation_info = self.CONSTELLATIONS[msg_type]
            constellation_name = constellation_info['name']
            min_prn = constellation_info['min_prn']
            max_prn = constellation_info['max_prn']
            
            print(f"\n{constellation_name} (MT{msg_type})")
            print("-" * 90)
            
            unique_prns = sorted(self.stats['unique_sats'][msg_type])
            prn_counts = self.stats['by_prn'][msg_type]
            
            # Coverage visualization
            print(f"Coverage range: PRN {min_prn}-{max_prn}")
            print(f"Unique PRNs received: {len(unique_prns)}/{max_prn - min_prn + 1}")
            
            # Show PRN distribution
            print(f"\nPRN Distribution:")
            for prn in unique_prns:
                count = prn_counts.get(prn, 0)
                bar_length = min(40, count // 2)
                bar = "█" * bar_length
                print(f"  PRN {prn:3d}: {count:4d} messages {bar}")
            
            # Missing PRNs
            all_prns = set(range(min_prn, max_prn + 1))
            missing = all_prns - self.stats['unique_sats'][msg_type]
            if missing:
                missing_list = sorted(missing)
                if len(missing_list) <= 10:
                    print(f"\nMissing PRNs: {missing_list}")
                else:
                    print(f"\nMissing PRNs: {missing_list[:5]}...{missing_list[-5:]} ({len(missing_list)} total)")
            else:
                print(f"\n✓ Complete constellation coverage - All {max_prn} satellites present")
        
        # Statistics
        if self.stats['frame_sizes']:
            print(f"\n{'='*90}")
            print("MESSAGE SIZE STATISTICS")
            print(f"{'='*90}")
            print(f"Min frame size: {min(self.stats['frame_sizes'])} bytes")
            print(f"Max frame size: {max(self.stats['frame_sizes'])} bytes")
            print(f"Average frame size: {sum(self.stats['frame_sizes'])/len(self.stats['frame_sizes']):.1f} bytes")
            print(f"Total bytes (all frames): {sum(self.stats['frame_sizes'])} bytes")
        
        print(f"\n{'='*90}")


class NTRIPClient:
    """Simple NTRIP client"""
    
    def __init__(self, host, port, mountpoint, timeout=30):
        self.host = host
        self.port = port
        self.mountpoint = mountpoint
        self.timeout = timeout
        self.socket = None
        self.connected = False
    
    def connect(self):
        """Connect to NTRIP caster"""
        try:
            print(f"[NTRIP] Connecting to {self.host}:{self.port}/{self.mountpoint}...")
            self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.socket.settimeout(self.timeout)
            self.socket.connect((self.host, self.port))
            
            # Send NTRIP request
            request = f"GET /{self.mountpoint} HTTP/1.0\r\nUser-Agent: EphemerisAnalyzer/1.0\r\n\r\n"
            self.socket.sendall(request.encode())
            
            # Skip HTTP headers
            response = b""
            while b"\r\n\r\n" not in response:
                chunk = self.socket.recv(4096)
                if not chunk:
                    raise ConnectionError("Connection closed while reading headers")
                response += chunk
            
            self.connected = True
            print(f"[NTRIP] ✓ Connected")
            return True
        except Exception as e:
            print(f"[NTRIP] ✗ Connection failed: {e}")
            return False
    
    def read_data(self, size=4096):
        """Read data from stream"""
        if not self.connected:
            return None
        try:
            return self.socket.recv(size)
        except:
            return None
    
    def close(self):
        """Close connection"""
        if self.socket:
            self.socket.close()
            self.connected = False


def main():
    import argparse
    
    parser = argparse.ArgumentParser(description='Ephemeris PRN Analyzer')
    parser.add_argument('--duration', type=int, default=60, help='Duration in seconds')
    parser.add_argument('--verbose', action='store_true', help='Verbose output')
    parser.add_argument('--host', default='caster.gepos.sapos.de', help='NTRIP host')
    parser.add_argument('--port', type=int, default=2101, help='NTRIP port')
    parser.add_argument('--mountpoint', default='ZSS-EPH-DE', help='NTRIP mountpoint')
    
    args = parser.parse_args()
    
    # Create decoder
    decoder = EphemerisDecoder(verbose=args.verbose)
    
    # Connect to NTRIP
    client = NTRIPClient(args.host, args.port, args.mountpoint)
    if not client.connect():
        sys.exit(1)
    
    print(f"[SCAN] Analyzing ephemeris messages for {args.duration} seconds...")
    
    start_time = time.time()
    buffer = b""
    
    try:
        while time.time() - start_time < args.duration:
            # Read data
            chunk = client.read_data(4096)
            if not chunk:
                break
            
            buffer += chunk
            
            # Extract frames
            frames = decoder.find_rtcm3_frames(buffer)
            
            # Process frames
            for frame in frames:
                decoder.process_frame(frame)
            
            # Keep unprocessed data
            if frames:
                last_frame_end = 0
                for frame in frames:
                    frame_end = buffer.find(frame) + len(frame)
                    last_frame_end = max(last_frame_end, frame_end)
                buffer = buffer[last_frame_end:]
    
    except KeyboardInterrupt:
        print("\n[SCAN] Interrupted by user")
    
    finally:
        client.close()
    
    # Print summary
    decoder.print_summary()


if __name__ == "__main__":
    main()
