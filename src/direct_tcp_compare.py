#!/usr/bin/env python3
"""
DIRECT TCP COMPARISON TEST - No cache, raw socket connection

This directly connects to RTKLIB port 2107 and compares VRS-computed Az/El
against RTKLIB reference data, working backward to identify the root cause.
"""

import sys
import socket
import time
import math
import re
import numpy as np

try:
    from coordinate_utils import compute_azimuth_elevation, llh_to_ecef, ecef_offset_to_enu
    print("[INIT] Coordinate utils imported successfully", file=sys.stderr, flush=True)
except ImportError as e:
    print(f"[ERROR] Import failed: {e}", file=sys.stderr, flush=True)
    sys.exit(1)


class SimpleRTKLibReader:
    """Simple direct TCP reader for RTKLIB satellite stream."""
    
    def __init__(self, host='127.0.0.1', port=2107):
        self.host = host
        self.port = port
        self.sock = None
        self.buffer = ""
        self.satellites = {}
    
    def connect(self):
        """Connect to RTKLIB satellite stream."""
        try:
            self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.sock.settimeout(5.0)
            self.sock.connect((self.host, self.port))
            print(f"[TCP] Connected to {self.host}:{self.port}", file=sys.stderr, flush=True)
            return True
        except Exception as e:
            print(f"[TCP-ERROR] Connection failed: {e}", file=sys.stderr, flush=True)
            return False
    
    def read_data(self, timeout=3.0):
        """Read and parse satellite data from stream."""
        start_time = time.time()
        
        while time.time() - start_time < timeout:
            try:
                data = self.sock.recv(4096).decode('utf-8', errors='ignore')
                if not data:
                    time.sleep(0.1)
                    continue
                
                self.buffer += data
                
                # Remove line endings and $ symbols (keep structure)
                self.buffer = self.buffer.replace('\n', ' ').replace('\r', ' ')
                
                # Parse [SAT-DATA] lines - extract Az/El for each satellite
                # Format: [SAT-DATA] ... | G01 Az=139.5 El=45.1 vs=OK | G02 Az=142.9 El=15.6 vs=OK | ...
                for match in re.finditer(r'G(\d{2})\s+Az=([\d.]+)\s+El=([\d.-]+)\s+vs=(\w+)', self.buffer):
                    sat_id = f"G{match.group(1)}"
                    try:
                        az = float(match.group(2))
                        el = float(match.group(3))
                        vs = match.group(4)
                        
                        if sat_id not in self.satellites:
                            self.satellites[sat_id] = {}
                        self.satellites[sat_id]['az'] = az
                        self.satellites[sat_id]['el'] = el
                        self.satellites[sat_id]['vs'] = vs
                    except:
                        pass
                
                # Parse [RTKRCV-SAT-ECEF] lines - extract ECEF for each satellite
                # Format: ... G01: x=21.229Mm y=13.315Mm z=8.907Mm, dt=0.0s, ... G02: x=20.217Mm ...
                for match in re.finditer(r'G(\d{2}):\s+x=([\d.-]+)Mm\s+y=([\d.-]+)Mm\s+z=([\d.-]+)Mm', self.buffer):
                    sat_id = f"G{match.group(1)}"
                    try:
                        x_mm = float(match.group(2))
                        y_mm = float(match.group(3))
                        z_mm = float(match.group(4))
                        
                        if sat_id not in self.satellites:
                            self.satellites[sat_id] = {}
                        self.satellites[sat_id]['x'] = x_mm * 1e6  # Convert Mm to m
                        self.satellites[sat_id]['y'] = y_mm * 1e6
                        self.satellites[sat_id]['z'] = z_mm * 1e6
                    except:
                        pass
                
                # Check if we have at least one complete satellite
                for sat_id, data_dict in self.satellites.items():
                    if 'az' in data_dict and 'x' in data_dict:
                        return True
                
                # Clean buffer if too large
                if len(self.buffer) > 50000:
                    self.buffer = self.buffer[-25000:]
                
                time.sleep(0.05)  # Don't spin
            
            except socket.timeout:
                time.sleep(0.05)
                continue
            except Exception as e:
                print(f"[TCP-READ-ERROR] {e}", file=sys.stderr, flush=True)
                time.sleep(0.1)
                continue
        
        return False
    
    def get_satellite(self, sat_id):
        """Get satellite data if complete."""
        sat = self.satellites.get(sat_id)
        if sat and 'az' in sat and 'el' in sat and 'x' in sat:
            return sat
        return None
    
    def get_all_complete(self):
        """Get all satellites with complete data."""
        complete = {}
        for sat_id, data in self.satellites.items():
            if 'az' in data and 'el' in data and 'x' in data:
                complete[sat_id] = data
        return complete
    
    def close(self):
        """Close connection."""
        if self.sock:
            self.sock.close()


