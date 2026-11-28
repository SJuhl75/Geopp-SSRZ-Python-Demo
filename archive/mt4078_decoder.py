#!/usr/bin/env python3
"""
MT4078 Grid Point Configuration - Production Decoder

Decodes MT4078 messages from ZSS-EPH-DE stream and extracts:
  - Grid origin (latitude, longitude)
  - Grid spacing (latitude, longitude)
  - Number of grid points
  - Active point mask
  - IODE synchronization value

Usage:
  python mt4078_decoder.py [--duration 120] [--verbose]
"""

import socket
import time
import sys
import argparse


class NTRIPClient:
    """NTRIP client for SSR stream access."""
    
    def __init__(self, host='caster.gepos.sapos.de', port=2101):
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
            request += "User-Agent: MT4078 Decoder/1.0\r\n"
            request += "Connection: close\r\n\r\n"
            
            self.socket.sendall(request.encode())
            response = self.socket.recv(1024).decode('latin-1', errors='ignore')
            
            return '200' in response or 'RTCM3' in response
        except Exception as e:
            print(f"[ERROR] Connection failed: {e}", file=sys.stderr)
            return False
        finally:
            if self.socket and ('200' in response or 'RTCM3' in response):
                self.connected = True
            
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


class MT4078Decoder:
    """Decode MT4078 Grid Point Mask messages (RTCM 3.3 Section 10.6)."""
    
    # Scaling factors
    LAT_SCALE = 90.0 / (1 << 14)       # ±90 degrees in 15 bits
    LON_SCALE = 360.0 / (1 << 15)      # ±360 degrees in 16 bits
    SPACING_SCALE = 0.01               # 0.01 degree per unit
    
    @staticmethod
    def decode_frame(frame_bytes):
        """Decode MT4078 frame from raw RTCM data.
        
        Args:
            frame_bytes: Complete RTCM frame (including D3 sync and CRC)
        
        Returns:
            dict with decoded parameters, or None if decode fails
        """
        try:
            if len(frame_bytes) < 20:
                return None
            
            # Extract message type from buffer indices [3] and [4]
            # (This is the standard RTCM extraction formula)
            msg_word = ((frame_bytes[3] & 0x3F) << 6) | ((frame_bytes[4] >> 2) & 0x3F)
            msg_type = msg_word & 0xFFF
            
            if msg_type != 4078:
                return None
            
            # Extract payload (skip 3-byte RTCM header, skip 3-byte CRC)
            payload = frame_bytes[3:-3]
            
            if len(payload) < 14:
                return None
            
            # Build binary string
            binary = ''.join(f'{b:08b}' for b in payload)
            
            if len(binary) < 107:  # Minimum bits needed
                return None
            
            # Parse RTCM fields
            epoch_time = int(binary[12:32], 2)
            multi_update = int(binary[32], 2)
            iode = int(binary[33:41], 2)
            
            # Signed integers (delta latitude/longitude)
            delta_lat_raw = int(binary[41:56], 2)
            if delta_lat_raw >= (1 << 14):
                delta_lat_raw -= (1 << 15)
            
            delta_lon_raw = int(binary[56:71], 2)
            if delta_lon_raw >= (1 << 14):
                delta_lon_raw -= (1 << 15)
            
            # Unsigned integers (spacing and point count)
            lat_spacing_raw = int(binary[71:83], 2)
            lon_spacing_raw = int(binary[83:95], 2)
            num_points = int(binary[95:107], 2)
            
            # Parse grid point mask
            mask_bits = binary[107:107+num_points] if 107+num_points <= len(binary) else binary[107:]
            active_points = sum(1 for b in mask_bits if b == '1')
            
            # Convert to physical units
            delta_lat = delta_lat_raw * MT4078Decoder.LAT_SCALE
            delta_lon = delta_lon_raw * MT4078Decoder.LON_SCALE
            
            lat_spacing_deg = (lat_spacing_raw + 1) * MT4078Decoder.SPACING_SCALE
            lon_spacing_deg = (lon_spacing_raw + 1) * MT4078Decoder.SPACING_SCALE
            
            lat_spacing_km = lat_spacing_deg * 111.0
            lon_spacing_km = lon_spacing_deg * 80.0
            
            return {
                'msg_type': 4078,
                'epoch_time': epoch_time,
                'multi_update': multi_update,
                'iode': iode,
                'delta_latitude_deg': delta_lat,
                'delta_latitude_raw': delta_lat_raw,
                'delta_longitude_deg': delta_lon,
                'delta_longitude_raw': delta_lon_raw,
                'latitude_spacing_deg': lat_spacing_deg,
                'latitude_spacing_km': lat_spacing_km,
                'latitude_spacing_raw': lat_spacing_raw,
                'longitude_spacing_deg': lon_spacing_deg,
                'longitude_spacing_km': lon_spacing_km,
                'longitude_spacing_raw': lon_spacing_raw,
                'num_points': num_points,
                'active_points': active_points,
                'points_mask': mask_bits,
                'frame_size': len(frame_bytes),
                'payload_size': len(payload),
            }
        
        except Exception as e:
            return None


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
        
        frame = buffer[i:i+total_len]
        frames.append(frame)
        i += total_len
    
    return frames, buffer[i:]


