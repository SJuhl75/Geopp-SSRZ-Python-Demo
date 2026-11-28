#!/usr/bin/env python3
"""
RTKLIB Satellite Stream Reader

Connects to RTKLIB rtkrcv satellite data stream and parses satellite information.
This allows real-time comparison of RTKLIB-computed azimuth/elevation with VRS.

Start rtkrcv with satellite stream enabled:
    rtkrcv -s -p 2101 -sat 2107

Then run this reader:
    python3 rtklib_sat_stream_reader.py
"""

import socket
import sys
import time
import threading
import re
from datetime import datetime
from collections import OrderedDict

class RTKLibSatelliteStreamReader:
    def __init__(self, host='127.0.0.1', port=2107):
        """Initialize satellite stream reader."""
        self.host = host
        self.port = port
        self.socket = None
        self.running = False
        self.thread = None
        self.latest_data = {}
        self.data_lock = threading.Lock()
        self.last_update_time = None
        
    def connect(self):
        """Connect to RTKLIB satellite stream server."""
        try:
            self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.socket.connect((self.host, self.port))
            self.socket.settimeout(5.0)
            print(f"[RTKLIB-SAT] Connected to {self.host}:{self.port}")
            return True
        except Exception as e:
            print(f"[RTKLIB-SAT] Connection failed: {e}", file=sys.stderr)
            return False
    
    def disconnect(self):
        """Disconnect from server."""
        if self.socket:
            try:
                self.socket.close()
            except:
                pass
            self.socket = None
            print("[RTKLIB-SAT] Disconnected")
    
    def parse_satellite_data(self, line):
        """Parse satellite data line from RTKLIB stream.
        
        Expected format:
        [SAT-DATA] 2026/02/03 20:54:33.0 | G01 Az=342.2 El=85.6 vs=OK | G02 Az=118.4 El=58.9 vs=OK | ...
        """
        try:
            # Extract timestamp
            time_match = re.search(r'\[SAT-DATA\]\s+([\d/\s:\.]+)\s*\|', line)
            if not time_match:
                return None
            
            timestamp_str = time_match.group(1).strip()
            
            # Parse satellite data
            satellites = OrderedDict()
            # Pattern: G01 Az=342.2 El=85.6 vs=OK
            sat_pattern = r'(G\d{2}|R\d{2}|E\d{2})\s+Az=([\d\.-]+)\s+El=([\d\.-]+)\s+vs=(\w+)'
            
            for match in re.finditer(sat_pattern, line):
                sat_id = match.group(1)
                az = float(match.group(2))
                el = float(match.group(3))
                vs = match.group(4)
                
                satellites[sat_id] = {
                    'az': az,
                    'el': el,
                    'vs': vs
                }
            
            return {
                'timestamp': timestamp_str,
                'satellites': satellites
            }
        except Exception as e:
            print(f"[RTKLIB-SAT] Parse error: {e}", file=sys.stderr)
            return None
    
    def _reader_thread(self):
        """Read satellite data from stream."""
        buffer = ""
        
        while self.running:
            try:
                # Read data from socket
                data = self.socket.recv(4096).decode('utf-8', errors='ignore')
                if not data:
                    print("[RTKLIB-SAT] Server closed connection", file=sys.stderr)
                    break
                
                buffer += data
                
                # Process complete lines
                while '\n' in buffer:
                    line, buffer = buffer.split('\n', 1)
                    line = line.strip()
                    
                    if '[SAT-DATA]' in line:
                        parsed = self.parse_satellite_data(line)
                        if parsed:
                            with self.data_lock:
                                self.latest_data = parsed
                                self.last_update_time = time.time()
            
            except socket.timeout:
                continue
            except Exception as e:
                print(f"[RTKLIB-SAT] Read error: {e}", file=sys.stderr)
                break
        
        self.running = False
    
    def start(self):
        """Start reading satellite data in background thread."""
        if not self.connect():
            return False
        
        self.running = True
        self.thread = threading.Thread(target=self._reader_thread, daemon=True)
        self.thread.start()
        return True
    
    def stop(self):
        """Stop reading and disconnect."""
        self.running = False
        self.disconnect()
        if self.thread:
            self.thread.join(timeout=2.0)
    
    def get_latest_data(self):
        """Get latest satellite data without blocking."""
        with self.data_lock:
            return dict(self.latest_data) if self.latest_data else None
    
    def get_satellite(self, sat_id):
        """Get data for specific satellite."""
        with self.data_lock:
            if self.latest_data and 'satellites' in self.latest_data:
                return self.latest_data['satellites'].get(sat_id)
        return None
    
    def print_latest(self):
        """Print latest satellite data in formatted table."""
        data = self.get_latest_data()
        if not data or not data.get('satellites'):
            print("[RTKLIB-SAT] No satellite data available")
            return
        
        timestamp = data.get('timestamp', 'N/A')
        print(f"\n[RTKLIB-SAT-DISPLAY] Solution time: {timestamp}")
        print(f"{'SAT':<6} {'Az (°)':<10} {'El (°)':<10} {'Status':<10}")
        print("-" * 36)
        
        for sat_id, sat_data in data['satellites'].items():
            az = sat_data.get('az', 0)
            el = sat_data.get('el', 0)
            vs = sat_data.get('vs', '-')
            print(f"{sat_id:<6} {az:<10.1f} {el:<10.1f} {vs:<10}")


def main():
    """Main entry point for testing."""
    reader = RTKLibSatelliteStreamReader(host='127.0.0.1', port=2107)
    
    if not reader.start():
        print("[ERROR] Failed to start reader", file=sys.stderr)
        return 1
    
    print("[RTKLIB-SAT] Reader started. Waiting for data (Ctrl+C to stop)...")
    
    try:
        last_print = 0
        while True:
            now = time.time()
            if now - last_print >= 1.0:
                reader.print_latest()
                last_print = now
            time.sleep(0.1)
    except KeyboardInterrupt:
        print("\n[RTKLIB-SAT] Stopping...")
    finally:
        reader.stop()
    
    return 0


if __name__ == '__main__':
    sys.exit(main())
