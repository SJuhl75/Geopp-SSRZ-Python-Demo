#!/usr/bin/env python3
"""
MT4078 Binary Decoder - Extract actual parameter values from real frames.

MT4078 Structure (RTCM 3.3 Section 10.6):
Bits  0-11:  Message Type (4078)
Bits 12-31:  GNSS Epoch Time (20 bits)
Bit  32:     Multiple Update Indicator (1 bit)
Bits 33-40:  IODE - Issue of Data Ephemeris (8 bits)
Bits 41-55:  Δ Latitude (15 bits, signed)
Bits 56-70:  Δ Longitude (15 bits, signed)
Bits 71-82:  Latitude Spacing (12 bits)
Bits 83-94:  Longitude Spacing (12 bits)
Bits 95-106: Number of grid points (12 bits)
Bits 107+:   Grid point mask (1 bit per point)
"""

import socket
import time
import sys
import struct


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
            request += "User-Agent: MT4078 Decoder/1.0\r\n"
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


class BitReader:
    """Read bits from a byte array."""
    
    def __init__(self, data):
        self.data = data
        self.bit_pos = 0
    
    def read(self, num_bits):
        """Read num_bits and return as integer."""
        value = 0
        for i in range(num_bits):
            byte_idx = self.bit_pos // 8
            bit_idx = 7 - (self.bit_pos % 8)
            
            if byte_idx >= len(self.data):
                raise ValueError(f"Not enough bits available")
            
            bit = (self.data[byte_idx] >> bit_idx) & 1
            value = (value << 1) | bit
            self.bit_pos += 1
        
        return value
    
    def read_signed(self, num_bits):
        """Read num_bits as signed integer."""
        value = self.read(num_bits)
        # Sign extend
        if value >= (1 << (num_bits - 1)):
            value -= (1 << num_bits)
        return value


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


def decode_mt4078(frame_data):
    """Decode MT4078 message - extract all parameter values.
    
    Args:
        frame_data: Raw RTCM frame (including sync 0xD3 and CRC)
    
    Returns:
        dict with decoded parameters, or None
    """
    try:
        if len(frame_data) < 20:
            return None
        
        # Extract payload (skip 3-byte RTCM header, skip 3-byte CRC)
        payload = frame_data[3:-3]
        
        if len(payload) < 14:  # Minimum payload for MT4078
            return None
        
        try:
            reader = BitReader(payload)
        except Exception as e:
            print(f"[DEBUG] BitReader init failed: {e}")
            return None
        
        # Parse fields according to RTCM 3.3 spec
        msg_type = reader.read(12)
        if msg_type != 4078:
            return None
        
        epoch_time = reader.read(20)       # 0-604799 seconds
        multi_update = reader.read(1)      # 0 or 1
        iode = reader.read(8)              # 0-255
        delta_lat_raw = reader.read_signed(15)   # Signed
        delta_lon_raw = reader.read_signed(15)   # Signed
        lat_spacing_raw = reader.read(12)        # Unsigned
        lon_spacing_raw = reader.read(12)        # Unsigned
        num_points = reader.read(12)             # 0-4096
        
        # Read grid point mask
        points_mask = []
        for i in range(min(num_points, 256)):  # Cap for safety
            bit = reader.read(1)
            points_mask.append(bit)
        
        # Convert to physical values using RTCM scaling
        # Latitude scale: 90° / 2^14 ≈ 0.00549316406 °/unit
        # Longitude scale: 360° / 2^15 ≈ 0.01098632813 °/unit
        lat_scale = 90.0 / (1 << 14)
        lon_scale = 360.0 / (1 << 15)
        
        delta_lat = delta_lat_raw * lat_scale
        delta_lon = delta_lon_raw * lon_scale
        
        # Spacing: (N+1) × 0.01 degrees
        lat_spacing = (lat_spacing_raw + 1) * 0.01
        lon_spacing = (lon_spacing_raw + 1) * 0.01
        
        # Convert to km (approximate)
        lat_spacing_km = lat_spacing * 111.0  # 1° latitude ≈ 111 km
        lon_spacing_km = lon_spacing * 80.0   # 1° longitude ≈ 80-90 km (mid-lat)
        
        active_points = sum(points_mask)
        
        return {
            'msg_type': msg_type,
            'epoch_time': epoch_time,
            'multi_update': multi_update,
            'iode': iode,
            'delta_latitude_deg': delta_lat,
            'delta_latitude_raw': delta_lat_raw,
            'delta_longitude_deg': delta_lon,
            'delta_longitude_raw': delta_lon_raw,
            'latitude_spacing_deg': lat_spacing,
            'latitude_spacing_km': lat_spacing_km,
            'latitude_spacing_raw': lat_spacing_raw,
            'longitude_spacing_deg': lon_spacing,
            'longitude_spacing_km': lon_spacing_km,
            'longitude_spacing_raw': lon_spacing_raw,
            'num_points': num_points,
            'num_active': active_points,
            'points_mask': points_mask[:min(num_points, 256)],
            'payload_hex': payload.hex(),
        }
    
    except Exception as e:
        return None


