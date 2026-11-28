#!/usr/bin/env python3
"""
VRS INTEGRATED CALCULATION DEBUGGER - BACKWARD ANALYSIS FROM AZ/EL

Starting from the final output (Azimuth/Elevation), this module traces calculation
errors backward through the entire computation chain to identify the root cause.

Analysis Flow:
1. Az/El Output (computed) vs Reference (RTKLIB)
2. ENU Frame (East/North/Up components)
3. ECEF Offset (satellite - receiver position)
4. Satellite ECEF Position (from ephemeris or provided)
5. Receiver ECEF Position (from geodetic)
6. Geodetic Receiver Coordinates (configuration)
7. Ephemeris Parameters (if used)

Author: Debug System
Date: February 2026
"""

import sys
import time
import socket
import threading
import json
import math
from collections import defaultdict
import numpy as np
from datetime import datetime
from typing import Dict, Tuple, Optional, List

# Try to import RTKLIB cache for reference data
try:
    from rtklib_sat_cache_v2 import RTKLibSatelliteCacheV2
    HAS_RTKLIB_CACHE = True
except ImportError:
    HAS_RTKLIB_CACHE = False

# Try to import coordinate utilities
try:
    from coordinate_utils import (
        llh_to_ecef, ecef_to_llh, ecef_offset_to_enu,
        compute_azimuth_elevation
    )
    HAS_COORD_UTILS = True
except ImportError:
    HAS_COORD_UTILS = False


