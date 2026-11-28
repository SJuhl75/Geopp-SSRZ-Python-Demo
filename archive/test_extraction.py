#!/usr/bin/env python3
"""
Simple CRC validation test for RTCM frames from Geo++ SAPOS
"""

import sys
import crcmod
from datetime import datetime, timezone
from ntrip_to_rinex_nav_advanced import RTCMFrameExtractor
import ntrip_client


def main():
    print("Testing CRC validation with actual Geo++ SAPOS stream\n")
    
    # Connect and collect data
    ntrip_url = "ntrip://ZSS-EPH-DE@caster.gepos.sapos.de:2101"
    client = ntrip_client.NTRIPClient(ntrip_url, timeout=30)
    
    print("Connecting...")
    try:
        client.connect()
    except Exception as e:
        print(f"Failed to connect: {e}")
        return
    
    print("Connected. Collecting data for 10 seconds...\n")
    
    # Collect raw data
    raw_data = b''
    chunk_count = 0
    
    for i in range(40):  # Try 40 times with 0.25 second timeout
        try:
            chunk = client.read_data(timeout=0.25)
            if chunk:
                raw_data += chunk
                chunk_count += 1
                print(f"  Chunk {chunk_count}: {len(chunk)} bytes (total: {len(raw_data)})")
        except:
            pass
    
    client.disconnect()
    
    print(f"\nTotal collected: {len(raw_data)} bytes in {chunk_count} chunks\n")
    
    if len(raw_data) == 0:
        print("ERROR: No data collected!")
        return
    
    # Try to extract frames
    extractor = RTCMFrameExtractor()
    extractor.add_data(raw_data)
    
    print("Analyzing frames with RTCMFrameExtractor:\n")
    
    frame_count = 0
    msg_types = {}
    
    for msg_type, msg_data in extractor.extract_frames():
        frame_count += 1
        msg_types[msg_type] = msg_types.get(msg_type, 0) + 1
        
        if frame_count <= 5:
            print(f"Frame {frame_count}: Message type {msg_type}, Data length {len(msg_data)}")
    
    stats = extractor.get_stats()
    
    print(f"\n═" * 60)
    print("RESULTS")
    print(f"═" * 60)
    print(f"Frames successfully extracted: {frame_count}")
    print(f"CRC errors encountered: {stats['crc_errors']}")
    print(f"Bytes skipped: {extractor.skip_count if hasattr(extractor, 'skip_count') else 'N/A'}")
    print(f"\nMessage types found:")
    for msg_type in sorted(msg_types.keys()):
        print(f"  Type {msg_type}: {msg_types[msg_type]} frames")
    
    if frame_count > 0:
        print(f"\n✓ SUCCESS! Extracted {frame_count} valid RTCM frames")
    else:
        print(f"\n✗ FAIL! Could not extract any valid frames")
        print(f"Check CRC validation logic")


if __name__ == '__main__':
    main()
