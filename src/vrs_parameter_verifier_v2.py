#!/usr/bin/env python3
"""
Enhanced VRS Parameter Verifier with ECEF Data Support
Compares VRS output against RTKLIB reference data including Az/El and ECEF positions
"""

import time
import math
from typing import Dict, Tuple, Optional, Any
from rtklib_sat_cache_v2 import RTKLibSatelliteCacheV2
import logging

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


class VRSParameterVerifierV2:
    """
    Enhanced VRS parameter verification with ECEF support.
    
    Compares:
    - Azimuth/Elevation (from [SAT-DATA])
    - ECEF positions (from [RTKRCV-SAT-ECEF])
    - Ephemeris parameters (M, e, i0, omega0, omega)
    """
    
    def __init__(self, rtklib_host='127.0.0.1', rtklib_port=2107,
                 receiver_lat=49.0589, receiver_lon=8.791, receiver_height=253.8):
        """
        Initialize the verifier.
        
        Args:
            rtklib_host: RTKLIB host
            rtklib_port: RTKLIB satellite stream port (default: 2107)
            receiver_lat: Receiver latitude (degrees)
            receiver_lon: Receiver longitude (degrees)  
            receiver_height: Receiver height (meters)
        """
        self.cache = RTKLibSatelliteCacheV2(host=rtklib_host, port=rtklib_port)
        self.receiver_lat = receiver_lat
        self.receiver_lon = receiver_lon
        self.receiver_height = receiver_height
        
        self.vrs_data = {}
        self.results = {}
        
    def start_cache(self):
        """Start the satellite data cache"""
        self.cache.start()
        time.sleep(1)  # Wait for first connection
        
    def stop_cache(self):
        """Stop the satellite data cache"""
        self.cache.stop()
        
    def compare_satellite(self, sat_id: str, vrs_az: Optional[float] = None, 
                         vrs_el: Optional[float] = None,
                         vrs_x: Optional[float] = None,
                         vrs_y: Optional[float] = None, 
                         vrs_z: Optional[float] = None) -> Dict[str, Any]:
        """
        Compare VRS vs RTKLIB for a single satellite.
        
        Args:
            sat_id: Satellite ID (e.g., 'G01')
            vrs_az: VRS azimuth (degrees, optional)
            vrs_el: VRS elevation (degrees, optional)
            vrs_x: VRS ECEF X (Mm, optional)
            vrs_y: VRS ECEF Y (Mm, optional)
            vrs_z: VRS ECEF Z (Mm, optional)
            
        Returns:
            Dict with comparison results
        """
        sat = self.cache.get_satellite(sat_id.upper())
        if not sat:
            return {'status': 'NO_DATA', 'sat_id': sat_id}
            
        result = {
            'sat_id': sat_id,
            'rtklib': sat,
            'vrs': {
                'az': vrs_az,
                'el': vrs_el,
                'x': vrs_x,
                'y': vrs_y,
                'z': vrs_z,
            },
            'errors': {}
        }
        
        # Compare Az/El if available
        if vrs_az is not None and sat.get('az') is not None:
            az_error = vrs_az - sat['az']
            # Handle azimuth wrapping
            if az_error > 180:
                az_error -= 360
            elif az_error < -180:
                az_error += 360
            result['errors']['az'] = az_error
            
        if vrs_el is not None and sat.get('el') is not None:
            result['errors']['el'] = vrs_el - sat['el']
            
        # Compare ECEF if available
        if vrs_x is not None and sat.get('x') is not None:
            dx = vrs_x - sat['x']
            dy = vrs_y - sat['y']
            dz = vrs_z - sat['z']
            ecef_error_km = math.sqrt(dx**2 + dy**2 + dz**2) * 1000  # Convert to km
            result['errors']['ecef_mag'] = ecef_error_km
            result['errors']['ecef_components'] = {'dx_mm': dx, 'dy_mm': dy, 'dz_mm': dz}
            
        return result
        
    def verify_all(self, vrs_data_dict: Dict[str, Dict[str, float]]) -> Dict[str, Dict[str, Any]]:
        """
        Verify all satellites in VRS data.
        
        Args:
            vrs_data_dict: Dict mapping sat_id to {'az': xx, 'el': yy, 'x': xx, 'y': yy, 'z': zz}
            
        Returns:
            Dict of comparison results per satellite
        """
        self.vrs_data = vrs_data_dict
        self.results = {}
        
        for sat_id, vrs_values in vrs_data_dict.items():
            self.results[sat_id] = self.compare_satellite(
                sat_id,
                vrs_az=vrs_values.get('az'),
                vrs_el=vrs_values.get('el'),
                vrs_x=vrs_values.get('x'),
                vrs_y=vrs_values.get('y'),
                vrs_z=vrs_values.get('z'),
            )
            
        return self.results
        
    def print_verification_report(self):
        """Print comprehensive verification report with diagnostics"""
        print(f"\n{'VRS vs RTKLIB Parameter Verification Report':=^120}")
        print(f"Receiver Position: {self.receiver_lat:.4f}°N {self.receiver_lon:.4f}°E {self.receiver_height:.1f}m")
        print(f"RTKLIB Stream: Connected")
        
        # Summary statistics
        total_sats = len(self.results)
        sats_with_data = sum(1 for r in self.results.values() if r.get('status') != 'NO_DATA')
        
        print(f"\n{'SUMMARY':=^120}")
        print(f"Total satellites: {total_sats}")
        print(f"With reference data: {sats_with_data}")
        
        # Azimuth/Elevation comparison
        print(f"\n{'AZIMUTH/ELEVATION COMPARISON':=^120}")
        print(f"{'SAT':<6} {'RTK Az':<10} {'VRS Az':<10} {'Az Err':<10} {'RTK El':<10} {'VRS El':<10} {'El Err':<10} {'Status':<12}")
        print("-" * 120)
        
        az_errors = []
        el_errors = []
        
        for sat_id in sorted(self.results.keys()):
            result = self.results[sat_id]
            
            if result.get('status') == 'NO_DATA':
                print(f"{sat_id:<6} {'---':<10} {'---':<10} {'---':<10} {'---':<10} {'---':<10} {'---':<10} {'NO DATA':<12}")
                continue
                
            rtk = result['rtklib']
            vrs = result['vrs']
            errors = result['errors']
            
            rtk_az = f"{rtk['az']:.1f}°" if rtk.get('az') is not None else "---"
            vrs_az = f"{vrs['az']:.1f}°" if vrs['az'] is not None else "---"
            az_err = f"{errors.get('az', float('nan')):.1f}°" if 'az' in errors else "---"
            
            rtk_el = f"{rtk['el']:.1f}°" if rtk.get('el') is not None else "---"
            vrs_el = f"{vrs['el']:.1f}°" if vrs['el'] is not None else "---"
            el_err = f"{errors.get('el', float('nan')):.1f}°" if 'el' in errors else "---"
            
            # Status indicator
            if 'az' in errors and 'el' in errors:
                az_mag = abs(errors['az'])
                el_mag = abs(errors['el'])
                if az_mag < 1 and el_mag < 1:
                    status = "✓ GOOD"
                elif az_mag < 5 and el_mag < 5:
                    status = "⚠ WARN"
                else:
                    status = "✗ BAD"
            else:
                status = "INCOMPLETE"
                
            if 'az' in errors:
                az_errors.append(errors['az'])
            if 'el' in errors:
                el_errors.append(errors['el'])
                
            print(f"{sat_id:<6} {rtk_az:<10} {vrs_az:<10} {az_err:<10} {rtk_el:<10} {vrs_el:<10} {el_err:<10} {status:<12}")
            
        # ECEF comparison
        print(f"\n{'ECEF POSITION COMPARISON':=^120}")
        print(f"{'SAT':<6} {'RTK X(Mm)':<12} {'VRS X(Mm)':<12} {'RTK Y(Mm)':<12} {'VRS Y(Mm)':<12} {'RTK Z(Mm)':<12} {'VRS Z(Mm)':<12} {'Error(km)':<12} {'Status':<12}")
        print("-" * 120)
        
        ecef_errors = []
        
        for sat_id in sorted(self.results.keys()):
            result = self.results[sat_id]
            
            if result.get('status') == 'NO_DATA':
                continue
                
            rtk = result['rtklib']
            vrs = result['vrs']
            errors = result['errors']
            
            if rtk.get('x') is None or vrs['x'] is None:
                continue
                
            rtk_x = f"{rtk['x']:.3f}" if rtk.get('x') is not None else "---"
            vrs_x = f"{vrs['x']:.3f}" if vrs['x'] is not None else "---"
            
            rtk_y = f"{rtk['y']:.3f}" if rtk.get('y') is not None else "---"
            vrs_y = f"{vrs['y']:.3f}" if vrs['y'] is not None else "---"
            
            rtk_z = f"{rtk['z']:.3f}" if rtk.get('z') is not None else "---"
            vrs_z = f"{vrs['z']:.3f}" if vrs['z'] is not None else "---"
            
            ecef_err = f"{errors.get('ecef_mag', 0):.1f}" if 'ecef_mag' in errors else "---"
            
            # Status
            if 'ecef_mag' in errors:
                ecef_errors.append(errors['ecef_mag'])
                if errors['ecef_mag'] < 10:
                    status = "✓ GOOD"
                elif errors['ecef_mag'] < 100:
                    status = "⚠ WARN"
                else:
                    status = "✗ BAD"
            else:
                status = "N/A"
                
            print(f"{sat_id:<6} {rtk_x:<12} {vrs_x:<12} {rtk_y:<12} {vrs_y:<12} {rtk_z:<12} {vrs_z:<12} {ecef_err:<12} {status:<12}")
            
        # Ephemeris parameters
        print(f"\n{'EPHEMERIS PARAMETERS':=^120}")
        print(f"{'SAT':<6} {'e':<12} {'M (rad)':<12} {'i0':<12} {'omega0':<12} {'omega':<12}")
        print("-" * 120)
        
        for sat_id in sorted(self.results.keys()):
            result = self.results[sat_id]
            rtk = result['rtklib']
            
            if rtk.get('e') is None:
                continue
                
            e_str = f"{rtk['e']:.6f}" if rtk.get('e') is not None else "---"
            m_str = f"{rtk['M']:.4f}" if rtk.get('M') is not None else "---"
            i0_str = f"{rtk['i0']:.6f}" if rtk.get('i0') is not None else "---"
            omega0_str = f"{rtk['omega0']:.6f}" if rtk.get('omega0') is not None else "---"
            omega_str = f"{rtk['omega']:.6f}" if rtk.get('omega') is not None else "---"
            
            print(f"{sat_id:<6} {e_str:<12} {m_str:<12} {i0_str:<12} {omega0_str:<12} {omega_str:<12}")
            
        # Statistics
        print(f"\n{'STATISTICS':=^120}")
        
        if az_errors:
            print(f"Azimuth  - Mean: {sum(az_errors)/len(az_errors):+.2f}°, Max: {max(az_errors, key=abs):+.2f}°, RMS: {math.sqrt(sum(e**2 for e in az_errors)/len(az_errors)):.2f}°")
        if el_errors:
            print(f"Elevation- Mean: {sum(el_errors)/len(el_errors):+.2f}°, Max: {max(el_errors, key=abs):+.2f}°, RMS: {math.sqrt(sum(e**2 for e in el_errors)/len(el_errors)):.2f}°")
        if ecef_errors:
            print(f"ECEF     - Mean: {sum(ecef_errors)/len(ecef_errors):.1f}km, Max: {max(ecef_errors):.1f}km, RMS: {math.sqrt(sum(e**2 for e in ecef_errors)/len(ecef_errors)):.1f}km")
            
        print("=" * 120)


def main():
    """Test the enhanced verifier"""
    verifier = VRSParameterVerifierV2(rtklib_port=37311)
    verifier.start_cache()
    
    try:
        # Wait for data to accumulate
        time.sleep(3)
        
        # Example VRS data (you would replace this with actual VRS output)
        vrs_data = {
            'G01': {'az': 128.3, 'el': 65.5, 'x': 19.249, 'y': 9.778, 'z': 15.514},
            'G02': {'az': 135.0, 'el': 33.7, 'x': 20.342, 'y': 16.750, 'z': 5.582},
            'G03': {'az': 318.6, 'el': 79.8, 'x': 15.321, 'y': -0.006, 'z': 21.489},
        }
        
        results = verifier.verify_all(vrs_data)
        verifier.print_verification_report()
        
    finally:
        verifier.stop_cache()


if __name__ == '__main__':
    main()