class VRSBackwardDebugger:
    """
    Backward calculation debugger starting from Az/El and working to root causes.
    
    This debugger compares VRS calculations at each stage against RTKLIB reference
    to identify exactly where discrepancies originate.
    """
    
    def __init__(self, receiver_lat: float, receiver_lon: float, receiver_height: float,
                 rtklib_host: str = '127.0.0.1', rtklib_port: int = 2107,
                 verbose: bool = False, logfile: Optional[str] = None, shared_cache=None):
        """
        Initialize the backward debugger.
        
        Args:
            receiver_lat: Receiver latitude in degrees
            receiver_lon: Receiver longitude in degrees
            receiver_height: Receiver height in meters
            rtklib_host: RTKLIB cache server host
            rtklib_port: RTKLIB cache server port
            verbose: Print detailed debug output
            logfile: Optional log file for detailed output
            shared_cache: Optional pre-initialized RTKLibSatelliteCacheV2 instance (to avoid duplicate connections)
        """
        self.receiver_lat = receiver_lat
        self.receiver_lon = receiver_lon
        self.receiver_height = receiver_height
        
        self.verbose = verbose
        self.logfile = logfile
        
        # RTKLIB reference data cache
        self.cache = None
        self.cache_available = False
        
        # Statistics tracking
        self.stats = {
            'total_checks': 0,
            'az_el_good': 0,  # < 1°
            'az_el_warn': 0,  # 1-5°
            'az_el_bad': 0,   # >= 5°
            'ecef_good': 0,   # < 10 km
            'ecef_warn': 0,   # 10-100 km
            'ecef_bad': 0,    # >= 100 km
            'errors_by_sat': defaultdict(dict),
            'error_magnitudes': [],
        }
        
        # Use shared cache if provided, otherwise create our own
        if shared_cache is not None:
            self.cache = shared_cache
            self.cache_available = (self.cache is not None) and len(self.cache.satellites) > 0
            self._log(f"✓ Using shared RTKLIB cache ({len(self.cache.satellites)} satellites)")
        elif HAS_RTKLIB_CACHE:
            try:
                self.cache = RTKLibSatelliteCacheV2(host=rtklib_host, port=rtklib_port)
                if self.cache.start():
                    self.cache_available = True
                    self._log(f"✓ RTKLIB cache connected to {rtklib_host}:{rtklib_port}")
                else:
                    self._log("⚠ RTKLIB cache failed to start")
            except Exception as e:
                self._log(f"⚠ Could not connect to RTKLIB: {e}")
        
        # Receiver ECEF position (computed once)
        self.receiver_ecef = None
        if HAS_COORD_UTILS:
            try:
                self.receiver_ecef = llh_to_ecef(receiver_lat, receiver_lon, receiver_height)
            except:
                pass
    
    def _log(self, msg: str):
        """Log message to stdout and optional logfile."""
        print(msg, file=sys.stderr, flush=True)
        if self.logfile:
            try:
                with open(self.logfile, 'a') as f:
                    f.write(msg + '\n')
            except:
                pass
    
    def debug_satellite_calculation(self, sat_id: str, vrs_az_deg: float, vrs_el_deg: float,
                                    vrs_x_ecef: float, vrs_y_ecef: float, vrs_z_ecef: float):
        """
        Debug a single satellite calculation by comparing against RTKLIB reference.
        
        Works backward from Az/El to identify the root cause of any discrepancy.
        
        Args:
            sat_id: Satellite ID (e.g., 'G01', 'R05')
            vrs_az_deg: VRS computed azimuth (degrees)
            vrs_el_deg: VRS computed elevation (degrees)
            vrs_x_ecef: VRS satellite ECEF X (meters)
            vrs_y_ecef: VRS satellite ECEF Y (meters)
            vrs_z_ecef: VRS satellite ECEF Z (meters)
        """
        self.stats['total_checks'] += 1
        
        if not self.cache_available:
            self._log(f"[{sat_id}] RTKLIB cache not available - skipping debug")
            return
        
        # Step 1: Get RTKLIB reference data
        rtk_data = self.cache.get_satellite(sat_id)
        if not rtk_data:
            self._log(f"[{sat_id}] Not in RTKLIB cache")
            return
        
        rtk_az = rtk_data.get('az', None)
        rtk_el = rtk_data.get('el', None)
        rtk_x = rtk_data.get('x', None) * 1e6 if rtk_data.get('x') else None  # Convert Mm to m
        rtk_y = rtk_data.get('y', None) * 1e6 if rtk_data.get('y') else None
        rtk_z = rtk_data.get('z', None) * 1e6 if rtk_data.get('z') else None
        
        if rtk_az is None or rtk_el is None:
            self._log(f"[{sat_id}] RTKLIB Az/El not available")
            return
        
        # Step 2: Compare Az/El (final output)
        self._debug_az_el(sat_id, vrs_az_deg, vrs_el_deg, rtk_az, rtk_el, rtk_data)
        
        # Step 3: Compare ECEF positions
        if rtk_x is not None and rtk_y is not None and rtk_z is not None:
            self._debug_ecef_position(sat_id, vrs_x_ecef, vrs_y_ecef, vrs_z_ecef, rtk_x, rtk_y, rtk_z)
        
        # Step 4: Debug ENU transformation (bridge between ECEF and Az/El)
        if HAS_COORD_UTILS and self.receiver_ecef and rtk_x is not None:
            self._debug_enu_frame(sat_id, vrs_x_ecef, vrs_y_ecef, vrs_z_ecef, rtk_x, rtk_y, rtk_z)
        
        # Step 5: Debug receiver ECEF position
        self._debug_receiver_ecef(sat_id, rtk_data)
        
        # Step 6: Display ephemeris parameters if available
        if rtk_data.get('M') is not None:
            self._debug_ephemeris_params(sat_id, rtk_data)
    
    def _debug_az_el(self, sat_id: str, vrs_az: float, vrs_el: float, 
                     rtk_az: float, rtk_el: float, rtk_data: dict):
        """Debug Az/El comparison and classify error."""
        daz = vrs_az - rtk_az
        del_deg = vrs_el - rtk_el
        
        # Handle azimuth wrapping
        if daz > 180:
            daz -= 360
        elif daz < -180:
            daz += 360
        
        magnitude = math.sqrt(daz**2 + del_deg**2)
        
        # Classify error
        if magnitude < 1.0:
            status = "✓ GOOD"
            self.stats['az_el_good'] += 1
        elif magnitude < 5.0:
            status = "⚠ WARN"
            self.stats['az_el_warn'] += 1
        else:
            status = "✗ BAD"
            self.stats['az_el_bad'] += 1
        
        # Store error
        self.stats['errors_by_sat'][sat_id]['az_el_error'] = magnitude
        self.stats['error_magnitudes'].append(magnitude)
        
        # Print detailed output
        self._log(f"\n[{sat_id}] AZIMUTH/ELEVATION CHECK {status}")
        self._log(f"  RTKLIB: Az={rtk_az:7.2f}°  El={rtk_el:6.2f}°")
        self._log(f"  VRS:    Az={vrs_az:7.2f}°  El={vrs_el:6.2f}°")
        self._log(f"  Error:  dAz={daz:+7.2f}° dEl={del_deg:+6.2f}°  Magnitude={magnitude:.2f}°")
        
        # Error analysis
        if magnitude >= 1.0:
            self._analyze_az_el_error(sat_id, daz, del_deg, magnitude, rtk_data)
    
    def _analyze_az_el_error(self, sat_id: str, daz: float, del_deg: float, magnitude: float, rtk_data: dict):
        """Analyze Az/El error and suggest root causes."""
        self._log(f"  Analysis:")
        
        # Check for systematic offsets
        if abs(daz) > abs(del_deg):
            self._log(f"    • Azimuth error dominates (|ΔAz|={abs(daz):.2f}° > |ΔEl|={abs(del_deg):.2f}°)")
            if daz > 10:
                self._log(f"      → Large +Az offset: Check receiver longitude")
            elif daz < -10:
                self._log(f"      → Large -Az offset: Check receiver longitude")
            else:
                self._log(f"      → Possible ENU frame transformation error")
        else:
            self._log(f"    • Elevation error dominates (|ΔEl|={abs(del_deg):.2f}° > |ΔAz|={abs(daz):.2f}°)")
            if del_deg > 10:
                self._log(f"      → Large +El offset: Check receiver latitude or height")
            elif del_deg < -10:
                self._log(f"      → Large -El offset: Check receiver latitude or height")
        
        if magnitude > 30:
            self._log(f"    • CRITICAL ERROR: Magnitude > 30° suggests formula error")
            self._log(f"      → Check coordinate_utils.compute_azimuth_elevation()")
            self._log(f"      → Check ENU transformation matrix")
            self._log(f"      → Check ECEF offset calculation")
    
    def _debug_ecef_position(self, sat_id: str, vrs_x: float, vrs_y: float, vrs_z: float,
                             rtk_x: float, rtk_y: float, rtk_z: float):
        """Debug satellite ECEF position comparison."""
        dx = vrs_x - rtk_x
        dy = vrs_y - rtk_y
        dz = vrs_z - rtk_z
        
        distance = math.sqrt(dx**2 + dy**2 + dz**2)
        distance_km = distance / 1000
        
        # Classify error
        if distance_km < 10:
            status = "✓ GOOD"
            self.stats['ecef_good'] += 1
        elif distance_km < 100:
            status = "⚠ WARN"
            self.stats['ecef_warn'] += 1
        else:
            status = "✗ BAD"
            self.stats['ecef_bad'] += 1
        
        # Store error
        self.stats['errors_by_sat'][sat_id]['ecef_error_km'] = distance_km
        
        self._log(f"\n[{sat_id}] ECEF POSITION CHECK {status}")
        self._log(f"  RTKLIB: X={rtk_x/1e6:8.3f}Mm  Y={rtk_y/1e6:8.3f}Mm  Z={rtk_z/1e6:8.3f}Mm")
        self._log(f"  VRS:    X={vrs_x/1e6:8.3f}Mm  Y={vrs_y/1e6:8.3f}Mm  Z={vrs_z/1e6:8.3f}Mm")
        self._log(f"  Error:  ΔX={dx/1000:7.2f}km  ΔY={dy/1000:7.2f}km  ΔZ={dz/1000:7.2f}km  Total={distance_km:.2f}km")
        
        if distance_km >= 10:
            self._log(f"  Analysis:")
            if distance_km > 100:
                self._log(f"    • CRITICAL: Position error > 100km")
                self._log(f"      → Check ephemeris source (RINEX age, weak signal)")
                self._log(f"      → Check GPS week/time alignment")
                self._log(f"      → Check if ephemeris is stale")
            else:
                self._log(f"    • Moderate position error: {distance_km:.1f}km")
                self._log(f"      → May be due to missing relativistic correction")
                self._log(f"      → Check ephemeris transmission time alignment")
    
    def _debug_enu_frame(self, sat_id: str, vrs_x: float, vrs_y: float, vrs_z: float,
                         rtk_x: float, rtk_y: float, rtk_z: float):
        """Debug ENU frame transformation (bridge between ECEF and Az/El)."""
        from coordinate_utils import ecef_offset_to_enu
        
        # Compute ENU for both VRS and RTKLIB
        try:
            vrs_dx = vrs_x - self.receiver_ecef[0]
            vrs_dy = vrs_y - self.receiver_ecef[1]
            vrs_dz = vrs_z - self.receiver_ecef[2]
            
            rtk_dx = rtk_x - self.receiver_ecef[0]
            rtk_dy = rtk_y - self.receiver_ecef[1]
            rtk_dz = rtk_z - self.receiver_ecef[2]
            
            # Normalize to unit vectors (like Az/El computation does)
            vrs_dist = math.sqrt(vrs_dx**2 + vrs_dy**2 + vrs_dz**2)
            rtk_dist = math.sqrt(rtk_dx**2 + rtk_dy**2 + rtk_dz**2)
            
            if vrs_dist > 0:
                vrs_dx_u = vrs_dx / vrs_dist
                vrs_dy_u = vrs_dy / vrs_dist
                vrs_dz_u = vrs_dz / vrs_dist
            else:
                vrs_dx_u = vrs_dy_u = vrs_dz_u = 0
            
            if rtk_dist > 0:
                rtk_dx_u = rtk_dx / rtk_dist
                rtk_dy_u = rtk_dy / rtk_dist
                rtk_dz_u = rtk_dz / rtk_dist
            else:
                rtk_dx_u = rtk_dy_u = rtk_dz_u = 0
            
            vrs_e, vrs_n, vrs_u = ecef_offset_to_enu(vrs_dx_u, vrs_dy_u, vrs_dz_u,
                                                      self.receiver_lat, self.receiver_lon)
            rtk_e, rtk_n, rtk_u = ecef_offset_to_enu(rtk_dx_u, rtk_dy_u, rtk_dz_u,
                                                      self.receiver_lat, self.receiver_lon)
            
            self._log(f"\n[{sat_id}] ENU FRAME CHECK (Unit Vector)")
            self._log(f"  RTKLIB: E={rtk_e:+.4f}  N={rtk_n:+.4f}  U={rtk_u:+.4f}")
            self._log(f"  VRS:    E={vrs_e:+.4f}  N={vrs_n:+.4f}  U={vrs_u:+.4f}")
            self._log(f"  Error:  ΔE={vrs_e - rtk_e:+.4f}  ΔN={vrs_n - rtk_n:+.4f}  ΔU={vrs_u - rtk_u:+.4f}")
            
            # The Up component is critical - it determines elevation
            if abs(vrs_u - rtk_u) > 0.01:
                self._log(f"  ⚠ Large error in U component (elevation determination)")
        except Exception as e:
            self._log(f"  ⚠ Could not compute ENU: {e}")
    
    def _debug_receiver_ecef(self, sat_id: str, rtk_data: dict):
        """Debug receiver ECEF position calculation."""
        if not self.receiver_ecef or not HAS_COORD_UTILS:
            return
        
        # Verify receiver ECEF is correct
        rx_x, rx_y, rx_z = self.receiver_ecef
        
        self._log(f"\n[{sat_id}] RECEIVER POSITION")
        self._log(f"  Config:   Lat={self.receiver_lat:.6f}°  Lon={self.receiver_lon:.6f}°  Height={self.receiver_height:.1f}m")
        self._log(f"  ECEF:     X={rx_x/1e6:.3f}Mm  Y={rx_y/1e6:.3f}Mm  Z={rx_z/1e6:.3f}Mm")
        
        # Verify by converting back to geodetic
        try:
            lat_check, lon_check, h_check = ecef_to_llh(rx_x, rx_y, rx_z)
            self._log(f"  Verify:   Lat={lat_check:.6f}° (Δ={lat_check - self.receiver_lat:.6f}°)")
            self._log(f"            Lon={lon_check:.6f}° (Δ={lon_check - self.receiver_lon:.6f}°)")
            self._log(f"            Height={h_check:.1f}m (Δ={h_check - self.receiver_height:.1f}m)")
        except:
            self._log(f"  Could not verify by reverse conversion")
    
    def _debug_ephemeris_params(self, sat_id: str, rtk_data: dict):
        """Display ephemeris parameters for reference."""
        self._log(f"\n[{sat_id}] EPHEMERIS PARAMETERS")
        self._log(f"  M (Mean Anomaly):      {rtk_data.get('M', 'N/A')}")
        self._log(f"  e (Eccentricity):      {rtk_data.get('e', 'N/A')}")
        self._log(f"  i0 (Inclination):      {rtk_data.get('i0', 'N/A')}")
        self._log(f"  Omega0 (RAAN):         {rtk_data.get('omega0', 'N/A')}")
        self._log(f"  omega (Arg Perigee):   {rtk_data.get('omega', 'N/A')}")
    
    def print_summary_report(self):
        """Print comprehensive summary of all debug checks."""
        if self.stats['total_checks'] == 0:
            self._log("\n[SUMMARY] No satellites debugged")
            return
        
        self._log("\n" + "="*80)
        self._log("VRS BACKWARD DEBUG SUMMARY")
        self._log("="*80)
        
        # Az/El statistics
        total = self.stats['total_checks']
        good = self.stats['az_el_good']
        warn = self.stats['az_el_warn']
        bad = self.stats['az_el_bad']
        
        self._log(f"\nAZIMUTH/ELEVATION CLASSIFICATION:")
        self._log(f"  ✓ GOOD (<1°):    {good:3d} / {total}  ({100*good/total:5.1f}%)")
        self._log(f"  ⚠ WARN (1-5°):   {warn:3d} / {total}  ({100*warn/total:5.1f}%)")
        self._log(f"  ✗ BAD  (≥5°):    {bad:3d} / {total}  ({100*bad/total:5.1f}%)")
        
        if self.stats['error_magnitudes']:
            mags = self.stats['error_magnitudes']
            self._log(f"\nERROR MAGNITUDE STATISTICS:")
            self._log(f"  Mean:   {np.mean(mags):.2f}°")
            self._log(f"  StdDev: {np.std(mags):.2f}°")
            self._log(f"  Max:    {np.max(mags):.2f}°")
            self._log(f"  Min:    {np.min(mags):.2f}°")
        
        # ECEF statistics
        good_e = self.stats['ecef_good']
        warn_e = self.stats['ecef_warn']
        bad_e = self.stats['ecef_bad']
        
        if good_e + warn_e + bad_e > 0:
            total_e = good_e + warn_e + bad_e
            self._log(f"\nECEF POSITION CLASSIFICATION:")
            self._log(f"  ✓ GOOD (<10km):   {good_e:3d} / {total_e}  ({100*good_e/total_e:5.1f}%)")
            self._log(f"  ⚠ WARN (10-100km):{warn_e:3d} / {total_e}  ({100*warn_e/total_e:5.1f}%)")
            self._log(f"  ✗ BAD  (≥100km):  {bad_e:3d} / {total_e}  ({100*bad_e/total_e:5.1f}%)")
        
        # Problem identification
        self._log(f"\nPROBLEM ANALYSIS:")
        if bad > total * 0.1:
            self._log(f"  ✗ CRITICAL: ≥10% of satellites BAD")
            self._log(f"    → Check coordinate transformation formulas")
            self._log(f"    → Review azimuth/elevation calculation")
        elif warn > total * 0.2:
            self._log(f"  ⚠ MODERATE: ≥20% of satellites in WARN category")
            self._log(f"    → Check receiver position configuration")
            self._log(f"    → Verify ECEF offset calculation")
        else:
            self._log(f"  ✓ Good accuracy: {good/total*100:.1f}% of satellites within tolerance")
        
        self._log("\n" + "="*80 + "\n")


def test_backward_debugger():
    """Quick test of the backward debugger."""
    print("[TEST] VRS Backward Debugger\n")
    
    # Receiver position (approximate)
    LAT = 49.0589  # Mannheim
    LON = 8.7910
    HEIGHT = 253.8
    
    debugger = VRSBackwardDebugger(LAT, LON, HEIGHT, verbose=True)
    
    if debugger.cache_available:
        # Simulate VRS observations (with small intentional errors)
        cache = debugger.cache
        
        for sat_id in ['G01', 'G02', 'G03']:
            data = cache.get_satellite(sat_id)
            if data:
                # Simulate VRS output (add 0.5° error)
                vrs_az = data['az'] + 0.3
                vrs_el = data['el'] + 0.2
                vrs_x = data['x'] * 1e6 + 5000  # 5km error
                vrs_y = data['y'] * 1e6 + 3000
                vrs_z = data['z'] * 1e6 + 2000
                
                print(f"Debugging {sat_id}...")
                debugger.debug_satellite_calculation(sat_id, vrs_az, vrs_el, vrs_x, vrs_y, vrs_z)
        
        debugger.print_summary_report()
    else:
        print("[ERROR] RTKLIB cache not available")


if __name__ == '__main__':
    test_backward_debugger()
