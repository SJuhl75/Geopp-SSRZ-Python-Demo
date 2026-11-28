#!/usr/bin/env python3
"""
Compare real receiver ephemeris vs. VRS simulated ephemeris.

This tool helps validate VRS data by comparing it against actual measurements
from a real receiver on site at nearly identical position.

Usage:
    python3 src/compare_real_vs_vrs.py [options]
    
Options:
    --real-rtkrcv-port PORT     Port where real receiver RTKRCV is running (default: 2001)
    --vrs-rtkrcv-port PORT      Port where VRS receiver RTKRCV is running (default: 2002)
    --vrs-ntrip-url URL         VRS NTRIP URL (default: ntrip://localhost:2103/VRS)
    --position LAT,LON,ALT      Receiver position for Az/El calculations
    --duration SECONDS          How long to collect data (default: 60)
    --output-csv FILE           Save comparison to CSV file
"""

import socket
import sys
import time
import json
import argparse
from datetime import datetime
from collections import defaultdict
import math
import numpy as np

class RTKRCVClient:
    """Connect to RTKRCV and extract satellite/ephemeris data."""
    
    def __init__(self, host='localhost', port=2001, timeout=5):
        self.host = host
        self.port = port
        self.timeout = timeout
        self.socket = None
        self.connected = False
        
    def connect(self):
        try:
            self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.socket.settimeout(self.timeout)
            self.socket.connect((self.host, self.port))
            self.connected = True
            print(f"[RTKRCV-CONNECT] Connected to {self.host}:{self.port}")
            return True
        except Exception as e:
            print(f"[RTKRCV-ERROR] Failed to connect: {e}", file=sys.stderr)
            return False
    
    def send_command(self, cmd):
        """Send command to RTKRCV."""
        if not self.connected:
            return False
        try:
            self.socket.send((cmd + '\n').encode())
            return True
        except Exception as e:
            print(f"[RTKRCV-SEND-ERROR] {e}", file=sys.stderr)
            return False
    
    def read_response(self, max_lines=100):
        """Read response from RTKRCV."""
        lines = []
        try:
            for _ in range(max_lines):
                line = self.socket.recv(4096).decode('utf-8', errors='ignore').strip()
                if not line:
                    break
                lines.append(line)
        except socket.timeout:
            pass
        except Exception as e:
            print(f"[RTKRCV-READ-ERROR] {e}", file=sys.stderr)
        return lines
    
    def get_satellite_data(self):
        """Get current satellite list and ephemeris."""
        # Send 'sat' command to RTKRCV
        if self.send_command('sat'):
            return self.read_response(100)
        return []
    
    def get_status(self):
        """Get solution status."""
        if self.send_command('status'):
            return self.read_response(50)
        return []
    
    def close(self):
        if self.socket:
            self.socket.close()
            self.connected = False


def parse_satellite_line(line):
    """Parse RTKRCV 'sat' command output line.
    
    Format example:
    GPS  1  45  123  43  OK
    (or similar depending on RTKRCV version)
    """
    parts = line.split()
    if len(parts) < 4:
        return None
    
    try:
        gnss = parts[0]  # GPS, GLO, GAL, BDS, etc.
        prn = int(parts[1])
        az = float(parts[2]) if len(parts) > 2 else 0
        el = float(parts[3]) if len(parts) > 3 else 0
        cnr = float(parts[4]) if len(parts) > 4 else 0
        status = parts[5] if len(parts) > 5 else "?"
        
        return {
            'constellation': gnss,
            'prn': prn,
            'azimuth': az,
            'elevation': el,
            'cnr': cnr,
            'status': status
        }
    except (ValueError, IndexError):
        return None


def extract_satellites_from_response(response_lines):
    """Extract satellite data from RTKRCV response."""
    satellites = defaultdict(list)
    
    for line in response_lines:
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        
        sat_data = parse_satellite_line(line)
        if sat_data:
            gnss = sat_data['constellation']
            satellites[gnss].append(sat_data)
    
    return satellites