def main():
    print("""
╔════════════════════════════════════════════════════════════════╗
║    MT4078 Binary Parameter Decoder                             ║
║    Geo++ SAPOS ZSS-EPH-DE Grid Point Configuration             ║
╚════════════════════════════════════════════════════════════════╝
    """)
    
    host = 'caster.gepos.sapos.de'
    mountpoint = 'ZSS-EPH-DE'
    
    print(f"Connecting to {host}:{mountpoint}...\n")
    
    client = NTRIPClient(host, 2101)
    if not client.connect(mountpoint):
        print("[ERROR] Failed to connect")
        return False
    
    print("[OK] Connected\n")
    print("Collecting MT4078 frames...\n")
    
    start_time = time.time()
    buffer = b''
    
    mt4078_data = []
    
    while time.time() - start_time < 90:
        chunk = client.read_data(timeout=2)
        if not chunk:
            continue
        
        frames, buffer = extract_rtcm_frames(chunk, buffer)
        
        for msg_type, frame_data in frames:
            if msg_type == 4078:
                params = decode_mt4078(frame_data)
                if params:
                    mt4078_data.append(params)
    
    client.disconnect()
    
    elapsed = time.time() - start_time
    
    # Print results
    print(f"\n{'='*70}")
    print(f"MT4078 Decoded Parameters ({elapsed:.1f}s)")
    print(f"{'='*70}\n")
    
    print(f"Total frames captured: {len(mt4078_data)}\n")
    
    if not mt4078_data:
        print("[INFO] No MT4078 frames decoded.")
        return False
    
    # Show all unique configurations
    unique_configs = {}
    for params in mt4078_data:
        key = (params['iode'], params['num_points'], params['latitude_spacing_deg'])
        if key not in unique_configs:
            unique_configs[key] = params
    
    print(f"Unique grid configurations: {len(unique_configs)}\n")
    
    # Detailed output for each unique config
    for idx, params in enumerate(unique_configs.values(), 1):
        print(f"{'─'*70}")
        print(f"Configuration #{idx}")
        print(f"{'─'*70}\n")
        
        print(f"RTCM Header:")
        print(f"  Message Type:        MT{params['msg_type']}")
        print(f"  Epoch Time:          {params['epoch_time']} seconds")
        print(f"  Multi-Update:        {params['multi_update']}")
        print(f"  IODE:                {params['iode']}\n")
        
        print(f"Grid Origin (Δ Lat/Lon):")
        print(f"  Δ Latitude:          {params['delta_latitude_deg']:+.6f}°")
        print(f"                       (raw: {params['delta_latitude_raw']:+6d}, scale: {90.0/(1<<14):.8f}°/unit)")
        print(f"  Δ Longitude:         {params['delta_longitude_deg']:+.6f}°")
        print(f"                       (raw: {params['delta_longitude_raw']:+6d}, scale: {360.0/(1<<15):.8f}°/unit)\n")
        
        print(f"Grid Spacing:")
        print(f"  Latitude:            {params['latitude_spacing_deg']:.5f}° ({params['latitude_spacing_km']:.2f} km)")
        print(f"                       (raw: {params['latitude_spacing_raw']}, formula: (N+1)×0.01°)")
        print(f"  Longitude:           {params['longitude_spacing_deg']:.5f}° ({params['longitude_spacing_km']:.2f} km)")
        print(f"                       (raw: {params['longitude_spacing_raw']}, formula: (N+1)×0.01°)\n")
        
        print(f"Grid Points:")
        print(f"  Total Defined:       {params['num_points']}")
        print(f"  Active (mask=1):     {params['num_active']}")
        print(f"  Inactive (mask=0):   {params['num_points'] - params['num_active']}\n")
        
        # Show grid map
        if params['num_points'] > 0:
            cols = int((params['num_points'] ** 0.5) + 1)
            rows = (params['num_points'] + cols - 1) // cols
            print(f"Grid Layout ({rows}×{cols} conceptual):\n")
            
            mask_str = ''.join(['●' if p else '○' for p in params['points_mask']])
            for i in range(0, len(mask_str), cols):
                print(f"  {mask_str[i:i+cols]}")
            
            print(f"\n  ● = Active (in MT4080/4081 corrections)")
            print(f"  ○ = Defined but inactive\n")
        
        # Payload analysis
        payload_len = len(bytes.fromhex(params['payload_hex']))
        print(f"Payload Analysis:")
        print(f"  Payload Size:        {payload_len} bytes")
        print(f"  First 32 bytes:      {params['payload_hex'][:64]}\n")
    
    # Summary statistics
    print(f"\n{'='*70}")
    print("Parameter Statistics")
    print(f"{'='*70}\n")
    
    iodes = [p['iode'] for p in mt4078_data]
    spacings_lat = [p['latitude_spacing_deg'] for p in mt4078_data]
    spacings_lon = [p['longitude_spacing_deg'] for p in mt4078_data]
    
    print("IODE Distribution:")
    for iode in sorted(set(iodes)):
        count = iodes.count(iode)
        print(f"  {iode:3d}: {count:2d} frames")
    
    print("\nLatitude Spacing Distribution:")
    for spacing in sorted(set(spacings_lat)):
        count = spacings_lat.count(spacing)
        print(f"  {spacing:.5f}° ({spacing*111.0:6.2f} km): {count:2d} frames")
    
    print("\nLongitude Spacing Distribution:")
    for spacing in sorted(set(spacings_lon)):
        count = spacings_lon.count(spacing)
        print(f"  {spacing:.5f}° ({spacing*80.0:6.2f} km): {count:2d} frames")
    
    print(f"\n{'='*70}")
    print("RTCM 3.3 Reference (Section 10.6)")
    print(f"{'='*70}\n")
    print("""
Parameter Scaling:
  Δ Latitude:      15 bits signed, scale = 90/2^14 = 0.00549316406 °/unit
  Δ Longitude:     15 bits signed, scale = 360/2^15 = 0.01098632813 °/unit
  Lat Spacing:     12 bits unsigned, (N+1)×0.01 degrees → 0.01° to 40.96°
  Lon Spacing:     12 bits unsigned, (N+1)×0.01 degrees → 0.01° to 40.96°
  Grid Points:     12 bits unsigned → 0 to 4096 points per epoch

Grid Point Mask:
  One bit per grid point (up to 4096)
  Bit = 1: Point included in MT4080 (ionosphere) and MT4081 (troposphere)
  Bit = 0: Point defined but no corrections in this epoch

IODE Synchronization:
  8-bit value that must match MT1019 (GPS ephemeris) IODE
  Changes when grid definition or ephemeris data changes
    """)
    
    return True


if __name__ == '__main__':
    success = main()
    sys.exit(0 if success else 1)
