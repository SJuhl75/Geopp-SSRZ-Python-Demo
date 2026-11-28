#!/usr/bin/env python3
"""
Analyzer for ZSS-EPH-DE NTRIP stream
Captures and analyzes RTCM message types (MT1019, MT1020, MT1042, MT1045, MT1046, MT4090, etc.)
"""

import sys
import socket
import struct
from collections import defaultdict
import time

def parse_rtcm_header(data, pos):
    """
    Parse RTCM message header.
    Returns (message_type, message_length, crc_value, raw_data) or (None, None, None, None) if invalid
    """
    if pos + 6 > len(data):
        return None, None, None, None
    
    # Byte 0: Preamble (should be 0xD3)
    if data[pos] != 0xD3:
        return None, None, None, None
    
    # Bytes 1-2: Reserved (1 bit) + Message length (10 bits)
    reserved_and_len = struct.unpack('>H', data[pos+1:pos+3])[0]
    msg_length = (reserved_and_len & 0x3FF)  # Lower 10 bits
    
    # Message type is in the first 12 bits of the message data (6 bits each from bytes 3-4)
    if pos + 3 + msg_length + 3 > len(data):
        return None, None, None, None
    
    msg_data = data[pos+3:pos+3+msg_length]
    if len(msg_data) < 2:
        return None, None, None, None
    
    # First 12 bits of message data = message type
    msg_type_bits = (msg_data[0] << 4) | ((msg_data[1] >> 4) & 0x0F)
    msg_type = msg_type_bits & 0xFFF
    
    # CRC is last 3 bytes (24 bits)
    crc_bytes = data[pos+3+msg_length:pos+3+msg_length+3]
    if len(crc_bytes) < 3:
        return None, None, None, None
    
    crc_value = struct.unpack('>I', b'\x00' + crc_bytes)[0]
    
    return msg_type, msg_length, crc_value, msg_data

def extract_prn_from_ephemeris(msg_type, msg_data):
    """
    Extract PRN/satellite number from ephemeris messages.
    Returns PRN number or None if cannot decode.
    """
    if len(msg_data) < 4:
        return None
    
    try:
        # Message type is in first 12 bits, skip it (1.5 bytes)
        # Different ephemeris types have PRN at different positions
        
        if msg_type == 1019:  # GPS Ephemeris
            # PRN is bits 12-17 (next 6 bits after message type)
            prn_bits = ((msg_data[1] & 0x0F) << 2) | ((msg_data[2] >> 6) & 0x03)
            return prn_bits
        
        elif msg_type == 1020:  # GLONASS Ephemeris
            # PRN is bits 12-16 (next 5 bits after message type)
            prn_bits = ((msg_data[1] & 0x0F) << 1) | ((msg_data[2] >> 7) & 0x01)
            return prn_bits
        
        elif msg_type == 1042:  # BeiDou Ephemeris
            # PRN is bits 12-17 (next 6 bits after message type)
            prn_bits = ((msg_data[1] & 0x0F) << 2) | ((msg_data[2] >> 6) & 0x03)
            return prn_bits
        
        elif msg_type == 1045 or msg_type == 1046:  # Galileo Ephemeris (F/NAV, I/NAV)
            # PRN is bits 12-17 (next 6 bits after message type)
            prn_bits = ((msg_data[1] & 0x0F) << 2) | ((msg_data[2] >> 6) & 0x03)
            return prn_bits
        
        elif msg_type == 1044:  # QZSS Ephemeris
            # PRN is bits 12-17 (next 6 bits after message type)
            prn_bits = ((msg_data[1] & 0x0F) << 2) | ((msg_data[2] >> 6) & 0x03)
            return prn_bits
        
    except Exception:
        return None
    
    return None

