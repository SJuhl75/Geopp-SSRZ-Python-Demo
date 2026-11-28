#!/usr/bin/env python3
"""
MT4078 Grid Point Configuration - Detailed Parameter Debugger

This script connects to ZSS-EPH-DE and extracts detailed parameters
from MT4078 (Grid Point Mask) messages, decoding actual values.

MT4078 Binary Structure (RTCM 3.3 Section 10.6):
┌─────────────────────────────────────────────────────────────┐
│ Field                    Bits  Type        Range             │
├─────────────────────────────────────────────────────────────┤
│ Message Type             12    uint        4078              │
│ Epoch Time (GNSS Sec)    20    uint        0-604799          │
│ Multiple Update Indicator 1    bit         0-1               │
│ Issue of Data (IODE)      8    uint        0-255             │
│ Delta Latitude           15    sint        -180 to +180 deg  │
│ Delta Longitude          15    sint        -360 to +360 deg  │
│ Latitude Spacing         12    uint        1-10000 km scale  │
│ Longitude Spacing        12    uint        1-10000 km scale  │
│ Number of Points         12    uint        1-4096 points     │
│ Grid Point Mask      variable  bitfield    1 bit per point   │
│ Reserved              5    bits        0                    │
└─────────────────────────────────────────────────────────────┘

Note: Lat/Lon/Spacing use fixed-point representations with
built-in scaling factors. See RTCM 3.3 for conversion formulas.
"""

import socket
import time
import sys
import struct
from datetime import datetime
from collections import defaultdict


class NTRIPClient:
    """Basic NTRIP client for stream access."""
    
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
            request += "User-Agent: MT4078 Debugger/1.0\r\n"
            request += "Connection: close\r\n\r\n"
            
            self.socket.sendall(request.encode())
            response = self.socket.recv(1024).decode('latin-1', errors='ignore')
            
            if '200' in response or 'RTCM3' in response:
                self.connected = True
                return True
            return False
        except Exception as e:
            print(f"[NTRIP] Connection failed: {e}")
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


class BitStream:
    """Helper to read bits from byte stream."""
    
    def __init__(self, data):
        self.data = data
        self.pos = 0  # Position in bits
    
    def read_bits(self, num_bits):
        """Read num_bits from stream."""
        if self.pos + num_bits > len(self.data) * 8:
            raise ValueError(f"Not enough data: need {num_bits} bits, have {len(self.data) * 8 - self.pos}")
        
        result = 0
        for i in range(num_bits):
            byte_pos = (self.pos + i) // 8
            bit_pos = 7 - ((self.pos + i) % 8)
            bit = (self.data[byte_pos] >> bit_pos) & 1
            result = (result << 1) | bit
        
        self.pos += num_bits
        return result
    
    def read_signed_bits(self, num_bits):
        """Read signed integer from bits."""
        value = self.read_bits(num_bits)
        # Sign extend
        if value & (1 << (num_bits - 1)):
            value -= (1 << num_bits)
        return value


