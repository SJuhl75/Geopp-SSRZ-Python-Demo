#!/usr/bin/env python3
"""
Debug script to test RTCM frame extraction and CRC validation

This helps identify where the frame extraction is failing.
"""

import sys
import crcmod
import ntrip_client
import time


def test_frame_extraction():
    """Test frame extraction with detailed CRC debugging."""
    
    print("Testing RTCM frame extraction and CRC validation\n")
    print("=" * 70)
    
    # Collect raw data
    ntrip_url = "ntrip://ZSS-EPH-DE@caster.gepos.sapos.de:2101"
    client = ntrip_client.NTRIPClient(ntrip_url)
    
    print("Connecting to Geo++ SAPOS...\n")
    client.connect()
    
    # Collect 5 seconds of data
    raw_data = b''
    start_time = time.time()
    
    while time.time() - start_time < 5:
        try:
            chunk = client.read_data(timeout=1)
            if chunk:
                raw_data += chunk
        except:
            pass
    
    client.disconnect()
    
    print(f"Collected {len(raw_data)} bytes\n")
    
    # Setup CRC
    crc_func = crcmod.mkCrcFun(0x1864CFB, rev=False,
                              initCrc=0x000000, xorOut=0x000000)
    
    # Find and analyze first few frames
    idx = 0
    frame_num = 0
    
    print("Analyzing first 10 frames:\n")
    print("-" * 70)
    
    while idx < len(raw_data) - 2 and frame_num < 10:
        # Look for preamble
        idx = raw_data.find(b'\xd3', idx)
        if idx == -1:
            break
        
        # Parse header
        if idx + 2 >= len(raw_data):
            break
        
        header = raw_data[idx:idx+3]
        msg_len = ((header[1] & 0x03) << 8) | header[2]
        
        # Check if reasonable
        if msg_len < 1 or msg_len > 1024:
            print(f"Frame at offset {idx:6d}: INVALID LENGTH {msg_len}")
            idx += 1
            continue
        
        frame_size = msg_len + 6
        
        if idx + frame_size > len(raw_data):
            print(f"Frame at offset {idx:6d}: INCOMPLETE (need {frame_size}, have {len(raw_data) - idx})")
            break
        
        # Extract and validate
        frame = raw_data[idx:idx + frame_size]
        frame_for_crc = frame[:3 + msg_len]
        
        # Try both CRC extraction methods
        crc_bytes = frame[3 + msg_len:frame_size]
        crc_received_v1 = int.from_bytes(crc_bytes, 'big') >> 8
        crc_received_v2 = (crc_bytes[0] << 16) | (crc_bytes[1] << 8) | crc_bytes[2]
        
        crc_computed = crc_func(frame_for_crc) & 0xFFFFFF
        
        # Extract message type
        msg_data = frame[3:3 + msg_len]
        msg_type = (msg_data[0] << 4) | (msg_data[1] >> 4) if len(msg_data) >= 2 else 0
        
        crc_ok_v1 = crc_received_v1 == crc_computed
        crc_ok_v2 = crc_received_v2 == crc_computed
        
        status_v1 = "✓ VALID" if crc_ok_v1 else "✗ FAIL"
        status_v2 = "✓ VALID" if crc_ok_v2 else "✗ FAIL"
        
        print(f"Frame {frame_num + 1:2d} at offset {idx:6d}:")
        print(f"  Message length: {msg_len}")
        print(f"  Message type: {msg_type}")
        print(f"  Frame size: {frame_size}")
        print(f"  CRC computed:  0x{crc_computed:06X}")
        print(f"  Method 1 (big-endian >> 8): 0x{crc_received_v1:06X} {status_v1}")
        print(f"  Method 2 (manual shift):    0x{crc_received_v2:06X} {status_v2}")
        print()
        
        if crc_ok_v2:
            frame_num += 1
        
        idx += 1
    
    print("-" * 70)
    print(f"\nSuccessfully validated {frame_num} frames")


if __name__ == '__main__':
    test_frame_extraction()