def format_params(params):
    """Format decoded parameters for display."""
    lines = []
    lines.append(f"  IODE:             {params['iode']}")
    lines.append(f"  Epoch Time:       {params['epoch_time']} sec")
    lines.append(f"  Δ Latitude:       {params['delta_latitude_deg']:+.6f}°")
    lines.append(f"  Δ Longitude:      {params['delta_longitude_deg']:+.6f}°")
    lines.append(f"  Lat Spacing:      {params['latitude_spacing_deg']:.5f}° ({params['latitude_spacing_km']:.1f} km)")
    lines.append(f"  Lon Spacing:      {params['longitude_spacing_deg']:.5f}° ({params['longitude_spacing_km']:.1f} km)")
    lines.append(f"  Grid Points:      {params['num_points']} total, {params['active_points']} active")
    return '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser(description='MT4078 Grid Point Configuration Decoder')
    parser.add_argument('--duration', type=int, default=120, help='Capture duration (seconds)')
    parser.add_argument('--verbose', action='store_true', help='Show detailed output')
    parser.add_argument('--host', default='caster.gepos.sapos.de', help='NTRIP host')
    parser.add_argument('--mountpoint', default='ZSS-EPH-DE', help='NTRIP mountpoint')
    
    args = parser.parse_args()
    
    print(f"MT4078 Grid Point Configuration Decoder")
    print(f"{'='*70}\n")
    
    print(f"Connecting to {args.host}:{args.mountpoint}...")
    
    client = NTRIPClient(args.host, 2101)
    if not client.connect(args.mountpoint):
        print("[ERROR] Failed to connect")
        return False
    
    print(f"[OK] Connected\n")
    
    start_time = time.time()
    buffer = b''
    
    mt4078_frames = []
    unique_configs = {}
    
    print(f"Collecting MT4078 frames for {args.duration} seconds...\n")
    
    try:
        while time.time() - start_time < args.duration:
            chunk = client.read_data(timeout=2)
            if not chunk:
                continue
            
            frames, buffer = extract_rtcm_frames(chunk, buffer)
            
            for frame_data in frames:
                params = MT4078Decoder.decode_frame(frame_data)
                if params:
                    mt4078_frames.append(params)
                    
                    # Track unique configurations
                    config_key = (params['iode'], params['num_points'], 
                                 params['latitude_spacing_deg'], params['longitude_spacing_deg'])
                    if config_key not in unique_configs:
                        unique_configs[config_key] = params
                    
                    if args.verbose:
                        print(f"[MT4078 #{len(mt4078_frames)}] IODE={params['iode']}, Points={params['num_points']}")
    
    except KeyboardInterrupt:
        print("\n[Interrupted by user]")
    
    finally:
        client.disconnect()
    
    elapsed = time.time() - start_time
    
    # Print results
    print(f"\n{'='*70}")
    print(f"Results ({elapsed:.1f}s)")
    print(f"{'='*70}\n")
    
    print(f"Total MT4078 frames: {len(mt4078_frames)}")
    print(f"Unique configurations: {len(unique_configs)}\n")
    
    if not mt4078_frames:
        print("[INFO] No MT4078 frames received in stream.")
        return False
    
    # Show details of each unique configuration
    for config_num, params in enumerate(unique_configs.values(), 1):
        print(f"Configuration #{config_num}:")
        print(format_params(params))
        print()
    
    # Statistics
    print(f"Update Frequency:")
    if len(mt4078_frames) > 1:
        avg_interval = elapsed / (len(mt4078_frames) - 1)
        print(f"  Average interval: {avg_interval:.1f} seconds")
        print(f"  Rate: {len(mt4078_frames)/elapsed:.3f} Hz")
    else:
        print(f"  Only 1 frame received")
    
    return True


if __name__ == '__main__':
    success = main()
    sys.exit(0 if success else 1)
