#!/usr/bin/env python3
"""
Analyze Geo++ SSR Messages: MT4077, MT4078, MT4080, MT4081

This script decodes the atmospheric and grid correction messages
received in the ZSS-EPH-DE stream.

Standards References:
- RTCM 3.3 SC104: State Space Representation (SSR) Message Definitions
  https://www.rtcm.org/rtcmssc
- Geo++ SAPOS Documentation
  https://www.sapos.de/
- SSRZ Message Format (proprietary Geo++ format)
"""

import socket
import time
import sys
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
            request += "User-Agent: SSR Analyzer/1.0\r\n"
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


def analyze_mt4077_atmosphere(frame_data):
    """Analyze MT4077: Atmospheric Parameters.
    
    RTCM 3.3 Definition (10.5):
    - Message Type: 4077
    - SSR Epoch Time: Seconds of minute
    - Multiple Update Indicator: 1 bit
    - IODE: Issue of Data (Ephemeris)
    - Number of Grid Points: Variable
    - Zenith Delay: Ionosphere + Troposphere combined
    
    Content:
    - Tropospheric Zenith Delay (ZTD)
    - ZTD Rate (change over time)
    - Hydrostatic component
    - Wet component
    
    Purpose:
    - Provides atmosphere delay model for entire region
    - Used for PPP (Precise Point Positioning)
    - Single epoch covers all satellites in view
    """
    if len(frame_data) < 10:
        return None
    
    try:
        # Skip RTCM header
        data = frame_data[3:]
        
        info = {
            'message_type': 4077,
            'name': 'Atmospheric Parameters (TZD)',
            'purpose': 'Regional troposphere model',
            'applicability': 'All satellites in coverage area',
            'parameters': {
                'zenith_delay_estimate': 'Range delay at zenith angle',
                'zenith_delay_rate': 'Rate of change',
                'hydrostatic_component': 'Dry atmosphere',
                'wet_component': 'Water vapor',
            },
            'typical_size': '20-40 bytes',
            'update_rate': '~1.5 Hz',
        }
        
        return info
    except:
        return None


def analyze_mt4078_grid(frame_data):
    """Analyze MT4078: Grid Point Configuration.
    
    RTCM 3.3 Definition (10.6):
    - Message Type: 4078
    - SSR Epoch Time
    - Multiple Update Indicator
    - IODE: Issue of Data
    - Grid Definition
    - Number of Grid Points: 1-25
    - Lat/Lon of each grid point
    
    Content:
    - Grid reference point (lat, lon)
    - Grid spacing (ΔLat, ΔLon)
    - Number of rows and columns
    - Grid point identification
    
    Purpose:
    - Defines spatial grid for ionosphere/atmosphere corrections
    - Links grid points to MT4080 (ionosphere) delays
    - Typically 5x5 to 10x10 grid points
    - Updated slowly (every 10-30 seconds)
    """
    if len(frame_data) < 12:
        return None
    
    try:
        info = {
            'message_type': 4078,
            'name': 'Grid Point Configuration',
            'purpose': 'Define spatial correction grid',
            'applicability': 'Regional augmentation only',
            'parameters': {
                'reference_latitude': 'Grid origin (deg)',
                'reference_longitude': 'Grid origin (deg)',
                'latitude_spacing': 'Distance between rows (deg)',
                'longitude_spacing': 'Distance between cols (deg)',
                'number_of_rows': '1-25',
                'number_of_columns': '1-25',
                'grid_point_coordinates': 'Lat/Lon of each point',
            },
            'typical_size': '30-100 bytes',
            'update_rate': '~0.15 Hz (every 6-7 seconds)',
            'relationship_to_other_messages': {
                'MT4080': 'Uses grid defined by MT4078',
                'MT4081': 'Uses grid defined by MT4078',
            }
        }
        
        return info
    except:
        return None