def analyze_satellite(sat_id, rtk_data, receiver_lat, receiver_lon, receiver_height):
    """Analyze single satellite backward from Az/El."""
    
    print(f"\n{'='*80}", file=sys.stderr, flush=True)
    print(f"[{sat_id}] ANALYSIS: Az/El Discrepancy Detection", file=sys.stderr, flush=True)
    print(f"{'='*80}", file=sys.stderr, flush=True)
    
    # RTKLIB reference
    rtk_az = rtk_data['az']
    rtk_el = rtk_data['el']
    rtk_x = rtk_data['x']
    rtk_y = rtk_data['y']
    rtk_z = rtk_data['z']
    
    # Compute VRS Az/El from SAME ECEF as RTKLIB
    vrs_el, vrs_az = compute_azimuth_elevation(rtk_x, rtk_y, rtk_z, receiver_lat, receiver_lon, receiver_height)
    
    print(f"\n[STEP 1] AZIMUTH/ELEVATION COMPARISON", file=sys.stderr, flush=True)
    print(f"  RTKLIB: Az={rtk_az:7.2f}°  El={rtk_el:6.2f}°", file=sys.stderr, flush=True)
    print(f"  VRS:    Az={vrs_az:7.2f}°  El={vrs_el:6.2f}°", file=sys.stderr, flush=True)
    
    daz = vrs_az - rtk_az
    del_deg = vrs_el - rtk_el
    
    # Handle azimuth wrapping
    if daz > 180:
        daz -= 360
    elif daz < -180:
        daz += 360
    
    magnitude = math.sqrt(daz**2 + del_deg**2)
    
    if magnitude < 1.0:
        status = "✓ GOOD"
    elif magnitude < 5.0:
        status = "⚠ WARN"
    else:
        status = "✗ BAD"
    
    print(f"  Error:  dAz={daz:+7.2f}° dEl={del_deg:+6.2f}°  Magnitude={magnitude:.2f}° {status}", 
          file=sys.stderr, flush=True)
    
    # If error is small, formula is correct
    if magnitude < 0.1:
        print(f"\n✓ RESULT: VRS Az/El computation is CORRECT!", file=sys.stderr, flush=True)
        return magnitude
    
    # Debug ENU transformation
    print(f"\n[STEP 2] ENU FRAME TRANSFORMATION", file=sys.stderr, flush=True)
    
    rx_x, rx_y, rx_z = llh_to_ecef(receiver_lat, receiver_lon, receiver_height)
    
    dx = rtk_x - rx_x
    dy = rtk_y - rx_y
    dz = rtk_z - rx_z
    distance = math.sqrt(dx**2 + dy**2 + dz**2)
    
    # Normalize to unit vector
    if distance > 0:
        dx_u = dx / distance
        dy_u = dy / distance
        dz_u = dz / distance
    else:
        dx_u = dy_u = dz_u = 0
    
    e, n, u = ecef_offset_to_enu(dx_u, dy_u, dz_u, receiver_lat, receiver_lon)
    
    print(f"  Receiver: X={rx_x/1e6:.3f}Mm  Y={rx_y/1e6:.3f}Mm  Z={rx_z/1e6:.3f}Mm", 
          file=sys.stderr, flush=True)
    print(f"  ENU:      E={e:+.4f}  N={n:+.4f}  U={u:+.4f}", file=sys.stderr, flush=True)
    
    # What elevation should we get from U?
    u_clamped = np.clip(u, -1.0, 1.0)
    el_from_u = math.degrees(math.asin(u_clamped))
    print(f"  El from U: {el_from_u:.2f}° (from asin(U)), VRS El={vrs_el:.2f}°", 
          file=sys.stderr, flush=True)
    
    # Check ECEF positions
    print(f"\n[STEP 3] ECEF POSITION", file=sys.stderr, flush=True)
    print(f"  RTKLIB: X={rtk_x/1e6:.3f}Mm  Y={rtk_y/1e6:.3f}Mm  Z={rtk_z/1e6:.3f}Mm", 
          file=sys.stderr, flush=True)
    print(f"  Receiver: X={rx_x/1e6:.3f}Mm  Y={rx_y/1e6:.3f}Mm  Z={rx_z/1e6:.3f}Mm", 
          file=sys.stderr, flush=True)
    
    return magnitude


def main():
    print("\n" + "="*80, file=sys.stderr, flush=True)
    print("DIRECT TCP: VRS vs RTKLIB COMPARISON", file=sys.stderr, flush=True)
    print("="*80, file=sys.stderr, flush=True)
    
    # Receiver position
    LAT = 49.0589
    LON = 8.7910
    HEIGHT = 253.8
    
    print(f"\nReceiver: Lat={LAT}° Lon={LON}° Height={HEIGHT}m", file=sys.stderr, flush=True)
    
    # Connect to RTKLIB
    reader = SimpleRTKLibReader()
    if not reader.connect():
        return
    
    print(f"[TCP] Reading satellite data...", file=sys.stderr, flush=True)
    
    if not reader.read_data(timeout=3.0):
        print(f"[ERROR] No data received from RTKLIB", file=sys.stderr, flush=True)
        reader.close()
        return
    
    complete = reader.get_all_complete()
    print(f"[DATA] Got {len(complete)} complete satellite records", file=sys.stderr, flush=True)
    print(f"[SATS] {', '.join(sorted(complete.keys())[:10])}", file=sys.stderr, flush=True)
    
    # Analyze each satellite
    errors = {}
    for sat_id in sorted(complete.keys())[:10]:  # First 10
        error = analyze_satellite(sat_id, complete[sat_id], LAT, LON, HEIGHT)
        errors[sat_id] = error
    
    # Summary
    print(f"\n" + "="*80, file=sys.stderr, flush=True)
    print("SUMMARY", file=sys.stderr, flush=True)
    print("="*80, file=sys.stderr, flush=True)
    
    for sat_id in sorted(errors.keys()):
        err = errors[sat_id]
        if err < 1.0:
            status = "✓ GOOD"
        elif err < 5.0:
            status = "⚠ WARN"
        else:
            status = "✗ BAD"
        print(f"  {sat_id}: {err:6.2f}° {status}", file=sys.stderr, flush=True)
    
    mean_error = np.mean(list(errors.values())) if errors else 0
    max_error = np.max(list(errors.values())) if errors else 0
    
    print(f"\nMean error: {mean_error:.2f}°", file=sys.stderr, flush=True)
    print(f"Max error:  {max_error:.2f}°", file=sys.stderr, flush=True)
    
    reader.close()
    print(f"\n" + "="*80 + "\n", file=sys.stderr, flush=True)


if __name__ == '__main__':
    main()
