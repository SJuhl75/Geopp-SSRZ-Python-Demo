#!/usr/bin/env python3
"""
Detailed inspection of MT1002 encoding structure.
"""

import sys
sys.path.insert(0, '/home/stefan/DEV/Geopp-SSRZ-Python-Demo/src')

from vrs_observations import VRSObservationSynthesizer
import struct

# VRS position
vrs_lat = 50.53769
vrs_lon = 8.67343
vrs_alt = 100.0

# Create synthesizer
synth = VRSObservationSynthesizer(vrs_lat, vrs_lon, vrs_alt)

# GPS time
gps_week = 2409
gps_sow = 604728.0

# Test with 1 satellite to see structure clearly
gps_sats = [
    (1, 45.0, 180.0, 45.0),
]

print("GENERATING SINGLE-SAT MT1002 FOR STRUCTURE ANALYSIS")
print("=" * 80)

mt1001, mt1002 = synth.synthesize_gps_observations(gps_week, gps_sow, gps_sats)

if mt1002:
    data = mt1002
    print(f"Total frame size: {len(data)} bytes")
    print(f"Hex dump: {data.hex()}")
    print()
    
    # Parse RTCM3 structure
    # Byte 0: Preamble (0xD3)
    preamble = data[0]
    print(f"Byte 0: Preamble = 0x{preamble:02X} (expect 0xD3)")
    
    if preamble == 0xD3:
        # Bytes 1-2: Reserved (6 bits) + Frame Length (10 bits)
        reserved_and_len = (data[1] << 8) | data[2]
        reserved = (reserved_and_len >> 10) & 0x3F
        frame_len = reserved_and_len & 0x3FF
        
        print(f"Bytes 1-2 (raw): 0x{data[1]:02X}{data[2]:02X}")
        print(f"  Reserved (6 bits): {reserved}")
        print(f"  Frame length (10 bits): {frame_len} bytes")
        print(f"    (includes message payload + 3-byte CRC)")
        
        # Expected: frame_len = payload bytes + 3 (for CRC)
        total_expected = frame_len + 3  # +3 for preamble+len field
        print(f"  Expected total (frame_len + 3 preamble bytes): {total_expected} bytes")
        print(f"  Actual total: {len(data)} bytes")
        
        # Parse message payload
        print()
        print("MESSAGE PAYLOAD:")
        payload_start = 3
        payload_end = 3 + frame_len - 3  # Frame length includes CRC, subtract 3 for CRC
        payload = data[payload_start:payload_end]
        
        print(f"Payload bytes: {payload_end - payload_start} (from offset {payload_start} to {payload_end})")
        print(f"Payload hex: {payload.hex()}")
        
        # CRC
        crc = data[payload_end:payload_end+3]
        print()
        print(f"CRC (last 3 bytes): {crc.hex()}")
        
        # Now decode MT1002 message type
        print()
        print("RTCM MT1002 STRUCTURE:")
        
        # Extract bits from payload
        def extract_bits(data, start_bit, num_bits):
            """Extract num_bits starting from start_bit (0=MSB of first byte)"""
            byte_idx = start_bit // 8
            bit_offset = start_bit % 8
            value = 0
            
            for i in range(num_bits):
                byte_pos = byte_idx + (bit_offset + i) // 8
                bit_pos = 7 - ((bit_offset + i) % 8)
                
                if byte_pos < len(data):
                    bit = (data[byte_pos] >> bit_pos) & 1
                    value = (value << 1) | bit
            
            return value
        
        bit_pos = 0
        msg_type = extract_bits(payload, bit_pos, 12)
        bit_pos += 12
        print(f"Message type (12 bits): {msg_type} (expect 1002)")
        
        station_id = extract_bits(payload, bit_pos, 12)
        bit_pos += 12
        print(f"Station ID (12 bits): {station_id}")
        
        tow = extract_bits(payload, bit_pos, 30)
        bit_pos += 30
        print(f"TOW (30 bits): {tow} ms = {tow/1000:.3f}s (expect {gps_sow:.3f}s)")
        
        sync = extract_bits(payload, bit_pos, 1)
        bit_pos += 1
        print(f"Synchronous flag (1 bit): {sync}")
        
        num_sats = extract_bits(payload, bit_pos, 5)
        bit_pos += 5
        print(f"Number of satellites (5 bits): {num_sats} (expect 1)")
        
        div_ind = extract_bits(payload, bit_pos, 1)
        bit_pos += 1
        print(f"Divergence indicator (1 bit): {div_ind}")
        
        reserved = extract_bits(payload, bit_pos, 3)
        bit_pos += 3
        print(f"Reserved (3 bits): {reserved}")
        
        print()
        print(f"Header size so far: {bit_pos} bits = {(bit_pos+7)//8} bytes")
        
        # Per-satellite data (expect 74 bits for MT1002 L1-only)
        print()
        print(f"SATELLITE #1 DATA (starting at bit {bit_pos}):")
        
        sat_id = extract_bits(payload, bit_pos, 6)
        bit_pos += 6
        print(f"  PRN (6 bits): {sat_id} (expect 1)")
        
        code_ind = extract_bits(payload, bit_pos, 1)
        bit_pos += 1
        print(f"  L1 code indicator (1 bit): {code_ind} (0=C/A, 1=P)")
        
        pr = extract_bits(payload, bit_pos, 24)
        bit_pos += 24
        print(f"  L1 pseudorange (24 bits): {pr} * 0.02m = {pr * 0.02:.1f}m")
        
        phase_diff = extract_bits(payload, bit_pos, 20)
        bit_pos += 20
        # Convert from unsigned to signed
        if phase_diff >= (1 << 19):
            phase_diff = phase_diff - (1 << 20)
        print(f"  L1 phase-PR diff (20 bits signed): {phase_diff} * 0.0005m = {phase_diff * 0.0005:.4f}m")
        
        lock_time = extract_bits(payload, bit_pos, 7)
        bit_pos += 7
        print(f"  L1 lock time (7 bits): {lock_time}")
        
        amb = extract_bits(payload, bit_pos, 8)
        bit_pos += 8
        print(f"  Ambiguity/MSBs (8 bits): {amb} * {299792.458:.0f}m = {amb * 299792.458:.0f}m")
        
        cnr = extract_bits(payload, bit_pos, 8)
        bit_pos += 8
        print(f"  L1 CNR (8 bits): {cnr} * 0.25 dB = {cnr * 0.25:.2f} dB-Hz")
        
        print()
        print(f"Satellite data size: {bit_pos - (52-24)} bits = {((bit_pos - (52-24)) + 7) // 8} bytes")
        print(f"Total message bits so far: {bit_pos}")
        print(f"Expected (header + 1 sat): {52 + 20 + 24 + 20 + 7 + 8 + 8} = {136} bits = 17 bytes")

print()
print("Analysis complete.")
