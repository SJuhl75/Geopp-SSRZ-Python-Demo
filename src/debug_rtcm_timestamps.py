#!/usr/bin/env python3
"""
Debug script to capture and analyze RTCM3 message timestamps.
Run the VRS server and pipe output to this script to see embedded timestamps.
"""

import struct
import sys
from datetime import datetime, timezone

def decode_rtcm3_mt1001(frame_bytes):
    """Extract timestamp from MT1001 message."""
    if len(frame_bytes) < 8:
        return None
    
    # RTCM3 MT1001 structure (after 12-bit message type):
    # Reference station ID: 12 bits
    # GPS TOW: 30 bits (milliseconds)
    # Synchronization bit: 1 bit
    # Number of satellites: 5 bits
    
    # Skip preamble (1), length (2), read from bit position 24 (after msg_type + ref_sta)
    try:
        # Extract GPS week and TOW from the message
        # This is a simplified parse - MT1001 is complex
        # The TOW is embedded in the RTCM3 frame
        pass
    except:
        return None
    
    return None

def process_rtcm_frames():
    """Monitor RTCM frames from server output."""
    gps_epoch = 315964800  # 1980-01-06 in Unix epoch
    leap_seconds = 18
    
    frame_count = 0
    while True:
        try:
            line = sys.stdin.readline()
            if not line:
                break
            
            # Look for VRS debug output
            if '[VRS-GPS-TIME]' in line:
                frame_count += 1
                print(f"[FRAME {frame_count}] {line.strip()}")
                
                # Parse the debug output
                # Format: [VRS-GPS-TIME] UTC=2026-01-21T00:16:43.999809034, leap_sec=18, GPS_week=2367, GPS_sow=258943.255
                if 'GPS_sow=' in line:
                    try:
                        sow_str = line.split('GPS_sow=')[1].strip()
                        gps_sow = float(sow_str)
                        
                        # Convert GPS time to UTC equivalent
                        utc_from_gps = gps_epoch + gps_sow - leap_seconds
                        
                        print(f"  -> GPS SOW: {gps_sow:.3f}s, UTC equivalent: {datetime.fromtimestamp(utc_from_gps, tz=timezone.utc).isoformat()}")
                    except:
                        pass
        except KeyboardInterrupt:
            break
        except Exception as e:
            print(f"Error: {e}", file=sys.stderr)
    
    print(f"\nProcessed {frame_count} frames", file=sys.stderr)

if __name__ == '__main__':
    print("Monitoring RTCM3 frame timestamps. Press Ctrl+C to exit.", file=sys.stderr)
    process_rtcm_frames()
