#!/usr/bin/env python3
"""
VRS Input/Output Parameter Verification Module
===============================================

Compares VRS-computed azimuth/elevation angles with RTKLIB reference values
using the satellite cache module. Helps identify and debug coordinate
transformation issues, receiver position errors, and ephemeris problems.

Usage:
    verify = VRSParameterVerifier(vrs_module)
    verify.start_cache()
    
    # Verify specific satellite
    errors = verify.verify_satellite('G02', vrs_module.get_satellite_az_el('G02'))
    
    verify.print_verification_report()
    verify.stop_cache()

Features:
- Real-time comparison of VRS vs RTKLIB azimuth/elevation
- Systematic error detection (receiver position, formula issues)
- Per-satellite and constellation-wide analysis
- Integration with VRS input/output parameters
"""

import sys
import time
import logging
from datetime import datetime
from typing import Dict, List, Optional, Tuple
from collections import defaultdict
import math

# Add source path
sys.path.insert(0, '/home/stefan/DEV/Geopp-SSRZ-Python-Demo/src')

try:
    from rtklib_sat_cache import RTKLibSatelliteCache
except ImportError as e:
    print(f"Error importing satellite cache: {e}")
    sys.exit(1)

logging.basicConfig(level=logging.INFO, format='[%(levelname)s-VERIFY] %(message)s')
logger = logging.getLogger(__name__)


