#!/usr/bin/env python3
"""Test RTCM message encoding."""

import sys
sys.path.insert(0, '/home/stefan/DEV/Geopp-SSRZ-Python-Demo/src')

from vrs_observations import VRSObservationSynthesizer

synth = VRSObservationSynthesizer(49.0667, 8.8, 100.0)

# Test GPS observations
gps_week = 2402
gps_sow = 254622.4

# Simple test satellite
test_sats = [
    (1, 45.0, 90.0, 45.0),  # PRN 1, 45 deg elevation, 90 deg azimuth
    (2, 30.0, 180.0, 40.0),
]

mt1001, mt1002 = synth.synthesize_gps_observations(gps_week, gps_sow, test_sats)

print(f"MT1001 length: {len(mt1001)} bytes")
print(f"MT1001 hex: {mt1001.hex()}")
print()

# Parse the frame
print("Frame structure:")
print(f"  Preamble: {mt1001[0]:02x} (should be d3)")
frame_len_byte1 = mt1001[1]
frame_len_byte2 = mt1001[2]
frame_len = ((frame_len_byte1 & 0x03) << 8) | frame_len_byte2
print(f"  Length field: {frame_len_byte1:02x} {frame_len_byte2:02x} -> {frame_len} bytes")
print(f"  Payload ({frame_len} bytes): {mt1001[3:3+frame_len].hex()}")

# Extract message type from payload
payload = mt1001[3:3+frame_len]
msg_type = ((payload[0] << 4) | (payload[1] >> 4)) & 0xFFF
print(f"  Message type from payload: {msg_type} (should be 1001)")

# Extract CRC
crc_bytes = mt1001[3+frame_len:3+frame_len+3]
crc = (crc_bytes[0] << 16) | (crc_bytes[1] << 8) | crc_bytes[2]
print(f"  CRC: {crc_bytes.hex()} -> {crc:06x}")

print()
print("Full frame bytes:")
for i in range(0, len(mt1001), 16):
    hex_str = ' '.join(f"{b:02x}" for b in mt1001[i:i+16])
    print(f"  {i:04d}: {hex_str}")
