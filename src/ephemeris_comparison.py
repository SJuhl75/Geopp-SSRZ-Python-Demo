#!/usr/bin/env python3
"""
Ephemeris Comparison Tool
Compares streamed ephemeris data (ZSS-EPH-DE) with RINEX navigation file data.

Usage:
    python3 ephemeris_comparison.py [--duration SECONDS] [--rinex FILE]
"""

import socket
import struct
import sys
import time
import argparse
from datetime import datetime, timedelta
from collections import defaultdict

def parse_rinex_ephemeris(rinex_file):
    """Parse RINEX 3.05 navigation file and extract ephemeris data."""
    ephemeris_data = defaultdict(dict)  # {constellation: {sat_id: {data}}}
    
    constellation_map = {
        'G': 'GPS',
        'R': 'GLONASS',
        'E': 'Galileo',
        'C': 'BeiDou',
        'J': 'QZSS',
        'S': 'SBAS',
        'I': 'IRNSS'
    }
    
    try:
        with open(rinex_file, 'r') as f:
            in_header = True
            
            for line in f:
                # Skip header
                if 'END OF HEADER' in line:
                    in_header = False
                    continue
                
                if in_header:
                    continue
                
                # Parse ephemeris lines (Rinex 3.05 format)
                if len(line) < 3:
                    continue
                
                sys_char = line[0]
                constellation = constellation_map.get(sys_char, 'Unknown')
                
                if sys_char not in constellation_map:
                    continue
                
                try:
                    sat_id = int(line[1:3])
                    year = int(line[4:8])
                    month = int(line[9:11])
                    day = int(line[12:14])
                    hour = int(line[15:17])
                    minute = int(line[18:20])
                    second = int(line[21:23])
                    
                    # Parse clock corrections and first line of ephemeris
                    af0 = float(line[23:42])
                    af1 = float(line[42:61])
                    af2 = float(line[61:80])
                    
                    epoch_str = f"{year:04d}-{month:02d}-{day:02d} {hour:02d}:{minute:02d}:{second:02d}"
                    
                    key = f"{sys_char}{sat_id:02d}"
                    
                    if key not in ephemeris_data[constellation]:
                        ephemeris_data[constellation][key] = []
                    
                    ephemeris_data[constellation][key].append({
                        'sat_id': sat_id,
                        'epoch': epoch_str,
                        'af0': af0,
                        'af1': af1,
                        'af2': af2,
                        'timestamp': datetime(year, month, day, hour, minute, second)
                    })
                    
                except (ValueError, IndexError):
                    continue
    
    except FileNotFoundError:
        print(f"Error: RINEX file not found: {rinex_file}")
        return ephemeris_data
    
    return ephemeris_data


def decode_message_header(data):
    """Decode RTCM3 message header and extract message type."""
    if len(data) < 3:
        return None, None
    
    # Frame preamble check
    if data[0] != 0xD3:
        return None, None
    
    try:
        # Extract frame length from bytes 1-2
        length_bits = ((data[1] & 0x03) << 8) | data[2]
        
        # Validate frame length
        if length_bits < 7 or length_bits > 1023:
            return None, None
        
        # Extract message type from payload (first 12 bits)
        payload = data[3:3+length_bits]
        
        if len(payload) < 2:
            return None, None
        
        msg_type = ((payload[0] << 4) | (payload[1] >> 4)) & 0xFFF
        
        return msg_type, length_bits
    
    except (IndexError, struct.error):
        return None, None


def extract_sat_id(payload):
    """Extract satellite ID (6 bits at position 12-17 in payload)."""
    if len(payload) < 3:
        return None
    
    try:
        sat_id = ((payload[1] & 0x0F) << 2) | ((payload[2] >> 6) & 0x03)
        return sat_id
    except (IndexError, TypeError):
        return None


def extract_epoch_time(payload, msg_type):
    """Extract epoch time from ephemeris message."""
    try:
        if msg_type == 1019:  # GPS
            # GPS: GNSS epoch time in seconds (17 bits at payload bits 18-34)
            tow = ((payload[2] & 0x3F) << 11) | (payload[3] << 3) | ((payload[4] >> 5) & 0x07)
            return f"GPS TOW: {tow}s"
        
        elif msg_type == 1020:  # GLONASS
            # GLONASS epoch time (similar structure)
            return "GLONASS Time"
        
        elif msg_type == 1042:  # BeiDou
            # BeiDou SOW
            return "BeiDou SOW"
        
        elif msg_type == 1045 or msg_type == 1046:  # Galileo
            # Galileo GAL week number
            return "Galileo Time"
        
        return "Unknown"
    except:
        return "Error"


