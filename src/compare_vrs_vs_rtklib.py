#!/usr/bin/env python3
"""
DIRECT VRS COMPARISON TEST - Find the discrepancy

This script compares VRS-computed Az/El directly against RTKLIB reference
to identify exactly where calculation differences originate.

Works BACKWARD from Az/El to identify root cause:
1. Az/El comparison → identify error magnitude
2. ENU frame analysis → check transformation
3. ECEF offset → check satellite position vs receiver
4. Receiver ECEF → verify coordinate transformation
5. Ephemeris parameters → check if stale
"""

import sys
import math
import numpy as np
from typing import Tuple

# Import modules
try:
    from rtklib_sat_cache_v2 import RTKLibSatelliteCacheV2
    from coordinate_utils import compute_azimuth_elevation, llh_to_ecef, ecef_offset_to_enu
    print("[INIT] Imports successful", file=sys.stderr, flush=True)
except ImportError as e:
    print(f"[ERROR] Import failed: {e}", file=sys.stderr, flush=True)
    sys.exit(1)


def analyze_single_satellite(sat_id_str: str, receiver_lat: float, receiver_lon: float, receiver_height: float, cache):
    """
    Analyze a single satellite by comparing VRS computation vs RTKLIB reference.
    
    Works BACKWARD from Az/El to identify root cause.
    """
    
    # Get RTKLIB reference data
    rtk_data = cache.get_satellite(sat_id_str)
    if not rtk_data:
        print(f"[{sat_id_str}] Not in RTKLIB cache", file=sys.stderr, flush=True)
        return
    
    rtk_az = rtk_data.get('az')
    rtk_el = rtk_data.get('el')
    rtk_x_mm = rtk_data.get('x')
    rtk_y_mm = rtk_data.get('y')
    rtk_z_mm = rtk_data.get('z')
    
    if rtk_az is None or rtk_el is None:
        print(f"[{sat_id_str}] RTKLIB Az/El not available", file=sys.stderr, flush=True)
        return
    
    # Convert ECEF from Mm to m
    rtk_x = rtk_x_mm * 1e6
    rtk_y = rtk_y_mm * 1e6
    rtk_z = rtk_z_mm * 1e6
    
    # Step 1: Compute VRS Az/El from SAME ECEF coordinates that RTKLIB uses
    print(f"\n{'='*80}", file=sys.stderr, flush=True)
    print(f"[{sat_id_str}] BACKWARD ANALYSIS: Az/El → Root Cause", file=sys.stderr, flush=True)
    print(f"{'='*80}", file=sys.stderr, flush=True)
    
    vrs_el, vrs_az = compute_azimuth_elevation(rtk_x, rtk_y, rtk_z, receiver_lat, receiver_lon, receiver_height)
    
    # Step 1: Compare Az/El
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
    
    # If error is negligible, formulas are correct
    if magnitude < 0.1:
        print(f"\n✓ RESULT: VRS Az/El computation is CORRECT (matches RTKLIB exactly)", 
              file=sys.stderr, flush=True)
        return
    
    # Step 2: Check ENU transformation
    print(f"\n[STEP 2] ENU FRAME TRANSFORMATION (unit vector)", file=sys.stderr, flush=True)
    
    rx_x, rx_y, rx_z = llh_to_ecef(receiver_lat, receiver_lon, receiver_height)
    
    # Offset vectors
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
    
    # Transform to ENU
    e, n, u = ecef_offset_to_enu(dx_u, dy_u, dz_u, receiver_lat, receiver_lon)
    
    print(f"  Receiver ECEF: X={rx_x/1e6:.3f}Mm  Y={rx_y/1e6:.3f}Mm  Z={rx_z/1e6:.3f}Mm", 
          file=sys.stderr, flush=True)
    print(f"  ENU (unit):    E={e:+.4f}  N={n:+.4f}  U={u:+.4f}", file=sys.stderr, flush=True)
    
    # Critical: U component determines elevation
    # El = asin(U) should give the elevation angle
    el_from_u = math.degrees(math.asin(np.clip(u, -1.0, 1.0)))
    print(f"  El from U:     {el_from_u:.2f}° (should match VRS El={vrs_el:.2f}°)", 
          file=sys.stderr, flush=True)
    
    # Step 3: Check ECEF offset calculation
    print(f"\n[STEP 3] ECEF OFFSET ANALYSIS", file=sys.stderr, flush=True)
    print(f"  RTKLIB sat:   X={rtk_x/1e6:.3f}Mm  Y={rtk_y/1e6:.3f}Mm  Z={rtk_z/1e6:.3f}Mm", 
          file=sys.stderr, flush=True)
    print(f"  Receiver:     X={rx_x/1e6:.3f}Mm  Y={rx_y/1e6:.3f}Mm  Z={rx_z/1e6:.3f}Mm", 
          file=sys.stderr, flush=True)
    print(f"  Offset:       ΔX={dx/1e6:+.3f}Mm ΔY={dy/1e6:+.3f}Mm ΔZ={dz/1e6:+.3f}Mm  Distance={distance/1e6:.3f}Mm", 
          file=sys.stderr, flush=True)
    
    # Step 4: Check receiver ECEF
    print(f"\n[STEP 4] RECEIVER POSITION", file=sys.stderr, flush=True)
    print(f"  Config:  Lat={receiver_lat:.6f}°  Lon={receiver_lon:.6f}°  Height={receiver_height:.1f}m", 
          file=sys.stderr, flush=True)
    print(f"  ECEF:    X={rx_x:.1f}m  Y={rx_y:.1f}m  Z={rx_z:.1f}m", 
          file=sys.stderr, flush=True)
    
    # Step 5: Display ephemeris
    if rtk_data.get('M') is not None:
        print(f"\n[STEP 5] EPHEMERIS PARAMETERS (for reference)", file=sys.stderr, flush=True)
        print(f"  M (Mean Anomaly):      {rtk_data.get('M')}", file=sys.stderr, flush=True)
        print(f"  e (Eccentricity):      {rtk_data.get('e')}", file=sys.stderr, flush=True)
        print(f"  i0 (Inclination):      {rtk_data.get('i0')}", file=sys.stderr, flush=True)
        print(f"  Omega0 (RAAN):         {rtk_data.get('omega0')}", file=sys.stderr, flush=True)
        print(f"  omega (Arg Perigee):   {rtk_data.get('omega')}", file=sys.stderr, flush=True)
    
    # Analysis
    print(f"\n[ANALYSIS]", file=sys.stderr, flush=True)
    
    if magnitude < 1.0:
        print(f"✓ RESULT: Az/El match RTKLIB within 1° - formulas are correct", 
              file=sys.stderr, flush=True)
    elif magnitude < 5.0:
        print(f"⚠ RESULT: Az/El match within 1-5° tolerance", 
              file=sys.stderr, flush=True)
        if abs(daz) > abs(del_deg):
            print(f"  → Azimuth error dominates: Check coordinate system orientation", 
                  file=sys.stderr, flush=True)
        else:
            print(f"  → Elevation error dominates: Check ENU transformation", 
                  file=sys.stderr, flush=True)
    else:
        print(f"✗ RESULT: Large Az/El error - formula issue", 
              file=sys.stderr, flush=True)
        print(f"  Possible root causes:", file=sys.stderr, flush=True)
        print(f"  1. Incorrect azimuth formula (check atan2 arguments)", 
              file=sys.stderr, flush=True)
        print(f"  2. Incorrect elevation formula (check asin/acos usage)", 
              file=sys.stderr, flush=True)
        print(f"  3. ENU transformation matrix incorrect", 
              file=sys.stderr, flush=True)
        print(f"  4. Receiver position wrong (Lat/Lon/Height)", 
              file=sys.stderr, flush=True)


