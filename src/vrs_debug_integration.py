#!/usr/bin/env python3
"""
VRS Integration Module - Drop-in debugging for vrs_observations.py

Add this to your VRS code to enable comprehensive calculation debugging.
Shows side-by-side comparison of VRS calculations vs RTKLIB reference.

Usage:
    from vrs_debug_integration import VRSDebugIntegration
    
    # At startup
    debug = VRSDebugIntegration(receiver_lat, receiver_lon, receiver_height)
    debug.start()
    
    # In observation synthesis loop, after computing VRS values
    debug.check_satellite('G01', vrs_az=130.5, vrs_el=60.2, vrs_x=20.1, ...)
    
    # At shutdown
    debug.stop()
    debug.print_report()
"""

import logging
import math
from datetime import datetime
from typing import Optional, Dict, Any
from vrs_calculation_debugger import VRSCalculationDebugger

logger = logging.getLogger(__name__)


class VRSDebugIntegration:
    """
    Easy integration of VRS debugging into existing observation synthesis code.
    
    Drop-in replacement for manual debugging - handles all comparison logic.
    """
    
    def __init__(self, receiver_lat: float, receiver_lon: float, receiver_height: float,
                 enable_logging: bool = True, logfile: str = '/tmp/vrs_observations_debug.log'):
        """
        Initialize debug integration.
        
        Args:
            receiver_lat: Receiver latitude (degrees)
            receiver_lon: Receiver longitude (degrees)  
            receiver_height: Receiver height (meters)
            enable_logging: Enable file logging
            logfile: Path to debug logfile
        """
        self.receiver_lat = receiver_lat
        self.receiver_lon = receiver_lon
        self.receiver_height = receiver_height
        
        # Setup logging
        if enable_logging:
            handler = logging.FileHandler(logfile)
            handler.setFormatter(logging.Formatter('%(asctime)s - %(levelname)s - %(message)s'))
            logger.addHandler(handler)
            logger.setLevel(logging.DEBUG)
        
        # Initialize debugger
        self.debugger = VRSCalculationDebugger(
            receiver_lat, receiver_lon, receiver_height
        )
        
        # Statistics
        self.checked_satellites = []
        self.errors_by_type = {
            'az_el_good': [],
            'az_el_warn': [],
            'az_el_bad': [],
            'ecef_good': [],
            'ecef_warn': [],
            'ecef_bad': []
        }
        
        logger.info("VRS Debug Integration initialized")
    
    def start(self) -> bool:
        """Start the debug system"""
        success = self.debugger.start()
        if success:
            logger.info("✓ VRS Debug System Started")
        else:
            logger.error("✗ Failed to start VRS Debug System (RTKLIB not available)")
        return success
    
    def stop(self):
        """Stop the debug system"""
        self.debugger.stop()
        logger.info("✓ VRS Debug System Stopped")
    
    def check_satellite(self, sat_id: str,
                       vrs_az: Optional[float] = None,
                       vrs_el: Optional[float] = None,
                       vrs_x: Optional[float] = None,
                       vrs_y: Optional[float] = None,
                       vrs_z: Optional[float] = None,
                       verbose: bool = True) -> Dict[str, Any]:
        """
        Check a single VRS satellite calculation against RTKLIB reference.
        
        Args:
            sat_id: Satellite ID (e.g., 'G01')
            vrs_az: Your computed azimuth (degrees)
            vrs_el: Your computed elevation (degrees)
            vrs_x: Your computed X position (Mm)
            vrs_y: Your computed Y position (Mm)
            vrs_z: Your computed Z position (Mm)
            verbose: Print detailed output
            
        Returns:
            Dict with comparison results and error info
        """
        # Get debug info
        debug_result = self.debugger.debug_satellite_calculation(
            sat_id, vrs_az, vrs_el, vrs_x, vrs_y, vrs_z
        )
        
        # Track errors
        self.checked_satellites.append(sat_id)
        self._track_errors(sat_id, debug_result)
        
        if verbose:
            self._print_check_result(sat_id, debug_result)
        
        return debug_result
    
    def _track_errors(self, sat_id: str, debug_result: Dict):
        """Track error statistics"""
        for step in debug_result.get('steps', []):
            if step['name'] == 'Azimuth/Elevation' and step.get('errors'):
                mag = step['errors'].get('magnitude_deg', 0)
                if mag < 1.0:
                    self.errors_by_type['az_el_good'].append((sat_id, mag))
                elif mag < 5.0:
                    self.errors_by_type['az_el_warn'].append((sat_id, mag))
                else:
                    self.errors_by_type['az_el_bad'].append((sat_id, mag))
            
            if step['name'] == 'ECEF Position' and step.get('errors'):
                dist_km = step['errors'].get('distance_error_km', 0)
                if dist_km < 0.010:
                    self.errors_by_type['ecef_good'].append((sat_id, dist_km))
                elif dist_km < 0.100:
                    self.errors_by_type['ecef_warn'].append((sat_id, dist_km))
                else:
                    self.errors_by_type['ecef_bad'].append((sat_id, dist_km))
    
    def _print_check_result(self, sat_id: str, debug_result: Dict):
        """Print concise check result"""
        print(f"\n[{sat_id}] Calculation Check at {datetime.utcnow().isoformat()}")
        
        for step in debug_result.get('steps', []):
            if step['name'] == 'Azimuth/Elevation':
                if step.get('vrs'):
                    rtk_az = step['rtk']['azimuth_deg']
                    rtk_el = step['rtk']['elevation_deg']
                    vrs_az = step['vrs']['azimuth_deg']
                    vrs_el = step['vrs']['elevation_deg']
                    err_az = step['errors']['az_err_deg']
                    err_el = step['errors']['el_err_deg']
                    mag = step['errors']['magnitude_deg']
                    
                    print(f"  Az/El:")
                    print(f"    RTKLIB: Az={rtk_az:7.2f}° El={rtk_el:7.2f}°")
                    print(f"    VRS:    Az={vrs_az:7.2f}° El={vrs_el:7.2f}°")
                    print(f"    Error:  dAz={err_az:7.2f}° dEl={err_el:7.2f}° (mag={mag:.2f}°)", end='')
                    
                    if mag < 1.0:
                        print(" ✓ GOOD")
                    elif mag < 5.0:
                        print(" ⚠ WARN")
                    else:
                        print(" ✗ BAD")
            
            elif step['name'] == 'ECEF Position':
                if step.get('vrs'):
                    rtk_x = step['rtk']['x_mm'] / 1000  # Back to Mm for display
                    rtk_y = step['rtk']['y_mm'] / 1000
                    rtk_z = step['rtk']['z_mm'] / 1000
                    vrs_x = step['vrs']['x_mm'] / 1000
                    vrs_y = step['vrs']['y_mm'] / 1000
                    vrs_z = step['vrs']['z_mm'] / 1000
                    err_km = step['errors']['distance_error_km']
                    
                    print(f"  ECEF:")
                    print(f"    RTKLIB: X={rtk_x:8.3f}Mm Y={rtk_y:8.3f}Mm Z={rtk_z:8.3f}Mm")
                    print(f"    VRS:    X={vrs_x:8.3f}Mm Y={vrs_y:8.3f}Mm Z={vrs_z:8.3f}Mm")
                    print(f"    Error:  {err_km:.3f}km", end='')
                    
                    if err_km < 0.010:
                        print(" ✓ GOOD")
                    elif err_km < 0.100:
                        print(" ✓ OK")
                    elif err_km < 1.0:
                        print(" ⚠ WARN")
                    else:
                        print(" ✗ BAD")
    
    def print_summary_report(self):
        """Print comprehensive summary report"""
        print("\n" + "="*100)
        print("VRS DEBUG INTEGRATION - SUMMARY REPORT")
        print("="*100 + "\n")
        
        total = len(self.checked_satellites)
        if total == 0:
            print("No satellites checked")
            return
        
        print(f"Satellites Checked: {total}")
        print(f"Unique satellites: {len(set(self.checked_satellites))}")
        
        print("\n" + "-"*100)
        print("AZIMUTH/ELEVATION ERROR CLASSIFICATION")
        print("-"*100)
        
        good = len(self.errors_by_type['az_el_good'])
        warn = len(self.errors_by_type['az_el_warn'])
        bad = len(self.errors_by_type['az_el_bad'])
        total_az_el = good + warn + bad
        
        if total_az_el > 0:
            print(f"\n✓ GOOD (<1°):   {good:3d}  ({100*good/total_az_el:5.1f}%)")
            if self.errors_by_type['az_el_good']:
                avg = sum(e[1] for e in self.errors_by_type['az_el_good']) / len(self.errors_by_type['az_el_good'])
                print(f"           Average error: {avg:.2f}°")
            
            print(f"⚠ WARN (1-5°):  {warn:3d}  ({100*warn/total_az_el:5.1f}%)")
            if self.errors_by_type['az_el_warn']:
                avg = sum(e[1] for e in self.errors_by_type['az_el_warn']) / len(self.errors_by_type['az_el_warn'])
                print(f"           Average error: {avg:.2f}°")
            
            print(f"✗ BAD (>5°):    {bad:3d}  ({100*bad/total_az_el:5.1f}%)")
            if self.errors_by_type['az_el_bad']:
                avg = sum(e[1] for e in self.errors_by_type['az_el_bad']) / len(self.errors_by_type['az_el_bad'])
                max_err = max(e[1] for e in self.errors_by_type['az_el_bad'])
                print(f"           Average error: {avg:.2f}°, Max: {max_err:.2f}°")
                bad_sats = [e[0] for e in self.errors_by_type['az_el_bad']]
                print(f"           Satellites: {', '.join(bad_sats)}")
        
        print("\n" + "-"*100)
        print("ECEF POSITION ERROR CLASSIFICATION")
        print("-"*100)
        
        good = len(self.errors_by_type['ecef_good'])
        warn = len(self.errors_by_type['ecef_warn'])
        bad = len(self.errors_by_type['ecef_bad'])
        total_ecef = good + warn + bad
        
        if total_ecef > 0:
            print(f"\n✓ GOOD (<10m):   {good:3d}  ({100*good/total_ecef:5.1f}%)")
            if self.errors_by_type['ecef_good']:
                avg = sum(e[1] for e in self.errors_by_type['ecef_good']) / len(self.errors_by_type['ecef_good'])
                print(f"            Average error: {avg*1000:.1f}m")
            
            print(f"✓ OK (<100m):    {warn:3d}  ({100*warn/total_ecef:5.1f}%)")
            if self.errors_by_type['ecef_warn']:
                avg = sum(e[1] for e in self.errors_by_type['ecef_warn']) / len(self.errors_by_type['ecef_warn'])
                print(f"            Average error: {avg*1000:.1f}m")
            
            print(f"✗ BAD (>100m):   {bad:3d}  ({100*bad/total_ecef:5.1f}%)")
            if self.errors_by_type['ecef_bad']:
                avg = sum(e[1] for e in self.errors_by_type['ecef_bad']) / len(self.errors_by_type['ecef_bad'])
                max_err = max(e[1] for e in self.errors_by_type['ecef_bad'])
                print(f"            Average error: {avg*1000:.1f}m, Max: {max_err*1000:.1f}m")
                bad_sats = [e[0] for e in self.errors_by_type['ecef_bad']]
                print(f"            Satellites: {', '.join(bad_sats)}")
        
        print("\n" + "-"*100)
        print("RECOMMENDATIONS")
        print("-"*100)
        
        if bad > 0:
            print("\n✗ Large Az/El errors detected. Check:")
            print("  1. Receiver position (LAT/LON/HEIGHT) - verify in main.py")
            print("  2. Coordinate transformation formulas - review coordinate_utils.py")
            print("  3. Observation synthesis - review vrs_observations.py")
            print("  4. RTKLIB ephemeris - verify ZSS-EPH-DE stream is active")
        
        if total_ecef > 0 and len(self.errors_by_type['ecef_bad']) > 0:
            print("\n✗ Large ECEF position errors detected. Check:")
            print("  1. Ephemeris data source and validity")
            print("  2. Clock correction application")
            print("  3. Time synchronization")
        
        if good == total_az_el and (warn + bad) == 0:
            print("\n✓ All Az/El calculations match RTKLIB within tolerance!")
        
        print("\n" + "="*100 + "\n")


# ============================================================================
# EXAMPLE INTEGRATION INTO vrs_observations.py
# ============================================================================

"""
Add to your vrs_observations.py:

    # At the top with other imports
    from vrs_debug_integration import VRSDebugIntegration
    
    # In VRSObservationSynthesizer.__init__
    self.debug = VRSDebugIntegration(
        receiver_lat=self.receiver_lat,
        receiver_lon=self.receiver_lon,
        receiver_height=self.receiver_height
    )
    if self.debug.start():
        print("✓ VRS Debugging enabled")
    
    # In your synthesize_observations() or similar method, after computing Az/El
    # and ECEF for each satellite:
    
    if self.debug:
        # Check this satellite
        self.debug.check_satellite(
            sat_id,
            vrs_az=your_computed_azimuth,
            vrs_el=your_computed_elevation,
            vrs_x=your_computed_x,
            vrs_y=your_computed_y,
            vrs_z=your_computed_z,
            verbose=True  # Set to False for less output
        )
    
    # At shutdown (in cleanup or exit handler)
    if self.debug:
        self.debug.print_summary_report()
        self.debug.stop()
"""
