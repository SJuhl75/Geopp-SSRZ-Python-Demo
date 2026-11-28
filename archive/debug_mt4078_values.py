#!/usr/bin/env python3
"""
MT4078 Grid Point Configuration - Detailed Parameter Debugger (FIXED)

Extracts and decodes actual MT4078 parameter values from the ZSS-EPH-DE stream.
"""

import socket
import time
import sys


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
    
    # RTCM 3.3 Scaling factors
    # See RTCM 3.3 Table 10.6-4
    LATITUDE_SCALE = 90.0 / (1 << 14)        # ±90 degrees in 15 bits
    LONGITUDE_SCALE = 360.0 / (1 << 15)      # ±360 degrees in 16 bits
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
            # Last 3 bytes are CRC
            if len(frame_data) < 6:
                return None
            
            payload = frame_data[3:-3]
            
            if len(payload) < 8:  # Minimum MT4078 payload size
                return None
            
            stream = BitStream(payload)
            
            # Parse RTCM header fields
            msg_type = stream.read_bits(12)
            if msg_type != 4078:
                return None
            
            epoch_time = stream.read_bits(20)  # Seconds of minute
            multi_update = stream.read_bits(1)
            iode = stream.read_bits(8)
            
            # Grid definition parameters
            delta_lat_raw = stream.read_signed_bits(15)
            delta_lon_raw = stream.read_signed_bits(15)
            lat_spacing_raw = stream.read_bits(12)
            lon_spacing_raw = stream.read_bits(12)
            
            # Number of grid points (up to 4096)
            num_points = stream.read_bits(12)
            
            # Grid point mask
            points_mask = []
            for i in range(num_points):
                bit = stream.read_bits(1)
                points_mask.append(bit == 1)
            
            # Convert raw values using RTCM scaling factors
            delta_lat = delta_lat_raw * MT4078Decoder.LATITUDE_SCALE
            delta_lon = delta_lon_raw * MT4078Decoder.LONGITUDE_SCALE
            lat_spacing_deg = (lat_spacing_raw + 1) * MT4078Decoder.SPACING_SCALE
            lon_spacing_deg = (lon_spacing_raw + 1) * MT4078Decoder.SPACING_SCALE
            
            # Convert to km (approximate)
            lat_spacing_km = lat_spacing_deg * 111.0
            lon_spacing_km = lon_spacing_deg * 80.0
            
            # Count active points
            active_points = sum(points_mask)
            
            # Calculate grid dimensions
            grid_width_deg = (num_points - 1) * lon_spacing_deg if num_points > 0 else 0
            grid_height_deg = (num_points - 1) * lat_spacing_deg if num_points > 0 else 0
            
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
                'frame_hex': frame_data.hex(),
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


def format_grid_map(params, max_width=80):
    """Create a detailed grid map showing point layout."""
    n = params['num_points_defined']
    if n < 1:
        return ""
    
    # Assume roughly square grid
    cols = int((n ** 0.5) + 0.5)
    if cols < 1:
        cols = 1
    rows = (n + cols - 1) // cols
    
    lines = [f"Grid Layout ({n} total points, ~{rows}×{cols}):"]
    lines.append("")
    
    for row in range(rows):
        row_str = "  "
        for col in range(cols):
            idx = row * cols + col
            if idx < n:
                if idx < len(params['points_mask']):
                    symbol = "●" if params['points_mask'][idx] else "◯"
                else:
                    symbol = "?"
            else:
                symbol = " "
            row_str += f" {symbol} "
        lines.append(row_str)
    
    lines.append("")
    lines.append("  ● = Active (included in MT4080/4081 corrections)")
    lines.append("  ◯ = Defined but inactive")
    
    return "\n".join(lines)


