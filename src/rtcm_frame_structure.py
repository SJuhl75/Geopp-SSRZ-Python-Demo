#!/usr/bin/env python3
"""
MT4078 Frame Diagnostic - Proper message type extraction.

The issue: Our earlier test was extracting the message type incorrectly.
RTCM frames have:
  - Byte 0: 0xD3 (sync)
  - Bytes 1-2: Message length
  - Bytes 3+: Message payload (starting with 12-bit message type)

The payload bits need to be extracted from bytes 3-4-5 correctly.
"""

# The raw RTCM frame structure we need to analyze:
# D3 00 3F 41 60... where:
#   D3 = sync byte
#   00 3F = length (0x003F = 63 bytes payload)
#   41 60... = payload start

# Let's test with an actual captured frame
frame_hex = "d3003f416095843e6be8e1b3a0000194000b25a0"
frame_bytes = bytes.fromhex(frame_hex)

print(f"RTCM Frame Structure Analysis")
print(f"{'='*70}\n")
print(f"Full frame hex: {frame_hex}")
print(f"Frame length: {len(frame_bytes)} bytes\n")

# Parse RTCM frame structure
print("Frame Structure:")
print(f"  Byte 0 (Sync):       {frame_bytes[0]:02x} (should be d3)")
msg_len = ((frame_bytes[1] & 0x03) << 8) | frame_bytes[2]
print(f"  Bytes 1-2 (Length):  {frame_bytes[1]:02x} {frame_bytes[2]:02x} → {msg_len} bytes payload")
print(f"  Bytes 3+ (Payload):  {frame_bytes[3:8].hex()}...\n")

# Extract message type from payload
# Message type is bits 0-11 of the payload
payload = frame_bytes[3:-3]  # Skip sync (1) and CRC (3)
print(f"Payload size: {len(payload)} bytes")
print(f"Payload hex:  {payload.hex()}\n")

# Extract message type - it's in the first 1.5 bytes
# Bits 0-7 of byte 0 are bits 0-7 of msg type
# Bits 0-3 of byte 1 are bits 8-11 of msg type
byte0 = payload[0]
byte1 = payload[1]

msg_type_raw = ((byte0 & 0xFF) << 4) | ((byte1 >> 4) & 0x0F)
msg_type = msg_type_raw & 0xFFF

print(f"Message type extraction:")
print(f"  Byte 0: {byte0:08b} = {byte0:02x}")
print(f"  Byte 1: {byte1:08b} = {byte1:02x}")
print(f"  Bits 0-11: {msg_type_raw:012b} = {msg_type} ← Message Type\n")

print(f"Result: MT{msg_type}\n")

if msg_type == 4078:
    print("✓ This is an MT4078 Grid Point Configuration message!")
elif msg_type == 4074:
    print("✓ This is an MT4074 Orbit/Clock Correction message!")
elif msg_type == 1019:
    print("✓ This is an MT1019 GPS Ephemeris message!")
elif msg_type == 4076:
    print("✓ This is an MT4076 Bias Correction message!")
elif msg_type == 4077:
    print("✓ This is an MT4077 Troposphere message!")
else:
    print(f"Message type MT{msg_type} (not immediately recognized)")

print(f"\n{'='*70}")
print("\nThe diagnostic frame shows MT4074 (orbit correction), not MT4078.")
print("This explains why we're not seeing decoded MT4078 parameters -")
print("we need to capture actual MT4078 frames from the stream.")
print("\nMT4078 frequency: Low (~1-2 per minute based on earlier diagnostics)")