def main():
    print("\n" + "="*80, file=sys.stderr, flush=True)
    print("VRS vs RTKLIB DIRECT COMPARISON TEST", file=sys.stderr, flush=True)
    print("="*80, file=sys.stderr, flush=True)
    
    # Receiver position (Mannheim)
    LAT = 49.0589
    LON = 8.7910
    HEIGHT = 253.8
    
    print(f"\nReceiver: Lat={LAT:.6f}° Lon={LON:.6f}° Height={HEIGHT:.1f}m", 
          file=sys.stderr, flush=True)
    
    # Connect to RTKLIB cache
    cache = RTKLibSatelliteCacheV2()
    if not cache.start():
        print(f"[ERROR] Could not connect to RTKLIB cache at 127.0.0.1:2107", 
              file=sys.stderr, flush=True)
        print(f"[HELP] Start RTKLIB with: cd /home/stefan/DEV/RTKLIB/bin && ./rtkrcv -s -sat 2107", 
              file=sys.stderr, flush=True)
        return
    
    import time
    time.sleep(0.5)
    
    # Get all visible satellites
    visible = cache.get_visible_satellites()
    print(f"\nVisible satellites: {len(visible)}", file=sys.stderr, flush=True)
    print(f"Satellites: {', '.join(visible[:10])}", file=sys.stderr, flush=True)
    
    # Analyze each satellite
    for sat_id in visible[:10]:  # Test first 10
        try:
            analyze_single_satellite(sat_id, LAT, LON, HEIGHT, cache)
        except Exception as e:
            print(f"[{sat_id}] Error during analysis: {e}", file=sys.stderr, flush=True)
            import traceback
            traceback.print_exc(file=sys.stderr)
    
    cache.stop()
    
    print(f"\n" + "="*80, file=sys.stderr, flush=True)
    print("ANALYSIS COMPLETE", file=sys.stderr, flush=True)
    print("="*80 + "\n", file=sys.stderr, flush=True)


if __name__ == '__main__':
    main()
