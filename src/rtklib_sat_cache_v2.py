#!/usr/bin/env python3
"""
Enhanced RTKLIB Satellite Cache with ECEF Data Support
Reads both [SAT-DATA] and [SAT-ECEF] messages from RTKLIB TCP stream
"""

import socket
import threading
import time
import re
from typing import Dict, Tuple, Optional, Any
from datetime import datetime
import logging

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


class RTKLibSatelliteCacheV2:
    """
    Enhanced satellite cache that reads and caches both azimuth/elevation and ECEF data.
    
    Attributes:
        host: TCP server host
        port: TCP server port
        satellites: Dict of cached satellite data
        running: Thread control flag
        reader_thread: Background reader thread
    """
    
    def __init__(self, host='127.0.0.1', port=2107, timeout=5.0):
        """
        Initialize the satellite cache.
        
        Args:
            host: RTKLIB server host (default: localhost)
            port: RTKLIB satellite stream port (default: 2107)
            timeout: Socket timeout in seconds
        """
        self.host = host
        self.port = port
        self.timeout = timeout
        self.socket = None
        self.running = False
        self.reader_thread = None
        self.satellites: Dict[str, Dict[str, Any]] = {}
        self.lock = threading.Lock()
        self.last_update = None
        self.message_count = 0
        self.error_count = 0
        
    def start(self) -> bool:
        """Start the background reader thread"""
        if self.running:
            logger.warning("Cache already running")
            return True
            
        self.running = True
        self.reader_thread = threading.Thread(target=self._reader_loop, daemon=True)
        self.reader_thread.start()
        logger.info(f"Satellite cache started, connecting to {self.host}:{self.port}")
        return True
        
    def stop(self):
        """Stop the background reader thread"""
        self.running = False
        if self.reader_thread:
            self.reader_thread.join(timeout=2.0)
        if self.socket:
            try:
                self.socket.close()
            except:
                pass
        logger.info("Satellite cache stopped")
        
    def _connect(self) -> bool:
        """Connect to RTKLIB satellite stream"""
        try:
            self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.socket.settimeout(self.timeout)
            self.socket.connect((self.host, self.port))
            logger.info(f"Connected to RTKLIB at {self.host}:{self.port}")
            return True
        except Exception as e:
            logger.error(f"Connection failed: {e}")
            self.socket = None
            return False
            
    def _reader_loop(self):
        """Main reader loop - connects and reads satellite data"""
        buffer = ""
        reconnect_delay = 1.0
        log_once = True
        
        while self.running:
            if not self.socket:
                if not self._connect():
                    time.sleep(reconnect_delay)
                    continue
                reconnect_delay = min(reconnect_delay * 1.5, 10.0)
                buffer = ""
                # Set socket timeout for recv() to avoid blocking forever
                try:
                    self.socket.settimeout(1.0)  # 1-second timeout for recv
                except:
                    pass
                
            try:
                data = self.socket.recv(4096)
                if not data:
                    logger.warning("Connection closed by server")
                    self.socket = None
                    continue
                
                if log_once:
                    logger.info(f"[CACHE-RECV] Got first data chunk: {len(data)} bytes")
                    log_once = False
                    
                buffer += data.decode('utf-8', errors='ignore')
                
                # Process complete lines
                while '\n' in buffer:
                    line, buffer = buffer.split('\n', 1)
                    line = line.strip()
                    
                    if line.startswith('[SAT-DATA]'):
                        self._process_sat_data(line)
                        self.message_count += 1
                    elif line.startswith('[RTKRCV-SAT-ECEF]'):
                        self._process_sat_ecef(line)
                        self.message_count += 1
                        
            except socket.timeout:
                pass  # Timeout is normal, just retry
            except Exception as e:
                logger.error(f"Reader error: {e}")
                self.error_count += 1
                self.socket = None
                time.sleep(reconnect_delay)
                
    def _process_sat_data(self, line: str):
        """Process [SAT-DATA] line with azimuth/elevation"""
        try:
            # Format: [SAT-DATA] timestamp | G01 Az=xxx El=yyy vs=ok | ...
            # Extract timestamp
            timestamp_match = re.search(r'\[SAT-DATA\]\s+(\S+\s+\S+)', line)
            if not timestamp_match:
                return
                
            timestamp = timestamp_match.group(1)
            
            # Extract satellite data - account for pipe separator before satellite ID
            # Pattern matches: | G01 Az=147.2 El=24.5 vs=OK |
            sat_pattern = r'\|\s*(\w\d{2})\s+Az=([\d.]+)\s+El=([\d.]+)\s+vs=(\S+)'
            matches = re.findall(sat_pattern, line)
            
            with self.lock:
                self.last_update = datetime.now()
                
                for sat_id, az, el, status in matches:
                    if sat_id not in self.satellites:
                        self.satellites[sat_id] = {
                            'id': sat_id,
                            'az': None,
                            'el': None,
                            'x': None,
                            'y': None,
                            'z': None,
                            'dt': None,
                            'e': None,
                            'M': None,
                            'i0': None,
                            'omega0': None,
                            'omega': None,
                            'timestamp': timestamp,
                            'last_az_el_update': datetime.now(),
                            'last_ecef_update': None,
                        }
                    
                    self.satellites[sat_id].update({
                        'az': float(az),
                        'el': float(el),
                        'vs': status,
                        'timestamp': timestamp,
                        'last_az_el_update': datetime.now(),
                    })
                    
        except Exception as e:
            logger.debug(f"Error parsing SAT-DATA: {e}")
            
    def _process_sat_ecef(self, line: str):
        """Process [RTKRCV-SAT-ECEF] line with ECEF position and ephemeris"""
        try:
            # Format: [RTKRCV-SAT-ECEF] G01: x=19.249Mm y=9.778Mm z=15.514Mm, dt=0.0s, M=2.3817, e=0.001467, i0=0.958475, omega0=-2.645353, omega=0.022643 G02: ...
            
            # Remove the [RTKRCV-SAT-ECEF] prefix
            line = line.replace('[RTKRCV-SAT-ECEF]', '').strip()
            
            # Pattern for each satellite: G01: x=19.249Mm y=9.778Mm z=15.514Mm, dt=0.0s, M=2.3817, e=0.001467, i0=0.958475, omega0=-2.645353, omega=0.022643
            sat_pattern = (
                r'(\w\d{2}):\s+'
                r'x=([\d.-]+)Mm\s+y=([\d.-]+)Mm\s+z=([\d.-]+)Mm,\s+'
                r'dt=([\d.-]+)s,\s+'
                r'M=([\d.-]+),\s+e=([\d.-]+),\s+'
                r'i0=([\d.-]+),\s+omega0=([\d.-]+),\s+omega=([\d.-]+)'
            )
            matches = re.findall(sat_pattern, line)
            
            with self.lock:
                self.last_update = datetime.now()
                
                for match in matches:
                    sat_id = match[0]
                    
                    if sat_id not in self.satellites:
                        self.satellites[sat_id] = {
                            'id': sat_id,
                            'az': None,
                            'el': None,
                            'x': None,
                            'y': None,
                            'z': None,
                            'dt': None,
                            'e': None,
                            'M': None,
                            'i0': None,
                            'omega0': None,
                            'omega': None,
                            'timestamp': None,
                            'last_az_el_update': None,
                            'last_ecef_update': datetime.now(),
                        }
                    
                    # Parse values
                    def parse_float(s):
                        try:
                            return float(s)
                        except:
                            return None
                    
                    self.satellites[sat_id].update({
                        'x': parse_float(match[1]),
                        'y': parse_float(match[2]),
                        'z': parse_float(match[3]),
                        'dt': parse_float(match[4]),
                        'M': parse_float(match[5]),
                        'e': parse_float(match[6]),
                        'i0': parse_float(match[7]),
                        'omega0': parse_float(match[8]),
                        'omega': parse_float(match[9]),
                        'last_ecef_update': datetime.now(),
                    })
                    
        except Exception as e:
            logger.debug(f"Error parsing RTKRCV-SAT-ECEF: {e}")
            
    def get_satellite(self, sat_id: str) -> Optional[Dict[str, Any]]:
        """Get satellite data by ID"""
        with self.lock:
            return self.satellites.get(sat_id.upper())
            
    def get_all_satellites(self) -> Dict[str, Dict[str, Any]]:
        """Get all cached satellites"""
        with self.lock:
            return dict(self.satellites)
            
    def get_visible_satellites(self) -> Dict[str, Dict[str, Any]]:
        """Get only satellites with valid elevation"""
        with self.lock:
            return {
                sat_id: data for sat_id, data in self.satellites.items()
                if data.get('el') is not None and data['el'] > 0
            }
            
    def get_satellites_with_ecef(self) -> Dict[str, Dict[str, Any]]:
        """Get satellites with ECEF data"""
        with self.lock:
            return {
                sat_id: data for sat_id, data in self.satellites.items()
                if data.get('x') is not None
            }
            
    def calculate_ecef_error(self, sat_id: str, vrs_x: float, vrs_y: float, vrs_z: float) -> Optional[Dict[str, Any]]:
        """
        Calculate ECEF position error vs VRS values.
        
        Args:
            sat_id: Satellite ID (e.g., 'G01')
            vrs_x: VRS X position in Mm (millions of meters)
            vrs_y: VRS Y position in Mm
            vrs_z: VRS Z position in Mm
            
        Returns:
            Error dict with magnitude, component errors, and classification
        """
        sat = self.get_satellite(sat_id.upper())
        if not sat or sat.get('x') is None:
            return None
            
        # RTKLIB outputs in Mm, VRS presumably in Mm as well
        dx = sat['x'] - vrs_x  # in Mm
        dy = sat['y'] - vrs_y
        dz = sat['z'] - vrs_z
        magnitude = (dx**2 + dy**2 + dz**2)**0.5 * 1000  # convert to km for readability
        
        # Classify error
        if magnitude < 10:  # < 10 km
            category = "GOOD"
        elif magnitude < 100:  # < 100 km
            category = "WARN"
        else:
            category = "BAD"
            
        return {
            'magnitude_km': magnitude,
            'dx_mm': dx,
            'dy_mm': dy,
            'dz_mm': dz,
            'category': category,
            'details': f'{magnitude:.1f} km ({category})'
        }
        
    def print_summary(self):
        """Print a summary of cached satellite data"""
        with self.lock:
            print(f"\n{'Satellite Data Summary':=^100}")
            print(f"Update Time: {self.last_update}")
            print(f"Messages processed: {self.message_count}, Errors: {self.error_count}")
            print(f"Total satellites: {len(self.satellites)}")
            
            visible = sum(1 for s in self.satellites.values() if s.get('el', 0) > 0)
            with_ecef = sum(1 for s in self.satellites.values() if s.get('x') is not None)
            print(f"Visible (El > 0): {visible}")
            print(f"With ECEF data: {with_ecef}")
            
            print(f"\n{'SAT':<6} {'AZ':<8} {'EL':<8} {'X(Mm)':<12} {'Y(Mm)':<12} {'Z(Mm)':<12} {'e':<10} {'M':<10}")
            print("-" * 100)
            
            for sat_id in sorted(self.satellites.keys()):
                sat = self.satellites[sat_id]
                az_str = f"{sat['az']:.1f}°" if sat.get('az') is not None else "---"
                el_str = f"{sat['el']:.1f}°" if sat.get('el') is not None else "---"
                x_str = f"{sat['x']:.3f}" if sat.get('x') is not None else "N/A"
                y_str = f"{sat['y']:.3f}" if sat.get('y') is not None else "N/A"
                z_str = f"{sat['z']:.3f}" if sat.get('z') is not None else "N/A"
                e_str = f"{sat['e']:.6f}" if sat.get('e') is not None else "N/A"
                m_str = f"{sat['M']:.4f}" if sat.get('M') is not None else "N/A"
                
                print(f"{sat_id:<6} {az_str:<8} {el_str:<8} {x_str:<12} {y_str:<12} {z_str:<12} {e_str:<10} {m_str:<10}")
                
            print("=" * 100)


def main():
    """Test the enhanced cache"""
    cache = RTKLibSatelliteCacheV2(host='127.0.0.1', port=2107)
    cache.start()
    
    try:
        for i in range(30):  # Run for 30 seconds
            time.sleep(1)
            if i % 5 == 0:
                cache.print_summary()
    except KeyboardInterrupt:
        print("\nShutting down...")
    finally:
        cache.stop()


if __name__ == '__main__':
    main()