class VRSParameterVerifier:
    """
    Verify VRS parameters against RTKLIB reference.
    
    Tracks:
    - Per-satellite azimuth/elevation errors
    - Systematic errors (receiver position, formulas)
    - Ephemeris data freshness and validity
    - Solution consistency metrics
    """
    
    def __init__(self, cache_host: str = '127.0.0.1', cache_port: int = 2107):
        """
        Initialize VRS parameter verifier.
        
        Args:
            cache_host: RTKLIB satellite stream host
            cache_port: RTKLIB satellite stream port
        """
        self.cache = RTKLibSatelliteCache(cache_host, cache_port)
        
        # Error tracking
        self.errors = defaultdict(list)  # sat_id -> [{'az': float, 'el': float, 'timestamp': str}, ...]
        self.statistics = {
            'az_mean': 0,
            'az_rms': 0,
            'az_max': 0,
            'az_min': 0,
            'el_mean': 0,
            'el_rms': 0,
            'el_max': 0,
            'el_min': 0,
            'num_comparisons': 0,
            'num_satellites': 0,
        }
    
    def start_cache(self) -> bool:
        """Start satellite cache connection."""
        return self.cache.start()
    
    def stop_cache(self):
        """Stop satellite cache connection."""
        self.cache.stop()
    
    def verify_satellite(self, sat_id: str, vrs_az: float, vrs_el: float) -> Optional[Dict]:
        """
        Verify a single satellite against RTKLIB reference.
        
        Args:
            sat_id: Satellite ID (e.g., 'G02')
            vrs_az: VRS-computed azimuth (degrees)
            vrs_el: VRS-computed elevation (degrees)
            
        Returns:
            Dict with error metrics, or None if satellite not in cache
        """
        rtklib_data = self.cache.get_satellite(sat_id)
        if not rtklib_data or 'az' not in rtklib_data or 'el' not in rtklib_data:
            return None
        
        rtklib_az = rtklib_data['az']
        rtklib_el = rtklib_data['el']
        
        # Calculate errors
        error_az = vrs_az - rtklib_az
        
        # Azimuth wrap-around correction
        if error_az > 180:
            error_az -= 360
        elif error_az < -180:
            error_az += 360
        
        error_el = vrs_el - rtklib_el
        magnitude = math.sqrt(error_az**2 + error_el**2)
        
        # Store error
        self.errors[sat_id].append({
            'az_error': error_az,
            'el_error': error_el,
            'magnitude': magnitude,
            'timestamp': self.cache.get_timestamp(),
            'vrs_az': vrs_az,
            'vrs_el': vrs_el,
            'rtklib_az': rtklib_az,
            'rtklib_el': rtklib_el
        })
        
        return {
            'sat_id': sat_id,
            'vrs_az': vrs_az,
            'vrs_el': vrs_el,
            'rtklib_az': rtklib_az,
            'rtklib_el': rtklib_el,
            'error_az': error_az,
            'error_el': error_el,
            'magnitude': magnitude,
            'status': self._classify_error(error_az, error_el)
        }
    
    def verify_all(self, vrs_satellites: Dict[str, Tuple[float, float]]) -> Dict[str, Dict]:
        """
        Verify all satellites in VRS output.
        
        Args:
            vrs_satellites: Dict mapping sat_id -> (az, el)
            
        Returns:
            Dict of verification results
        """
        results = {}
        for sat_id, (az, el) in vrs_satellites.items():
            result = self.verify_satellite(sat_id, az, el)
            if result:
                results[sat_id] = result
        
        # Update statistics
        self._update_statistics(results)
        
        return results
    
    def _update_statistics(self, results: Dict):
        """Calculate statistical metrics from verification results."""
        if not results:
            return
        
        az_errors = []
        el_errors = []
        
        for result in results.values():
            if 'error_az' in result:
                az_errors.append(abs(result['error_az']))
            if 'error_el' in result:
                el_errors.append(abs(result['error_el']))
        
        if az_errors:
            self.statistics['az_mean'] = sum(az_errors) / len(az_errors)
            self.statistics['az_rms'] = (sum(e**2 for e in az_errors) / len(az_errors))**0.5
            self.statistics['az_max'] = max(az_errors)
            self.statistics['az_min'] = min(az_errors)
        
        if el_errors:
            self.statistics['el_mean'] = sum(el_errors) / len(el_errors)
            self.statistics['el_rms'] = (sum(e**2 for e in el_errors) / len(el_errors))**0.5
            self.statistics['el_max'] = max(el_errors)
            self.statistics['el_min'] = min(el_errors)
        
        self.statistics['num_comparisons'] = len(results)
        self.statistics['num_satellites'] = len(self.errors)
    
    def _classify_error(self, az_error: float, el_error: float) -> str:
        """
        Classify error severity.
        
        Returns:
            'GOOD' if <5°, 'WARN' if <15°, 'BAD' if >=15°
        """
        magnitude = math.sqrt(az_error**2 + el_error**2)
        if magnitude < 5.0:
            return 'GOOD'
        elif magnitude < 15.0:
            return 'WARN'
        else:
            return 'BAD'
    
    def print_verification_report(self):
        """Print comprehensive verification report."""
        print("\n" + "="*100)
        print("VRS PARAMETER VERIFICATION REPORT")
        print("="*100)
        
        # Cache status
        print(f"\n[CACHE STATUS]")
        print(f"  Timestamp:        {self.cache.get_timestamp()}")
        print(f"  Last Update:      {self.cache.get_last_update()}")
        print(f"  Freshness:        {'✓ Fresh' if self.cache.is_fresh() else '✗ Stale'}")
        print(f"  Visible Satellites: {self.cache.get_satellite_count()}")
        print(f"  Total Messages:   {self.cache.get_message_count()}")
        
        # Statistics
        print(f"\n[AZIMUTH ERROR STATISTICS]")
        print(f"  Mean:  {self.statistics['az_mean']:.2f}°")
        print(f"  RMS:   {self.statistics['az_rms']:.2f}°")
        print(f"  Max:   {self.statistics['az_max']:.2f}°")
        print(f"  Min:   {self.statistics['az_min']:.2f}°")
        
        print(f"\n[ELEVATION ERROR STATISTICS]")
        print(f"  Mean:  {self.statistics['el_mean']:.2f}°")
        print(f"  RMS:   {self.statistics['el_rms']:.2f}°")
        print(f"  Max:   {self.statistics['el_max']:.2f}°")
        print(f"  Min:   {self.statistics['el_min']:.2f}°")
        
        # Per-satellite errors
        print(f"\n[PER-SATELLITE ERRORS]")
        print(f"{'SAT':<5} {'VRS Az':<10} {'RTK Az':<10} {'Az Error':<10} {'VRS El':<10} {'RTK El':<10} {'El Error':<10} {'Status':<8}")
        print("-" * 100)
        
        for sat_id in sorted(self.errors.keys()):
            if not self.errors[sat_id]:
                continue
            
            # Get most recent error
            latest = self.errors[sat_id][-1]
            print(f"{sat_id:<5} "
                  f"{latest['vrs_az']:<10.1f} "
                  f"{latest['rtklib_az']:<10.1f} "
                  f"{latest['az_error']:+<10.1f} "
                  f"{latest['vrs_el']:<10.1f} "
                  f"{latest['rtklib_el']:<10.1f} "
                  f"{latest['el_error']:+<10.1f} "
                  f"{self._classify_error(latest['az_error'], latest['el_error']):<8}")
        
        # Diagnostic messages
        print(f"\n[DIAGNOSTICS]")
        self._print_diagnostics()
        
        print("\n" + "="*100 + "\n")
    
    def _print_diagnostics(self):
        """Print diagnostic messages based on error patterns."""
        diagnostics = []
        
        # Check azimuth offset pattern (suggests receiver position error)
        az_errors = [e['az_error'] for sat_errors in self.errors.values() for e in sat_errors]
        if az_errors and abs(sum(az_errors) / len(az_errors)) > 10:
            diagnostics.append(
                f"⚠ Large systematic azimuth offset ({sum(az_errors)/len(az_errors):.1f}°) "
                f"→ Check receiver LAT/LON in main.py"
            )
        
        # Check elevation offset pattern (suggests receiver height error)
        el_errors = [e['el_error'] for sat_errors in self.errors.values() for e in sat_errors]
        if el_errors and abs(sum(el_errors) / len(el_errors)) > 5:
            diagnostics.append(
                f"⚠ Large systematic elevation offset ({sum(el_errors)/len(el_errors):.1f}°) "
                f"→ Check receiver HEIGHT in main.py"
            )
        
        # Check for high elevation angle errors (suggests formula issue)
        high_el_sat = [sat_id for sat_id, errors in self.errors.items()
                       if errors and max(e['magnitude'] for e in errors) > 30]
        if high_el_sat:
            diagnostics.append(
                f"⚠ Satellites with large errors: {', '.join(high_el_sat)} "
                f"→ Check coordinate transformation formula"
            )
        
        # Check ephemeris validity
        visible = self.cache.get_visible_satellites()
        if not visible:
            diagnostics.append(
                "✗ No visible satellites in cache "
                "→ Check RTKLIB ephemeris load and observation stream"
            )
        
        if diagnostics:
            for msg in diagnostics:
                print(f"  {msg}")
        else:
            print(f"  ✓ All checks passed - VRS parameters match RTKLIB reference within tolerance")
    
    def get_error_summary(self, sat_id: str) -> Optional[Dict]:
        """
        Get error summary for a specific satellite across all verifications.
        
        Args:
            sat_id: Satellite ID
            
        Returns:
            Dict with mean, rms, count of errors
        """
        if sat_id not in self.errors or not self.errors[sat_id]:
            return None
        
        errors = self.errors[sat_id]
        az_errs = [e['az_error'] for e in errors]
        el_errs = [e['el_error'] for e in errors]
        
        return {
            'sat_id': sat_id,
            'num_verifications': len(errors),
            'az_mean': sum(az_errs) / len(az_errs),
            'az_rms': (sum(e**2 for e in az_errs) / len(az_errs))**0.5,
            'el_mean': sum(el_errs) / len(el_errs),
            'el_rms': (sum(e**2 for e in el_errs) / len(el_errs))**0.5,
        }