def main():
    """Main debugger loop."""
    
    print("""
╔════════════════════════════════════════════════════════════════╗
║    MT4078 Grid Configuration - Parameter Value Extractor       ║
║    RTCM 3.3 Section 10.6: Grid Point Mask                      ║
╚════════════════════════════════════════════════════════════════╝
    """)
    
    host = 'caster.gepos.sapos.de'
    port = 2101
    mountpoint = 'ZSS-EPH-DE'
    
    print(f"Connecting to {host}:{port}/{mountpoint}")
    print(f"Waiting for MT4078 messages...\n")
    
    client = NTRIPClient(host, port)
    if not client.connect(mountpoint):
        print("[ERROR] Failed to connect")
        return False
    
    print("[MAIN] Connected, extracting MT4078 parameters...\n")
    
    start_time = time.time()
    buffer = b''
    
    mt4078_frames = []
    unique_grids = []
    found_any = False
    
    try:
        while time.time() - start_time < 180:  # 3 minutes
            chunk = client.read_data(timeout=2)
            if not chunk:
                continue
            
            frames, buffer = extract_rtcm_frames(chunk, buffer)
            
            for msg_type, frame_data in frames:
                if msg_type == 4078:
                    found_any = True
                    params = MT4078Decoder.decode_frame(frame_data)
                    if params:
                        mt4078_frames.append(params)
                        
                        # Check if new grid configuration
                        is_new = True
                        for existing in unique_grids:
                            if (existing['iode'] == params['iode'] and
                                existing['num_points_defined'] == params['num_points_defined']):
                                is_new = False
                                break
                        
                        if is_new:
                            unique_grids.append(params)
                            print(f"[NEW GRID] IODE={params['iode']}, Points={params['num_points_defined']}")
    
    except KeyboardInterrupt:
        print("\n[MAIN] Interrupted by user")
    
    finally:
        client.disconnect()
    
    elapsed = time.time() - start_time
    
    # Print results
    print(f"\n{'='*70}")
    print(f"MT4078 Parameter Analysis ({elapsed:.1f}s)")
    print(f"{'='*70}\n")
    
    if not found_any:
        print("[INFO] No MT4078 frames received.")
        return False
    
    if not mt4078_frames:
        print("[ERROR] MT4078 frames found but could not decode.")
        return False
    
    print(f"Total MT4078 frames received: {len(mt4078_frames)}")
    print(f"Unique grid configurations:   {len(unique_grids)}\n")
    
    # Detailed analysis of each unique grid
    for grid_idx, grid in enumerate(unique_grids, 1):
        print(f"{'─'*70}")
        print(f"Grid Configuration #{grid_idx}")
        print(f"{'─'*70}\n")
        
        print(f"RTCM Header:")
        print(f"  IODE (Issue of Data):            {grid['iode']}")
        print(f"  Epoch Time:                      {grid['epoch_time']} seconds")
        print(f"  Multi-Update Indicator:          {grid['multi_update']}")
        print(f"  Payload Size:                    {grid['payload_bytes']} bytes\n")
        
        print(f"Grid Origin Point (Δ Lat/Δ Lon):")
        print(f"  Δ Latitude:                      {grid['delta_latitude_deg']:+.6f}°")
        print(f"                                   (raw: {grid['delta_latitude_raw']:+6d}, scale: {MT4078Decoder.LATITUDE_SCALE:.8f}°/unit)")
        print(f"  Δ Longitude:                     {grid['delta_longitude_deg']:+.6f}°")
        print(f"                                   (raw: {grid['delta_longitude_raw']:+6d}, scale: {MT4078Decoder.LONGITUDE_SCALE:.8f}°/unit)\n")
        
        print(f"Grid Spacing (Distance between points):")
        print(f"  Latitude Spacing:                {grid['latitude_spacing_deg']:.5f}° = {grid['latitude_spacing_km']:.2f} km")
        print(f"                                   (raw: {grid['latitude_spacing_raw']}, formula: (N+1)×0.01°)")
        print(f"  Longitude Spacing:               {grid['longitude_spacing_deg']:.5f}° = {grid['longitude_spacing_km']:.2f} km")
        print(f"                                   (raw: {grid['longitude_spacing_raw']}, formula: (N+1)×0.01°)\n")
        
        print(f"Grid Size:")
        print(f"  Total Points Defined:            {grid['num_points_defined']}")
        print(f"  Active Points (mask=1):          {grid['num_points_active']}")
        print(f"  Coverage Area:")
        print(f"    Width:  {grid['grid_width_deg']:.2f}° ({grid['grid_width_km']:.0f} km)")
        print(f"    Height: {grid['grid_height_deg']:.2f}° ({grid['grid_height_km']:.0f} km)\n")
        
        # Grid visualization
        print(format_grid_map(grid))
        
        # First few points in mask
        if len(grid['points_mask']) > 0:
            mask_bits = ''.join(['1' if p else '0' for p in grid['points_mask'][:32]])
            print(f"\nGrid Point Mask (first 32 bits):")
            print(f"  {mask_bits}")
            if len(grid['points_mask']) > 32:
                print(f"  ... ({len(grid['points_mask']) - 32} more bits)")
        
        print()
    
    # Statistics
    print(f"\n{'='*70}")
    print("Parameter Statistics")
    print(f"{'='*70}\n")
    
    iodes = [f['iode'] for f in mt4078_frames]
    n_points = [f['num_points_defined'] for f in mt4078_frames]
    lat_spacings = [f['latitude_spacing_deg'] for f in mt4078_frames]
    lon_spacings = [f['longitude_spacing_deg'] for f in mt4078_frames]
    
    print(f"IODE Distribution:")
    for iode in sorted(set(iodes)):
        count = iodes.count(iode)
        print(f"  IODE {iode:3d}: {count} frames")
    
    print(f"\nGrid Points Distribution:")
    for n in sorted(set(n_points)):
        count = n_points.count(n)
        print(f"  {n:4d} points: {count} frames")
    
    print(f"\nLatitude Spacing Distribution:")
    for spacing in sorted(set(lat_spacings)):
        count = lat_spacings.count(spacing)
        print(f"  {spacing:.5f}° ({spacing*111.0:6.2f} km): {count} frames")
    
    print(f"\nLongitude Spacing Distribution:")
    for spacing in sorted(set(lon_spacings)):
        count = lon_spacings.count(spacing)
        print(f"  {spacing:.5f}° ({spacing*80.0:6.2f} km): {count} frames")
    
    # RTCM reference
    print(f"\n{'='*70}")
    print("RTCM 3.3 Parameter Scaling Reference")
    print(f"{'='*70}\n")
    print(f"""
Grid Origin (Δ Latitude/Longitude):
  Latitude:  15 bits signed, scale = 90/2^14 = {MT4078Decoder.LATITUDE_SCALE:.8f}°/unit
  Longitude: 15 bits signed, scale = 360/2^15 = {MT4078Decoder.LONGITUDE_SCALE:.8f}°/unit
  
  Represents offset from reference grid point in degrees.
  
Grid Spacing (Δ Latitude/Longitude):
  Both:      12 bits unsigned, formula = (N+1) × 0.01 degrees
  Range:     0.01° to 40.96° (1 km to 4,550 km at equator)
  
  Determines distance between adjacent grid points.

Number of Grid Points:
  12 bits unsigned, range 1 to 4096 points
  Organized as rows × columns in spatial grid

Grid Point Mask:
  1 bit per point, indicates which points have corrections
  Bit = 1: Point included in MT4080 (ionosphere) and MT4081 (troposphere)
  Bit = 0: Point defined but not corrected in this epoch

IODE (Issue of Data):
  8 bits unsigned, synchronization tag with broadcast ephemeris (MT1019)
  Changes when grid definition changes
""")
    
    return True


if __name__ == '__main__':
    success = main()
    sys.exit(0 if success else 1)