def decode_mt4090_details(msg_data):
    """
    Decode MT4090 State Space Representation (SSR) message details.
    Returns dict with epoch time, reference station, message count, etc.
    """
    if len(msg_data) < 8:
        return {}
    
    try:
        # MT4090 structure (simplified):
        # Bits 0-11: Message Type (4090)
        # Bits 12-25: Epoch Time (in GNSS time scale)
        # Bits 26-31: Message Type Extension
        # Bits 32-38: Reference Station ID
        # Bits 39-44: Number of satellites
        
        # Extract epoch time (14 bits starting at bit 12)
        epoch_bits = ((msg_data[1] & 0x0F) << 10) | (msg_data[2] << 2) | ((msg_data[3] >> 6) & 0x03)
        
        # Extract reference station (7 bits)
        ref_station = ((msg_data[3] >> 1) & 0x1F) | ((msg_data[4] & 0x03) << 5)
        
        return {
            'epoch': epoch_bits,
            'ref_station': ref_station,
            'size_bytes': len(msg_data)
        }
    except Exception:
        return {}

def decode_mt2836_details(msg_data):
    """
    Decode MT2836 message details.
    MT2836 is part of SSRZ proprietary messages.
    """
    if len(msg_data) < 6:
        return {}
    
    try:
        # MT2836 is typically gridpoint-related or auxiliary data
        # Extract basic fields
        msg_type = ((msg_data[0] << 4) | (msg_data[1] >> 4)) & 0xFFF
        
        return {
            'type': msg_type,
            'size_bytes': len(msg_data),
            'desc': 'SSRZ Proprietary Message (Gridpoint/Auxiliary Data)'
        }
    except Exception:
        return {}

def decode_mt3268_details(msg_data):
    """
    Decode MT3268 message details.
    MT3268 is part of SSRZ proprietary messages.
    """
    if len(msg_data) < 6:
        return {}
    
    try:
        msg_type = ((msg_data[0] << 4) | (msg_data[1] >> 4)) & 0xFFF
        
        return {
            'type': msg_type,
            'size_bytes': len(msg_data),
            'desc': 'SSRZ Proprietary Message (Advanced Corrections/Metadata)'
        }
    except Exception:
        return {}