class MT4078Decoder:
    """Decode MT4078 Grid Point Mask messages."""
    
    # RTCM 3.3 Scaling factors for grid parameters
    LATITUDE_SCALE = 90.0 / (1 << 14)      # ±90 degrees in 15 bits
    LONGITUDE_SCALE = 360.0 / (1 << 15)    # ±360 degrees in 16 bits
    SPACING_SCALE = 0.01  # 0.01 degree per unit = ~1 km at equator
    
    @staticmethod
    def decode_frame(frame_data):
        """Decode MT4078 frame and extract all parameters.
        
        Args:
            frame_data: Raw RTCM frame (including sync byte 0xD3)
        
        Returns:
            dict with decoded parameters, or None if decode fails
        """
        try:
            # Skip RTCM frame header (3 bytes: 0xD3, length high, length low)
            if len(frame_data) < 6:
                return None
            
            # Extract message payload (skip 3-byte header, last 3 bytes are CRC)
            payload = frame_data[3:-3]
            
            if len(payload) < 8:  # Minimum MT4078 payload size
                return None
            
            stream = BitStream(payload)
            
            # Parse RTCM header fields (all MT4078 messages have these)
            msg_type = stream.read_bits(12)
            if msg_type != 4078:
                return None
            
            epoch_time = stream.read_bits(20)  # Seconds of minute (0-604799)
            multi_update = stream.read_bits(1)
            iode = stream.read_bits(8)
            
            # Grid definition parameters
            delta_lat_raw = stream.read_signed_bits(15)
            delta_lon_raw = stream.read_signed_bits(15)
            lat_spacing_raw = stream.read_bits(12)
            lon_spacing_raw = stream.read_bits(12)
            
            # Number of grid points
            num_points = stream.read_bits(12)
            
            # Grid point mask (which points are active)
            # Each bit = 1 point (if set = point is included in corrections)
            points_mask = []
            for i in range(num_points):
                bit = stream.read_bits(1)
                points_mask.append(bit == 1)
            
            # Convert raw values to degrees/km using RTCM scaling
            delta_lat = delta_lat_raw * MT4078Decoder.LATITUDE_SCALE
            delta_lon = delta_lon_raw * MT4078Decoder.LONGITUDE_SCALE
            lat_spacing_deg = (lat_spacing_raw + 1) * MT4078Decoder.SPACING_SCALE  # +1 per spec
            lon_spacing_deg = (lon_spacing_raw + 1) * MT4078Decoder.SPACING_SCALE
            
            # Convert spacing to km (approximately)
            # 1 degree latitude ≈ 111 km
            # 1 degree longitude ≈ 111 * cos(lat) km (use ~80 km at mid-latitude)
            lat_spacing_km = lat_spacing_deg * 111.0
            lon_spacing_km = lon_spacing_deg * 80.0  # Approximate
            
            # Count active points
            active_points = sum(points_mask)
            
            # Calculate grid coverage
            grid_width_deg = (num_points - 1) * lon_spacing_deg if lon_spacing_deg > 0 else 0
            grid_height_deg = (num_points - 1) * lat_spacing_deg if lat_spacing_deg > 0 else 0
            
            return {
                'msg_type': msg_type,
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
                'num_points_defined': num_points,
                'num_points_active': active_points,
                'points_mask': points_mask,
                'grid_width_deg': grid_width_deg,
                'grid_height_deg': grid_height_deg,
                'grid_width_km': grid_width_deg * 111.0,
                'grid_height_km': grid_height_deg * 111.0,
                'payload_bytes': len(payload),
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
        
        msg_word = ((buffer[i+3] & 0x3F) << 6) | ((buffer[i+4] >> 2) & 0x3F)
        msg_type = msg_word & 0xFFF
        
        frame = buffer[i:i+total_len]
        frames.append((msg_type, frame))
        i += total_len
    
    remaining = buffer[i:]
    return frames, remaining


def format_grid_visualization(params):
    """Create ASCII visualization of grid configuration."""
    if not params or params['num_points_defined'] < 1:
        return ""
    
    n_rows = min(int((params['num_points_defined'] ** 0.5) + 1), 12)
    n_cols = min((params['num_points_defined'] + n_rows - 1) // n_rows, 12)
    
    grid = []
    grid.append(f"Grid Layout ({n_rows}×{n_cols} conceptual):")
    grid.append("")
    
    # Show grid structure
    for row in range(min(n_rows, 6)):
        row_str = ""
        for col in range(min(n_cols, 8)):
            idx = row * n_cols + col
            if idx < params['num_points_defined']:
                if idx < len(params['points_mask']):
                    symbol = "●" if params['points_mask'][idx] else "○"
                else:
                    symbol = "?"
            else:
                symbol = " "
            row_str += f" {symbol} "
        if row < min(n_rows - 1, 5):
            grid.append(row_str)
    
    grid.append("")
    grid.append(f"● = Active point (in MT4080/4081 messages)")
    grid.append(f"○ = Defined but inactive")
    
    return "\n  ".join(grid)


def main():
    """Main debugger loop."""
    
    print("""
╔════════════════════════════════════════════════════════════════╗
║    MT4078 Grid Point Configuration - Detailed Debugger         ║
║    Geo++ SAPOS ZSS-EPH-DE Stream Parameter Extraction          ║
╚════════════════════════════════════════════════════════════════╝
    """)
    
    print("Standards Reference:")
    print("  RTCM SC104 v3.3 - Section 10.6: Grid Point Mask")
    print("  https://www.rtcm.org/rtcmssc")
    print()
    
    host = 'caster.gepos.sapos.de'
    port = 2101
    mountpoint = 'ZSS-EPH-DE'
    
    print(f"Connecting to {host}:{port}/{mountpoint}")
    print(f"Listening for MT4078 messages...\n")
    
    client = NTRIPClient(host, port)
    if not client.connect(mountpoint):
        print("[ERROR] Failed to connect")
        return False
    
    print("[MAIN] Connected, extracting MT4078 parameters...\n")
    
    start_time = time.time()
    buffer = b''
    
    mt4078_frames = []
    unique_grids = []  # Store unique grid configurations
    
    try:
        while time.time() - start_time < 120:  # 2 minutes
            chunk = client.read_data(timeout=2)
            if not chunk:
                continue
            
            frames, buffer = extract_rtcm_frames(chunk, buffer)
            
            for msg_type, frame_data in frames:
                if msg_type == 4078:
                    params = MT4078Decoder.decode_frame(frame_data)
                    if params:
                        mt4078_frames.append(params)
                        
                        # Check if this is a new grid configuration
                        is_new = True
                        for existing in unique_grids:
                            if (existing['iode'] == params['iode'] and
                                existing['num_points_defined'] == params['num_points_defined'] and
                                existing['latitude_spacing_deg'] == params['latitude_spacing_deg'] and
                                existing['longitude_spacing_deg'] == params['longitude_spacing_deg']):
                                is_new = False
                                break
                        
                        if is_new:
                            unique_grids.append(params)
    
    except KeyboardInterrupt:
        print("\n[MAIN] Interrupted by user")
    
    finally:
        client.disconnect()
    
    elapsed = time.time() - start_time
    
    # Print detailed results
    print(f"\n{'='*70}")
    print(f"MT4078 Parameter Analysis ({elapsed:.1f}s)")
    print(f"{'='*70}\n")
    
    print(f"Total MT4078 frames received: {len(mt4078_frames)}")
    print(f"Unique grid configurations:   {len(unique_grids)}\n")
    
    if not mt4078_frames:
        print("[INFO] No MT4078 frames received.")
        return False
    
    # Analyze unique grids
    for grid_idx, grid in enumerate(unique_grids, 1):
        print(f"\n{'─'*70}")
        print(f"Grid Configuration #{grid_idx}")
        print(f"{'─'*70}\n")
        
        print(f"Header Fields:")
        print(f"  IODE (Issue of Data):            {grid['iode']}")
        print(f"  Epoch Time:                      {grid['epoch_time']} sec (of minute)")
        print(f"  Multiple Update Indicator:       {grid['multi_update']}")
        print(f"  Payload Size:                    {grid['payload_bytes']} bytes")
        
        print(f"\nGrid Origin (Delta Point):")
        print(f"  Latitude:                        {grid['delta_latitude_deg']:+.4f}° (raw: {grid['delta_latitude_raw']:+6d})")
        print(f"  Longitude:                       {grid['delta_longitude_deg']:+.4f}° (raw: {grid['delta_longitude_raw']:+6d})")
        
        print(f"\nGrid Spacing:")
        print(f"  Latitude Spacing:                {grid['latitude_spacing_deg']:.4f}° ({grid['latitude_spacing_km']:.2f} km)")
        print(f"  Longitude Spacing:               {grid['longitude_spacing_deg']:.4f}° ({grid['longitude_spacing_km']:.2f} km)")
        print(f"  (Raw values: lat={grid['latitude_spacing_raw']}, lon={grid['longitude_spacing_raw']})")
        
        print(f"\nGrid Dimensions:")
        print(f"  Total Points Defined:            {grid['num_points_defined']}")
        print(f"  Active Points:                   {grid['num_points_active']}")
        print(f"  Approximate Coverage:")
        print(f"    Width:                         {grid['grid_width_deg']:.2f}° ({grid['grid_width_km']:.0f} km)")
        print(f"    Height:                        {grid['grid_height_deg']:.2f}° ({grid['grid_height_km']:.0f} km)")
        
        # Visualize grid
        print(f"\n{format_grid_visualization(grid)}\n")
    
    # Statistics
    print(f"\n{'='*70}")
    print("Parameter Statistics")
    print(f"{'='*70}\n")
    
    iodes = [f['iode'] for f in mt4078_frames]
    spacings_lat = [f['latitude_spacing_deg'] for f in mt4078_frames]
    spacings_lon = [f['longitude_spacing_deg'] for f in mt4078_frames]
    
    print(f"IODE Distribution:")
    for iode, count in sorted([(iode, iodes.count(iode)) for iode in set(iodes)]):
        print(f"  IODE {iode:3d}: {count:3d} frames")
    
    if spacings_lat:
        print(f"\nLatitude Spacing Distribution:")
        unique_lat_spacing = set(spacings_lat)
        for spacing in sorted(unique_lat_spacing):
            count = spacings_lat.count(spacing)
            print(f"  {spacing:.4f}°: {count} frames")
    
    if spacings_lon:
        print(f"\nLongitude Spacing Distribution:")
        unique_lon_spacing = set(spacings_lon)
        for spacing in sorted(unique_lon_spacing):
            count = spacings_lon.count(spacing)
            print(f"  {spacing:.4f}°: {count} frames")
    
    # Example frame details
    if mt4078_frames:
        print(f"\n{'='*70}")
        print("Latest MT4078 Frame Details")
        print(f"{'='*70}\n")
        
        latest = mt4078_frames[-1]
        print(f"Timestamp:         {latest['epoch_time']}")
        print(f"Grid Points:       {latest['num_points_defined']}")
        print(f"Active Points:     {latest['num_points_active']}")
        print(f"Lat Spacing:       {latest['latitude_spacing_km']:.2f} km")
        print(f"Lon Spacing:       {latest['longitude_spacing_km']:.2f} km")
        print(f"Coverage Area:     ~{latest['grid_width_km']:.0f} × {latest['grid_height_km']:.0f} km")
        
        # Show first 16 points mask
        if len(latest['points_mask']) > 0:
            mask_str = ''.join(['1' if p else '0' for p in latest['points_mask'][:32]])
            print(f"\nPoints Mask (first 32):")
            print(f"  {mask_str}")
    
    print(f"\n{'='*70}")
    print("RTCM 3.3 Parameter Reference")
    print(f"{'='*70}\n")
    print("""
Latitude/Longitude Scaling:
  - 15 bits for latitude:  ±90 degrees / 2^14 ≈ ±0.0055°
  - 15 bits for longitude: ±360 degrees / 2^15 ≈ ±0.011°

Spacing Scaling:
  - 12 bits for latitude:  (N+1) × 0.01° where N = 0-4095
  - 12 bits for longitude: (N+1) × 0.01° where N = 0-4095
  - Result: 0.01° to 40.96° spacing between grid points

Grid Point Mask:
  - 1 bit per grid point (up to 4096 points)
  - Bit = 1: Point is included in MT4080/4081 corrections
  - Bit = 0: Point is defined but not corrected

IODE (Issue of Data):
  - Synchronization tag with MT1019 broadcast ephemeris
  - Changes when grid definition changes
  - Must match IODE in MT4080/4081 for correct interpretation
    """)
    
    return True


if __name__ == '__main__':
    success = main()
    sys.exit(0 if success else 1)
