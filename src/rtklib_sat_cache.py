#!/usr/bin/env python3
"""
RTKLIB Satellite Cache Module
==============================

Read satellite stream data from RTKLIB TCP server, cache it, and provide
lookup APIs for verification of VRS input/output parameters.

Usage:
    cache = RTKLibSatelliteCache(host='127.0.0.1', port=2107)
    cache.start()
    
    # Later, access cached data:
    sat_data = cache.get_satellite('G02')
    all_sats = cache.get_all_satellites()
    
    cache.stop()

Features:
- Thread-safe caching of satellite data
- Azimuth/elevation and ECEF positions (when available)
- Lookup by satellite ID (e.g., 'G02', 'R01', 'E11')
- Timestamp tracking for freshness validation
- Per-satellite error calculation utilities
"""

import socket
import threading
import re
import time
from datetime import datetime
from collections import defaultdict
from typing import Dict, List, Optional, Tuple
import logging

# Setup logging
logging.basicConfig(level=logging.INFO, format='[%(levelname)s-CACHE] %(message)s')
logger = logging.getLogger(__name__)


class RTKLibSatelliteCache:
    """
    Cache satellite data from RTKLIB TCP stream with thread-safe access.
    
    Attributes:
        host (str): TCP server host
        port (int): TCP server port
        _cache (dict): Thread-safe cache of satellite data
        _socket (socket): TCP socket connection
        _reader_thread (Thread): Background reader thread
        _running (bool): Thread control flag
        _lock (threading.Lock): Cache access lock
        _last_update (datetime): Timestamp of last successful read
    """
    
    def __init__(self, host: str = '127.0.0.1', port: int = 2107):
        """
        Initialize satellite cache.
        
        Args:
            host: TCP server host (default: localhost)
            port: TCP server port (default: 2107)
        """
        self.host = host
        self.port = port
        
        # Cache storage
        self._cache = {
            'timestamp': None,
            'epoch': None,
            'satellites': {},  # sat_id -> {'az': float, 'el': float, 'vs': str, 'x': float, 'y': float, 'z': float}
            'message_count': 0,
            'last_message_type': None
        }
        
        # Thread management
        self._socket = None
        self._reader_thread = None
        self._running = False
        self._lock = threading.Lock()
        
        # Statistics
        self._last_update = None
        self._error_log = []
        
        logger.info(f"Initialized cache (will connect to {host}:{port})")
    
    def start(self) -> bool:
        """
        Connect to RTKLIB satellite stream and start background reader.
        
        Returns:
            bool: True if connection successful, False otherwise
        """
        import time as time_module
        
        if self._running:
            logger.warning("Cache already running")
            return False
        
        try:
            # Create socket
            logger.info(f"[CACHE-DETAIL] Creating socket...")
            self._socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self._socket.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            
            # Connect with timeout
            self._socket.settimeout(5)
            t0 = time_module.time()
            logger.info(f"[CACHE-DETAIL] Starting connect() to {self.host}:{self.port}...")
            self._socket.connect((self.host, self.port))
            t1 = time_module.time()
            logger.info(f"[CACHE-DETAIL] connect() succeeded in {t1-t0:.3f}s")
            
            # Set socket to non-blocking for recv with timeout
            self._socket.settimeout(1.0)  # Shorter timeout for recv
            logger.info(f"[CACHE-DETAIL] Starting background reader thread...")
            
            # Start reader thread
            self._running = True
            t2 = time_module.time()
            self._reader_thread = threading.Thread(target=self._reader_loop, daemon=True)
            self._reader_thread.start()
            logger.info(f"[CACHE-DETAIL] Reader thread started in {time_module.time()-t2:.3f}s")
            logger.info(f"✓ Connected to satellite stream at {self.host}:{self.port}")
            
            return True
        
        except socket.timeout as e:
            logger.error(f"[CACHE-DETAIL] Socket timeout during connect: {e}")
            self._running = False
            if self._socket:
                try:
                    self._socket.close()
                except:
                    pass
            return False
        except ConnectionRefusedError as e:
            logger.error(f"[CACHE-DETAIL] Connection refused (is RTKLIB running on {self.host}:{self.port}?): {e}")
            self._running = False
            if self._socket:
                try:
                    self._socket.close()
                except:
                    pass
            return False
        except Exception as e:
            logger.error(f"[CACHE-DETAIL] Failed to connect: {type(e).__name__}: {e}")
            self._running = False
            if self._socket:
                try:
                    self._socket.close()
                except:
                    pass
            return False
    
    def stop(self):
        """Stop background reader and close connection."""
        self._running = False
        if self._reader_thread:
            self._reader_thread.join(timeout=2)
        if self._socket:
            try:
                self._socket.close()
            except:
                pass
        logger.info("Cache stopped")
    
    def _reader_loop(self):
        """Background thread: read and parse satellite data."""
        buffer = ""
        
        while self._running:
            try:
                # Receive data with timeout
                data = self._socket.recv(4096)
                if not data:
                    logger.warning("Connection closed by server")
                    break
                
                buffer += data.decode('utf-8', errors='ignore')
                
                # Process complete lines
                while '\n' in buffer:
                    line, buffer = buffer.split('\n', 1)
                    line = line.strip()
                    if line:
                        self._process_line(line)
            
            except socket.timeout:
                # No data available, continue
                continue
            except Exception as e:
                logger.error(f"Reader error: {e}")
                break
        
        # Reconnection attempt
        if self._running:
            logger.warning("Connection lost, attempting to reconnect in 5s...")
            time.sleep(5)
            if self._running:
                self.start()
    
    def _process_line(self, line: str):
        """
        Parse a single line from satellite stream.
        
        Supports:
        - [SAT-DATA] YYYY/MM/DD HH:MM:SS.S | G01 Az=xxx El=yyy vs=OK | ...
        - [SAT-ECEF] YYYY/MM/DD HH:MM:SS.S | G01 X=xxx Y=yyy Z=zzz | ...
        """
        try:
            with self._lock:
                # Parse timestamp
                time_match = re.search(r'(\d{4}/\d{2}/\d{2} \d{2}:\d{2}:\d{2}\.\d+)', line)
                if not time_match:
                    return
                
                timestamp = time_match.group(1)
                
                # Detect message type
                if '[SAT-DATA]' in line:
                    self._parse_sat_data(line, timestamp)
                elif '[SAT-ECEF]' in line:
                    self._parse_sat_ecef(line, timestamp)
        
        except Exception as e:
            self._error_log.append((datetime.now(), str(e)))
            if len(self._error_log) > 100:
                self._error_log = self._error_log[-100:]
    
    def _parse_sat_data(self, line: str, timestamp: str):
        """Parse [SAT-DATA] message with azimuth/elevation."""
        # Update cache timestamp
        self._cache['timestamp'] = timestamp
        self._cache['epoch'] = datetime.strptime(timestamp, '%Y/%m/%d %H:%M:%S.%f')
        self._cache['last_message_type'] = 'SAT-DATA'
        self._cache['message_count'] += 1
        self._last_update = datetime.now()
        
        # Extract satellite data: G01 Az=342.2 El=85.6 vs=OK
        sat_pattern = r'(G\d{2}|R\d{2}|E\d{2}|C\d{2}|J\d{2}|I\d{2})\s+Az=([\d\.-]+)\s+El=([\d\.-]+)\s+vs=(\w+)'
        
        for match in re.finditer(sat_pattern, line):
            sat_id = match.group(1)
            az = float(match.group(2))
            el = float(match.group(3))
            vs = match.group(4)
            
            # Ensure satellite entry exists
            if sat_id not in self._cache['satellites']:
                self._cache['satellites'][sat_id] = {}
            
            # Update with new data
            self._cache['satellites'][sat_id].update({
                'az': az,
                'el': el,
                'vs': vs,
                'timestamp': timestamp
            })
    
    def _parse_sat_ecef(self, line: str, timestamp: str):
        """Parse [SAT-ECEF] message with ECEF positions."""
        # Update cache timestamp
        self._cache['timestamp'] = timestamp
        self._cache['epoch'] = datetime.strptime(timestamp, '%Y/%m/%d %H:%M:%S.%f')
        self._cache['last_message_type'] = 'SAT-ECEF'
        self._cache['message_count'] += 1
        self._last_update = datetime.now()
        
        # Extract satellite ECEF data: G01 X=16833000.0 Y=4103000.0 Z=20149000.0
        sat_pattern = r'(G\d{2}|R\d{2}|E\d{2}|C\d{2}|J\d{2}|I\d{2})\s+X=([\d\.-]+)\s+Y=([\d\.-]+)\s+Z=([\d\.-]+)'
        
        for match in re.finditer(sat_pattern, line):
            sat_id = match.group(1)
            x = float(match.group(2))
            y = float(match.group(3))
            z = float(match.group(4))
            
            # Ensure satellite entry exists
            if sat_id not in self._cache['satellites']:
                self._cache['satellites'][sat_id] = {}
            
            # Update with new data
            self._cache['satellites'][sat_id].update({
                'x': x,
                'y': y,
                'z': z,
                'timestamp': timestamp
            })
    
    # =========================================================================
    # Public Lookup APIs
    # =========================================================================
    
    def get_satellite(self, sat_id: str) -> Optional[Dict]:
        """
        Get cached data for a specific satellite.
        
        Args:
            sat_id: Satellite ID (e.g., 'G02', 'R01')
            
        Returns:
            Dict with az, el, vs, x, y, z fields, or None if not found
        """
        with self._lock:
            return self._cache['satellites'].get(sat_id.upper(), None)
    
    def get_all_satellites(self) -> Dict:
        """
        Get cached data for all satellites.
        
        Returns:
            Dict mapping sat_id -> satellite data
        """
        with self._lock:
            # Return a copy to avoid external modifications
            return dict(self._cache['satellites'])
    
    def get_timestamp(self) -> Optional[str]:
        """Get most recent cache timestamp."""
        with self._lock:
            return self._cache['timestamp']
    
    def get_epoch(self) -> Optional[datetime]:
        """Get most recent cache epoch as datetime."""
        with self._lock:
            return self._cache['epoch']
    
    def get_last_update(self) -> Optional[datetime]:
        """Get time of last successful cache update."""
        return self._last_update
    
    def get_visible_satellites(self) -> List[str]:
        """Get list of currently visible (vs=OK) satellites."""
        with self._lock:
            return [sat_id for sat_id, data in self._cache['satellites'].items() 
                    if data.get('vs') == 'OK']
    
    def get_satellite_count(self) -> int:
        """Get count of visible satellites."""
        with self._lock:
            return len([s for s in self._cache['satellites'].values() if s.get('vs') == 'OK'])
    
    def get_message_count(self) -> int:
        """Get total messages received."""
        with self._lock:
            return self._cache['message_count']
    
    def is_fresh(self, max_age_seconds: float = 5.0) -> bool:
        """
        Check if cache is fresh (updated recently).
        
        Args:
            max_age_seconds: Maximum age before considered stale
            
        Returns:
            bool: True if cache was updated within max_age_seconds
        """
        if not self._last_update:
            return False
        age = (datetime.now() - self._last_update).total_seconds()
        return age < max_age_seconds
    
    # =========================================================================
    # Comparison & Analysis APIs
    # =========================================================================
    
    def calculate_error(self, sat_id: str, expected_az: float, expected_el: float) -> Optional[Dict]:
        """
        Calculate error between cached and expected values.
        
        Args:
            sat_id: Satellite ID
            expected_az: Expected azimuth (degrees)
            expected_el: Expected elevation (degrees)
            
        Returns:
            Dict with error_az, error_el, magnitude fields, or None if satellite not found
        """
        data = self.get_satellite(sat_id)
        if not data or 'az' not in data or 'el' not in data:
            return None
        
        cached_az = data['az']
        cached_el = data['el']
        
        # Azimuth wrap-around correction
        error_az = cached_az - expected_az
        if error_az > 180:
            error_az -= 360
        elif error_az < -180:
            error_az += 360
        
        error_el = cached_el - expected_el
        
        magnitude = (error_az**2 + error_el**2)**0.5
        
        return {
            'sat_id': sat_id,
            'cached_az': cached_az,
            'cached_el': cached_el,
            'expected_az': expected_az,
            'expected_el': expected_el,
            'error_az': error_az,
            'error_el': error_el,
            'magnitude': magnitude
        }
    
    def get_ecef_position(self, sat_id: str) -> Optional[Tuple[float, float, float]]:
        """
        Get ECEF position of satellite.
        
        Args:
            sat_id: Satellite ID
            
        Returns:
            Tuple of (x, y, z) in meters, or None if not available
        """
        data = self.get_satellite(sat_id)
        if not data or 'x' not in data or 'y' not in data or 'z' not in data:
            return None
        return (data['x'], data['y'], data['z'])
    
    def print_summary(self):
        """Print formatted summary of cached satellite data."""
        with self._lock:
            timestamp = self._cache['timestamp']
            visible = len([s for s in self._cache['satellites'].values() if s.get('vs') == 'OK'])
            total = len(self._cache['satellites'])
            
            print(f"\n[CACHE-SUMMARY] Timestamp: {timestamp}")
            print(f"[CACHE-SUMMARY] Visible satellites: {visible}/{total}")
            print(f"[CACHE-SUMMARY] Total messages received: {self._cache['message_count']}")
            print(f"[CACHE-SUMMARY] Cache freshness: {self.is_fresh()}\n")
            
            # Print all satellites
            print(f"{'SAT':<5} {'Az (°)':<10} {'El (°)':<10} {'X (m)':<15} {'Y (m)':<15} {'Z (m)':<15} {'Status':<6}")
            print("-" * 80)
            
            for sat_id in sorted(self._cache['satellites'].keys()):
                data = self._cache['satellites'][sat_id]
                az = data.get('az', 'N/A')
                el = data.get('el', 'N/A')
                x = data.get('x', 'N/A')
                y = data.get('y', 'N/A')
                z = data.get('z', 'N/A')
                vs = data.get('vs', '?')
                
                # Format numbers
                az_str = f"{az:.1f}" if isinstance(az, float) else str(az)
                el_str = f"{el:.1f}" if isinstance(el, float) else str(el)
                x_str = f"{x:.0f}" if isinstance(x, float) else str(x)
                y_str = f"{y:.0f}" if isinstance(y, float) else str(y)
                z_str = f"{z:.0f}" if isinstance(z, float) else str(z)
                
                print(f"{sat_id:<5} {az_str:<10} {el_str:<10} {x_str:<15} {y_str:<15} {z_str:<15} {vs:<6}")


if __name__ == '__main__':
    # Demo usage
    cache = RTKLibSatelliteCache()
    if cache.start():
        print("\nCache started. Waiting for data...\n")
        
        try:
            # Wait for some data
            while not cache.get_visible_satellites():
                time.sleep(0.5)
            
            # Display summary
            for _ in range(5):
                cache.print_summary()
                time.sleep(2)
        
        except KeyboardInterrupt:
            print("\nShutting down...")
        finally:
            cache.stop()
    else:
        print("Failed to start cache - is RTKLIB running with -sat 2107?")
