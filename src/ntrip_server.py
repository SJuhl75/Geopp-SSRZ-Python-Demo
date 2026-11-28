#!/usr/bin/env python3
"""
Local NTRIP Server
Accepts client connections and streams RTCM3 SSR messages.

Suitable for:
- Local RTKLIB clients
- Development and testing
- Closed-network GNSS applications

Usage:
    server = NTRIPServer(host='localhost', port=2102)
    server.start()
    server.stream_message(rtcm_message_bytes)
"""

import socket
import sys
import threading
import time
from collections import deque
import logging

logging.basicConfig(level=logging.INFO, format='[NTRIP-SERVER] %(message)s')
logger = logging.getLogger(__name__)

class NMEAParser:
    """Parse NMEA sentences to extract rover position"""
    
    @staticmethod
    def parse_gprmc(sentence):
        """Parse GPRMC sentence
        Format: $GPRMC,hhmmss.ss,A,ddmm.mmmm,N/S,dddmm.mmmm,E/W,speed,course,ddmmyy,magvar,E/W*checksum
        Returns: (lat, lon) or (None, None) if invalid
        """
        try:
            parts = sentence.replace('$', '').replace('*', ',').split(',')
            if len(parts) < 10 or parts[0] != 'GPRMC':
                return None, None, None
            
            status = parts[2]  # A=Active, V=Void
            if status != 'A':
                return None, None, None
            
            lat_str = parts[3]
            lat_ns = parts[4]
            lon_str = parts[5]
            lon_ew = parts[6]
            
            if not lat_str or not lon_str:
                return None, None, None
            
            # Parse latitude: DDMM.MMMM
            lat_deg = int(lat_str[:2])
            lat_min = float(lat_str[2:])
            lat = lat_deg + lat_min / 60.0
            if lat_ns == 'S':
                lat = -lat
            
            # Parse longitude: DDDMM.MMMM
            lon_deg = int(lon_str[:3])
            lon_min = float(lon_str[3:])
            lon = lon_deg + lon_min / 60.0
            if lon_ew == 'W':
                lon = -lon
            
            return lat, lon, None
        except (ValueError, IndexError):
            return None, None, None
    
    @staticmethod
    def parse_gpgga(sentence):
        """Parse GPGGA sentence
        Format: $GPGGA,hhmmss.ss,ddmm.mmmm,N/S,dddmm.mmmm,E/W,fixqual,numsats,hdop,alt,M,geoidheight,M*checksum
        Returns: (lat, lon, alt) or (None, None, None) if invalid
        """
        try:
            parts = sentence.replace('$', '').replace('*', ',').split(',')
            if len(parts) < 10 or parts[0] != 'GPGGA':
                return None, None, None
            
            lat_str = parts[2]
            lat_ns = parts[3]
            lon_str = parts[4]
            lon_ew = parts[5]
            fix_quality = int(parts[6]) if parts[6] else 0
            alt_str = parts[9]
            
            if not lat_str or not lon_str or fix_quality == 0:
                return None, None, None
            
            # Parse latitude: DDMM.MMMM
            lat_deg = int(lat_str[:2])
            lat_min = float(lat_str[2:])
            lat = lat_deg + lat_min / 60.0
            if lat_ns == 'S':
                lat = -lat
            
            # Parse longitude: DDDMM.MMMM
            lon_deg = int(lon_str[:3])
            lon_min = float(lon_str[3:])
            lon = lon_deg + lon_min / 60.0
            if lon_ew == 'W':
                lon = -lon
            
            # Parse altitude
            alt = float(alt_str) if alt_str else None
            
            return lat, lon, alt
        except (ValueError, IndexError):
            return None, None, None

