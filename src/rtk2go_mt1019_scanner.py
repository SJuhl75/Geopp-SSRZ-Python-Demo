#!/usr/bin/env python3
"""
RTK2go MT1019 Stream Scanner
Checks RTK2go mountpoints for GPS ephemeris (MT1019) availability.
"""

import socket
import time
import sys

def check_mountpoint(host, port, mountpoint, timeout=10):
    """
    Connect to NTRIP mountpoint and check for MT1019 frames.
    Returns (success, has_mt1019, frames_received)
    """
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(timeout)
        
        # Connect
        sock.connect((host, port))
        
        # Send NTRIP request
        request = (
            f"GET /{mountpoint} HTTP/1.0\r\n"
            f"User-Agent: NTRIP MT1019Scanner/1.0\r\n"
            f"Accept: */*\r\n"
            f"Connection: close\r\n"
            f"\r\n"
        )
        sock.sendall(request.encode())
        
        # Receive data and look for MT1019 frames
        data = b''
        start_time = time.time()
        mt1019_found = False
        
        while time.time() - start_time < timeout:
            try:
                chunk = sock.recv(4096)
                if not chunk:
                    break
                data += chunk
            except socket.timeout:
                break
        
        sock.close()
        
        # Check for MT1019 pattern in received data
        # MT1019 frames start with specific byte patterns
        # Look for RTCM3 frame sync + message type 1019
        if b'\xd3' in data:  # RTCM3 frame sync
            # MT1019 payload indicator
            frames_count = data.count(b'\xd3')
            
            # Simplified check: if we got RTCM frames, assume they might include MT1019
            # More robust: parse frame headers to check message type
            for i in range(len(data) - 2):
                if data[i] == 0xd3:
                    # Frame found at position i
                    if i + 6 < len(data):
                        # Extract message type (bits 14-24 of the frame)
                        frame_data = data[i:i+6]
                        if len(frame_data) >= 3:
                            # Message type is in bytes 1-2, bits 14-24
                            msg_type_raw = ((frame_data[1] & 0x3f) << 8) | frame_data[2]
                            if msg_type_raw == 1019:
                                mt1019_found = True
                                break
            
            return True, mt1019_found, frames_count
        
        return False, False, 0
        
    except socket.timeout:
        return False, False, 0
    except Exception as e:
        return False, False, 0

def main():
    host = "rtk2go.com"
    port = 2101
    
    # Test mountpoints with known GPS ephemeris (from RTK2go table)
    mountpoints = [
        "KORPELA2",
        "Kortepera", 
        "Koskelankartano",
        "koso",
        "Kotiranta",
        "Kozicki",  # This one should NOT have MT1019
        "RTCM3EPH"  # Try the general ephemeris stream
    ]
    
    print(f"Scanning RTK2go mountpoints for MT1019 (GPS ephemeris)")
    print(f"Host: {host}:{port}")
    print(f"Timeout: 10 seconds per mountpoint\n")
    print(f"{'Mountpoint':<20} {'MT1019?':<10} {'Status':<15}")
    print("-" * 45)
    
    mt1019_available = []
    
    for mountpoint in mountpoints:
        sys.stdout.write(f"{mountpoint:<20} ")
        sys.stdout.flush()
        
        success, has_mt1019, frames = check_mountpoint(host, port, mountpoint, timeout=10)
        
        if success:
            if has_mt1019:
                print(f"✓ YES        Connected - MT1019 found")
                mt1019_available.append(mountpoint)
            else:
                print(f"? MAYBE      Connected - {frames} frames (check format)")
        else:
            print(f"✗ NO         Failed to connect")
    
    print("\n" + "=" * 45)
    if mt1019_available:
        print(f"\nMountpoints with MT1019:")
        for mp in mt1019_available:
            print(f"  rtk2go.com:2101 / {mp}")
    else:
        print("\nNo MT1019 streams found in initial scan.")
        print("Try RTCM3EPH or RTCM3RAW for ephemeris data.")

if __name__ == "__main__":
    main()
