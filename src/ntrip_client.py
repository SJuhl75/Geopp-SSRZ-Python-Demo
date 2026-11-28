"""
    ---------------------------------------------------------------------------
    Copyright (C) 2020 Francesco Darugna <fd@geopp.de>  Geo++ GmbH,
                       Jannes B. Wübbena <jw@geopp.de>  Geo++ GmbH.
    A list of all the historical SSRZ Python Demonstrator contributors in
    CREDITS.info
    ---------------------------------------------------------------------------

    This program is free software: you can redistribute it and/or modify
    it under the terms of the GNU Affero General Public License as published
    by the Free Software Foundation, either version 3 of the License, or
    (at your option) any later version.

    This program is distributed in the hope that it will be useful,
    but WITHOUT ANY WARRANTY; without even the implied warranty of
    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
    GNU Affero General Public License for more details.

    You should have received a copy of the GNU Affero General Public License
    along with this program.  If not, see <https://www.gnu.org/licenses/>.
    ***************************************************************************
    NTRIP Client for SSRZ Data Streaming
    
    Provides functionality to connect to NTRIP casters and stream SSRZ data.
    Supports URL format: ntrip://mountpoint@host:port
"""

import socket
import urllib.parse
import time
import threading


class NTRIPClient:
    """NTRIP client for streaming SSRZ data from an NTRIP caster."""
    
    def __init__(self, ntrip_url, timeout=30, max_buffer_size=1048576):
        """
        Initialize NTRIP client with a URL.
        
        :param ntrip_url: NTRIP URL in format ntrip://mountpoint@host:port
        :param timeout: Connection timeout in seconds
        :param max_buffer_size: Maximum buffer size for accumulating data
        """
        self.ntrip_url = ntrip_url
        self.timeout = timeout
        self.max_buffer_size = max_buffer_size
        self.socket = None
        self.connected = False
        self.data_buffer = b''
        self.lock = threading.Lock()
        self.disconnect_reason = None
        self.bytes_received = 0
        self.last_activity_time = None
        self._parse_url()
    
    def _parse_url(self):
        """Parse NTRIP URL and extract connection parameters."""
        if not self.ntrip_url.startswith('ntrip://'):
            raise ValueError(f"Invalid NTRIP URL format: {self.ntrip_url}")
        
        # Remove ntrip:// prefix
        url_part = self.ntrip_url[8:]
        
        # Parse format: mountpoint@host:port
        if '@' not in url_part:
            raise ValueError(f"Invalid NTRIP URL format (missing @): {self.ntrip_url}")
        
        mountpoint, host_port = url_part.split('@', 1)
        
        if ':' not in host_port:
            raise ValueError(f"Invalid NTRIP URL format (missing :port): {self.ntrip_url}")
        
        host, port_str = host_port.rsplit(':', 1)
        
        try:
            port = int(port_str)
        except ValueError:
            raise ValueError(f"Invalid port number: {port_str}")
        
        self.mountpoint = mountpoint
        self.host = host
        self.port = port
        
        print(f"[NTRIP] Parsed URL - Mountpoint: {self.mountpoint}, Host: {self.host}, Port: {self.port}")
    
    def connect(self):
        """Connect to the NTRIP caster and request data stream."""
        try:
            print(f"[NTRIP] Connecting to {self.host}:{self.port}...")
            self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.socket.settimeout(self.timeout)
            self.socket.connect((self.host, self.port))
            
            # Send NTRIP request
            request = f"GET /{self.mountpoint} HTTP/1.0\r\nUser-Agent: NTRIP SSRZClient/1.0\r\nAccept: */*\r\nConnection: close\r\n\r\n"
            print(f"[NTRIP] Sending request for mountpoint: {self.mountpoint}")
            self.socket.sendall(request.encode())
            
            # Read HTTP response header
            response = b''
            while b'\r\n\r\n' not in response:
                chunk = self.socket.recv(4096)
                if not chunk:
                    raise ConnectionError("Connection closed while receiving HTTP header")
                response += chunk
            
            # Parse HTTP response
            header, _ = response.split(b'\r\n\r\n', 1)
            header_str = header.decode('utf-8', errors='ignore')
            lines = header_str.split('\r\n')
            
            if not lines or '200' not in lines[0]:
                raise ConnectionError(f"NTRIP server error: {lines[0] if lines else 'No response'}")
            
            print(f"[NTRIP] Connected successfully, receiving data stream...")
            self.connected = True
            self.disconnect_reason = None
            self.bytes_received = 0
            self.last_activity_time = time.time()
            
            # Continue with remaining data from response
            if b'\r\n\r\n' in response:
                self.data_buffer = response.split(b'\r\n\r\n', 1)[1]
            
            return True
            
        except socket.timeout:
            self.disconnect_reason = "Connection timeout"
            raise ConnectionError(f"Timeout connecting to NTRIP caster at {self.host}:{self.port}")
        except Exception as e:
            self.disconnect_reason = f"Connection error: {str(e)}"
            raise ConnectionError(f"Failed to connect to NTRIP caster: {e}")
    
    def read_data(self, max_bytes=65536, timeout=5):
        """
        Read data from the NTRIP stream.
        
        :param max_bytes: Maximum bytes to read at once
        :param timeout: Read timeout in seconds
        :return: Bytes read from stream
        """
        if not self.connected:
            raise RuntimeError("Not connected to NTRIP caster")
        
        try:
            self.socket.settimeout(timeout)
            data = self.socket.recv(max_bytes)
            
            if not data:
                self.disconnect_reason = "Server closed connection"
                print("[NTRIP] Connection closed by server (graceful)")
                self.disconnect()
                return b''
            
            self.bytes_received += len(data)
            self.last_activity_time = time.time()
            return data
            
        except socket.timeout:
            # Timeout is normal when waiting for data
            return b''
        except Exception as e:
            self.disconnect_reason = f"Read error: {str(e)}"
            print(f"[NTRIP] Error reading from stream: {e}")
            self.disconnect()
            return b''
    
    def accumulate_data(self, data):
        """
        Accumulate data in buffer.
        
        :param data: Bytes to add to buffer
        """
        with self.lock:
            self.data_buffer += data
            if len(self.data_buffer) > self.max_buffer_size:
                # Keep only the most recent data
                self.data_buffer = self.data_buffer[-self.max_buffer_size:]
    
    def get_buffered_data(self):
        """
        Get all buffered data and clear buffer.
        
        :return: Accumulated data bytes
        """
        with self.lock:
            data = self.data_buffer
            self.data_buffer = b''
            return data
    
    def disconnect(self, reason=None):
        """Disconnect from NTRIP caster and report reason if available.
        
        :param reason: Optional disconnect reason to override auto-detected reason
        """
        if self.socket:
            try:
                self.socket.close()
            except:
                pass
        self.socket = None
        self.connected = False
        
        # Report disconnection with reason
        final_reason = reason or self.disconnect_reason
        if final_reason:
            print(f"[NTRIP] Disconnected from caster. Reason: {final_reason}")
            print(f"[NTRIP] Total bytes received before disconnect: {self.bytes_received / (1024*1024):.2f} MB")
        else:
            print("[NTRIP] Disconnected from caster (normal closure)")
    
    def __del__(self):
        """Cleanup on object deletion."""
        self.disconnect()


def stream_ntrip_data(ntrip_url, duration=None, callback=None):
    """
    Stream data from NTRIP caster for a specified duration.
    
    :param ntrip_url: NTRIP URL
    :param duration: Duration to stream in seconds (None for infinite)
    :param callback: Callback function to call with data chunks
    :return: Accumulated data bytes
    """
    client = NTRIPClient(ntrip_url)
    client.connect()
    
    accumulated_data = b''
    start_time = time.time()
    
    try:
        while True:
            if duration and (time.time() - start_time) > duration:
                print(f"[NTRIP] Streaming duration of {duration} seconds completed")
                break
            
            data = client.read_data(timeout=5)
            if data:
                accumulated_data += data
                if callback:
                    callback(data)
                print(f"[NTRIP] Received {len(data)} bytes (total: {len(accumulated_data)} bytes)")
            elif not client.connected:
                # Connection was closed
                break
            
    except KeyboardInterrupt:
        print("[NTRIP] Streaming interrupted by user")
    finally:
        client.disconnect()
    
    return accumulated_data
