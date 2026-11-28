#!/usr/bin/env python3
"""
Manual bit-by-bit extraction of MT1002 to find where amb field ends up.
"""

import sys
sys.path.insert(0, '/home/stefan/DEV/Geopp-SSRZ-Python-Demo/src')

from vrs_observations import VRSObservationSynthesizer

vrs_lat = 50.53769
vrs_lon = 8.67343
vrs_alt = 100.0

synth = VRSObservationSynthesizer(vrs_lat, vrs_lon, vrs_alt)

gps_week = 2409
gps_sow = 604728.0

gps_sats = [(1, 45.0, 180.0, 45.0)]

print("=" * 80)
mt1001, mt1002 = synth.synthesize_gps_observations(gps_week, gps_sow, gps_sats)

if mt1002:
    data = mt1002
    payload = data[3:len(data)-3]  # Skip preamble and CRC
    
    print(f"\nPayload ({len(payload)} bytes):")
    print(f"Hex: {payload.hex()}")
    print()
    
    def get_bit(data, bit_idx):
        byte_idx = bit_idx // 8
        bit_in_byte = 7 - (bit_idx % 8)
        return (data[byte_idx] >> bit_in_byte) & 1
    
    def extract_bits_debug(data, start_bit, num_bits, name=""):
        """Extract and show bits"""
        value = 0
        bits_str = ""
        for i in range(num_bits):
            bit = get_bit(data, start_bit + i)
            value = (value << 1) | bit
            bits_str += str(bit)
        
        byte_off = start_bit // 8
        bit_off = start_bit % 8
        print(f"{name:40s} @ bit {start_bit:3d} (byte {byte_off}.{bit_off}): {bits_str:32s} = {value:10d} (0x{value:06X})")
        return value, start_bit + num_bits
    
    bit_pos = 0
    
    print("RTCM MT1002 STRUCTURE:")
    msg_type, bit_pos = extract_bits_debug(payload, bit_pos, 12, "Message type")
    station_id, bit_pos = extract_bits_debug(payload, bit_pos, 12, "Station ID")
    tow, bit_pos = extract_bits_debug(payload, bit_pos, 30, "TOW (ms)")
    sync, bit_pos = extract_bits_debug(payload, bit_pos, 1, "Sync flag")
    num_sats, bit_pos = extract_bits_debug(payload, bit_pos, 5, "Num satellites")
    div_ind, bit_pos = extract_bits_debug(payload, bit_pos, 1, "Divergence")
    reserved, bit_pos = extract_bits_debug(payload, bit_pos, 3, "Reserved")
    
    print()
    print(f"Header ends at bit {bit_pos} (byte {bit_pos//8}.{bit_pos%8})")
    print()
    print("SATELLITE #1 FIELDS:")
    
    sat_id, bit_pos = extract_bits_debug(payload, bit_pos, 6, "PRN")
    code_ind, bit_pos = extract_bits_debug(payload, bit_pos, 1, "Code indicator")
    pr, bit_pos = extract_bits_debug(payload, bit_pos, 24, "Pseudorange (24-bit)")
    phase, bit_pos = extract_bits_debug(payload, bit_pos, 20, "Phase (20-bit signed)")
    lock_time, bit_pos = extract_bits_debug(payload, bit_pos, 7, "Lock time (7-bit)")
    amb, bit_pos = extract_bits_debug(payload, bit_pos, 8, "AMBIGUITY (8-bit) **TARGET**")
    cnr, bit_pos = extract_bits_debug(payload, bit_pos, 8, "CNR (8-bit)")
    
    print()
    print(f"Message ends at bit {bit_pos}")
    print(f"Expected: 64 (header) + 74 (1 sat) = 138 bits = 17.25 bytes -> round to 18 bytes payload")
    print()
    print(f"DECODED VALUES:")
    print(f"  PR (24-bit): {pr} * 0.02m = {pr * 0.02:.1f}m")
    print(f"  AMB (8-bit): {amb} * 299792.458m = {amb * 299792.458:.0f}m")
    print(f"  TOTAL_PR: {(pr * 0.02) + (amb * 299792.458):.1f}m")
    print(f"  Expected PR: ~21,681,343 m")
    print()
    if amb == 0:
        print("⚠️  BUG: Ambiguity field is 0, should be ~72!")
    elif amb == 72:
        print("✓  Ambiguity field correctly encoded as 72")
