#!/usr/bin/env python3
"""
MT4078 Quick Test - Simple parameter extraction from real stream frames.
"""

import socket
import time
import sys


class NTRIPClient:
    def __init__(self, host, port=2101):
        self.host = host
        self.port = port
        self.socket = None
        self.connected = False
        
    def connect(self, mountpoint):
        try:
            self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.socket.settimeout(10)
            self.socket.connect((self.host, self.port))
            
            request = f"GET /{mountpoint} HTTP/1.0\r\n"
            request += f"Host: {self.host}:{self.port}\r\n"
            request += "User-Agent: MT4078 Test/1.0\r\n"
            request += "Connection: close\r\n\r\n"
            
            self.socket.sendall(request.encode())
            response = self.socket.recv(1024).decode('latin-1', errors='ignore')
            
            if '200' in response or 'RTCM3' in response:
                self.connected = True
                return True
            return False
        except Exception as e:
            print(f"Connection failed: {e}")
            return False
            
    def read_data(self, timeout=5):
        if not self.socket:
            return None
        try:
            self.socket.settimeout(timeout)
            data = self.socket.recv(4096)
            return data if data else None
        except:
            self.connected = False
            return None
            
    def disconnect(self):
        if self.socket:
            self.socket.close()
            self.connected = False


def extract_rtcm_frames(data, buffer):
    """Extract RTCM frames from byte stream."""
    buffer += data
    frames = []
    
    i = 0
    while i < len(buffer) - 5:
        if buffer[i] != 0xD3:
            i += 1
            continue
            
        msg_len = ((buffer[i+1] & 0x03) << 8) | buffer[i+2]
        total_len = 6 + msg_len
        
        if i + total_len > len(buffer):
            break
        
        msg_word = ((buffer[i+3] & 0x3F) << 6) | ((buffer[i+4] >> 2) & 0x3F)
        msg_type = msg_word & 0xFFF
        
        frame = buffer[i:i+total_len]
        frames.append((msg_type, frame))
        i += total_len
    
    remaining = buffer[i:]
    return frames, remaining


def decode_mt4078_simple(frame_data):
    """Minimal MT4078 decoder - just extract key parameters."""
    try:
        if len(frame_data) < 20:
            return None
        
        # Payload = frame minus header (3 bytes) and CRC (3 bytes)
        payload = frame_data[3:-3]
        
        # Read first few bytes to get message type
        # Message type is in bits 0-11
        msg_type = ((payload[0] & 0x3F) << 6) | ((payload[1] >> 2) & 0x3F)
        
        if msg_type != 4078:
            return None
        
        # For now, just return frame size and structure info
        # Actual bit-level decoding is complex due to variable-length fields
        return {
            'type': 4078,
            'frame_size': len(frame_data),
            'payload_size': len(payload),
            'first_bytes_hex': payload[:16].hex(),
            'msg_type_check': msg_type,
        }
    except:
        return None


def main():
    print("MT4078 Quick Test\n")
    
    host = 'caster.gepos.sapos.de'
    mountpoint = 'ZSS-EPH-DE'
    
    print(f"Connecting to {host}:{mountpoint}...\n")
    
    client = NTRIPClient(host, 2101)
    if not client.connect(mountpoint):
        print("[ERROR] Failed to connect")
        return False
    
    print("[OK] Connected\n")
    
    start_time = time.time()
    buffer = b''
    
    mt4078_frames = []
    
    print("Listening for frames...\n")
    
    while time.time() - start_time < 90:
        chunk = client.read_data(timeout=2)
        if not chunk:
            continue
        
        frames, buffer = extract_rtcm_frames(chunk, buffer)
        
        for msg_type, frame_data in frames:
            if msg_type == 4078:
                result = decode_mt4078_simple(frame_data)
                if result:
                    mt4078_frames.append(result)
                    print(f"[MT4078 #{len(mt4078_frames)}]")
                    print(f"  Frame size: {result['frame_size']} bytes")
                    print(f"  Payload: {result['payload_size']} bytes")
                    print(f"  First 16 bytes: {result['first_bytes_hex']}\n")
    
    client.disconnect()
    
    elapsed = time.time() - start_time
    
    print(f"\n{'='*70}")
    print(f"Results ({elapsed:.1f}s)")
    print(f"{'='*70}")
    print(f"MT4078 frames captured: {len(mt4078_frames)}\n")
    
    if mt4078_frames:
        print("Frame Details:")
        for i, frame in enumerate(mt4078_frames, 1):
            print(f"  Frame {i}: {frame['frame_size']} bytes (payload: {frame['payload_size']})")
    
    return len(mt4078_frames) > 0


if __name__ == '__main__':
    success = main()
    sys.exit(0 if success else 1)