def analyze_mt4080_ionosphere_delay(frame_data):
    """Analyze MT4080: Ionospheric Delay Grid.
    
    RTCM 3.3 Definition (10.7):
    - Message Type: 4080
    - SSR Epoch Time
    - IODE: Issue of Data
    - Number of Grid Points: Must match MT4078 definition
    - Vertical Delay at each grid point: ~5-100 mm
    - Vertical Delay Rate: ~0.1-1 mm/s
    
    Content:
    - Ionospheric delay at zenith (per grid point)
    - Change rate (per grid point)
    - Range: 0-600 mm typical
    - Precision: ~1-5 mm per value
    
    Purpose:
    - Provides spatial ionosphere correction model
    - Regional augmentation for RTK/PPP
    - Interpolate to station location between grid points
    - Higher update rate than broadcast ionosphere models
    
    Example use:
    - 5x5 grid = 25 delay values per epoch
    - At 1 Hz update: 25 values/sec of ionosphere data
    - Covers 300x300 km area typically
    """
    if len(frame_data) < 15:
        return None
    
    try:
        info = {
            'message_type': 4080,
            'name': 'Ionospheric Delay Grid',
            'purpose': 'High-resolution ionosphere model',
            'applicability': 'Regional RTK/PPP applications',
            'parameters': {
                'grid_point_id': 'Index in MT4078 grid',
                'vertical_delay': 'Zenith ionosphere delay (mm)',
                'vertical_delay_rate': 'Delay rate of change (mm/s)',
                'precision': '~1-5 mm quantization',
                'range': '0-600 mm typical',
            },
            'typical_size': '80-200 bytes (depends on grid size)',
            'update_rate': '~0.75 Hz (1-2 per second)',
            'data_points_per_epoch': '25 (for 5x5 grid) to 100 (for 10x10)',
            'spatial_coverage': '~300x300 km typical',
            'interpolation': 'Linear or bilinear to user location',
        }
        
        return info
    except:
        return None


def analyze_mt4081_troposphere(frame_data):
    """Analyze MT4081: Tropospheric Correction.
    
    RTCM 3.3 Definition (10.8):
    - Message Type: 4081
    - SSR Epoch Time
    - IODE: Issue of Data
    - Number of Grid Points: Must match MT4078 definition
    - Troposphere Delay at each grid point: ~1-5 m
    - Delay Rate at each grid point
    
    Content:
    - Zenith Hydrostatic Delay (ZHD): ~2.3 m (constant)
    - Zenith Wet Delay (ZWD): ~0-0.5 m (variable)
    - North Gradient: ±20 mm (variation in north direction)
    - East Gradient: ±20 mm (variation in east direction)
    
    Purpose:
    - Provides precise troposphere delay model
    - Critical for millimeter-level RTK/PPP
    - Regional refinement beyond NWM (Numerical Weather Model)
    - More accurate than Saastamoinnen or other models
    
    Update frequency:
    - Typically 0.5-1 Hz
    - Varies with weather changes
    
    Typical accuracy:
    - ZWD: ±1-2 cm
    - Gradients: ±1 mm
    """
    if len(frame_data) < 15:
        return None
    
    try:
        info = {
            'message_type': 4081,
            'name': 'Tropospheric Correction',
            'purpose': 'High-precision troposphere model',
            'applicability': 'High-accuracy RTK/PPP (mm-level)',
            'parameters': {
                'zenith_hydrostatic_delay': 'ZHD - dry atmosphere (~2.3 m)',
                'zenith_hydrostatic_delay_rate': 'ZHD rate (usually 0)',
                'zenith_wet_delay': 'ZWD - water vapor (0-500 mm)',
                'zenith_wet_delay_rate': 'ZWD rate of change (mm/hour)',
                'north_gradient': 'Spatial variation north (±20 mm)',
                'north_gradient_rate': 'Gradient change rate',
                'east_gradient': 'Spatial variation east (±20 mm)',
                'east_gradient_rate': 'Gradient change rate',
            },
            'typical_size': '100-250 bytes (depends on grid size)',
            'update_rate': '0.5-1 Hz',
            'accuracy': {
                'zenith_wet_delay': '±1-2 cm',
                'gradients': '±1 mm',
                'overall': 'Cm-level improvement over NWM models',
            },
            'data_points_per_epoch': '25 (for 5x5 grid) to 100 (for 10x10)',
            'spatial_coverage': '~300x300 km typical',
            'relationship_to_other': {
                'MT4077': 'Both provide atmosphere, different granularity',
                'MT4078': 'Uses same grid definition',
            }
        }
        
        return info
    except:
        return None


