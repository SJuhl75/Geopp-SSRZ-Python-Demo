#!/usr/bin/env python3
"""
Diagnostic tool for NTRIP stream analysis

This script connects to an NTRIP caster and analyzes the raw byte stream
to diagnose why RTCM frames aren't being extracted properly.
"""

import sys
import time
import argparse
from collections import defaultdict
import ntrip_client


def analyze_stream(host, port, mountpoint, duration=30):
    """Analyze raw NTRIP stream for diagnostic purposes.
    
    :param host: NTRIP caster hostname
    :param port: NTRIP caster port
    :param mountpoint: NTRIP mountpoint name
    :param duration: Analysis duration in seconds
    """
    
    print(f"╔════════════════════════════════════════════════════════════════╗")
    print(f"║ NTRIP Stream Diagnostic Tool                                   ║")
    print(f"╚════════════════════════════════════════════════════════════════╝\n")
    
    ntrip_url = f"ntrip://{mountpoint}@{host}:{port}"
    client = ntrip_client.NTRIPClient(ntrip_url)
    
    print(f"Connecting to {host}:{port}/{mountpoint}...\n")
    
    try:
        client.connect()
        
        raw_data = b''
        preamble_count = 0
        byte_stats = defaultdict(int)
        start_time = time.time()
        
        print(f"Collecting data for {duration} seconds...\n")
        
        while time.time() - start_time < duration:
            chunk = client.read_data(timeout=5)
            
            if chunk:
                raw_data += chunk
                print(f"[{time.time() - start_time:5.1f}s] Received {len(chunk):6d} bytes, "
                      f"Total: {len(raw_data):8d} bytes", end='\r')
            elif not client.connected:
                print("\nConnection closed")
                break
        
        print("\n")
        
        # Analyze the data
        print("═" * 70)
        print("STREAM ANALYSIS")
        print("═" * 70)
        print(f"Total bytes received: {len(raw_data)}")
        
        # Count preambles
        preamble_count = raw_data.count(b'\xd3')
        print(f"Preamble bytes (0xD3) found: {preamble_count}")
        print(f"Density: {preamble_count / max(1, len(raw_data)) * 100:.2f}%")
        
        # Check if data is mostly 0xD3 or varied
        byte_histogram = defaultdict(int)
        for byte in raw_data:
            byte_histogram[byte] += 1
        
        most_common = sorted(byte_histogram.items(), key=lambda x: x[1], reverse=True)[:10]
        
        print(f"\nMost common bytes:")
        for byte_val, count in most_common:
            pct = count / len(raw_data) * 100
            if 32 <= byte_val <= 126:
                char = chr(byte_val)
            else:
                char = '?'
            print(f"  0x{byte_val:02X} ({char:1}): {count:8d} ({pct:5.1f}%)")
        
        # Look for patterns
        print(f"\nPattern Analysis:")
        
        # Check for RTCM frame structure at each preamble position
        valid_frames = 0
        invalid_length = 0
        
        idx = 0
        while idx < len(raw_data) - 2:
            idx = raw_data.find(b'\xd3', idx)
            if idx == -1:
                break
            
            # Try to parse as RTCM header
            if idx + 2 < len(raw_data):
                header = raw_data[idx:idx+3]
                # Extract length (10 bits)
                msg_len = ((header[1] & 0x03) << 8) | header[2]
                
                if 1 <= msg_len <= 1024:
                    # Looks valid
                    frame_size = msg_len + 6
                    if idx + frame_size <= len(raw_data):
                        valid_frames += 1
                else:
                    invalid_length += 1
            
            idx += 1
        
        print(f"  Potential valid frames: {valid_frames}")
        print(f"  Invalid message lengths: {invalid_length}")
        print(f"  Preamble false positive rate: {invalid_length / max(1, preamble_count) * 100:.1f}%")
        
        # Show first few bytes in hex
        print(f"\nFirst 128 bytes (hex):")
        hex_str = ' '.join(f"{b:02X}" for b in raw_data[:128])
        # Format in rows
        for i in range(0, len(hex_str), 48):
            print(f"  {hex_str[i:i+48]}")
        
        # Check if this looks like RTCM or something else
        print(f"\n═" * 70)
        print("DIAGNOSIS")
        print("═" * 70)
        
        if preamble_count == 0:
            print("⚠️  NO PREAMBLES FOUND - Stream may not be RTCM format")
            print("   Check: Is the mountpoint broadcasting RTCM messages?")
            print("   Try: Different mountpoint or NTRIP caster")
        elif invalid_length / max(1, preamble_count) > 0.5:
            print("⚠️  MANY INVALID LENGTHS - Stream may be corrupted or wrong format")
            print("   Most 0xD3 bytes are probably NOT frame starts")
            print("   Check: NTRIP stream encoding, network quality")
        else:
            print("✓ Stream looks like valid RTCM format")
            print(f"  Approximately {valid_frames} frames could be extracted")
        
        client.disconnect()
        
    except KeyboardInterrupt:
        print("\nInterrupted by user")
        client.disconnect()
    except Exception as e:
        print(f"Error: {e}")
        client.disconnect()


def main():
    parser = argparse.ArgumentParser(
        description='Analyze NTRIP stream to diagnose RTCM extraction issues'
    )
    parser.add_argument('--host', default='caster.gepos.sapos.de',
                       help='NTRIP caster hostname')
    parser.add_argument('--port', type=int, default=2101,
                       help='NTRIP caster port')
    parser.add_argument('--mountpoint', default='ZSS-EPH-DE',
                       help='NTRIP mountpoint')
    parser.add_argument('--duration', '-d', type=int, default=30,
                       help='Analysis duration in seconds (default: 30)')
    
    args = parser.parse_args()
    
    analyze_stream(args.host, args.port, args.mountpoint, args.duration)


if __name__ == '__main__':
    main()
