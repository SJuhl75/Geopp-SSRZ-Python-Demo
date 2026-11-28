#!/usr/bin/env python3
from rtcm_encoder import RTCMEncoder

encoder = RTCMEncoder()
corrections = {5: {'gnss': 'GPS', 'orb': 0.5, 'clk': None, 'clk_hr': None, 'cbias': None, 'pbias': None, 'epoch': 0, 'week': 2401}}

msg = encoder.encode_gps_orbit(0, corrections)
print(f"Message hex: {msg.hex()}")
print(f"First 5 bytes: {msg[:5].hex()}")

# Extract with 12-bit method
data = msg
msg_type = (data[3] << 4) | ((data[4] >> 4) & 0x0F)
print(f"Extracted message type (12-bit): {msg_type}")
print(f"Expected: 1057")
print(f"Match: {msg_type == 1057}")