def calculate_azimuth_elevation(sat_ecef, rx_ecef):
    """Calculate azimuth and elevation for a satellite from receiver position.
    
    Args:
        sat_ecef: Satellite ECEF position (X, Y, Z) in meters
        rx_ecef: Receiver ECEF position (X, Y, Z) in meters
    
    Returns:
        (azimuth_deg, elevation_deg)
    """
    # Vector from receiver to satellite
    dx = sat_ecef[0] - rx_ecef[0]
    dy = sat_ecef[1] - rx_ecef[1]
    dz = sat_ecef[2] - rx_ecef[2]
    
    # Convert ECEF to topocentric (ENU) coordinates
    # Using simplified transformation (assumes small receiver area)
    lat, lon = rx_ecef[0], rx_ecef[1]  # Rough approximation
    
    # More precise: use actual geodetic conversion
    # For now, simplified calculation
    sin_lat = math.sin(math.radians(lat))
    cos_lat = math.cos(math.radians(lat))
    sin_lon = math.sin(math.radians(lon))
    cos_lon = math.cos(math.radians(lon))
    
    # Topocentric coordinate transformation
    E = -sin_lon * dx + cos_lon * dy
    N = -sin_lat * cos_lon * dx - sin_lat * sin_lon * dy + cos_lat * dz
    U = cos_lat * cos_lon * dx + cos_lat * sin_lon * dy + sin_lat * dz
    
    # Calculate azimuth and elevation
    horiz_dist = math.sqrt(E*E + N*N)
    
    azimuth = math.degrees(math.atan2(E, N))
    if azimuth < 0:
        azimuth += 360
    
    elevation = math.degrees(math.atan2(U, horiz_dist))
    
    return azimuth, elevation


