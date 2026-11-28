#!/usr/bin/env python3
"""
VRS Calculation Debugger with RTKLIB Reference Comparison

Integrates RTKLIB satellite stream with detailed VRS calculation debugging.
Provides step-by-step comparison of:
- Satellite positions (ECEF)
- Receiver position transformations
- Azimuth/Elevation calculations
- Observation synthesis
- Parameter differences with root cause analysis
"""

import sys
import math
import logging
from datetime import datetime
from typing import Dict, Tuple, Optional, Any
from rtklib_sat_cache_v2 import RTKLibSatelliteCacheV2
from coordinate_utils import llh_to_ecef, ecef_to_llh, ecef_offset_to_enu, compute_azimuth_elevation

# Configure logging for debugging
logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s - [%(levelname)s] - %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler('/tmp/vrs_debug.log')
    ]
)
logger = logging.getLogger(__name__)


class VRSCalculationDebugger:
    """
    Comprehensive VRS calculation debugger with RTKLIB reference comparison.
    
    Tracks every calculation step and compares against RTKLIB reference values
    to identify where errors originate.
    """
    
    def __init__(self, receiver_lat: float, receiver_lon: float, receiver_height: float,
                 rtklib_host: str = '127.0.0.1', rtklib_port: int = 2107):
        """
        Initialize debugger.
        
        Args:
            receiver_lat: Receiver latitude (degrees)
            receiver_lon: Receiver longitude (degrees)
            receiver_height: Receiver height (meters)
            rtklib_host: RTKLIB server host
            rtklib_port: RTKLIB satellite stream port
        """
        self.receiver_lat = receiver_lat
        self.receiver_lon = receiver_lon
        self.receiver_height = receiver_height
        
        # Initialize RTKLIB cache
        self.cache = RTKLibSatelliteCacheV2(host=rtklib_host, port=rtklib_port)
        
        # Computation results storage
        self.results = {}
        self.satellite_calcs = {}
        
        logger.info(f"VRS Debugger initialized")
        logger.info(f"  Receiver: {receiver_lat:.6f}°N, {receiver_lon:.6f}°E, {receiver_height:.1f}m")
    
    def start(self) -> bool:
        """Start the RTKLIB cache connection"""
        if self.cache.start():
            logger.info("✓ RTKLIB cache connected and running")
            return True
        else:
            logger.error("✗ Failed to connect to RTKLIB cache")
            return False
    
    def stop(self):
        """Stop the RTKLIB cache"""
        self.cache.stop()
        logger.info("✓ RTKLIB cache stopped")
    
    def get_receiver_ecef(self) -> Tuple[float, float, float]:
        """Compute receiver ECEF position"""
        x, y, z = llh_to_ecef(self.receiver_lat, self.receiver_lon, self.receiver_height)
        logger.debug(f"Receiver ECEF: x={x:.3f}m, y={y:.3f}m, z={z:.3f}m")
        return x, y, z
    
    def debug_satellite_calculation(self, sat_id: str, 
                                   vrs_az: Optional[float] = None,
                                   vrs_el: Optional[float] = None,
                                   vrs_x: Optional[float] = None,
                                   vrs_y: Optional[float] = None,
                                   vrs_z: Optional[float] = None) -> Dict[str, Any]:
        """
        Debug a single satellite calculation with detailed step-by-step comparison.
        
        Args:
            sat_id: Satellite ID (e.g., 'G01')
            vrs_az: VRS-computed azimuth (degrees)
            vrs_el: VRS-computed elevation (degrees)
            vrs_x: VRS-computed X position (Mm)
            vrs_y: VRS-computed Y position (Mm)
            vrs_z: VRS-computed Z position (Mm)
            
        Returns:
            Dict with detailed debug information and error analysis
        """
        result = {
            'sat_id': sat_id,
            'timestamp': datetime.utcnow().isoformat(),
            'steps': [],
            'errors': {},
            'status': 'PENDING'
        }
        
        # Get RTKLIB reference
        rtk_sat = self.cache.get_satellite(sat_id)
        if not rtk_sat:
            logger.warning(f"{sat_id}: Not in RTKLIB cache - cannot debug")
            result['status'] = 'NO_REFERENCE'
            return result
        
        logger.info(f"\n{'='*100}")
        logger.info(f"DEBUGGING SATELLITE {sat_id}")
        logger.info(f"{'='*100}\n")
        
        # Step 1: Compare ECEF positions
        self._debug_ecef_position(sat_id, rtk_sat, vrs_x, vrs_y, vrs_z, result)
        
        # Step 2: Compare receiver transformation
        self._debug_receiver_transform(sat_id, rtk_sat, vrs_x, vrs_y, vrs_z, result)
        
        # Step 3: Compare Az/El calculation
        self._debug_az_el(sat_id, rtk_sat, vrs_az, vrs_el, result)
        
        # Step 4: Compare ephemeris parameters
        self._debug_ephemeris(sat_id, rtk_sat, result)
        
        # Step 5: Identify root causes
        self._analyze_errors(sat_id, result)
        
        result['status'] = 'COMPLETE'
        self.satellite_calcs[sat_id] = result
        
        return result
    
    def _debug_ecef_position(self, sat_id: str, rtk_sat: Dict, 
                            vrs_x: Optional[float], vrs_y: Optional[float], 
                            vrs_z: Optional[float], result: Dict):
        """Debug ECEF position calculation"""
        step = {
            'name': 'ECEF Position',
            'rtk': {},
            'vrs': {},
            'errors': {},
            'analysis': ''
        }
        
        # RTKLIB values (convert from Mm to m)
        rtk_x = rtk_sat.get('x', 0) * 1e6  # Megameters to meters
        rtk_y = rtk_sat.get('y', 0) * 1e6
        rtk_z = rtk_sat.get('z', 0) * 1e6
        rtk_distance = math.sqrt(rtk_x**2 + rtk_y**2 + rtk_z**2)
        
        step['rtk'] = {
            'x_m': rtk_x,
            'y_m': rtk_y,
            'z_m': rtk_z,
            'distance_m': rtk_distance,
            'x_mm': rtk_x * 1000,
            'y_mm': rtk_y * 1000,
            'z_mm': rtk_z * 1000
        }
        
        if vrs_x is not None and vrs_y is not None and vrs_z is not None:
            # VRS values (assuming in megameters like RTKLIB format)
            vrs_x_m = vrs_x * 1e6 if vrs_x < 1000 else vrs_x
            vrs_y_m = vrs_y * 1e6 if vrs_y < 1000 else vrs_y
            vrs_z_m = vrs_z * 1e6 if vrs_z < 1000 else vrs_z
            vrs_distance = math.sqrt(vrs_x_m**2 + vrs_y_m**2 + vrs_z_m**2)
            
            step['vrs'] = {
                'x_m': vrs_x_m,
                'y_m': vrs_y_m,
                'z_m': vrs_z_m,
                'distance_m': vrs_distance,
                'x_mm': vrs_x_m * 1000,
                'y_mm': vrs_y_m * 1000,
                'z_mm': vrs_z_m * 1000
            }
            
            # Calculate errors
            err_x = vrs_x_m - rtk_x
            err_y = vrs_y_m - rtk_y
            err_z = vrs_z_m - rtk_z
            err_distance = math.sqrt(err_x**2 + err_y**2 + err_z**2)
            err_distance_km = err_distance / 1000
            
            step['errors'] = {
                'dx_m': err_x,
                'dy_m': err_y,
                'dz_m': err_z,
                'distance_error_m': err_distance,
                'distance_error_km': err_distance_km,
                'max_component_m': max(abs(err_x), abs(err_y), abs(err_z))
            }
            
            # Analysis
            if err_distance_km < 0.010:
                step['analysis'] = "✓ EXCELLENT - positions match within 10 meters"
            elif err_distance_km < 0.100:
                step['analysis'] = "✓ GOOD - positions match within 100 meters"
            elif err_distance_km < 1.0:
                step['analysis'] = "⚠ WARN - positions differ by ~1 km (formula or ephemeris issue)"
            else:
                step['analysis'] = f"✗ BAD - large position error of {err_distance_km:.1f} km"
        
        logger.info(f"  RTKLIB ECEF: X={rtk_x/1e6:.3f}Mm Y={rtk_y/1e6:.3f}Mm Z={rtk_z/1e6:.3f}Mm")
        if vrs_x is not None:
            logger.info(f"  VRS ECEF:    X={vrs_x:.3f}Mm Y={vrs_y:.3f}Mm Z={vrs_z:.3f}Mm")
            logger.info(f"  Error:       dX={step['errors'].get('dx_m', 0)/1000:.1f}km dY={step['errors'].get('dy_m', 0)/1000:.1f}km dZ={step['errors'].get('dz_m', 0)/1000:.1f}km")
        
        result['steps'].append(step)
    
    def _debug_receiver_transform(self, sat_id: str, rtk_sat: Dict,
                                 vrs_x: Optional[float], vrs_y: Optional[float],
                                 vrs_z: Optional[float], result: Dict):
        """Debug receiver to satellite transformation"""
        step = {
            'name': 'Receiver Transform',
            'rtk': {},
            'vrs': {},
            'errors': {},
            'analysis': ''
        }
        
        rx, ry, rz = self.get_receiver_ecef()
        
        # RTKLIB offset (convert from Mm to m)
        rtk_dx = (rtk_sat.get('x', 0) * 1e6) - rx
        rtk_dy = (rtk_sat.get('y', 0) * 1e6) - ry
        rtk_dz = (rtk_sat.get('z', 0) * 1e6) - rz
        rtk_distance = math.sqrt(rtk_dx**2 + rtk_dy**2 + rtk_dz**2)
        
        # Transform to ENU
        rtk_e, rtk_n, rtk_u = ecef_offset_to_enu(rtk_dx, rtk_dy, rtk_dz,
                                                 self.receiver_lat, self.receiver_lon)
        
        step['rtk'] = {
            'ecef_offset': {'dx': rtk_dx, 'dy': rtk_dy, 'dz': rtk_dz, 'distance': rtk_distance},
            'enu': {'e': rtk_e, 'n': rtk_n, 'u': rtk_u},
            'distance_m': rtk_distance
        }
        
        if vrs_x is not None:
            vrs_x_m = vrs_x * 1e6 if vrs_x < 1000 else vrs_x
            vrs_y_m = vrs_y * 1e6 if vrs_y < 1000 else vrs_y
            vrs_z_m = vrs_z * 1e6 if vrs_z < 1000 else vrs_z
            
            vrs_dx = vrs_x_m - rx
            vrs_dy = vrs_y_m - ry
            vrs_dz = vrs_z_m - rz
            vrs_distance = math.sqrt(vrs_dx**2 + vrs_dy**2 + vrs_dz**2)
            
            vrs_e, vrs_n, vrs_u = ecef_offset_to_enu(vrs_dx, vrs_dy, vrs_dz,
                                                     self.receiver_lat, self.receiver_lon)
            
            step['vrs'] = {
                'ecef_offset': {'dx': vrs_dx, 'dy': vrs_dy, 'dz': vrs_dz, 'distance': vrs_distance},
                'enu': {'e': vrs_e, 'n': vrs_n, 'u': vrs_u},
                'distance_m': vrs_distance
            }
            
            # Errors in ENU
            err_e = vrs_e - rtk_e
            err_n = vrs_n - rtk_n
            err_u = vrs_u - rtk_u
            err_enu_dist = math.sqrt(err_e**2 + err_n**2 + err_u**2)
            
            step['errors'] = {
                'de_m': err_e,
                'dn_m': err_n,
                'du_m': err_u,
                'distance_error_m': err_enu_dist
            }
            
            logger.info(f"  RTKLIB ENU: E={rtk_e:.1f}m N={rtk_n:.1f}m U={rtk_u:.1f}m")
            logger.info(f"  VRS ENU:    E={vrs_e:.1f}m N={vrs_n:.1f}m U={vrs_u:.1f}m")
            logger.info(f"  ENU Error:  dE={err_e:.1f}m dN={err_n:.1f}m dU={err_u:.1f}m")
        
        result['steps'].append(step)
    
    def _debug_az_el(self, sat_id: str, rtk_sat: Dict,
                    vrs_az: Optional[float], vrs_el: Optional[float], result: Dict):
        """Debug azimuth/elevation calculation"""
        step = {
            'name': 'Azimuth/Elevation',
            'rtk': {},
            'vrs': {},
            'errors': {},
            'analysis': ''
        }
        
        # RTKLIB Az/El
        rtk_az = rtk_sat.get('az', 0)
        rtk_el = rtk_sat.get('el', 0)
        
        step['rtk'] = {
            'azimuth_deg': rtk_az,
            'elevation_deg': rtk_el,
            'visibility': rtk_sat.get('vs', 'UNKNOWN')
        }
        
        if vrs_az is not None and vrs_el is not None:
            step['vrs'] = {
                'azimuth_deg': vrs_az,
                'elevation_deg': vrs_el
            }
            
            # Calculate errors (handle azimuth wrapping)
            az_err = vrs_az - rtk_az
            # Normalize azimuth error to -180 to +180
            if az_err > 180:
                az_err -= 360
            elif az_err < -180:
                az_err += 360
            
            el_err = vrs_el - rtk_el
            magnitude = math.sqrt(az_err**2 + el_err**2)
            
            step['errors'] = {
                'az_err_deg': az_err,
                'el_err_deg': el_err,
                'magnitude_deg': magnitude
            }
            
            # Classification
            if magnitude < 1.0:
                step['analysis'] = "✓ EXCELLENT - Az/El match within 1°"
                status = "✓ GOOD"
            elif magnitude < 5.0:
                step['analysis'] = "✓ GOOD - Az/El match within 5°"
                status = "⚠ WARN"
            elif magnitude < 30.0:
                step['analysis'] = "⚠ WARN - Az/El differ by 5-30° (likely formula issue)"
                status = "⚠ WARN"
            else:
                step['analysis'] = f"✗ BAD - large Az/El error of {magnitude:.1f}° (major formula error)"
                status = "✗ BAD"
            
            logger.info(f"  RTKLIB Az/El: Az={rtk_az:.1f}° El={rtk_el:.1f}°")
            logger.info(f"  VRS Az/El:    Az={vrs_az:.1f}° El={vrs_el:.1f}°")
            logger.info(f"  Error:        dAz={az_err:.1f}° dEl={el_err:.1f}° {status}")
        
        result['steps'].append(step)
    
    def _debug_ephemeris(self, sat_id: str, rtk_sat: Dict, result: Dict):
        """Debug ephemeris parameters"""
        step = {
            'name': 'Ephemeris Parameters',
            'rtk_params': {
                'mean_anomaly_rad': rtk_sat.get('M', 0),
                'eccentricity': rtk_sat.get('e', 0),
                'inclination_rad': rtk_sat.get('i0', 0),
                'raan_rad': rtk_sat.get('omega0', 0),
                'arg_perigee_rad': rtk_sat.get('omega', 0),
                'clock_correction_s': rtk_sat.get('dt', 0)
            },
            'analysis': 'Ephemeris data from RTKLIB reference'
        }
        
        logger.info(f"  Ephemeris:")
        logger.info(f"    M(mean anom):  {step['rtk_params']['mean_anomaly_rad']:.6f} rad")
        logger.info(f"    e(eccentric):  {step['rtk_params']['eccentricity']:.6f}")
        logger.info(f"    i0(inclination): {step['rtk_params']['inclination_rad']:.6f} rad")
        logger.info(f"    omega0(RAAN):  {step['rtk_params']['raan_rad']:.6f} rad")
        logger.info(f"    omega(ArgPer): {step['rtk_params']['arg_perigee_rad']:.6f} rad")
        logger.info(f"    dt(clock):     {step['rtk_params']['clock_correction_s']:.6f} s")
        
        result['steps'].append(step)
    
    def _analyze_errors(self, sat_id: str, result: Dict):
        """Analyze errors and suggest root causes"""
        logger.info(f"\n  ERROR ANALYSIS:")
        
        for step in result['steps']:
            if step['name'] == 'ECEF Position' and step.get('errors'):
                dist_km = step['errors'].get('distance_error_km', 0)
                if dist_km > 1.0:
                    logger.warning(f"    → ECEF error {dist_km:.1f}km suggests:")
                    logger.warning(f"      - Ephemeris issue (wrong data source)")
                    logger.warning(f"      - Clock correction not applied")
                    logger.warning(f"      - Time synchronization error")
            
            if step['name'] == 'Azimuth/Elevation' and step.get('errors'):
                mag = step['errors'].get('magnitude_deg', 0)
                az_err = step['errors'].get('az_err_deg', 0)
                el_err = step['errors'].get('el_err_deg', 0)
                
                if mag > 5.0:
                    logger.warning(f"    → Az/El error {mag:.1f}° suggests:")
                    if abs(az_err) > abs(el_err):
                        logger.warning(f"      - Systematic azimuth offset (check coordinate_utils.py)")
                        logger.warning(f"      - Receiver LAT/LON might be wrong")
                    if abs(el_err) > 5.0:
                        logger.warning(f"      - Elevation calculation error")
                        logger.warning(f"      - Receiver HEIGHT might be wrong")
    
    def debug_constellation(self, vrs_observations: Dict[str, Dict]) -> Dict[str, Dict]:
        """
        Debug entire constellation at once.
        
        Args:
            vrs_observations: Dict mapping sat_id to {'az': xx, 'el': yy, 'x': xx, 'y': yy, 'z': zz}
            
        Returns:
            Dict of debug results for all satellites
        """
        all_results = {}
        
        logger.info(f"\n{'='*100}")
        logger.info(f"DEBUGGING {len(vrs_observations)} SATELLITES")
        logger.info(f"{'='*100}\n")
        
        for sat_id, vrs_data in vrs_observations.items():
            result = self.debug_satellite_calculation(
                sat_id,
                vrs_az=vrs_data.get('az'),
                vrs_el=vrs_data.get('el'),
                vrs_x=vrs_data.get('x'),
                vrs_y=vrs_data.get('y'),
                vrs_z=vrs_data.get('z')
            )
            all_results[sat_id] = result
        
        return all_results
    
    def print_debug_summary(self):
        """Print summary of all debug calculations"""
        if not self.satellite_calcs:
            logger.info("No satellite calculations to summarize")
            return
        
        logger.info(f"\n{'='*100}")
        logger.info(f"DEBUG SUMMARY - {len(self.satellite_calcs)} satellites analyzed")
        logger.info(f"{'='*100}\n")
        
        # Statistics
        good_az_el = 0
        warn_az_el = 0
        bad_az_el = 0
        
        for sat_id, calc in self.satellite_calcs.items():
            for step in calc.get('steps', []):
                if step['name'] == 'Azimuth/Elevation' and step.get('errors'):
                    mag = step['errors'].get('magnitude_deg', 0)
                    if mag < 1.0:
                        good_az_el += 1
                    elif mag < 5.0:
                        warn_az_el += 1
                    else:
                        bad_az_el += 1
        
        logger.info(f"Az/El Classification:")
        logger.info(f"  ✓ GOOD (<1°):   {good_az_el}")
        logger.info(f"  ⚠ WARN (1-5°):  {warn_az_el}")
        logger.info(f"  ✗ BAD (>5°):    {bad_az_el}")
        logger.info(f"  Total:          {good_az_el + warn_az_el + bad_az_el}")