def find_rtcm3_frames(data):
    """Find all valid RTCM3 frames in binary data."""
    frames = []
    i = 0
    
    while i < len(data) - 6:
        # Look for preamble
        if data[i] == 0xD3:
            # Try to decode header
            msg_type, length = decode_message_header(data[i:])
            
            if msg_type is not None and length is not None:
                frame_size = 3 + length + 3  # header + payload + CRC
                
                if i + frame_size <= len(data):
                    frames.append({
                        'pos': i,
                        'msg_type': msg_type,
                        'length': length,
                        'data': data[i:i+frame_size],
                        'payload': data[i+3:i+3+length]
                    })
                    i += frame_size
                else:
                    i += 1
            else:
                i += 1
        else:
            i += 1
    
    return frames


def collect_stream_ephemeris(host, port, duration=60, username=None, password=None):
    """Connect to NTRIP stream and collect ephemeris data."""
    ephemeris_data = defaultdict(dict)
    
    constellation_names = {
        1019: 'GPS',
        1020: 'GLONASS',
        1042: 'BeiDou',
        1045: 'Galileo I/NAV',
        1046: 'Galileo F/NAV'
    }
    
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(5)
        
        print(f"[*] Connecting to {host}:{port}...")
        sock.connect((host, port))
        
        # Send NTRIP request
        request = "GET / HTTP/1.0\r\n"
        request += f"Host: {host}:{port}\r\n"
        request += "Connection: close\r\n"
        
        if username and password:
            import base64
            auth = base64.b64encode(f"{username}:{password}".encode()).decode()
            request += f"Authorization: Basic {auth}\r\n"
        
        request += "\r\n"
        
        sock.sendall(request.encode())
        
        # Skip HTTP response headers
        response = b""
        header_done = False
        
        while not header_done:
            try:
                chunk = sock.recv(4096)
                if not chunk:
                    break
                response += chunk
                
                if b'\r\n\r\n' in response:
                    header_done = True
            except socket.timeout:
                break
        
        # Collect ephemeris data
        start_time = time.time()
        buffer = b""
        ephemeris_count = {msg_type: 0 for msg_type in constellation_names}
        sat_ids = {msg_type: set() for msg_type in constellation_names}
        
        print(f"[*] Collecting ephemeris for {duration} seconds...")
        
        while time.time() - start_time < duration:
            try:
                chunk = sock.recv(4096)
                if not chunk:
                    break
                
                buffer += chunk
                
                # Find frames
                frames = find_rtcm3_frames(buffer)
                
                for frame in frames:
                    msg_type = frame['msg_type']
                    
                    if msg_type in constellation_names:
                        sat_id = extract_sat_id(frame['payload'])
                        
                        if sat_id is not None:
                            constellation = constellation_names[msg_type]
                            ephemeris_count[msg_type] += 1
                            sat_ids[msg_type].add(sat_id)
                            
                            key = f"{sat_id:02d}"
                            if key not in ephemeris_data[constellation]:
                                ephemeris_data[constellation][key] = []
                            
                            ephemeris_data[constellation][key].append({
                                'sat_id': sat_id,
                                'msg_type': msg_type
                            })
                
                # Clear processed frames
                if frames:
                    last_pos = frames[-1]['pos'] + 3 + frames[-1]['length'] + 3
                    buffer = buffer[last_pos:]
            
            except socket.timeout:
                continue
            except Exception as e:
                print(f"[!] Error: {e}")
                break
        
        sock.close()
        
        return ephemeris_data, ephemeris_count, sat_ids
    
    except Exception as e:
        print(f"[!] Connection error: {e}")
        return defaultdict(dict), {}, {}


