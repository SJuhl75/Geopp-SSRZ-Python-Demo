#!/usr/bin/env python3
"""Verify our RTKLIB CRC-24Q implementation matches crcmod"""

import sys
sys.path.insert(0, '/home/stefan/DEV/Geopp-SSRZ-Python-Demo/src')

try:
    import crcmod
    HAS_CRCMOD = True
except:
    HAS_CRCMOD = False
    print("ERROR: crcmod not available")
    sys.exit(1)

from vrs_observations import VRSObservationSynthesizer, TBL_CRC24Q

# Create a test synthesizer
synth = VRSObservationSynthesizer(49.05895995, 8.79133724, 229.977)

# Generate test data
gps_week = 2402
gps_sow = 255944.7
satellites = [(1, 45.0, 180.0, 48), (2, 60.0, 90.0, 50)]

msg1001, msg1002 = synth.synthesize_gps_observations(gps_week, gps_sow, satellites)

print("=" * 80)
print("CRC Verification: Our Implementation vs crcmod")
print("=" * 80)

if msg1001:
    # Extract parts
    preamble = msg1001[0:1]
    length_bytes = msg1001[1:3]
    crc_bytes = msg1001[-3:]
    payload = msg1001[1:-3]  # length field + message data (without CRC)
    
    print(f"\nMT1001 Frame Analysis:")
    print(f"  Preamble: 0x{preamble[0]:02X}")
    print(f"  Length field: 0x{length_bytes[0]:02X}{length_bytes[1]:02X}")
    print(f"  Payload: {len(payload)} bytes")
    print(f"  CRC (embedded): 0x{crc_bytes[0]:02X}{crc_bytes[1]:02X}{crc_bytes[2]:02X}")
    
    # Calculate CRC using our table-based method
    our_crc = synth._calc_crc24(payload)
    print(f"\n  CRC (our table): 0x{our_crc:06X}")
    
    # Calculate CRC using crcmod
    crc_fun = crcmod.mkCrcFun(0x1864CFB, rev=False, initCrc=0x000000, xorOut=0x000000)
    crcmod_crc = crc_fun(bytes(payload)) & 0xFFFFFF
    print(f"  CRC (crcmod):   0x{crcmod_crc:06X}")
    
    # Extract embedded CRC
    embedded_crc = (crc_bytes[0] << 16) | (crc_bytes[1] << 8) | crc_bytes[2]
    print(f"  CRC (embedded): 0x{embedded_crc:06X}")
    
    # Compare
    print(f"\n  ✓ Our table matches crcmod: {our_crc == crcmod_crc}")
    print(f"  ✓ Our table matches embedded: {our_crc == embedded_crc}")
    print(f"  ✓ crcmod matches embedded: {crcmod_crc == embedded_crc}")
    
    if our_crc == crcmod_crc == embedded_crc:
        print("\n✅ CRC IMPLEMENTATION IS CORRECT!")
    else:
        print("\n❌ CRC MISMATCH - there is still a problem!")
        sys.exit(1)
else:
    print("ERROR: Failed to generate MT1001 message")
    sys.exit(1)
