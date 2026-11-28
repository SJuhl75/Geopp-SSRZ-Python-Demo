#!/usr/bin/env python3
"""
Extract and list PRNs from ephemeris NTRIP streams
Connects to ZSS-EPH-DE and shows which satellites are being broadcast
"""

import sys
import socket
import struct
from collections import defaultdict
import time

def parse_rtcm_header(data, pos):
    """Parse RTCM message header and return message details"""
    if pos + 6 > len(data):
        return None, None, None, None
    
    if data[pos] != 0xD3:
        return None, None, None, None
    
    reserved_and_len = struct.unpack('>H', data[pos+1:pos+3])[0]
    msg_length = (reserved_and_len & 0x3FF)
    
    if pos + 3 + msg_length + 3 > len(data):
        return None, None, None, None
    
    msg_data = data[pos+3:pos+3+msg_length]
    if len(msg_data) < 2:
        return None, None, None, None
    
    msg_type_bits = (msg_data[0] << 4) | ((msg_data[1] >> 4) & 0x0F)
    msg_type = msg_type_bits & 0xFFF
    
    crc_bytes = data[pos+3+msg_length:pos+3+msg_length+3]
    if len(crc_bytes) < 3:
        return None, None, None, None
    
    crc_value = struct.unpack('>I', b'\x00' + crc_bytes)[0]
    
    return msg_type, msg_length, crc_value, msg_data

def extract_prn(msg_type, msg_data):
    """Extract PRN from ephemeris message data"""
    if len(msg_data) < 4:
        return None
    
    try:
        # Message type is 12 bits (bits 0-11)
        # PRN field starts at bit 12, varies by message type
        
        if msg_type == 1019:  # GPS Ephemeris
            # GPS PRN: bits 12-17 (6 bits)
            prn = ((msg_data[1] & 0x0F) << 2) | ((msg_data[2] >> 6) & 0x03)
            return prn if 1 <= prn <= 32 else None
        
        elif msg_type == 1020:  # GLONASS Ephemeris
            # GLONASS PRN: bits 12-16 (5 bits)
            prn = ((msg_data[1] & 0x0F) << 1) | ((msg_data[2] >> 7) & 0x01)
            return prn if 1 <= prn <= 27 else None
        
        elif msg_type == 1042:  # BeiDou Ephemeris
            # BeiDou PRN: bits 12-17 (6 bits)
            prn = ((msg_data[1] & 0x0F) << 2) | ((msg_data[2] >> 6) & 0x03)
            return prn if 1 <= prn <= 63 else None
        
        elif msg_type in [1045, 1046]:  # Galileo Ephemeris
            # Galileo PRN: bits 12-17 (6 bits)
            prn = ((msg_data[1] & 0x0F) << 2) | ((msg_data[2] >> 6) & 0x03)
            return prn if 1 <= prn <= 36 else None
        
        elif msg_type == 1044:  # QZSS Ephemeris
            # QZSS PRN: bits 12-17 (6 bits)
            prn = ((msg_data[1] & 0x0F) << 2) | ((msg_data[2] >> 6) & 0x03)
            return prn if 1 <= prn <= 10 else None
    
    except Exception:
        pass
    
    return None

