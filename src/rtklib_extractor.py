#!/usr/bin/env python3
"""
RTKLIB Satellite Data Extractor

Connects to rtkrcv status socket and extracts satellite observations
in real-time, logging them to CSV for comparison with VRS data.

Usage:
  python rtklib_extractor.py --host 127.0.0.1 --port 2000 --output-dir .
"""

import socket
import sys
import time
import argparse
import threading
from datetime import datetime
from typing import Optional, Tuple

# Import satellite debugging utilities
try:
    from satellite_comparison_debug import get_rtklib_satellite_debugger
    HAS_SAT_DEBUGGER = True
except ImportError:
    HAS_SAT_DEBUGGER = False
    print("[RTKLIB-EXTRACT] Warning: satellite_comparison_debug not available", file=sys.stderr)


class RTKRCVExtractor:
    """Extract satellite data from RTKLIB rtkrcv status socket."""
    
    def __init__(self, host: str = '127.0.0.1', port: int = 2000, output_dir: str = '.'):
        """
        Initialize RTKLIB extractor.
        
        Args:
            host: rtkrcv status socket host
            port: rtkrcv status socket port
            output_dir: Directory to write debug CSVs
        """
        self.host = host
        self.port = port
        self.output_dir = output_dir
        self.socket = None
        self.running = False
        self.thread = None
        
        # Debugger instance
        self.debugger = get_rtklib_satellite_debugger(output_dir) if HAS_SAT_DEBUGGER else None
        
        # Statistics
        self.stats = {
            'connected': False,
            'epochs_processed': 0,
            'last_connection': None,
            'errors': 0
        }
    
    def connect(self) -> bool:
        """Connect to rtkrcv status socket."""
        try:
            self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.socket.settimeout(5.0)
            self.socket.connect((self.host, self.port))
            self.stats['connected'] = True
            self.stats['last_connection'] = datetime.utcnow().isoformat()
            print(f"[RTKLIB-EXTRACT] Connected to {self.host}:{self.port}", file=sys.stderr, flush=True)
            return True
        except Exception as e:
            print(f"[RTKLIB-EXTRACT] Failed to connect: {e}", file=sys.stderr, flush=True)
            self.stats['connected'] = False
            self.stats['errors'] += 1
            return False
    
    def disconnect(self):
        """Disconnect from rtkrcv."""
        if self.socket:
            try:
                self.socket.close()
            except:
                pass
            self.socket = None
            self.stats['connected'] = False
    
    def start(self):
        """Start the extraction thread."""
        if self.running:
            return
        
        self.running = True
        self.thread = threading.Thread(target=self._extraction_loop, daemon=True)
        self.thread.start()
        print(f"[RTKLIB-EXTRACT] Extraction thread started", file=sys.stderr, flush=True)
    
    def stop(self):
        """Stop the extraction thread."""
        if not self.running:
            return
        
        self.running = False
        self.disconnect()
        if self.thread:
            self.thread.join(timeout=5.0)
        
        if self.debugger:
            self.debugger.close()
        
        print(f"[RTKLIB-EXTRACT] Extraction stopped (processed {self.stats['epochs_processed']} epochs)", file=sys.stderr, flush=True)
    
    def _extraction_loop(self):
        """Main extraction loop."""
        reconnect_attempts = 0
        max_reconnect_attempts = 5
        buffer = b''
        
        while self.running:
            try:
                # Connect if not connected
                if not self.stats['connected']:
                    if reconnect_attempts >= max_reconnect_attempts:
                        print(f"[RTKLIB-EXTRACT] Max reconnect attempts reached, stopping", file=sys.stderr, flush=True)
                        self.running = False
                        break
                    
                    print(f"[RTKLIB-EXTRACT] Reconnecting ({reconnect_attempts + 1}/{max_reconnect_attempts})...", file=sys.stderr, flush=True)
                    if not self.connect():
                        reconnect_attempts += 1
                        time.sleep(5.0)
                        continue
                    
                    reconnect_attempts = 0
                
                # Receive data
                data = self.socket.recv(4096)
                if not data:
                    print(f"[RTKLIB-EXTRACT] Connection closed by rtkrcv", file=sys.stderr, flush=True)
                    self.disconnect()
                    continue
                
                # Append to buffer
                buffer += data
                
                # Process complete lines
                while b'\n' in buffer:
                    line, buffer = buffer.split(b'\n', 1)
                    line = line.strip()
                    
                    if line:
                        try:
                            self._process_rtkrcv_line(line.decode('utf-8', errors='ignore'))
                        except Exception as e:
                            print(f"[RTKLIB-EXTRACT] Error processing line: {e}", file=sys.stderr, flush=True)
                            self.stats['errors'] += 1
            
            except socket.timeout:
                # Timeout is expected, just continue
                continue
            except Exception as e:
                print(f"[RTKLIB-EXTRACT] Socket error: {e}", file=sys.stderr, flush=True)
                self.disconnect()
                self.stats['errors'] += 1
                time.sleep(2.0)
    
    def _process_rtkrcv_line(self, line: str):
        """Process a line from rtkrcv status output."""
        # Expected format: "sat  1G01 ... el=45.2 az=120.1 ... ss=45.3 ..."
        # Example line from rtkrcv 'sat' command:
        # "  1 G01    2001    2001       0.0    0.0    0.0  44 125.1  45.3  44.3"
        
        # Parse satellite line (starts with whitespace, contains satellite PRN)
        if not line.strip():
            return
        
        parts = line.split()
        if len(parts) < 9:
            return  # Not a satellite line
        
        try:
            # Try to parse as satellite line
            # Format: sat_index constellation prn ... elevation azimuth ...
            
            # Look for elevation and azimuth indicators
            el_val = None
            az_val = None
            cnr_val = None
            
            # Try to extract from positional fields
            # Typical rtkrcv 'sat' output:
            # index gnss prn ... el az cnr_1 cnr_2
            
            # For now, use a simple heuristic: look for floating point numbers
            # that could be elevation/azimuth
            floats = []
            for part in parts[2:]:
                try:
                    floats.append(float(part))
                except:
                    continue
            
            # Extract sat info from first few fields
            if len(parts) >= 3:
                gnss_char = parts[1].upper()[0] if len(parts[1]) > 0 else '?'
                try:
                    prn = int(parts[2])
                except:
                    return  # Not a valid PRN
                
                # Try to extract el/az from the float values
                # Elevation should be -90 to 90, Azimuth should be 0-360
                # For rtkrcv output, typical order is: ... el az cnr ...
                
                # Search for values that look like elevation/azimuth
                if len(floats) >= 2:
                    el_candidates = [v for v in floats if -90 <= v <= 90]
                    az_candidates = [v for v in floats if 0 <= v <= 360]
                    
                    if el_candidates:
                        el_val = el_candidates[0]
                    if az_candidates:
                        az_val = az_candidates[0]
                    if len(floats) >= 3:
                        cnr_val = floats[-1]  # Last float is usually CNR
                
                if el_val is not None and az_val is not None:
                    # Valid satellite observation
                    constellation = self._gnss_char_to_name(gnss_char)
                    
                    # Log to debugger
                    if self.debugger:
                        # Use dummy GPS week/SOW (would need to extract from rtkrcv status)
                        gps_week = 2300  # Placeholder
                        gps_sow = time.time() % 604800  # Current second of week
                        
                        self.debugger.log_satellite_observations(
                            gps_week, gps_sow, constellation,
                            [(prn, el_val, az_val, cnr_val if cnr_val else 0.0)],
                            solution_status='unknown'
                        )
                    
                    self.stats['epochs_processed'] += 1
        
        except Exception as e:
            # Silently ignore parsing errors for non-satellite lines
            pass
    
    @staticmethod
    def _gnss_char_to_name(gnss_char: str) -> str:
        """Convert GNSS character to constellation name."""
        mapping = {
            'G': 'GPS',
            'R': 'GLONASS',
            'E': 'Galileo',
            'C': 'BeiDou',
            'J': 'QZSS'
        }
        return mapping.get(gnss_char.upper(), gnss_char.upper())
    
    def get_statistics(self) -> dict:
        """Get extraction statistics."""
        return self.stats.copy()


