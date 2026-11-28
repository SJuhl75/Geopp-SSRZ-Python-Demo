#!/usr/bin/env python3
"""
Debug script to inspect actual observation values being generated in MT1002 and MT1010.
"""

import sys
sys.path.insert(0, '/home/stefan/DEV/Geopp-SSRZ-Python-Demo/src')

from vrs_observations import VRSObservationSynthesizer
import numpy as np

# VRS position (same as demo)
vrs_lat = 50.53769
vrs_lon = 8.67343
vrs_alt = 100.0

# Create synthesizer
synth = VRSObservationSynthesizer(vrs_lat, vrs_lon, vrs_alt)

# GPS time (2026-02-01 23:49 UTC)
gps_week = 2409
gps_sow = 604728.0  # ~23:45:28 UTC

# Simulate satellite geometry (4 GPS satellites)
gps_sats = [
    (1, 45.0, 180.0, 45.0),   # Sat 1: 45° elevation
    (2, 60.0, 270.0, 48.0),   # Sat 2: 60° elevation
    (3, 30.0, 0.0, 42.0),     # Sat 3: 30° elevation
    (4, 75.0, 90.0, 50.0),    # Sat 4: 75° elevation
]

# Synthesize GPS observations
print("=" * 80)
print("SYNTHESIZING GPS OBSERVATIONS (MT1002)")
print("=" * 80)
print(f"VRS Position: {vrs_lat}°, {vrs_lon}°, {vrs_alt}m")
print(f"GPS Time: week={gps_week}, sow={gps_sow:.3f}s")
print()

try:
    mt1001, mt1002 = synth.synthesize_gps_observations(gps_week, gps_sow, gps_sats)
    
    if mt1002:
        print(f"✓ MT1002 generated: {len(mt1002)} bytes")
        print(f"  Hex: {mt1002.hex()[:80]}...")
        
        # Try to decode and inspect values
        print("\nDECODING MT1002 STRUCTURE:")
        # Parse RTCM3 header
        import struct
        
        # Skip RTCM3 preamble (first 3 bytes: 0xD3 + 2-byte frame start)
        if mt1002[0] == 0xD3:
            # Frame length in bytes 2-3 (14 bits)
            frame_len = ((mt1002[1] << 6) | (mt1002[2] >> 2)) & 0x3FF
            print(f"  Frame length: {frame_len} bytes (including CRC)")
            
            # Message starts at byte 3
            print(f"  Total bytes (with CRC): {len(mt1002)}")
            print(f"  Payload bytes: {len(mt1002) - 3}")  # Minus CRC
        
except Exception as e:
    import traceback
    print(f"✗ ERROR generating GPS observations: {e}")
    traceback.print_exc()

print()
print("=" * 80)
print("SYNTHESIZING GLONASS OBSERVATIONS (MT1010)")
print("=" * 80)

# Simulate satellite geometry (3 GLONASS satellites)
# GLONASS slots 1-24, encoded as 65-88 in RTCM
glonass_sats = [
    (1, 50.0, 45.0, 46.0),     # Slot 1: 50° elevation
    (5, 40.0, 135.0, 44.0),    # Slot 5: 40° elevation
    (10, 65.0, 225.0, 49.0),   # Slot 10: 65° elevation
]

print(f"VRS Position: {vrs_lat}°, {vrs_lon}°, {vrs_alt}m")
print(f"GPS Time: week={gps_week}, sow={gps_sow:.3f}s")
print()

try:
    mt1009, mt1010 = synth.synthesize_glonass_observations(gps_week, gps_sow, glonass_sats)
    
    if mt1010:
        print(f"✓ MT1010 generated: {len(mt1010)} bytes")
        print(f"  Hex: {mt1010.hex()[:80]}...")
        print()
        
except Exception as e:
    import traceback
    print(f"✗ ERROR generating GLONASS observations: {e}")
    traceback.print_exc()

print()
print("=" * 80)
print("Debug script completed. Check stderr for detailed observation values.")
print("=" * 80)