def compare_ephemeris(real_sats, vrs_sats, position):
    """Compare ephemeris from real receiver vs. VRS.
    
    Args:
        real_sats: Dict of satellites from real receiver
        vrs_sats: Dict of satellites from VRS
        position: (lat, lon, alt) for Az/El calculation
    
    Returns:
        Comparison results
    """
    comparison = {
        'timestamp': datetime.now().isoformat(),
        'position': position,
        'real_sats': real_sats,
        'vrs_sats': vrs_sats,
        'matches': [],
        'real_only': [],
        'vrs_only': [],
        'differences': []
    }
    
    # Build satellite lookup
    real_lookup = {}
    for gnss, sats in real_sats.items():
        for sat in sats:
            key = f"{gnss}{sat['prn']:02d}"
            real_lookup[key] = sat
    
    vrs_lookup = {}
    for gnss, sats in vrs_sats.items():
        for sat in sats:
            key = f"{gnss}{sat['prn']:02d}"
            vrs_lookup[key] = sat
    
    # Compare
    for key in real_lookup:
        if key in vrs_lookup:
            real_sat = real_lookup[key]
            vrs_sat = vrs_lookup[key]
            
            # Calculate differences
            az_diff = abs(real_sat['azimuth'] - vrs_sat['azimuth'])
            if az_diff > 180:
                az_diff = 360 - az_diff
            
            el_diff = abs(real_sat['elevation'] - vrs_sat['elevation'])
            
            comparison['matches'].append({
                'satellite': key,
                'real_az': real_sat['azimuth'],
                'real_el': real_sat['elevation'],
                'vrs_az': vrs_sat['azimuth'],
                'vrs_el': vrs_sat['elevation'],
                'az_diff': az_diff,
                'el_diff': el_diff
            })
        else:
            comparison['real_only'].append(key)
    
    for key in vrs_lookup:
        if key not in real_lookup:
            comparison['vrs_only'].append(key)
    
    return comparison


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--real-rtkrcv-port', type=int, default=2001,
                       help='Port for real receiver RTKRCV (default: 2001)')
    parser.add_argument('--vrs-rtkrcv-port', type=int, default=2002,
                       help='Port for VRS receiver RTKRCV (default: 2002)')
    parser.add_argument('--position', type=str, default='49.059,8.791,233',
                       help='Receiver position LAT,LON,ALT (default: 49.059,8.791,233)')
    parser.add_argument('--duration', type=int, default=60,
                       help='Collection duration in seconds (default: 60)')
    parser.add_argument('--output-csv', type=str, default=None,
                       help='Save results to CSV file')
    parser.add_argument('--interval', type=float, default=5,
                       help='Polling interval in seconds (default: 5)')
    
    args = parser.parse_args()
    
    # Parse position
    try:
        pos_parts = args.position.split(',')
        position = {
            'lat': float(pos_parts[0]),
            'lon': float(pos_parts[1]),
            'alt': float(pos_parts[2]) if len(pos_parts) > 2 else 0
        }
    except (ValueError, IndexError) as e:
        print(f"[ERROR] Invalid position: {e}", file=sys.stderr)
        return 1
    
    print(f"[SETUP] Real receiver RTKRCV @ localhost:{args.real_rtkrcv_port}")
    print(f"[SETUP] VRS receiver RTKRCV @ localhost:{args.vrs_rtkrcv_port}")
    print(f"[SETUP] Position: {position['lat']}°N, {position['lon']}°E, {position['alt']}m")
    print(f"[SETUP] Collection duration: {args.duration}s")
    print()
    
    # Connect to both RTKRCV instances
    real_client = RTKRCVClient('localhost', args.real_rtkrcv_port)
    vrs_client = RTKRCVClient('localhost', args.vrs_rtkrcv_port)
    
    real_ok = real_client.connect()
    vrs_ok = vrs_client.connect()
    
    if not real_ok:
        print("[ERROR] Could not connect to real receiver RTKRCV", file=sys.stderr)
        print("[INFO] Make sure RTKRCV is running: rtkrcv -c rtkrcv.conf -l log", file=sys.stderr)
        return 1
    
    if not vrs_ok:
        print("[WARN] Could not connect to VRS receiver RTKRCV", file=sys.stderr)
        print("[INFO] VRS comparison will be skipped", file=sys.stderr)
    
    # Collect data
    comparisons = []
    start_time = time.time()
    poll_count = 0
    
    try:
        while time.time() - start_time < args.duration:
            print(f"[POLL-{poll_count}] Collecting satellite data...", file=sys.stderr, flush=True)
            
            # Get real receiver data
            real_response = real_client.get_satellite_data()
            real_sats = extract_satellites_from_response(real_response)
            
            # Get VRS data
            vrs_sats = {}
            if vrs_ok:
                vrs_response = vrs_client.get_satellite_data()
                vrs_sats = extract_satellites_from_response(vrs_response)
            
            # Print summary
            real_count = sum(len(sats) for sats in real_sats.values())
            vrs_count = sum(len(sats) for sats in vrs_sats.values())
            
            print(f"[RESULT-{poll_count}] Real: {real_count} satellites | VRS: {vrs_count} satellites")
            print(f"  Real: {' | '.join([f'{k}:{len(v)}' for k,v in real_sats.items() if v])}")
            if vrs_sats:
                print(f"  VRS:  {' | '.join([f'{k}:{len(v)}' for k,v in vrs_sats.items() if v])}")
            
            # Compare
            if real_sats and vrs_sats:
                comparison = compare_ephemeris(real_sats, vrs_sats, position)
                comparisons.append(comparison)
                
                # Show first few matches
                if comparison['matches']:
                    print(f"  Matches: {len(comparison['matches'])} satellites")
                    for i, match in enumerate(comparison['matches'][:3]):
                        print(f"    {match['satellite']}: Real(Az={match['real_az']:.0f}°,El={match['real_el']:.0f}°) " +
                              f"VRS(Az={match['vrs_az']:.0f}°,El={match['vrs_el']:.0f}°) " +
                              f"ΔAz={match['az_diff']:.1f}° ΔEl={match['el_diff']:.1f}°")
                
                if comparison['real_only']:
                    print(f"  Real only: {comparison['real_only'][:5]}")
                if comparison['vrs_only']:
                    print(f"  VRS only: {comparison['vrs_only'][:5]}")
            
            poll_count += 1
            time.sleep(args.interval)
    
    except KeyboardInterrupt:
        print("\n[USER] Stopped by user", file=sys.stderr)
    
    finally:
        real_client.close()
        vrs_client.close()
    
    print()
    print(f"[SUMMARY] Collected {poll_count} samples")
    
    # Save results
    if args.output_csv and comparisons:
        print(f"[SAVE] Writing results to {args.output_csv}")
        try:
            with open(args.output_csv, 'w') as f:
                f.write("timestamp,satellite,real_az,real_el,vrs_az,vrs_el,az_diff,el_diff\n")
                for comp in comparisons:
                    for match in comp.get('matches', []):
                        f.write(f"{comp['timestamp']},{match['satellite']}," +
                               f"{match['real_az']:.1f},{match['real_el']:.1f}," +
                               f"{match['vrs_az']:.1f},{match['vrs_el']:.1f}," +
                               f"{match['az_diff']:.1f},{match['el_diff']:.1f}\n")
        except Exception as e:
            print(f"[ERROR] Failed to write CSV: {e}", file=sys.stderr)
    
    return 0


if __name__ == '__main__':
    sys.exit(main())