def compare_ephemeris(stream_data, stream_count, stream_sats, rinex_data):
    """Compare streamed ephemeris with RINEX data."""
    
    print("\n" + "="*70)
    print("EPHEMERIS DATA COMPARISON: ZSS-EPH-DE Stream vs RINEX File")
    print("="*70)
    
    constellations = {
        1019: 'GPS',
        1020: 'GLONASS',
        1042: 'BeiDou',
        1045: 'Galileo I/NAV',
        1046: 'Galileo F/NAV'
    }
    
    for msg_type, const_name in constellations.items():
        print(f"\n{const_name} ({msg_type}):")
        print("-" * 70)
        
        stream_count_val = stream_count.get(msg_type, 0)
        stream_sat_set = stream_sats.get(msg_type, set())
        
        # Determine constellation base name
        if const_name.startswith('Galileo'):
            base_const = 'Galileo'
        else:
            base_const = const_name
        
        rinex_sats = set()
        for constellation, sats in rinex_data.items():
            if base_const in constellation or base_const.upper() in constellation:
                rinex_sats.update(int(k.split('G')[1] if 'G' in k else k.split('C')[1] if 'C' in k else k.split('R')[1] if 'R' in k else k.split('E')[1] if 'E' in k else 0) for k in sats.keys())
        
        print(f"Stream Messages:        {stream_count_val}")
        print(f"Stream Satellites:      {len(stream_sat_set)} unique")
        print(f"RINEX Satellites:       {len(rinex_sats)} unique")
        
        if stream_sat_set and rinex_sats:
            common = stream_sat_set & rinex_sats
            only_stream = stream_sat_set - rinex_sats
            only_rinex = rinex_sats - stream_sat_set
            
            print(f"\nIntersection:           {len(common)} satellites")
            print(f"Only in stream:         {sorted(only_stream)}")
            print(f"Only in RINEX:          {sorted(only_rinex)}")
            
            if stream_sat_set:
                coverage = len(common) / len(stream_sat_set) * 100 if stream_sat_set else 0
                print(f"Match rate:             {coverage:.1f}%")
        
        elif stream_sat_set:
            print(f"Note: Stream has data but no RINEX data for comparison")
        
        else:
            print(f"Note: No stream data available for comparison")


def print_summary(rinex_path):
    """Print summary of RINEX file."""
    print("\n" + "="*70)
    print(f"RINEX FILE ANALYSIS: {rinex_path}")
    print("="*70)
    
    rinex_data = parse_rinex_ephemeris(rinex_path)
    
    for constellation in sorted(rinex_data.keys()):
        sats = rinex_data[constellation]
        sat_ids = sorted([int(k.split('G')[1] if 'G' in k else k.split('C')[1] if 'C' in k else k.split('R')[1] if 'R' in k else k.split('E')[1] if 'E' in k else 0) for k in sats.keys()])
        
        print(f"\n{constellation}:")
        print(f"  Satellites: {sat_ids}")
        print(f"  Total:      {len(sat_ids)} unique")
        
        if sats:
            first_sat = list(sats.keys())[0]
            if sats[first_sat]:
                epoch = sats[first_sat][0]['epoch']
                print(f"  Epoch:      {epoch}")


def main():
    parser = argparse.ArgumentParser(
        description='Compare streamed ephemeris data with RINEX navigation file'
    )
    parser.add_argument('--host', default='mgex.igs-ip.net',
                       help='NTRIP server host')
    parser.add_argument('--port', type=int, default=2101,
                       help='NTRIP server port')
    parser.add_argument('--stream', default='ZSS-EPH-DE',
                       help='NTRIP stream name')
    parser.add_argument('--duration', type=int, default=60,
                       help='Collection duration in seconds')
    parser.add_argument('--rinex', default='/home/stefan/DEV/Geopp-SSRZ-Python-Demo/test_data/brdc_last.rnx',
                       help='Path to RINEX navigation file')
    parser.add_argument('--input-file', default='',
                       help='Input RTCM3 binary file (for offline analysis)')
    parser.add_argument('--user', default='', help='NTRIP username')
    parser.add_argument('--password', default='', help='NTRIP password')
    parser.add_argument('--offline-only', action='store_true',
                       help='Only analyze RINEX file (skip stream connection)')
    
    args = parser.parse_args()
    
    # Parse RINEX file first
    print(f"[*] Parsing RINEX file: {args.rinex}")
    rinex_data = parse_rinex_ephemeris(args.rinex)
    print_summary(args.rinex)
    
    # Collect stream data
    if args.offline_only:
        print(f"\n[*] Offline mode - skipping stream connection")
        stream_data = defaultdict(dict)
        stream_count = {1019: 0, 1020: 0, 1042: 0, 1045: 0, 1046: 0}
        stream_sats = {1019: set(), 1020: set(), 1042: set(), 1045: set(), 1046: set()}
    else:
        print(f"\n[*] Connecting to ZSS-EPH-DE stream...")
        stream_data, stream_count, stream_sats = collect_stream_ephemeris(
            args.host,
            args.port,
            args.duration,
            args.user if args.user else None,
            args.password if args.password else None
        )
    
    # Compare
    compare_ephemeris(stream_data, stream_count, stream_sats, rinex_data)
    
    print("\n" + "="*70)
    print("Comparison Complete")
    print("="*70)


if __name__ == '__main__':
    main()