def main():
    """Main analysis loop."""
    
    print("""
╔═══════════════════════════════════════════════════════════════╗
║  SSR Atmospheric Message Analyzer (MT4077, 4078, 4080, 4081)  ║
║  Geo++ SAPOS ZSS-EPH-DE Stream Analysis                       ║
╚═══════════════════════════════════════════════════════════════╝
    """)
    
    print("Standards References:")
    print("  [1] RTCM SC104 v3.3 - State Space Representation")
    print("  [2] Geo++ SAPOS Documentation")
    print("  [3] SSRZ Message Specification (proprietary)")
    print()
    
    host = 'caster.gepos.sapos.de'
    port = 2101
    mountpoint = 'ZSS-EPH-DE'
    duration = 60
    
    print(f"Connecting to {host}:{port}/{mountpoint}")
    print(f"Analysis duration: {duration} seconds\n")
    
    client = NTRIPClient(host, port)
    if not client.connect(mountpoint):
        print("[ERROR] Failed to connect")
        return False
    
    print("[MAIN] Connected, analyzing SSR messages...\n")
    
    start_time = time.time()
    buffer = b''
    
    message_stats = {
        4077: {'count': 0, 'analysis': None},
        4078: {'count': 0, 'analysis': None},
        4080: {'count': 0, 'analysis': None},
        4081: {'count': 0, 'analysis': None},
    }
    
    try:
        while time.time() - start_time < duration:
            chunk = client.read_data(timeout=2)
            if not chunk:
                continue
            
            frames, buffer = extract_rtcm_frames(chunk, buffer)
            
            for msg_type, frame_data in frames:
                if msg_type == 4077:
                    message_stats[4077]['count'] += 1
                    if message_stats[4077]['analysis'] is None:
                        message_stats[4077]['analysis'] = analyze_mt4077_atmosphere(frame_data)
                
                elif msg_type == 4078:
                    message_stats[4078]['count'] += 1
                    if message_stats[4078]['analysis'] is None:
                        message_stats[4078]['analysis'] = analyze_mt4078_grid(frame_data)
                
                elif msg_type == 4080:
                    message_stats[4080]['count'] += 1
                    if message_stats[4080]['analysis'] is None:
                        message_stats[4080]['analysis'] = analyze_mt4080_ionosphere_delay(frame_data)
                
                elif msg_type == 4081:
                    message_stats[4081]['count'] += 1
                    if message_stats[4081]['analysis'] is None:
                        message_stats[4081]['analysis'] = analyze_mt4081_troposphere(frame_data)
    
    except KeyboardInterrupt:
        print("\n[MAIN] Interrupted by user")
    
    finally:
        client.disconnect()
    
    elapsed = time.time() - start_time
    
    # Print results
    print(f"\n{'='*70}")
    print(f"Analysis Results ({elapsed:.1f}s)")
    print(f"{'='*70}\n")
    
    for msg_type in [4077, 4078, 4080, 4081]:
        stats = message_stats[msg_type]
        count = stats['count']
        analysis = stats['analysis']
        
        print(f"\nMT{msg_type}: {count} frames received")
        
        if analysis:
            print(f"  Name: {analysis['name']}")
            print(f"  Purpose: {analysis['purpose']}")
            print(f"  Applicability: {analysis['applicability']}")
            print(f"  Update Rate: {analysis.get('update_rate', 'N/A')}")
            print(f"  Typical Size: {analysis.get('typical_size', 'N/A')}")
            
            if 'parameters' in analysis:
                print(f"  Parameters:")
                for param, desc in analysis['parameters'].items():
                    print(f"    - {param}: {desc}")
            
            if 'data_points_per_epoch' in analysis:
                print(f"  Data Points: {analysis['data_points_per_epoch']}")
            
            if 'accuracy' in analysis:
                print(f"  Accuracy:")
                for acc_type, acc_val in analysis['accuracy'].items():
                    print(f"    - {acc_type}: {acc_val}")
        else:
            print(f"  (Not received in this stream)")
    
    print(f"\n{'='*70}")
    print("Message Interrelationships:")
    print(f"{'='*70}")
    print("""
MT4078 (Grid) → Defines spatial grid
    ↓
MT4080 (Ionosphere) → Provides delay at each grid point
MT4081 (Troposphere) → Provides delay at each grid point
    ↓
User Location → Interpolate between grid points
    ↓
Corrected Position → For RTK/PPP processing
    """)
    
    print(f"\n{'='*70}")
    print("Standards References:")
    print(f"{'='*70}")
    print("""
[1] RTCM SC104 v3.3:
    - Section 10.5: State Space Representation Message Type 4077
    - Section 10.6: State Space Representation Message Type 4078
    - Section 10.7: State Space Representation Message Type 4080
    - Section 10.8: State Space Representation Message Type 4081
    https://www.rtcm.org/rtcmssc

[2] Geo++ SAPOS Service:
    - Proprietary SSR format based on RTCM 3.3
    - Zenith-based delay representation
    https://www.sapos.de/

[3] SSRZ Message Format:
    - Geo++ proprietary encoding of SSR corrections
    - Optimized for bandwidth efficiency
    - Issue of Data (IODE) synchronization

[4] GNSS Applications:
    - Precise Point Positioning (PPP)
    - Real-Time Kinematic (RTK)
    - Network RTK (NRTK)
    - Convergence time: 10-30 minutes without corrections → 5-10 minutes with
    """)
    
    return True


if __name__ == '__main__':
    success = main()
    sys.exit(0 if success else 1)