# ============================================================================
# Demo / Testing
# ============================================================================

if __name__ == '__main__':
    print("[VRS-VERIFY] Initializing parameter verifier...\n")
    
    verifier = VRSParameterVerifier()
    
    if verifier.start_cache():
        print("[VRS-VERIFY] Cache started, waiting for satellite data...\n")
        
        # Wait for cache to populate
        start_time = time.time()
        while not verifier.cache.get_visible_satellites() and time.time() - start_time < 10:
            time.sleep(0.5)
        
        # Demo verification with synthetic VRS data
        # (In real usage, this would come from vrs_observations.py)
        print("[VRS-VERIFY] Running verification...\n")
        
        rtklib_sats = verifier.cache.get_all_satellites()
        
        # Create synthetic VRS data with some error
        vrs_data = {}
        for sat_id, data in rtklib_sats.items():
            if 'az' in data and 'el' in data:
                # Add synthetic error for demo
                vrs_az = data['az'] + 2.0  # +2° az error
                vrs_el = data['el'] + 1.0  # +1° el error
                vrs_data[sat_id] = (vrs_az, vrs_el)
        
        # Verify
        if vrs_data:
            results = verifier.verify_all(vrs_data)
            verifier.print_verification_report()
        else:
            print("[VRS-VERIFY] No satellite data available\n")
        
        verifier.stop_cache()
    else:
        print("[ERROR] Failed to connect to satellite cache")
        print("Is RTKLIB running with: rtkrcv -s -sat 2107 -o rtkrcv.conf")