def main():
    """Command-line interface."""
    parser = argparse.ArgumentParser(description='Extract satellite data from RTKLIB rtkrcv')
    parser.add_argument('--host', default='127.0.0.1', help='rtkrcv status socket host')
    parser.add_argument('--port', type=int, default=2000, help='rtkrcv status socket port')
    parser.add_argument('--output-dir', default='.', help='Output directory for CSV files')
    parser.add_argument('--duration', type=int, default=0, help='Run for N seconds (0=infinite)')
    
    args = parser.parse_args()
    
    extractor = RTKRCVExtractor(args.host, args.port, args.output_dir)
    
    try:
        extractor.start()
        
        if args.duration > 0:
            print(f"[RTKLIB-EXTRACT] Running for {args.duration} seconds...", file=sys.stderr, flush=True)
            time.sleep(args.duration)
        else:
            print(f"[RTKLIB-EXTRACT] Running continuously (press Ctrl+C to stop)...", file=sys.stderr, flush=True)
            try:
                while True:
                    time.sleep(1.0)
                    stats = extractor.get_statistics()
                    if stats['epochs_processed'] % 10 == 0 and stats['epochs_processed'] > 0:
                        print(f"[RTKLIB-EXTRACT] Processed {stats['epochs_processed']} epochs, errors={stats['errors']}", file=sys.stderr, flush=True)
            except KeyboardInterrupt:
                print(f"\n[RTKLIB-EXTRACT] Interrupted by user", file=sys.stderr, flush=True)
    
    finally:
        extractor.stop()
        print(f"[RTKLIB-EXTRACT] Stopped", file=sys.stderr, flush=True)


if __name__ == '__main__':
    main()
