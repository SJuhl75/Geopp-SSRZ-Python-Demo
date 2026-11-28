#!/usr/bin/env python3
"""
Real-Time RTKLIB vs VRS Azimuth/Elevation Comparison

This tool connects to both RTKLIB satellite stream and VRS to compare
computed azimuth/elevation angles in real-time.

Prerequisites:
1. Start RTKLIB rtkrcv:
   rtkrcv -s -p 2101 -sat 2107 -o rtkrcv.conf
   
2. Start VRS server (in Python):
   python3 main.py  # Run the Geopp demo with VRS enabled
   
3. Run this comparison tool:
   python3 compare_rtklib_vrs.py
"""

import sys
import time
import threading
from datetime import datetime
from collections import OrderedDict

try:
    from rtklib_sat_stream_reader import RTKLibSatelliteStreamReader
except ImportError:
    print("[ERROR] Could not import rtklib_sat_stream_reader. Make sure it's in the same directory.", 
          file=sys.stderr)
    sys.exit(1)

class AzElComparator:
    def __init__(self, rtklib_port=2107):
        """Initialize comparator."""
        self.rtklib_reader = RTKLibSatelliteStreamReader(port=rtklib_port)
        self.rtklib_data = None
        self.vrs_data = None
        self.lock = threading.Lock()
        self.running = False
        
    def start(self):
        """Start reading data from RTKLIB."""
        if not self.rtklib_reader.start():
            print("[ERROR] Failed to connect to RTKLIB satellite stream", file=sys.stderr)
            return False
        
        self.running = True
        return True
    
    def stop(self):
        """Stop reading data."""
        self.running = False
        self.rtklib_reader.stop()
    
    def update_vrs_data(self, vrs_data):
        """Update VRS data (called from external source)."""
        with self.lock:
            self.vrs_data = vrs_data
    
    def get_comparison(self):
        """Get comparison data for all satellites."""
        with self.lock:
            rtklib_data = self.rtklib_reader.get_latest_data()
        
        if not rtklib_data or not rtklib_data.get('satellites'):
            return None
        
        comparison = OrderedDict()
        rtklib_sats = rtklib_data.get('satellites', {})
        
        for sat_id, rtklib_sat in rtklib_sats.items():
            rtklib_az = rtklib_sat.get('az', 0)
            rtklib_el = rtklib_sat.get('el', 0)
            
            # Get VRS data if available
            vrs_az = None
            vrs_el = None
            if self.vrs_data and sat_id in self.vrs_data:
                vrs_az = self.vrs_data[sat_id].get('az')
                vrs_el = self.vrs_data[sat_id].get('el')
            
            # Calculate errors
            az_error = None
            el_error = None
            if vrs_az is not None and vrs_el is not None:
                az_error = abs(rtklib_az - vrs_az)
                # Handle azimuth wrap-around (360° = 0°)
                if az_error > 180:
                    az_error = 360 - az_error
                el_error = abs(rtklib_el - vrs_el)
            
            comparison[sat_id] = {
                'rtklib_az': rtklib_az,
                'rtklib_el': rtklib_el,
                'vrs_az': vrs_az,
                'vrs_el': vrs_el,
                'az_error': az_error,
                'el_error': el_error
            }
        
        return comparison
    
    def print_comparison_table(self):
        """Print comparison table."""
        comparison = self.get_comparison()
        if not comparison:
            print("[COMPARE] No data available")
            return
        
        rtklib_data = self.rtklib_reader.get_latest_data()
        timestamp = rtklib_data.get('timestamp', 'N/A') if rtklib_data else 'N/A'
        
        print(f"\n{'='*100}")
        print(f"RTKLIB vs VRS Azimuth/Elevation Comparison - {timestamp}")
        print(f"{'='*100}")
        print(f"{'SAT':<6} {'RTKLIB Az':<12} {'VRS Az':<12} {'Az Error':<12} " +
              f"{'RTKLIB El':<12} {'VRS El':<12} {'El Error':<12}")
        print(f"{'-'*100}")
        
        az_errors = []
        el_errors = []
        
        for sat_id, data in comparison.items():
            rtklib_az = data['rtklib_az']
            vrs_az = data['vrs_az']
            az_error = data['az_error']
            
            rtklib_el = data['rtklib_el']
            vrs_el = data['vrs_el']
            el_error = data['el_error']
            
            # Format output
            az_str = f"{rtklib_az:.1f}°" if rtklib_az is not None else "N/A"
            vrs_az_str = f"{vrs_az:.1f}°" if vrs_az is not None else "N/A"
            az_err_str = f"{az_error:.1f}°" if az_error is not None else "N/A"
            
            el_str = f"{rtklib_el:.1f}°" if rtklib_el is not None else "N/A"
            vrs_el_str = f"{vrs_el:.1f}°" if vrs_el is not None else "N/A"
            el_err_str = f"{el_error:.1f}°" if el_error is not None else "N/A"
            
            print(f"{sat_id:<6} {az_str:<12} {vrs_az_str:<12} {az_err_str:<12} " +
                  f"{el_str:<12} {vrs_el_str:<12} {el_err_str:<12}")
            
            if az_error is not None:
                az_errors.append(az_error)
            if el_error is not None:
                el_errors.append(el_error)
        
        # Print statistics
        if az_errors:
            print(f"{'-'*100}")
            print(f"{'STATISTICS':<6} Az Mean Error: {sum(az_errors)/len(az_errors):.2f}° " +
                  f"(RMS: {(sum(e**2 for e in az_errors)/len(az_errors))**0.5:.2f}°) " +
                  f"Max: {max(az_errors):.2f}°")
            if el_errors:
                print(f"{'':6} El Mean Error: {sum(el_errors)/len(el_errors):.2f}° " +
                      f"(RMS: {(sum(e**2 for e in el_errors)/len(el_errors))**0.5:.2f}°) " +
                      f"Max: {max(el_errors):.2f}°")
        
        print(f"{'='*100}")


def main():
    """Main entry point."""
    comparator = AzElComparator(rtklib_port=2107)
    
    if not comparator.start():
        return 1
    
    print("[COMPARE] Waiting for RTKLIB satellite data (Ctrl+C to stop)...")
    print("[COMPARE] NOTE: VRS data must be manually provided via update_vrs_data()")
    
    try:
        last_print = 0
        while True:
            now = time.time()
            if now - last_print >= 2.0:
                comparator.print_comparison_table()
                last_print = now
            time.sleep(0.1)
    except KeyboardInterrupt:
        print("\n[COMPARE] Stopping...")
    finally:
        comparator.stop()
    
    return 0


if __name__ == '__main__':
    sys.exit(main())
