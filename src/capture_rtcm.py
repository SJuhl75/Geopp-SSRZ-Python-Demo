#!/usr/bin/env python3
"""
Capture raw RTCM messages from VRS server for analysis.
"""

import socket
import sys
import struct

def capture_rtcm(host='127.0.0.1', port=2103, mount='VRS', duration=10):
    """Capture RTCM messages from NTRIP server."""
    
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.connect((host, port))
    
    # Send NTRIP request
    request = f"GET /{mount} HTTP/1.0\r\nUser-Agent: RTCM3-Capture/1.0\r\n\r\n"
    sock.sendall(request.encode())
    
    # Read response
    response = b''
    while b'\r\n\r\n' not in response:
        response += sock.recv(4096)
    
    print("[CAPTURE] Connected to NTRIP server", file=sys.stderr)
    
    # Extract RTCM data after headers
    header_end = response.find(b'\r\n\r\n')
    rtcm_data = response[header_end + 4:]
    
    # Receive more data
    sock.settimeout(duration)
    try:
        while True:
            chunk = sock.recv(4096)
            if not chunk:
                break
            rtcm_data += chunk
    except socket.timeout:
        pass
    
    sock.close()
    
    # Parse RTCM messages
    print(f"[CAPTURE] Received {len(rtcm_data)} bytes of RTCM data", file=sys.stderr)
    
    # RTCM3 frame start is 0xD3 (11010011)
    messages = []
    i = 0
    while i < len(rtcm_data):
        # Look for frame sync
        if rtcm_data[i:i+1] == b'\xd3':
            # Read frame length (10 bits after sync)
            if i + 3 <= len(rtcm_data):
                # Frame format: 1 byte sync + 2 bytes length/type + payload + 3 bytes CRC
                length_bits = (rtcm_data[i+1] << 8 | rtcm_data[i+2]) & 0x3FF
                frame_length = length_bits + 6  # +6 for sync, length, CRC
                
                if i + frame_length <= len(rtcm_data):
                    frame = rtcm_data[i:i+frame_length]
                    msg_type = (rtcm_data[i+1] >> 4) | ((rtcm_data[i+2] & 0xF0) << 4)
                    msg_type = msg_type >> 4  # Adjust for bit alignment
                    
                    messages.append({
                        'offset': i,
                        'length': frame_length,
                        'type': msg_type,
                        'hex': frame[:min(20, frame_length)].hex(),
                    })
                    i += frame_length
                else:
                    i += 1
            else:
                i += 1
        else:
            i += 1
    
    print(f"[CAPTURE] Found {len(messages)} RTCM messages", file=sys.stderr)
    print()
    
    # Print summary
    from collections import defaultdict
    msg_types = defaultdict(int)
    for msg in messages:
        msg_types[msg['type']] += 1
    
    print("Message Type Summary:")
    for msg_type in sorted(msg_types.keys()):
        print(f"  MT{msg_type}: {msg_types[msg_type]} messages")
    
    print()
    print("First 20 messages:")
    for i, msg in enumerate(messages[:20]):
        print(f"  [{i}] Offset={msg['offset']:6d} Length={msg['length']:3d} Type={msg['type']:4d} Hex={msg['hex']}")
    
    # Print raw hex dump of first message
    if messages:
        first_msg_offset = messages[0]['offset']
        first_msg_length = messages[0]['length']
        first_msg_data = rtcm_data[first_msg_offset:first_msg_offset + first_msg_length]
        
        print()
        print(f"First message (MT{messages[0]['type']}) raw bytes:")
        print("  " + ' '.join(f"{b:02x}" for b in first_msg_data))
        print()
        print(f"  ASCII: {repr(first_msg_data)}")

if __name__ == '__main__':
    capture_rtcm(duration=5)