def extract_ephemeris_prns(host, port, mountpoint, duration=60):
    """
    Connect to ephemeris stream and extract PRNs from broadcast
    """
    print(f"[EPHEMERIS-PRN] Connecting to {host}:{port}/{mountpoint}")
    print(f"[EPHEMERIS-PRN] Capturing for {duration} seconds...\n")
    
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.connect((host, port))
    
    # NTRIP request
    request = f"GET /{mountpoint} HTTP/1.0\r\nUser-Agent: NTRIP PRN Extractor\r\n\r\n"
    sock.sendall(request.encode())
    
    # Skip HTTP response
    response = b''
    while b'\r\n\r\n' not in response:
        chunk = sock.recv(4096)
        if not chunk:
            print("[ERROR] Connection closed during handshake")
            return
        response += chunk
    
    print("[NTRIP] Connected successfully\n")
    
    prn_by_type = defaultdict(set)
    msg_count_by_type = defaultdict(int)
    start_time = time.time()
    buffer = b''
    
    try:
        while time.time() - start_time < duration:
            sock.settimeout(5)
            try:
                data = sock.recv(4096)
                if not data:
                    break
            except socket.timeout:
                break
            
            buffer += data
            
            # Parse RTCM messages
            pos = 0
            while pos < len(buffer):
                if buffer[pos] != 0xD3:
                    pos += 1
                    continue
                
                msg_type, msg_len, crc, msg_data = parse_rtcm_header(buffer, pos)
                if msg_type is None:
                    pos += 1
                    continue
                
                # Extract PRN from ephemeris messages
                if msg_type in [1019, 1020, 1042, 1045, 1046, 1044]:
                    msg_count_by_type[msg_type] += 1
                    prn = extract_prn(msg_type, msg_data)
                    if prn is not None:
                        prn_by_type[msg_type].add(prn)
                
                pos += 3 + msg_len + 3
            
            buffer = buffer[pos:]
    
    except KeyboardInterrupt:
        print("\n[EPHEMERIS-PRN] Interrupted by user")
    except Exception as e:
        print(f"[ERROR] {e}")
    finally:
        sock.close()
    
    # Print results
    duration_actual = time.time() - start_time
    
    print("="*80)
    print("EPHEMERIS PRN EXTRACTION RESULTS")
    print("="*80)
    print(f"\nCapture duration: {duration_actual:.1f}s")
    
    eph_types = {
        1019: ("GPS", 32),
        1020: ("GLONASS", 27),
        1042: ("BeiDou", 63),
        1045: ("Galileo F/NAV", 36),
        1046: ("Galileo I/NAV", 36),
        1044: ("QZSS", 10),
    }
    
    print("\n" + "-"*80)
    print(f"{'GNSS':<20} {'Messages':<12} {'Unique PRNs':<20} {'PRN List':<50}")
    print("-"*80)
    
    for msg_type, (name, max_prn) in eph_types.items():
        count = msg_count_by_type.get(msg_type, 0)
        prns = sorted(prn_by_type.get(msg_type, set()))
        
        if count > 0:
            prn_str = ", ".join(str(p) for p in prns[:15])
            if len(prns) > 15:
                prn_str += f" ... ({len(prns)} total)"
            print(f"{name:<20} {count:<12} {len(prns):<20} {prn_str:<50}")
    
    print("\n" + "="*80)
    print("SUMMARY")
    print("="*80)
    
    total_msgs = sum(msg_count_by_type.values())
    total_unique_prns = sum(len(prns) for prns in prn_by_type.values())
    
    print(f"\nTotal ephemeris messages: {total_msgs}")
    print(f"Total unique PRNs broadcast: {total_unique_prns}")
    
    print("\nBy constellation:")
    for msg_type, (name, _) in eph_types.items():
        prns = sorted(prn_by_type.get(msg_type, set()))
        if prns:
            print(f"\n{name}:")
            # Print in columns
            cols = 8
            for i in range(0, len(prns), cols):
                prn_chunk = prns[i:i+cols]
                print(f"  PRNs: {', '.join(str(p) for p in prn_chunk)}")
    
    print("\n" + "="*80)

if __name__ == '__main__':
    duration = int(sys.argv[1]) if len(sys.argv) > 1 else 60
    mountpoint = sys.argv[2] if len(sys.argv) > 2 else 'ZSS-EPH-DE'
    
    try:
        extract_ephemeris_prns(
            host='caster.gepos.sapos.de',
            port=2101,
            mountpoint=mountpoint,
            duration=duration
        )
    except Exception as e:
        print(f"[ERROR] Failed: {e}")
        sys.exit(1)