def main():
    """Example usage of VRS calculation debugger"""
    import time
    
    # Initialize debugger
    debugger = VRSCalculationDebugger(
        receiver_lat=49.0589,
        receiver_lon=8.7910,
        receiver_height=253.8
    )
    
    # Start RTKLIB connection
    if not debugger.start():
        logger.error("Failed to start debugger - RTKLIB not available")
        return
    
    # Wait for data
    time.sleep(2)
    
    # Get RTKLIB reference data
    cache = debugger.cache
    
    # Example VRS observations (you would get these from your VRS code)
    vrs_data = {}
    for sat_id in ['G01', 'G02', 'G03', 'G04']:
        rtk_sat = cache.get_satellite(sat_id)
        if rtk_sat:
            # Simulate VRS with slight error
            vrs_data[sat_id] = {
                'az': rtk_sat['az'] + 0.5,  # Add 0.5° error for demo
                'el': rtk_sat['el'] + 0.3,
                'x': rtk_sat['x'] + 0.01,   # Add small error
                'y': rtk_sat['y'] + 0.01,
                'z': rtk_sat['z'] + 0.01
            }
    
    # Debug constellation
    debugger.debug_constellation(vrs_data)
    
    # Print summary
    debugger.print_debug_summary()
    
    debugger.stop()


if __name__ == '__main__':
    main()
