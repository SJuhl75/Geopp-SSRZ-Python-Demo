#!/usr/bin/env python3
"""
Quick test to verify MT1268 tropospheric encoder implementation
"""

import sys
sys.path.insert(0, '/home/stefan/DEV/Geopp-SSRZ-Python-Demo/src')

from rtcm_encoder import RTCMEncoder
import time

def test_mt1268_encoders():
    """Test MT1268 tropospheric encoders"""
    
    print("=" * 70)
    print("MT1268 Tropospheric Slant Range Encoder Test")
    print("=" * 70)
    
    encoder = RTCMEncoder()
    epoch = int(time.time())
    
    # Test data: per-satellite tropospheric delays
    # Keys are numeric PRNs (1-32 for GPS, etc.)
    test_corrections = {
        1: {'gnss': 'GPS', 'tropo': [2.1]},
        2: {'gnss': 'GPS', 'tropo': [2.3]},
        5: {'gnss': 'GPS', 'tropo': [1.8]},
        101: {'gnss': 'GLONASS', 'tropo': [2.5]},
        102: {'gnss': 'GLONASS', 'tropo': [2.2]},
        201: {'gnss': 'Galileo', 'tropo': [2.0]},
        202: {'gnss': 'Galileo', 'tropo': [2.4]},
        301: {'gnss': 'BeiDou', 'tropo': [2.6]},
        302: {'gnss': 'BeiDou', 'tropo': [2.2]},
    }
    
    # Test GPS tropo encoding
    print("\n[TEST] GPS Tropospheric Encoding (MT1268)")
    msg_gps = encoder.encode_gps_tropo(epoch, test_corrections)
    if msg_gps:
        print(f"  ✓ Successfully encoded GPS MT1268 message")
        print(f"    Message length: {len(msg_gps)} bytes")
        print(f"    Hex: {msg_gps[:20].hex()}...")
    else:
        print(f"  ✗ Failed to encode GPS MT1268 message")
    
    # Test GLONASS tropo encoding
    print("\n[TEST] GLONASS Tropospheric Encoding (MT1268)")
    msg_glo = encoder.encode_glonass_tropo(epoch, test_corrections)
    if msg_glo:
        print(f"  ✓ Successfully encoded GLONASS MT1268 message")
        print(f"    Message length: {len(msg_glo)} bytes")
        print(f"    Hex: {msg_glo[:20].hex()}...")
    else:
        print(f"  ✗ Failed to encode GLONASS MT1268 message")
    
    # Test Galileo tropo encoding
    print("\n[TEST] Galileo Tropospheric Encoding (MT1268)")
    msg_gal = encoder.encode_galileo_tropo(epoch, test_corrections)
    if msg_gal:
        print(f"  ✓ Successfully encoded Galileo MT1268 message")
        print(f"    Message length: {len(msg_gal)} bytes")
        print(f"    Hex: {msg_gal[:20].hex()}...")
    else:
        print(f"  ✗ Failed to encode Galileo MT1268 message")
    
    # Test BeiDou tropo encoding
    print("\n[TEST] BeiDou Tropospheric Encoding (MT1268)")
    msg_bds = encoder.encode_bds_tropo(epoch, test_corrections)
    if msg_bds:
        print(f"  ✓ Successfully encoded BeiDou MT1268 message")
        print(f"    Message length: {len(msg_bds)} bytes")
        print(f"    Hex: {msg_bds[:20].hex()}...")
    else:
        print(f"  ✗ Failed to encode BeiDou MT1268 message")
    
    # Test with empty corrections (should return empty message)
    print("\n[TEST] Empty Corrections Handling")
    empty_msg = encoder.encode_gps_tropo(epoch, {})
    if empty_msg == b'':
        print(f"  ✓ Correctly handles empty corrections (returns empty bytes)")
    else:
        print(f"  ✗ Failed to handle empty corrections")
    
    # Verify RTCM frame structure
    print("\n[TEST] RTCM3 Frame Structure Validation")
    if msg_gps and len(msg_gps) >= 3:
        # Check preamble (0xD3)
        if msg_gps[0] == 0xD3:
            print(f"  ✓ Correct preamble (0xD3)")
            
            # Extract length (10 bits in bytes 1-2)
            reserved = (msg_gps[1] & 0xC0) >> 6  # Upper 2 bits
            length = ((msg_gps[1] & 0x3F) << 4) | ((msg_gps[2] & 0xF0) >> 4)
            print(f"    Reserved bits: {reserved}")
            print(f"    Message length: {length} bytes")
            
            if length > 0 and length == len(msg_gps) - 3:
                print(f"  ✓ Frame length consistent")
            else:
                print(f"  ⚠ Frame length mismatch")
        else:
            print(f"  ✗ Invalid preamble: {hex(msg_gps[0])}")
    
    print("\n" + "=" * 70)
    print("MT1268 Encoder Test Complete")
    print("=" * 70)

if __name__ == '__main__':
    test_mt1268_encoders()
