#!/usr/bin/env python3
"""
RTKLIB Interactive Output Parser

Parses 'sat' command output from RTKLIB interactive terminal
and logs satellite data to CSV for comparison.

This is a workaround for monitor stream not outputting to port 2000.
"""

import subprocess
import re
import sys
import csv
import time
import threading
from pathlib import Path
from datetime import datetime
from typing import Optional

# Import satellite debugging utilities
try:
    from satellite_comparison_debug import get_rtklib_satellite_debugger
    HAS_SAT_DEBUGGER = True
except ImportError:
    HAS_SAT_DEBUGGER = False


class RTKLIBInteractiveExtractor:
    """Parse RTKLIB interactive sat command output."""
    
    def __init__(self, output_dir: str = '.'):
        """
        Initialize extractor.
        
        Args:
            output_dir: Directory to write debug CSVs
        """
        self.output_dir = output_dir
        self.debugger = get_rtklib_satellite_debugger(output_dir) if HAS_SAT_DEBUGGER else None
        self.running = False
        self.thread = None
        
        # Statistics
        self.stats = {
            'epochs_processed': 0,
            'satellites_logged': 0,
            'last_update': None,
            'errors': 0
        }
    
    def parse_sat_line(self, line: str) -> Optional[dict]:
        """
        Parse a satellite line from RTKLIB sat command.
        
        Expected format:
        G30 OK   0.0 90.0  -  -     -     --5309822.177  0.000  0.0000  0.0000    0    0      0      0   0   0
        
        Format: SAT C1 Az El L1 L2 Fix1 Fix2 P1Res P2Res L1Res L2Res Sl1 Sl2 Lock1 Lock2 Rj1 Rj2
        """
        line = line.strip()
        if not line or line.startswith('SAT') or line.startswith('---'):
            return None
        
        try:
            # Parse the satellite line
            parts = line.split()
            if len(parts) < 4:
                return None
            
            sat_id = parts[0]  # e.g., "G30"
            # C1 status is parts[1]
            az = float(parts[2])
            el = float(parts[3])
            
            # Extract constellation and PRN
            const = sat_id[0]
            prn = int(sat_id[1:])
            
            # Map constellation letter to name
            const_map = {
                'G': 'GPS',
                'R': 'GLONASS',
                'E': 'Galileo',
                'C': 'BeiDou',
                'J': 'QZSS',
                'S': 'SBAS'
            }
            
            constellation = const_map.get(const, const)
            
            return {
                'sat_id': sat_id,
                'constellation': constellation,
                'prn': prn,
                'azimuth': az,
                'elevation': el,
                'timestamp': datetime.utcnow().isoformat()
            }
        
        except (ValueError, IndexError) as e:
            return None
    
    def run_sat_command(self, rtkrcv_cmd: str = 'rtkrcv') -> bool:
        """
        Run rtkrcv with sat command and capture output.
        
        This spawns rtkrcv and continuously runs 'sat' command.
        """
        try:
            print(f"[RTKLIB-INTERACTIVE] Starting {rtkrcv_cmd}...", file=sys.stderr, flush=True)
            
            # Start rtkrcv process
            self.process = subprocess.Popen(
                [rtkrcv_cmd],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                bufsize=1
            )
            
            self.running = True
            
            # Send 'sat' command repeatedly
            sat_interval = 1.0  # Get satellite data every 1 second
            last_sat_cmd = 0
            
            while self.running and self.process.poll() is None:
                current_time = time.time()
                
                # Send sat command every interval
                if current_time - last_sat_cmd >= sat_interval:
                    try:
                        self.process.stdin.write("sat\n")
                        self.process.stdin.flush()
                        last_sat_cmd = current_time
                    except BrokenPipeError:
                        break
                
                # Read available output
                try:
                    line = self.process.stdout.readline()
                    if not line:
                        break
                    
                    # Parse satellite line
                    sat_data = self.parse_sat_line(line)
                    if sat_data:
                        self.log_satellite(sat_data)
                
                except Exception as e:
                    self.stats['errors'] += 1
            
            return True
        
        except Exception as e:
            print(f"[RTKLIB-INTERACTIVE] Error: {e}", file=sys.stderr, flush=True)
            self.stats['errors'] += 1
            return False
    
    def log_satellite(self, sat_data: dict):
        """Log satellite data via debugger."""
        if not HAS_SAT_DEBUGGER or not self.debugger:
            return
        
        try:
            # Get current GPS time (simplified - use seconds since epoch)
            gps_week = 2403  # Placeholder - should calculate from timestamp
            gps_sow = 363000  # Placeholder
            
            # Log via debugger
            # Format: timestamp, gps_week, gps_sow, constellation, prn, elevation, azimuth, cnr
            if hasattr(self.debugger, '_csv_file') and self.debugger._csv_file:
                self.debugger._csv_file.write(
                    f"{sat_data['timestamp']},{gps_week},{gps_sow},"
                    f"{sat_data['constellation']},{sat_data['prn']},"
                    f"{sat_data['elevation']:.2f},{sat_data['azimuth']:.2f},"
                    f"0.0,RTKLIB-interactive\n"
                )
                self.debugger._csv_file.flush()
            
            self.stats['satellites_logged'] += 1
            self.stats['last_update'] = datetime.utcnow().isoformat()
        
        except Exception as e:
            print(f"[RTKLIB-INTERACTIVE] Log error: {e}", file=sys.stderr, flush=True)
            self.stats['errors'] += 1
    
    def stop(self):
        """Stop extraction."""
        self.running = False
        if hasattr(self, 'process') and self.process:
            try:
                self.process.stdin.write("exit\n")
                self.process.stdin.close()
            except:
                pass
            self.process.terminate()
            self.process.wait(timeout=5)


def main():
    """Command-line interface."""
    import argparse
    
    parser = argparse.ArgumentParser(
        description='Extract RTKLIB satellite data from interactive terminal'
    )
    parser.add_argument('--output-dir', default='.', help='Output directory for CSVs')
    parser.add_argument('--duration', type=int, default=60, help='How long to run (seconds)')
    parser.add_argument('--rtkrcv-cmd', default='rtkrcv', help='Path to rtkrcv command')
    
    args = parser.parse_args()
    
    # Create extractor
    extractor = RTKLIBInteractiveExtractor(args.output_dir)
    
    # Run in thread
    def run():
        extractor.run_sat_command(args.rtkrcv_cmd)
    
    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    
    # Run for specified duration
    try:
        for i in range(args.duration):
            print(f"[RTKLIB-INTERACTIVE] Running... {i+1}/{args.duration}s (logged {extractor.stats['satellites_logged']} sats)", 
                  file=sys.stderr, flush=True)
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        extractor.stop()
        print(f"\n[RTKLIB-INTERACTIVE] Done. Statistics:", file=sys.stderr, flush=True)
        print(f"  Satellites logged: {extractor.stats['satellites_logged']}", file=sys.stderr, flush=True)
        print(f"  Errors: {extractor.stats['errors']}", file=sys.stderr, flush=True)


if __name__ == '__main__':
    main()
