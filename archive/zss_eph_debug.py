#!/usr/bin/env python3
"""Debug script to capture and analyze raw RTCM3 frames from ZSS-EPH-DE"""

import socket
import sys

def connect_ntrip(host, port, stream):
    """Connect to NTRIP caster"""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.connect((host, port))
    
    # Send NTRIP request
    request = f"GET /{stream} HTTP/1.1\r\nHost: {host}:{port}\r\nConnection: close\r\n\r\n"
    sock.send(request.encode())
    
    # Read HTTP response
    response = b""
    while b"\r\n\r\n" not in response:
        chunk = sock.recv(4096)
        if not chunk:
            break
        response += chunk
    
    print("[DEBUG] NTRIP response received")
    return sock

def analyze_frame(data):
    """Analyze a single frame in detail"""
    if len(data) < 6:
        return
    
    if data[0] != 0xD3:
        return
    
    # Extract using different methods
    # Method 1: (byte1 & 0x3F) << 8 | byte2
    len_m1 = ((data[1] & 0x3F) << 8) | data[2]
    
    # Method 2: (byte1 & 0x03) << 8 | byte2
    len_m2 = ((data[1] & 0x03) << 8) | data[2]
    
    # Method 3: byte1 << 8 | byte2 (raw)
    len_m3 = (data[1] << 8) | data[2]
    
    print(f"\n{'='*70}")
    print(f"Frame header analysis:")
    print(f"  Byte 0: 0x{data[0]:02X} (preamble)")
    print(f"  Byte 1: 0x{data[1]:02X} = 0b{data[1]:08b}")
    print(f"  Byte 2: 0x{data[2]:02X} = 0b{data[2]:08b}")
    print(f"  Byte 3: 0x{data[3]:02X} = 0b{data[3]:08b}")
    print(f"  Byte 4: 0x{data[4]:02X} = 0b{data[4]:08b}")
    
    print(f"\nLength extraction methods:")
    print(f"  Method 1 (len = (b1&0x3F)<<8 | b2): {len_m1} bytes -> frame = {len_m1 + 6} bytes")
    print(f"  Method 2 (len = (b1&0x03)<<8 | b2): {len_m2} bytes -> frame = {len_m2 + 6} bytes")
    print(f"  Method 3 (len = b1<<8 | b2):        {len_m3} bytes")
    
    print(f"\nMessage type extraction methods:")
    
    # If correct length is len_m1, then bytes after (0, 1, 2) are message
    # Message type starts at byte 3
    # Method A: ((data[2] & 0x03) << 8) | data[3]
    msg_a = ((data[2] & 0x03) << 8) | data[3]
    
    # Method B: ((data[3] << 2) | ((data[4] >> 6) & 0x03)) & 0x3FF
    msg_b = ((data[3] << 2) | ((data[4] >> 6) & 0x03)) & 0x3FF
    
    # Method C: data[3] << 2 | data[4] >> 6
    msg_c = data[3] << 2 | data[4] >> 6
    
    # Method D: ((data[3] & 0xFF) << 2) | ((data[4] & 0xC0) >> 6)
    msg_d = ((data[3] & 0xFF) << 2) | ((data[4] & 0xC0) >> 6)
    
    print(f"  Method A ((d2&0x03)<<8 | d3):           MT {msg_a}")
    print(f"  Method B ((d3<<2 | d4>>6) & 0x3FF):    MT {msg_b}")
    print(f"  Method C (d3<<2 | d4>>6):               MT {msg_c}")
    print(f"  Method D ((d3&0xFF)<<2 | d4>>6):       MT {msg_d}")
    
    print(f"\nExpected message types: 1019, 1020, 1042, 1045, 1046 (ephemerides)")
    
    # Check which frame size makes sense
    if len(data) >= len_m1 + 6:
        print(f"\nFrame appears to be: {len_m1 + 6} bytes (method 1)")
    if len(data) >= len_m2 + 6:
        print(f"Frame appears to be: {len_m2 + 6} bytes (method 2)")

def main():
    print("Connecting to ZSS-EPH-DE...")
    sock = connect_ntrip("caster.gepos.sapos.de", 2101, "ZSS-EPH-DE")
    
    print("Receiving and analyzing first few frames...")
    
    buffer = b""
    frame_count = 0
    
    while frame_count < 5:
        chunk = sock.recv(4096)
        if not chunk:
            break
        
        buffer += chunk
        
        # Look for frames
        while len(buffer) > 6:
            if buffer[0] == 0xD3:
                # Try to extract frame length
                len_candidate = ((buffer[1] & 0x3F) << 8) | buffer[2]
                frame_size = len_candidate + 6
                
                if frame_size > 1000:
                    # Probably wrong, skip this byte
                    buffer = buffer[1:]
                    continue
                
                if len(buffer) >= frame_size:
                    frame = buffer[:frame_size]
                    analyze_frame(frame)
                    buffer = buffer[frame_size:]
                    frame_count += 1
                else:
                    break
            else:
                buffer = buffer[1:]
    
    sock.close()

if __name__ == "__main__":
    main()