class NTRIPServer:
    """HTTP-based NTRIP server for streaming RTCM corrections"""
    
    def __init__(self, host='localhost', port=2102, max_clients=10):
        """
        Initialize NTRIP server
        
        Args:
            host: Bind address (localhost for local only)
            port: TCP port to listen on
            max_clients: Maximum concurrent client connections
        """
        self.host = host
        self.port = port
        self.max_clients = max_clients
        self.server_socket = None
        self.running = False
        self.clients = []
        self.client_lock = threading.Lock()
        
        # Message queue for broadcasting
        self.message_queue = deque(maxlen=1000)
        self.queue_lock = threading.Lock()
        
        # Rover position from client NMEA messages
        self.rover_position = None  # Will store (lat, lon, alt)
        self.rover_position_lock = threading.Lock()
        self.rover_position_updated = False
        self.last_rover_update_time = 0
        
        # Server info
        self.server_name = "SSRZ-RTCM-Server/1.0"
        self.start_time = time.time()
    
    def get_rover_position(self):
        """Get current rover position from last client NMEA message
        Returns: (lat, lon, alt) or (None, None, None) if not available
        """
        with self.rover_position_lock:
            if self.rover_position:
                return self.rover_position
            return None, None, None
    
    def set_rover_position_updated(self, updated=False):
        """Mark rover position as processed (or reset)"""
        with self.rover_position_lock:
            self.rover_position_updated = updated
    
    def start(self):
        """Start the NTRIP server"""
        if self.running:
            logger.warning("Server already running")
            return False
        
        try:
            self.server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.server_socket.bind((self.host, self.port))
            self.server_socket.listen(self.max_clients)
            
            self.running = True
            logger.info(f"Starting NTRIP server on {self.host}:{self.port}")
            
            # Start accept thread
            self.accept_thread = threading.Thread(target=self._accept_clients, daemon=True)
            self.accept_thread.start()
            
            # Start heartbeat thread
            self.heartbeat_thread = threading.Thread(target=self._send_heartbeat, daemon=True)
            self.heartbeat_thread.start()
            
            return True
        
        except Exception as e:
            logger.error(f"Failed to start server: {e}")
            self.running = False
            return False
    
    def stop(self):
        """Stop the NTRIP server"""
        logger.info("Stopping NTRIP server")
        self.running = False
        
        # Close all client connections
        with self.client_lock:
            for client_sock, client_addr in self.clients:
                try:
                    client_sock.close()
                except:
                    pass
            self.clients.clear()
        
        # Close server socket
        if self.server_socket:
            try:
                self.server_socket.close()
            except:
                pass
            self.server_socket = None
    
    def _accept_clients(self):
        """Accept client connections (runs in background thread)"""
        while self.running:
            try:
                client_sock, client_addr = self.server_socket.accept()
                
                if len(self.clients) >= self.max_clients:
                    logger.warning(f"Max clients reached, rejecting {client_addr}")
                    client_sock.close()
                    continue
                
                logger.info(f"Client connected: {client_addr}")
                
                with self.client_lock:
                    self.clients.append((client_sock, client_addr))
                
                # Handle client in separate thread
                client_thread = threading.Thread(
                    target=self._handle_client,
                    args=(client_sock, client_addr),
                    daemon=True
                )
                client_thread.start()
            
            except Exception as e:
                if self.running:
                    logger.error(f"Accept error: {e}")
    
    def _handle_client(self, client_sock, client_addr):
        """Handle individual client connection"""
        try:
            # Receive HTTP request
            request = b""
            client_sock.settimeout(5.0)
            logger.info(f"[DEBUG] Waiting for HTTP request from {client_addr}")
            
            while b"\r\n\r\n" not in request:
                chunk = client_sock.recv(1024)
                if not chunk:
                    logger.info(f"Client {client_addr} closed connection during handshake")
                    return
                request += chunk
                logger.info(f"[DEBUG] Received {len(chunk)} bytes from {client_addr}, total: {len(request)} bytes")
            
            # Parse HTTP request
            request_str = request.decode('utf-8', errors='ignore')
            request_lines = request_str.split('\r\n')
            request_line = request_lines[0]
            
            logger.info(f"[DEBUG] Request from {client_addr}: {request_line}")
            for header_line in request_lines[1:5]:
                if header_line:
                    logger.info(f"[DEBUG] Header: {header_line[:80]}")
            
            # Extract mountpoint
            parts = request_line.split()
            if len(parts) < 2:
                logger.error(f"[DEBUG] Invalid request format from {client_addr}")
                self._send_error(client_sock, 400, "Bad Request")
                return
            
            path = parts[1]
            mountpoint = path.lstrip('/')
            logger.info(f"[DEBUG] Mountpoint requested: '{mountpoint}'")
            
            # Simple authentication check
            auth_header = None
            for line in request_lines[1:]:
                if line.startswith('Authorization:'):
                    auth_header = line
                    break
            
            # For now, accept all connections (no auth required)
            # Can be extended to check credentials
            
            # Send HTTP response (Sourcetable or data stream)
            if mountpoint == "":
                logger.info(f"[DEBUG] Sending sourcetable to {client_addr}")
                self._send_sourcetable(client_sock)
            elif mountpoint == "SSRZ-SSR":
                logger.info(f"[DEBUG] Starting stream corrections for {client_addr}")
                self._stream_corrections(client_sock, client_addr)
            else:
                logger.info(f"[DEBUG] Mountpoint '{mountpoint}' not found, sending 404")
                self._send_error(client_sock, 404, "Mountpoint not found")
        
        except socket.timeout:
            logger.info(f"Client {client_addr} timeout during handshake")
        except Exception as e:
            logger.error(f"Client error {client_addr}: {type(e).__name__}: {e}")
        finally:
            try:
                client_sock.close()
            except:
                pass
            
            # Remove from client list
            with self.client_lock:
                self.clients = [(s, a) for s, a in self.clients if a != client_addr]
            
            logger.info(f"Client disconnected: {client_addr}")
    
    def _send_error(self, client_sock, code, message):
        """Send HTTP error response"""
        response = f"HTTP/1.0 {code} {message}\r\n\r\n"
        try:
            client_sock.sendall(response.encode())
        except:
            pass
    
    def _send_sourcetable(self, client_sock):
        """Send NTRIP SOURCETABLE"""
        sourcetable = """SOURCETABLE 200 OK
STR;ID;FORMAT;FORMAT-DETAILS;CARRIER;NAV-SYSTEM;NETWORK;COUNTRY;LATITUDE;LONGITUDE;FALLBACK;RATE;SETUP;STREAM-URL;STR-LATITUDE;STR-LONGITUDE;STR-RANGE;SEND-NMEA;SEND-RTCM3;AUDIO-URL;MISC;OWNED-BY;OPERATOR
STR;SSRZ-SSR;RTCM3;2.3;None;GPS+GLONASS+Galileo+BeiDou+QZSS;SSRZ;DE;52.0;10.0;;1;none;ntrip://localhost:2102/SSRZ-SSR;52.0;10.0;0;0;1;;;Geo++;SSRZ
ENDTABLE
"""
        try:
            client_sock.sendall(sourcetable.encode())
        except:
            pass
    
    def _stream_corrections(self, client_sock, client_addr):
        """Stream RTCM corrections to client"""
        logger.info(f"Streaming corrections to {client_addr}")
        
        # Send NTRIP response header (ICY 200 OK is the NTRIP protocol response)
        # NOT HTTP/1.0 200 OK - that confuses NTRIP clients like RTKLIB
        response = "ICY 200 OK\r\n"
        try:
            client_sock.sendall(response.encode())
            logger.info(f"[DEBUG] Sent NTRIP 'ICY 200 OK' response to {client_addr}")
        except Exception as e:
            logger.error(f"[DEBUG] Failed to send NTRIP response to {client_addr}: {e}")
            return
        
        # Set socket to blocking mode with timeout for reliability
        client_sock.settimeout(5.0)
        
        # Stream messages from queue
        msg_count = 0
        client_buffer = b''
        last_activity = time.time()
        idle_timeout = 60.0  # Disconnect if idle for 60 seconds
        last_log_time = time.time()
        
        logger.info(f"[DEBUG] Starting message stream to {client_addr}, waiting for messages from queue")
        
        while self.running:
            try:
                # Try to receive data from client (e.g., rover position in NMEA format)
                try:
                    client_data = client_sock.recv(4096)
                    if client_data:
                        last_activity = time.time()
                        client_buffer += client_data
                        logger.info(f"[DEBUG] Received {len(client_data)} bytes from client {client_addr}")
                        
                        # Try to parse NMEA sentences from client buffer
                        while b'\n' in client_buffer:
                            line_end = client_buffer.find(b'\n')
                            line = client_buffer[:line_end].rstrip(b'\r\n')
                            client_buffer = client_buffer[line_end+1:]
                            
                            if line.startswith(b'$'):
                                try:
                                    nmea_str = line.decode('utf-8', errors='ignore')
                                    logger.info(f"[CLIENT] Received from {client_addr}: {nmea_str[:60]}")
                                    
                                    if nmea_str.startswith('$GPRMC'):
                                        lat, lon, _ = NMEAParser.parse_gprmc(nmea_str)
                                        if lat is not None and lon is not None:
                                            with self.rover_position_lock:
                                                if self.rover_position:
                                                    old_alt = self.rover_position[2]
                                                    self.rover_position = (lat, lon, old_alt)
                                                else:
                                                    self.rover_position = (lat, lon, 0.0)
                                                self.rover_position_updated = True
                                            logger.info(f"[ROVER-POS] Updated from GPRMC: {lat:.6f}°N, {lon:.6f}°E")
                                    
                                    elif nmea_str.startswith('$GPGGA'):
                                        lat, lon, alt = NMEAParser.parse_gpgga(nmea_str)
                                        if lat is not None and lon is not None and alt is not None:
                                            with self.rover_position_lock:
                                                self.rover_position = (lat, lon, alt)
                                                self.rover_position_updated = True
                                            logger.info(f"[ROVER-POS] Updated from GPGGA: {lat:.6f}°N, {lon:.6f}°E, {alt:.2f}m")
                                
                                except Exception as e:
                                    logger.error(f"Failed to parse NMEA from {client_addr}: {e}")
                except socket.timeout:
                    # Timeout is expected when no client data available - normal for streaming
                    pass
                
                # Send all messages currently in queue
                messages_sent_this_cycle = 0
                with self.queue_lock:
                    if self.message_queue:  # Only log if we have messages to send
                        current_time = time.time()
                        if current_time - last_log_time > 5.0:  # Log every 5 seconds
                            logger.debug(f"[DEBUG] Queue has {len(self.message_queue)} messages for {client_addr}")
                            last_log_time = current_time
                        
                        while self.message_queue:
                            msg_type, msg_data = self.message_queue.popleft()
                            
                            try:
                                client_sock.sendall(msg_data)
                                msg_count += 1
                                messages_sent_this_cycle += 1
                                last_activity = time.time()
                            except (socket.timeout, BrokenPipeError, ConnectionResetError) as e:
                                # Client disconnected
                                logger.info(f"[DEBUG] Client {client_addr} disconnected while sending: {type(e).__name__}")
                                raise
                
                if messages_sent_this_cycle > 0:
                    logger.debug(f"[DEBUG] Sent {messages_sent_this_cycle} message(s) to {client_addr} (total: {msg_count})")
                
                # Check for idle timeout
                idle_time = time.time() - last_activity
                if idle_time > idle_timeout:
                    logger.info(f"[DEBUG] Client {client_addr} idle for {idle_time:.1f}s, disconnecting")
                    break
                
                # Small sleep to avoid busy-waiting
                time.sleep(0.01)
            
            except (socket.timeout, socket.error, BrokenPipeError, ConnectionResetError):
                logger.info(f"Client {client_addr} disconnected after {msg_count} messages")
                break
            except Exception as e:
                logger.error(f"Stream error for {client_addr}: {type(e).__name__}: {e}")
                break
    
    def stream_message(self, msg_type, msg_data):
        """
        Queue a message for streaming to all connected clients
        
        Args:
            msg_type: RTCM message type (e.g., 1057 for GPS Orbit)
            msg_data: Raw RTCM3 message bytes
        """
        with self.queue_lock:
            self.message_queue.append((msg_type, msg_data))
    
    def get_client_count(self):
        """Get current number of connected clients"""
        with self.client_lock:
            return len(self.clients)
    
    def get_uptime(self):
        """Get server uptime in seconds"""
        return time.time() - self.start_time
    
    def get_stats(self):
        """Get server statistics"""
        return {
            'running': self.running,
            'clients': self.get_client_count(),
            'uptime_seconds': self.get_uptime(),
            'queue_size': len(self.message_queue),
            'host': f"{self.host}:{self.port}"
        }
    
    def _send_heartbeat(self):
        """Send periodic heartbeat messages to indicate server is alive"""
        while self.running:
            try:
                time.sleep(5)  # Send heartbeat every 5 seconds
                if self.running and self.get_client_count() > 0:
                    # Send a minimal beacon message
                    # Format: RTCM preamble (0xD3) + minimal valid structure
                    beacon = b'\xd3\x00\x01\xff'  # Preamble + length=1 + payload=0xFF
                    self.stream_message(0, beacon)
                    logger.debug(f"Heartbeat sent. Queue size: {len(self.message_queue)}")
            except Exception as e:
                logger.error(f"Heartbeat error: {e}")


if __name__ == '__main__':
    # Test server
    server = NTRIPServer(host='localhost', port=2102)
    
    if server.start():
        print("Server started. Press Ctrl+C to stop.")
        
        # Stream test messages
        try:
            while True:
                # Stream a test message every second
                test_msg = b'\xd3\x00\x13' + b'test_message_content' + b'\x00\x00\x00'
                server.stream_message(1057, test_msg)
                
                stats = server.get_stats()
                print(f"Server stats: {stats}")
                
                time.sleep(1)
        
        except KeyboardInterrupt:
            print("\nShutting down...")
            server.stop()
    else:
        print("Failed to start server")
