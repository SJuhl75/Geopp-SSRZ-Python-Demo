#!/usr/bin/env python3
"""Verify RTCM frame structure matches RTKLIB expectations"""

import sys
sys.path.insert(0, '/home/stefan/DEV/Geopp-SSRZ-Python-Demo/src')

from vrs_observations import VRSObservationSynthesizer

synth = VRSObservationSynthesizer(49.05895995, 8.79133724, 229.977)
msg1001, msg1002 = synth.synthesize_gps_observations(2402, 255944.7, [(1, 45.0, 180.0, 48)])

print("=" * 80)
print("RTCM3 Frame Structure Verification (vs RTKLIB expectations)")
print("=" * 80)

# Parse frame like RTKLIB does
frame = msg1001

# Step 1: Read preamble
preamble = frame[0]
print(f"\n1. Preamble: 0x{preamble:02X} {'✓' if preamble == 0xD3 else '✗'}")

# Step 2: Read length (10 bits from bits 6-15)
# Byte 1: 6 reserved bits (0) + 2 high bits of length
# Byte 2: 8 low bits of length
length_high = frame[1] & 0x03
length_low = frame[2]
length = (length_high << 8) | length_low
print(f"\n2. Length field: {length} bytes (payload only, NOT including CRC)")
print(f"   Bytes 1-2: 0x{frame[1]:02X} 0x{frame[2]:02X}")

# Step 3: Verify frame size
expected_frame_size = 1 + 2 + length + 3
print(f"\n3. Frame size verification:")
print(f"   Formula: 1 (preamble) + 2 (length) + {length} (payload) + 3 (CRC) = {expected_frame_size}")
print(f"   Actual size: {len(frame)}")
print(f"   Match: {'✓' if expected_frame_size == len(frame) else '✗'}")

# Step 4: Verify CRC location
crc_location = 1 + 2 + length
crc_bytes = frame[crc_location:crc_location+3]
embedded_crc = (crc_bytes[0] << 16) | (crc_bytes[1] << 8) | crc_bytes[2]
print(f"\n4. CRC location and value:")
print(f"   CRC starts at byte {crc_location}")
print(f"   CRC bytes: 0x{crc_bytes[0]:02X}{crc_bytes[1]:02X}{crc_bytes[2]:02X}")
print(f"   CRC value: 0x{embedded_crc:06X}")

# Step 5: What RTKLIB will calculate CRC over
crc_input = frame[1:crc_location]  # length field + payload
print(f"\n5. CRC calculation:")
print(f"   CRC input (bytes 1 to {crc_location-1}): {len(crc_input)} bytes")
print(f"   This includes: length field (2 bytes) + payload ({length} bytes)")
calculated_crc = synth._calc_crc24(crc_input)
print(f"   Calculated CRC: 0x{calculated_crc:06X}")
print(f"   Match embedded: {'✓' if calculated_crc == embedded_crc else '✗'}")

print(f"\n" + "=" * 80)
if expected_frame_size == len(frame) and calculated_crc == embedded_crc:
    print("✅ FRAME STRUCTURE IS CORRECT - RTKLIB SHOULD ACCEPT THIS!")
else:
    print("❌ FRAME STRUCTURE HAS ISSUES")
    sys.exit(1)
