#!/usr/bin/env python3
"""Simple RTCM capture - just dump hex bytes."""

import socket
import sys
import time

sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
sock.connect(('127.0.0.1', 2103))

# Send NTRIP request
request = b"GET /VRS HTTP/1.0\r\nUser-Agent: test\r\n\r\n"
sock.sendall(request)

# Read headers
response = b''
while b'\r\n\r\n' not in response:
    chunk = sock.recv(4096)
    if not chunk:
        break
    response += chunk

header_end = response.find(b'\r\n\r\n')
print(f"[OK] Connected, header_end at {header_end}", file=sys.stderr, flush=True)

# Receive RTCM data
rtcm_data = response[header_end + 4:]
print(f"[OK] Got {len(rtcm_data)} bytes in handshake", file=sys.stderr, flush=True)

sock.settimeout(3)
count = 0
try:
    while count < 5:  # Get 5 chunks
        chunk = sock.recv(4096)
        if not chunk:
            break
        rtcm_data += chunk
        print(f"[CHUNK {count}] +{len(chunk)} bytes, total={len(rtcm_data)}", file=sys.stderr, flush=True)
        count += 1
except socket.timeout:
    pass

sock.close()

print(f"\n[FINAL] Captured {len(rtcm_data)} bytes total", file=sys.stderr, flush=True)
print(f"\nFirst 200 bytes (hex):", file=sys.stderr, flush=True)
print(rtcm_data[:200].hex(), file=sys.stderr, flush=True)

print(f"\nSearching for 0xD3 frame markers:", file=sys.stderr, flush=True)
count = 0
for i, byte in enumerate(rtcm_data[:500]):
    if byte == 0xD3:
        # Try to parse frame length
        if i + 3 <= len(rtcm_data):
            len_bits = ((rtcm_data[i+1] & 0x03) << 8) | rtcm_data[i+2]
            msg_type = ((rtcm_data[i+1] & 0xFC) >> 2) | ((rtcm_data[i+2] & 0xC0) >> 6) << 6
            print(f"  [Frame {count}] Offset={i} FrameLen~{len_bits} Type~{msg_type}", file=sys.stderr, flush=True)
            count += 1

print(f"\nRaw bytes dump (first 500):", file=sys.stderr, flush=True)
for i in range(0, min(500, len(rtcm_data)), 32):
    hex_str = rtcm_data[i:i+32].hex()
    ascii_str = ''.join(chr(b) if 32 <= b < 127 else '.' for b in rtcm_data[i:i+32])
    print(f"{i:04x}: {hex_str:<64} {ascii_str}", file=sys.stderr, flush=True)
