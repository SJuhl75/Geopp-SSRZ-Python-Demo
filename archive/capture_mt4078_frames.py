#!/usr/bin/env python3
"""
MT4078 Frame Capture - Save real MT4078 frames for analysis.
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
            request += "User-Agent: MT4078 Capture/1.0\r\n"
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
    """Extract RTCM frames."""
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
    
    return frames, buffer[i:]


def main():
    print("MT4078 Frame Capture for Analysis\n")
    
    host = 'caster.gepos.sapos.de'
    mountpoint = 'ZSS-EPH-DE'
    
    print(f"Connecting to {host}:{mountpoint}...\n")
    
    client = NTRIPClient(host, 2101)
    if not client.connect(mountpoint):
        print("[ERROR] Failed to connect")
        return False
    
    print("[OK] Connected\n")
    print("Capturing MT4078 frames for decoding analysis...\n")
    
    start_time = time.time()
    buffer = b''
    
    mt4078_frames = []
    
    while time.time() - start_time < 120:
        chunk = client.read_data(timeout=2)
        if not chunk:
            continue
        
        frames, buffer = extract_rtcm_frames(chunk, buffer)
        
        for msg_type, frame_data in frames:
            if msg_type == 4078:
                mt4078_frames.append(frame_data)
                print(f"[MT4078 #{len(mt4078_frames)}] {len(frame_data):2d} bytes: {frame_data.hex()}")
    
    client.disconnect()
    
    elapsed = time.time() - start_time
    
    print(f"\n{'='*70}")
    print(f"Capture Results ({elapsed:.1f}s)")
    print(f"{'='*70}\n")
    
    print(f"Total MT4078 frames captured: {len(mt4078_frames)}\n")
    
    if mt4078_frames:
        # Analyze first frame in detail
        frame = mt4078_frames[0]
        payload = frame[3:-3]
        
        print(f"First Frame Analysis:")
        print(f"  Full frame hex: {frame.hex()}")
        print(f"  Frame size: {len(frame)} bytes")
        print(f"  Payload: {payload.hex()}\n")
        
        # Extract message type
        byte0 = payload[0]
        byte1 = payload[1]
        msg_type_val = ((byte0 & 0xFF) << 4) | ((byte1 >> 4) & 0x0F)
        msg_type = msg_type_val & 0xFFF
        
        print(f"Message Type Extraction:")
        print(f"  Byte 0: {byte0:08b} ({byte0:02x})")
        print(f"  Byte 1: {byte1:08b} ({byte1:02x})")
        print(f"  Extracted: {msg_type_val:012b} = MT{msg_type}")
        
        # Try to parse as MT4078
        if msg_type == 4078:
            print(f"\n✓ Confirmed MT4078 Grid Point Mask!\n")
            
            # Parse basic structure
            binary = ''.join(f'{b:08b}' for b in payload)
            
            epoch = int(binary[12:32], 2)
            iode = int(binary[33:41], 2)
            
            # Signed fields
            delta_lat = int(binary[41:56], 2)
            if delta_lat >= (1 << 14):
                delta_lat -= (1 << 15)
            delta_lon = int(binary[56:71], 2)
            if delta_lon >= (1 << 14):
                delta_lon -= (1 << 15)
            
            lat_sp = int(binary[71:83], 2)
            lon_sp = int(binary[83:95], 2)
            num_pts = int(binary[95:107], 2)
            
            print(f"Decoded Parameters:")
            print(f"  IODE:         {iode}")
            print(f"  Epoch:        {epoch} seconds")
            print(f"  Δ Latitude:   {delta_lat:+7d} → {delta_lat * 90.0/(1<<14):+.6f}°")
            print(f"  Δ Longitude:  {delta_lon:+7d} → {delta_lon * 360.0/(1<<15):+.6f}°")
            print(f"  Lat Spacing:  {lat_sp:4d} → {(lat_sp+1)*0.01:.5f}° ({(lat_sp+1)*0.01*111:.1f} km)")
            print(f"  Lon Spacing:  {lon_sp:4d} → {(lon_sp+1)*0.01:.5f}° ({(lon_sp+1)*0.01*80:.1f} km)")
            print(f"  Grid Points:  {num_pts}")
        else:
            print(f"\n⚠️  This is MT{msg_type}, not MT4078!")
            print(f"The extraction logic or frame data may be incorrect.")
    
    return len(mt4078_frames) > 0


if __name__ == '__main__':
    success = main()
    sys.exit(0 if success else 1)
