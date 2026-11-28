#!/usr/bin/env python3
"""Test RTCM frame generation to find the format issue"""

import sys
sys.path.insert(0, '/home/stefan/DEV/Geopp-SSRZ-Python-Demo/src')

from vrs_observations import VRSObservationSynthesizer

# Create synthesizer
synth = VRSObservationSynthesizer(49.05895995, 8.79133724, 229.977)

# Generate a test observation
gps_week = 2402
gps_sow = 255944.7
satellites = [
    (1, 45.0, 180.0, 48),   # PRN 1
    (2, 60.0, 90.0, 50),    # PRN 2
    (3, 30.0, 270.0, 42),   # PRN 3
]

msg1001, msg1002 = synth.synthesize_gps_observations(gps_week, gps_sow, satellites)

print("=" * 80)
print("MT1001 Message Analysis")
print("=" * 80)

if msg1001:
    print(f"Total bytes: {len(msg1001)}")
    print(f"Hex: {msg1001.hex()}")
    print(f"\nByte-by-byte breakdown:")
    print(f"  Byte 0 (Preamble): 0x{msg1001[0]:02X} (should be 0xD3)")
    
    # Extract length field (bits 6-15 of bytes 0-1)
    # Byte 1 has 6 reserved bits + 2 high length bits
    # Byte 2 has 8 low length bits
    length_high = msg1001[1] & 0x03  # Last 2 bits
    length_low = msg1001[2]
    length = (length_high << 8) | length_low
    print(f"  Bytes 1-2 (Length field): 0x{msg1001[1]:02X} 0x{msg1001[2]:02X}")
    print(f"    Length value: {length} bytes (payload without CRC)")
    
    # Verify frame structure per RTKLIB
    # Frame = [1 preamble] [2 length field] [length bytes payload] [3 CRC]
    expected_total = 1 + 2 + length + 3
    print(f"    Frame structure: 1 (preamble) + 2 (length) + {length} (payload) + 3 (CRC) = {expected_total} total")
    print(f"    Actual frame size: {len(msg1001)} bytes")
    print(f"    Match: {'✓ CORRECT' if expected_total == len(msg1001) else '✗ ERROR'}")
    
    # CRC should be last 3 bytes
    crc_bytes = msg1001[-3:]
    print(f"\n  Last 3 bytes (CRC): 0x{crc_bytes[0]:02X}{crc_bytes[1]:02X}{crc_bytes[2]:02X}")
    
    # Verify CRC range
    payload_bytes = msg1001[3:-3]  # Everything between length field and CRC
    print(f"\n  Payload bytes: {len(payload_bytes)} (should be {length})")
    print(f"    Match: {'✓ CORRECT' if len(payload_bytes) == length else '✗ ERROR'}")
    
    # Extract message type (first 12 bits of payload)
    byte0_payload = msg1001[3]
    byte1_payload = msg1001[4]
    msg_type = ((byte0_payload & 0xFF) << 4) | ((byte1_payload >> 4) & 0x0F)
    print(f"\n  Message type (first 12 bits): 0x{msg_type:03X} = {msg_type} (should be 1001)")
    
    print(f"\nRaw frame (first 32 bytes):")
    for i in range(min(32, len(msg1001))):
        print(f"  {i:3d}: 0x{msg1001[i]:02X} = {msg1001[i]:08b}b = {msg1001[i]:3d}d")

print("\n" + "=" * 80)
print("RTKLIB Specification")
print("=" * 80)
print("RTKLIB interprets RTCM3 frame as:")
print("  1. Read preamble (0xD3)")
print("  2. Read length field (10 bits from bytes 1-2)")
print("  3. CRC input = length field (2 bytes) + payload (length bytes)")
print("  4. Read CRC (24 bits = 3 bytes)")
print("  5. Verify CRC matches")
print("")
print("Frame bytes = 1 (preamble) + 2 (length field) + length (payload) + 3 (CRC)")
print("CRC is calculated over: [length field bytes] + [payload bytes]")
print("CRC is NOT calculated over preamble or the CRC itself")
