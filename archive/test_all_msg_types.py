#!/usr/bin/env python3
"""
Quick test to verify RTCM message types are encoded/decoded correctly
"""
import sys
sys.path.insert(0, '/home/stefan/DEV/Geopp-SSRZ-Python-Demo/src')

from rtcm_encoder import RTCMEncoder

# Test each GPS SSR message type
test_cases = [
    (1057, "GPS Orbit"),
    (1058, "GPS Clock"),
    (1059, "GPS Code Bias"),
    (1060, "GPS Orb+Clk"),
    (1061, "GPS URA"),
    (1062, "GPS HR Clock"),
]

corrections = {
    5: {
        'gnss': 'GPS',
        'orb': 0.5,
        'clk': 0.1,
        'clk_hr': 0.01,
        'cbias': 0.05,
        'pbias': 0.02,
        'epoch': 0,
        'week': 2401
    }
}

encoder = RTCMEncoder()

print("RTCM3 Message Type Encoding/Decoding Test")
print("=" * 60)

for expected_mt, name in test_cases:
    # Encode
    if expected_mt == 1057:
        msg = encoder.encode_gps_orbit(0, corrections)
    elif expected_mt == 1058:
        msg = encoder.encode_gps_clock(0, corrections)
    elif expected_mt == 1059:
        msg = encoder.encode_gps_code_bias(0, corrections)
    elif expected_mt == 1060:
        msg = encoder.encode_gps_obt_clk(0, corrections)
    elif expected_mt == 1061:
        msg = encoder.encode_gps_ura(0, corrections)
    elif expected_mt == 1062:
        msg = encoder.encode_gps_hr_clock(0, corrections)
    else:
        continue
    
    # Decode (using the monitor's extraction method)
    data = msg
    decoded_mt = (data[3] << 4) | ((data[4] >> 4) & 0x0F)
    
    match = "✓" if decoded_mt == expected_mt else "✗"
    print(f"{match} MT{expected_mt:4d} ({name:20s}): Encoded={expected_mt}, Decoded={decoded_mt}, Bytes={len(msg)}")

print("=" * 60)
print("\nAll message types should show ✓ if encoding/decoding is correct")
