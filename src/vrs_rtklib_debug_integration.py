#!/usr/bin/env python3
"""
Integration Example: Real-Time VRS Debugging with RTKLIB Reference

This script demonstrates how to integrate the RTKLIB satellite stream
with VRS for real-time tuning and debugging.

Usage:
1. Start RTKLIB:
   rtkrcv -s -sat 2107 -o rtkrcv.conf
   
2. In another terminal, run this script:
   python3 vrs_rtklib_debug_integration.py
   
3. The script will:
   - Connect to RTKLIB satellite stream
   - Extract VRS satellite data from debug logs
   - Compare azimuth/elevation in real-time
   - Identify systematic errors for tuning
"""

import sys
import time
import re
from datetime import datetime
from collections import defaultdict

try:
    from rtklib_sat_stream_reader import RTKLibSatelliteStreamReader
except ImportError:
    print("[ERROR] rtklib_sat_stream_reader.py not found", file=sys.stderr)
    sys.exit(1)


class VRSDebugIntegrator:
    """Integrates RTKLIB reference data with VRS for real-time debugging."""
    
    def __init__(self, rtklib_port=2107, debug_log_file=None):
        """Initialize integrator.
        
        Args:
            rtklib_port: RTKLIB satellite stream port
            debug_log_file: Optional file to read VRS debug output from
        """
        self.rtklib = RTKLibSatelliteStreamReader(port=rtklib_port)
        self.debug_log_file = debug_log_file
        self.vrs_data = {}
        self.errors = defaultdict(list)
        self.az_errors = []
        self.el_errors = []
    
    def start(self):
        """Start RTKLIB reader."""
        if not self.rtklib.start():
            print("[ERROR] Could not connect to RTKLIB", file=sys.stderr)
            return False
        
        print("[VRS-DEBUG] RTKLIB satellite stream connected")
        return True
    
    def stop(self):
        """Stop RTKLIB reader."""
        self.rtklib.stop()
    
    def parse_vrs_ephemeris_output(self, line):
        """Parse VRS ephemeris debug output.
        
        Expected format from vrs_observations.py:
        [VRS-EPH-ECEF] G02: Real AZ/EL el=60.1° az=115.4° (computed from RTCM3 ephemeris)
        """
        match = re.search(
            r'\[VRS-EPH-ECEF\]\s+(G\d{2}|R\d{2}|E\d{2}):\s+.*el=([\d\.-]+)°\s+az=([\d\.-]+)°',
            line
        )
        if match:
            sat_id = match.group(1)
            el = float(match.group(2))
            az = float(match.group(3))
            return sat_id, az, el
        return None
    
    def update_vrs_from_debug_line(self, line):
        """Update VRS data from debug line."""
        result = self.parse_vrs_ephemeris_output(line)
        if result:
            sat_id, az, el = result
            self.vrs_data[sat_id] = {
                'az': az,
                'el': el,
                'timestamp': datetime.now()
            }
    
    def compare_epoch(self):
        """Compare RTKLIB and VRS data for current epoch."""
        rtklib_data = self.rtklib.get_latest_data()
        if not rtklib_data or not rtklib_data.get('satellites'):
            return None
        
        rtklib_sats = rtklib_data.get('satellites', {})
        comparisons = {}
        
        for sat_id, rtklib_sat in rtklib_sats.items():
            if sat_id not in self.vrs_data:
                continue  # Skip satellites not in VRS
            
            rtklib_az = rtklib_sat.get('az', 0)
            rtklib_el = rtklib_sat.get('el', 0)
            
            vrs_az = self.vrs_data[sat_id].get('az', 0)
            vrs_el = self.vrs_data[sat_id].get('el', 0)
            
            # Calculate errors
            az_error = abs(rtklib_az - vrs_az)
            if az_error > 180:
                az_error = 360 - az_error
            el_error = abs(rtklib_el - vrs_el)
            
            self.errors[sat_id].append({
                'az_error': az_error,
                'el_error': el_error,
                'timestamp': datetime.now()
            })
            
            self.az_errors.append(az_error)
            self.el_errors.append(el_error)
            
            comparisons[sat_id] = {
                'rtklib_az': rtklib_az,
                'rtklib_el': rtklib_el,
                'vrs_az': vrs_az,
                'vrs_el': vrs_el,
                'az_error': az_error,
                'el_error': el_error
            }
        
        return comparisons
    
    def print_summary(self):
        """Print error summary for tuning."""
        if not self.az_errors or not self.el_errors:
            print("[VRS-DEBUG] No comparison data yet")
            return
        
        print("\n" + "="*80)
        print("VRS Tuning Summary - Real-Time Error Analysis")
        print("="*80)
        
        # Per-satellite errors
        print("\nPer-Satellite Statistics:")
        print(f"{'SAT':<6} {'Az Error (°)':<15} {'El Error (°)':<15} {'#Epochs':<10}")
        print("-"*46)
        
        for sat_id in sorted(self.errors.keys()):
            errors = self.errors[sat_id]
            az_errs = [e['az_error'] for e in errors]
            el_errs = [e['el_error'] for e in errors]
            
            az_mean = sum(az_errs) / len(az_errs)
            el_mean = sum(el_errs) / len(el_errs)
            n_epochs = len(errors)
            
            print(f"{sat_id:<6} {az_mean:<15.2f} {el_mean:<15.2f} {n_epochs:<10}")
        
        # Overall statistics
        print("\n" + "-"*80)
        print("Overall Statistics:")
        
        az_mean = sum(self.az_errors) / len(self.az_errors)
        el_mean = sum(self.el_errors) / len(self.el_errors)
        az_rms = (sum(e**2 for e in self.az_errors) / len(self.az_errors))**0.5
        el_rms = (sum(e**2 for e in self.el_errors) / len(self.el_errors))**0.5
        
        print(f"Azimuth Error:")
        print(f"  Mean:   {az_mean:.2f}°")
        print(f"  RMS:    {az_rms:.2f}°")
        print(f"  Max:    {max(self.az_errors):.2f}°")
        print(f"  Min:    {min(self.az_errors):.2f}°")
        
        print(f"\nElevation Error:")
        print(f"  Mean:   {el_mean:.2f}°")
        print(f"  RMS:    {el_rms:.2f}°")
        print(f"  Max:    {max(self.el_errors):.2f}°")
        print(f"  Min:    {min(self.el_errors):.2f}°")
        
        # Tuning recommendations
        print("\n" + "-"*80)
        print("Tuning Recommendations:")
        
        if az_mean > 10:
            print(f"⚠ Azimuth error {az_mean:.1f}° suggests:")
            print("  - Check azimuth formula in coordinate_utils.py")
            print("  - Verify receiver position (lat/lon)")
            print("  - Check Earth rotation correction (omega_e_dot term)")
        
        if el_mean > 10:
            print(f"⚠ Elevation error {el_mean:.1f}° suggests:")
            print("  - Check elevation formula in coordinate_utils.py")
            print("  - Verify receiver height (altitude)")
            print("  - Check ENU coordinate transformation")
        
        if az_rms < 5 and el_rms < 5:
            print("✓ Excellent agreement! Azimuth/elevation computation is correct.")
        
        print("="*80)
    
    def interactive_debug_loop(self):
        """Run interactive debugging loop."""
        print("[VRS-DEBUG] Starting real-time comparison loop")
        print("[VRS-DEBUG] Paste VRS debug lines (from stderr) to update VRS data")
        print("[VRS-DEBUG] Type 'summary' to print error summary")
        print("[VRS-DEBUG] Type 'quit' to exit")
        print()
        
        try:
            while True:
                # Get RTKLIB data
                comparison = self.compare_epoch()
                
                # Prompt for VRS data or commands
                try:
                    line = input("vrs> ").strip()
                except EOFError:
                    break
                
                if line.lower() == 'quit':
                    break
                elif line.lower() == 'summary':
                    self.print_summary()
                elif line.startswith('[VRS'):
                    self.update_vrs_from_debug_line(line)
                    print("[VRS-DEBUG] VRS data updated")
        
        except KeyboardInterrupt:
            print("\n[VRS-DEBUG] Interrupted by user")
    
    def batch_debug_from_file(self, vrs_debug_file):
        """Process VRS debug file for batch analysis."""
        print(f"[VRS-DEBUG] Processing VRS debug file: {vrs_debug_file}")
        
        try:
            with open(vrs_debug_file, 'r') as f:
                for line in f:
                    self.update_vrs_from_debug_line(line)
                    self.compare_epoch()
            
            self.print_summary()
        except FileNotFoundError:
            print(f"[ERROR] File not found: {vrs_debug_file}", file=sys.stderr)


def main():
    """Main entry point."""
    integrator = VRSDebugIntegrator(rtklib_port=2107)
    
    if not integrator.start():
        return 1
    
    print("[VRS-DEBUG] RTKLIB reference data stream connected")
    print("[VRS-DEBUG] Ready for real-time VRS debugging")
    print()
    
    try:
        integrator.interactive_debug_loop()
    finally:
        integrator.print_summary()
        integrator.stop()
    
    return 0


if __name__ == '__main__':
    sys.exit(main())