def analyze_stream(host, port, mountpoint, duration=30, max_messages=1000):
    """
    Connect to NTRIP stream and analyze message types
    """
    print(f"[ANALYZER] Connecting to {host}:{port}/{mountpoint}")
    print(f"[ANALYZER] Capturing for {duration} seconds (max {max_messages} messages)...\n")
    
    # NTRIP connection
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.connect((host, port))
    
    # Send NTRIP request
    request = f"GET /{mountpoint} HTTP/1.0\r\nUser-Agent: NTRIP Analyzer\r\n\r\n"
    sock.sendall(request.encode())
    
    # Receive and skip HTTP response
    response = b''
    while b'\r\n\r\n' not in response:
        chunk = sock.recv(4096)
        if not chunk:
            print("[ERROR] Connection closed during handshake")
            return
        response += chunk
    
    print("[NTRIP] Connected successfully")
    print("[NTRIP] Analyzing RTCM message types...\n")
    
    msg_stats = defaultdict(int)
    msg_details = defaultdict(list)
    prn_by_type = defaultdict(set)  # Track PRNs per message type
    special_msgs = defaultdict(list)  # MT2836, MT3268, MT4090 details
    total_bytes = 0
    preamble_count = 0
    start_time = time.time()
    msg_count = 0
    
    # Message type names
    msg_names = {
        1001: "GPS RTK Float",
        1002: "GPS RTK Fixed",
        1003: "GPS Extended RTK Float",
        1004: "GPS Extended RTK Fixed",
        1005: "Station Position (ARP)",
        1006: "Station Position (ARP) with height",
        1007: "Antenna Description",
        1008: "Antenna Description and Serial",
        1009: "GLONASS RTK Float",
        1010: "GLONASS RTK Fixed",
        1011: "GLONASS Extended RTK Float",
        1012: "GLONASS Extended RTK Fixed",
        1013: "System Parameter Message",
        1014: "Network Auxiliary Station Data",
        1015: "GPS Ionospheric Correction Differences",
        1016: "GPS Geometric Correction Differences",
        1017: "GPS Combined Geometric/Ionospheric Correction Differences",
        1018: "GLONASS Ionospheric Correction Differences",
        1019: "GPS Ephemeris",
        1020: "GLONASS Ephemeris",
        1021: "Helmert/Similarity Transformation Parameters",
        1022: "Molden Transformation Parameters",
        1023: "Residual, Moving Mean, Discontinuity, Bias in Ellipsoidal Height",
        1024: "SSRZ Schema Information",
        1025: "Ionospheric and Tropospheric Errors",
        1026: "Ionospheric Grid Information",
        1027: "SSRZ Service Indicator",
        1029: "Unicode Text String",
        1030: "Network Auxiliary Station Data",
        1031: "Ionospheric Disturbance Indices",
        1032: "Tropospheric Correction Difference",
        1033: "DGPS Correction Data",
        1034: "GLONASS DGPS Correction Data",
        1035: "SSRZ Bias-Phase Bias Corrections",
        1042: "BeiDou Ephemeris",
        1044: "QZSS Ephemeris",
        1045: "Galileo Ephemeris (F/NAV)",
        1046: "Galileo Ephemeris (I/NAV)",
        1057: "GPS SSR Orbit Corrections",
        1058: "GPS SSR Clock Corrections",
        1059: "GPS SSR Code Bias Corrections",
        1060: "GPS SSR Combined Orbit/Clock",
        1061: "GPS SSR URA",
        1062: "GPS SSR HR Clock Correction",
        1064: "GLONASS SSR Orbit Corrections",
        1065: "GLONASS SSR Clock Corrections",
        1066: "GLONASS SSR Code Bias Corrections",
        1067: "GLONASS SSR Combined Orbit/Clock",
        1068: "GLONASS SSR URA",
        1069: "GLONASS SSR HR Clock Correction",
        1071: "GPS MSM1",
        1072: "GPS MSM2",
        1073: "GPS MSM3",
        1074: "GPS MSM4",
        1075: "GPS MSM5",
        1076: "GPS MSM6",
        1077: "GPS MSM7",
        1081: "GLONASS MSM1",
        1082: "GLONASS MSM2",
        1083: "GLONASS MSM3",
        1084: "GLONASS MSM4",
        1085: "GLONASS MSM5",
        1086: "GLONASS MSM6",
        1087: "GLONASS MSM7",
        1091: "Galileo MSM1",
        1092: "Galileo MSM2",
        1093: "Galileo MSM3",
        1094: "Galileo MSM4",
        1095: "Galileo MSM5",
        1096: "Galileo MSM6",
        1097: "Galileo MSM7",
        1101: "BeiDou MSM1",
        1102: "BeiDou MSM2",
        1103: "BeiDou MSM3",
        1104: "BeiDou MSM4",
        1105: "BeiDou MSM5",
        1106: "BeiDou MSM6",
        1107: "BeiDou MSM7",
        1111: "QZSS MSM1",
        1112: "QZSS MSM2",
        1113: "QZSS MSM3",
        1114: "QZSS MSM4",
        1115: "QZSS MSM5",
        1116: "QZSS MSM6",
        1117: "QZSS MSM7",
        1121: "BeiDou SBAS MSM1",
        1122: "BeiDou SBAS MSM2",
        1123: "BeiDou SBAS MSM3",
        1124: "BeiDou SBAS MSM4",
        1125: "BeiDou SBAS MSM5",
        1126: "BeiDou SBAS MSM6",
        1127: "BeiDou SBAS MSM7",
        2070: "RTCM SSR",
        4090: "State Space Representation (SSR)",
    }
    
    buffer = b''
    
    try:
        while True:
            if time.time() - start_time > duration or msg_count >= max_messages:
                break
            
            # Set timeout so we don't hang forever
            sock.settimeout(5)
            try:
                data = sock.recv(4096)
                if not data:
                    print("[NTRIP] Connection closed")
                    break
            except socket.timeout:
                print("[NTRIP] No data received (timeout)")
                break
            
            buffer += data
            total_bytes += len(data)
            
            # Parse RTCM messages from buffer
            pos = 0
            while pos < len(buffer):
                # Find preamble
                if buffer[pos] != 0xD3:
                    pos += 1
                    continue
                
                preamble_count += 1
                
                msg_type, msg_len, crc, msg_data = parse_rtcm_header(buffer, pos)
                if msg_type is None:
                    pos += 1
                    continue
                
                msg_name = msg_names.get(msg_type, f"Unknown MT{msg_type}")
                msg_stats[msg_type] += 1
                msg_details[msg_type].append({
                    'length': msg_len,
                    'crc': crc,
                    'timestamp': time.time() - start_time
                })
                
                # Extract PRN from ephemeris messages
                if msg_type in [1019, 1020, 1042, 1045, 1046, 1044]:
                    prn = extract_prn_from_ephemeris(msg_type, msg_data)
                    if prn is not None:
                        prn_by_type[msg_type].add(prn)
                
                # Decode special message types
                if msg_type == 4090 and msg_data:
                    details = decode_mt4090_details(msg_data)
                    special_msgs[4090].append(details)
                elif msg_type == 2836 and msg_data:
                    details = decode_mt2836_details(msg_data)
                    special_msgs[2836].append(details)
                elif msg_type == 3268 and msg_data:
                    details = decode_mt3268_details(msg_data)
                    special_msgs[3268].append(details)
                
                msg_count += 1
                
                # Move to next message
                pos += 3 + msg_len + 3
            
            # Keep only unconsumed data
            buffer = buffer[pos:]
    
    except KeyboardInterrupt:
        print("\n[ANALYZER] Interrupted by user")
    except Exception as e:
        print(f"[ERROR] {e}")
    finally:
        sock.close()
    
    # Print results
    print("\n" + "="*80)
    print("RTCM MESSAGE TYPE ANALYSIS")
    print("="*80)
    print(f"\nStream duration: {time.time() - start_time:.1f}s")
    print(f"Total bytes received: {total_bytes / 1024:.2f} KB")
    print(f"Preambles found: {preamble_count}")
    print(f"Valid messages decoded: {msg_count}")
    
    print("\n" + "-"*80)
    print(f"{'MSG Type':<10} {'Name':<45} {'Count':<8} {'Avg Size':<10}")
    print("-"*80)
    
    for msg_type in sorted(msg_stats.keys()):
        count = msg_stats[msg_type]
        details = msg_details[msg_type]
        avg_size = sum(d['length'] for d in details) / len(details) if details else 0
        name = msg_names.get(msg_type, f"Unknown")
        
        print(f"MT{msg_type:<7} {name:<45} {count:<8} {avg_size:.0f} bytes")
    
    print("\n" + "="*80)
    print("KEY FINDINGS:")
    print("="*80)
    
    # Ephemeris messages
    eph_msgs = {1019: "GPS", 1020: "GLONASS", 1042: "BeiDou", 1045: "Galileo F/NAV", 1046: "Galileo I/NAV", 1044: "QZSS"}
    eph_found = {name: count for mt, name in eph_msgs.items() if (count := msg_stats.get(mt, 0)) > 0}
    
    if eph_found:
        print("\n✓ Ephemeris messages found:")
        for mt, name in eph_msgs.items():
            count = msg_stats.get(mt, 0)
            if count > 0:
                prns = sorted(prn_by_type.get(mt, set()))
                prn_str = ", ".join(str(p) for p in prns[:20])
                if len(prns) > 20:
                    prn_str += f" ... ({len(prns)} total)"
                print(f"  - {name}: {count} messages, PRNs: {prn_str}")
    else:
        print("\n✗ No ephemeris messages (MT1019/1020/1042/1045/1046) found")
    
    # SSR messages
    ssr_mts = [1057, 1058, 1059, 1060, 1064, 1065, 1066, 1067, 2070, 4090]
    ssr_found = {msg_names.get(mt): count for mt in ssr_mts if (count := msg_stats.get(mt, 0)) > 0}
    
    if ssr_found:
        print("\n✓ SSR (State Space Representation) messages found:")
        for name, count in ssr_found.items():
            print(f"  - {name}: {count} messages")
    else:
        print("\n✗ No SSR messages found")
    
    # MSM messages
    msm_mts = [1071, 1072, 1073, 1074, 1075, 1076, 1077, 
               1081, 1082, 1083, 1084, 1085, 1086, 1087,
               1091, 1092, 1093, 1094, 1095, 1096, 1097,
               1101, 1102, 1103, 1104, 1105, 1106, 1107]
    msm_count = sum(msg_stats.get(mt, 0) for mt in msm_mts)
    
    if msm_count > 0:
        print(f"\n✓ MSM (Multiple Signal Message) messages found: {msm_count} total")
    else:
        print("\n✗ No MSM messages found")
    
    # Detailed analysis of special message types
    print("\n" + "="*80)
    print("DETAILED ANALYSIS: MT4090, MT2836, MT3268")
    print("="*80)
    
    if 4090 in special_msgs and special_msgs[4090]:
        print("\n[MT4090] State Space Representation (SSR) - Correction Message")
        print(f"  Total messages: {msg_stats[4090]}")
        print(f"  Message size: {msg_stats[4090] and (sum(d['length'] for d in msg_details[4090])/len(msg_details[4090])):.0f} bytes avg")
        
        if special_msgs[4090]:
            first_msg = special_msgs[4090][0]
            if 'epoch' in first_msg:
                print(f"  Epoch time: {first_msg.get('epoch', 'N/A')}")
            if 'ref_station' in first_msg:
                print(f"  Reference station: {first_msg.get('ref_station', 'N/A')}")
            print(f"  Purpose: Contains satellite orbit/clock/bias corrections for multiple constellations")
            print(f"           Applies to: GPS, GLONASS, Galileo, BeiDou simultaneously")
            print(f"  Interval: ~10-30 messages per second (high update rate)")
    else:
        print("\n[MT4090] State Space Representation (SSR)")
        print("  Not found in this stream")
    
    if 2836 in special_msgs and special_msgs[2836]:
        print("\n[MT2836] SSRZ Proprietary Message")
        print(f"  Total messages: {msg_stats[2836]}")
        if special_msgs[2836]:
            print(f"  Description: {special_msgs[2836][0].get('desc', 'Proprietary SSRZ data')}")
            print(f"  Purpose: Gridpoint-based or auxiliary correction data")
            print(f"  Status: This is proprietary Geo++ / BKG extension to RTCM3 standard")
    else:
        print("\n[MT2836] SSRZ Proprietary Message")
        print("  Not found in this stream")
    
    if 3268 in special_msgs and special_msgs[3268]:
        print("\n[MT3268] SSRZ Proprietary Message")
        print(f"  Total messages: {msg_stats[3268]}")
        if special_msgs[3268]:
            print(f"  Description: {special_msgs[3268][0].get('desc', 'Proprietary SSRZ data')}")
            print(f"  Purpose: Advanced corrections or metadata (may contain atmospheric/ionospheric models)")
            print(f"  Status: This is proprietary Geo++ / BKG extension to RTCM3 standard")
    else:
        print("\n[MT3268] SSRZ Proprietary Message")
        print("  Not found in this stream")
    
    print("\n" + "="*80)
    print("INTERPRETATION")
    print("="*80)
    print("""
ZSS-EPH-DE stream composition:
  ├─ Ephemeris layer (MT1019/1020/1042/1045/1046)
  │  └─ Broadcast ephemeris for GPS, GLONASS, Galileo, BeiDou
  │     (Used as reference to compute corrections)
  │
  ├─ SSR correction layer (MT4090)
  │  └─ State Space Representation corrections
  │     (Orbit, clock, bias corrections for all constellations)
  │
  └─ Proprietary extensions (MT2836, MT3268)
     └─ SSRZ-specific metadata and gridpoint corrections
        (BKG/Geo++ proprietary enhancements)

Data flow:
  1. Receiver gets broadcast ephemeris (MT1019/1045/etc)
  2. Receiver downloads SSR corrections (MT4090)
  3. Receiver applies proprietary SSRZ corrections (MT2836/3268)
  4. Result: Precise position (cm-level accuracy)
""")

if __name__ == '__main__':
    if len(sys.argv) > 1:
        duration = int(sys.argv[1])
    else:
        duration = 30
    
    # Allow specifying mount point as second argument
    mountpoint = 'ZSS-SSRZ-BRST-DE'
    if len(sys.argv) > 2:
        mountpoint = sys.argv[2]
    
    try:
        analyze_stream(
            host='caster.gepos.sapos.de',
            port=2101,
            mountpoint=mountpoint,
            duration=duration,
            max_messages=2000
        )
    except KeyboardInterrupt:
        print("\n[ANALYZER] Stopped by user")
    except Exception as e:
        print(f"[ERROR] Failed to connect: {e}")
        sys.exit(1)
