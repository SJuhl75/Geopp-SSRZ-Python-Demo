#!/usr/bin/env python3
"""
VRS NTRIP Server - Decoupled Architecture

Broadcasts Virtual Reference Station observations as RTCM3 messages.
Uses observation cache for decoupled generation/transmission.

Streams:
- /VRS - Virtual Reference Station observations (queried from cache)

Architecture:
- Generator thread: Updates observation cache (fresh observations replace old)
- Server thread: On-demand queries cache, generates RTCM messages, streams to clients
- This decouples generation frequency from transmission frequency
- Observations are always fresh (not queued up becoming stale)

Configuration:
- Host: localhost (or configurable)
- Port: 2102 (configurable)
- VRS Position: Configurable (default: Mannheim centroid)
- Mountpoint: /VRS

Usage:
    from vrs_ntrip_server import VRSNTRIPServer
    
    server = VRSNTRIPServer(
        host='localhost',
        port=2102,
        vrs_lat=49.0589,
        vrs_lon=8.791,
        vrs_height=253.8
    )
    server.start()
"""

import socket
import threading
import time
import logging
import sys
import os
from datetime import datetime, timezone
from typing import Optional, List

# Import observation cache and RTCM synthesizer
from vrs_observation_cache import get_observation_cache
from vrs_observations import VRSObservationSynthesizer

logging.basicConfig(
    level=logging.INFO,
    format='[VRS-NTRIP] %(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class VRSNTRIPServer:
    """
    Virtual Reference Station NTRIP Server - Decoupled Architecture
    
    Instead of buffering observation messages, this server:
    1. Queries the observation cache on-demand (every 100-200ms)
    2. Synthesizes fresh RTCM messages from current cache state
    3. Streams to clients immediately (no queueing)
    
    This ensures observations are always fresh, never sit in queues becoming stale.
    """
    
    # NTRIP server defaults
    DEFAULT_HOST = 'localhost'
    DEFAULT_PORT = 2102
    DEFAULT_MOUNTPOINT = '/VRS'
    DEFAULT_USER = 'vrs'
    DEFAULT_PASSWORD = 'vrs'
    
    # Query interval: how often to pull observations from cache and send to clients
    # 100ms = 10 Hz transmission rate (typical for VRS systems)
    OBSERVATION_QUERY_INTERVAL = 0.1  # seconds
    
    def __init__(
        self,
        host: str = DEFAULT_HOST,
        port: int = DEFAULT_PORT,
        vrs_lat: float = 49.0589,
        vrs_lon: float = 8.791,
        vrs_height: float = 253.8,
        mountpoint: str = DEFAULT_MOUNTPOINT,
        username: str = DEFAULT_USER,
        password: str = DEFAULT_PASSWORD,
        max_clients: int = 10,
        shared_cache=None
    ):
        """
        Initialize VRS NTRIP Server.
        
        Args:
            host: Server hostname/IP
            port: Server port (2102)
            vrs_lat: VRS latitude (degrees)
            vrs_lon: VRS longitude (degrees)
            vrs_height: VRS height (meters)
            mountpoint: NTRIP mountpoint (e.g., /VRS)
            username: NTRIP username
            password: NTRIP password
            max_clients: Maximum concurrent clients
            shared_cache: Optional shared RTKLibSatelliteCacheV2 instance (avoids duplicate cache creation)
        """
        self.host = host
        self.port = port
        self.vrs_lat = vrs_lat
        self.vrs_lon = vrs_lon
        self.vrs_height = vrs_height
        self.mountpoint = mountpoint
        self.username = username
        self.password = password
        self.max_clients = max_clients
        
        self.socket = None
        self.is_running = False
        self.client_lock = threading.Lock()
        self.clients: List[socket.socket] = []
        
        # Initialize observation synthesizer for on-demand RTCM generation
        # Pass shared_cache to avoid duplicate cache creation (CRITICAL FIX)
        self.synthesizer = VRSObservationSynthesizer(
            vrs_lat, vrs_lon, vrs_height,
            shared_cache=shared_cache
        )
        
        # Statistics
        self.messages_sent = 0
        self.query_count = 0
        self.clients_connected = 0
        self.clients_disconnected = 0

    def set_synthesizer(self, synthesizer):
        """Set the shared VRSObservationSynthesizer instance.
        Use this to ensure consistent message-type selection (e.g., MT1004).
        """
        self.synthesizer = synthesizer
    
    def broadcast_message(self, msg_type, raw_data):
        """
        Broadcast an RTCM message to all connected clients.
        
        Args:
            msg_type: RTCM message type (e.g., 1019, 1020)
            raw_data: Raw RTCM message bytes
        """
        if not isinstance(raw_data, bytes):
            return False
        
        sent_count = 0
        with self.client_lock:
            dead_clients = []
            for idx, client_socket in enumerate(self.clients):
                try:
                    client_socket.sendall(raw_data)
                    sent_count += 1
                except (socket.error, BrokenPipeError):
                    dead_clients.append(idx)
            
            # Remove dead clients
            for idx in reversed(dead_clients):
                try:
                    self.clients[idx].close()
                except:
                    pass
                del self.clients[idx]
        
        return sent_count > 0
        
    def start(self):
        """Start the NTRIP server."""
        if self.is_running:
            logger.warning("Server already running")
            return
        
        try:
            self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.socket.bind((self.host, self.port))
            self.socket.listen(self.max_clients)
            
            self.is_running = True
            
            logger.info(f"VRS NTRIP Server starting on {self.host}:{self.port}")
            logger.info(f"Mountpoint: {self.mountpoint}")
            logger.info(f"VRS Position: {self.vrs_lat:.6f}°, {self.vrs_lon:.6f}°, {self.vrs_height:.1f}m")
            
            # Start accept thread
            accept_thread = threading.Thread(target=self._accept_clients, daemon=True)
            accept_thread.start()
            
            # Start cleanup thread (periodically removes dead sockets)
            cleanup_thread = threading.Thread(target=self._cleanup_dead_sockets, daemon=True)
            cleanup_thread.start()
            
            # Start stats printer thread (prints RX-Line every 10 seconds)
            stats_thread = threading.Thread(target=self._print_stats_loop, daemon=True)
            stats_thread.start()
            
        except Exception as e:
            logger.error(f"Failed to start server: {e}")
            self.is_running = False
            raise
    
    def stop(self):
        """Stop the NTRIP server."""
        if not self.is_running:
            return
        
        self.is_running = False
        
        # Close all clients
        with self.client_lock:
            for client in self.clients:
                try:
                    client.close()
                except:
                    pass
            self.clients.clear()
        
        # Close server socket
        if self.socket:
            try:
                self.socket.close()
            except:
                pass
        
        logger.info("VRS NTRIP Server stopped")
    
    def _accept_clients(self):
        """Accept incoming client connections."""
        logger.info("Accepting client connections")
        
        while self.is_running:
            try:
                client_socket, client_address = self.socket.accept()
                
                if not self.is_running:
                    client_socket.close()
                    break
                
                # CRITICAL FIX: Check max_clients BEFORE spawning handler thread
                # This prevents race condition where threads are created but then rejected
                with self.client_lock:
                    if len(self.clients) >= self.max_clients:
                        logger.warning(f"Max clients ({self.max_clients}) reached, rejecting {client_address}")
                        client_socket.close()
                        continue
                
                # Handle client in separate thread
                client_thread = threading.Thread(
                    target=self._handle_client,
                    args=(client_socket, client_address),
                    daemon=True
                )
                client_thread.start()
                
            except socket.timeout:
                continue
            except Exception as e:
                if self.is_running:
                    logger.error(f"Error accepting connection: {e}")
    
    def _print_stats_loop(self):
        """Print RX-Line statistics every 10 seconds."""
        # Disabled - stats now shown on main RX-Line output
        while self.is_running:
            time.sleep(10)
    
    def _cleanup_dead_sockets(self):
        """Periodically remove dead/closed sockets from client list (every 5 seconds)."""
        while self.is_running:
            try:
                time.sleep(5)
                
                # Remove sockets that are no longer connected
                with self.client_lock:
                    dead_sockets = []
                    for client in self.clients:
                        try:
                            # Test if socket is alive by checking if it's still valid
                            # Send empty data (non-blocking check)
                            client.setblocking(False)
                            try:
                                client.send(b'')
                                client.setblocking(True)
                            except BlockingIOError:
                                # Socket still alive, just would block
                                client.setblocking(True)
                            except (BrokenPipeError, ConnectionResetError, socket.error):
                                # Socket is dead
                                dead_sockets.append(client)
                        except:
                            dead_sockets.append(client)
                    
                    # Remove dead sockets
                    for dead_socket in dead_sockets:
                        try:
                            self.clients.remove(dead_socket)
                            self.clients_disconnected += 1
                            try:
                                dead_socket.close()
                            except:
                                pass
                            logger.info(f"Cleaned up dead socket (active clients: {len(self.clients)})")
                        except ValueError:
                            pass  # Already removed
                    
            except Exception as e:
                logger.error(f"Error in socket cleanup: {e}")
    
    def _handle_client(self, client_socket: socket.socket, client_address):
        """
        Handle a single client connection.
        
        NTRIP protocol:
        1. Client connects
        2. Client sends: GET /mountpoint HTTP/1.0\r\nAuthorization: Basic ...\r\n\r\n
        3. Server responds: HTTP/1.1 200 OK\r\n\r\n
        4. Server streams RTCM3 data
        """
        client_id = f"{client_address[0]}:{client_address[1]}"
        
        try:
            # Set socket timeout
            client_socket.settimeout(10.0)
            
            # Read NTRIP request
            request = b''
            while b'\r\n\r\n' not in request:
                chunk = client_socket.recv(1024)
                if not chunk:
                    logger.warning(f"Client {client_id}: Connection closed before request")
                    return
                request += chunk
            
            # Parse request
            request_str = request.decode('ascii', errors='ignore')
            logger.debug(f"Client {client_id} request:\n{request_str[:200]}")
            
            # Verify mountpoint
            if self.mountpoint not in request_str:
                logger.warning(f"Client {client_id}: Invalid mountpoint (requested: {request_str.split()[1]})")
                client_socket.close()
                return
            
            # Send NTRIP response (using Shoutcast protocol for RTKLIB compatibility)
            response = (
                "ICY 200 OK\r\n"
                "Server: VRS-NTRIP/1.0\r\n"
                "Content-Type: application/octet-stream\r\n"
                "Cache-Control: no-store, no-cache, must-revalidate\r\n"
                "Pragma: no-cache\r\n"
                "Connection: close\r\n"
                "\r\n"
            )
            client_socket.sendall(response.encode('ascii'))
            
            # CRITICAL: Send MT1005 (reference station position) as FIRST message
            # This tells RTKLIB where the VRS base station is located
            # Without this, RTKLIB assumes position (0,0,0) and computes wrong satellite geometry
            try:
                mt1005 = self.synthesizer.synthesize_reference_station_position()
                if mt1005:
                    sent_bytes = client_socket.sendall(mt1005)
                    print(f"[VRS-SERVER] MT1005: Sent {len(mt1005)} bytes to {client_id}", flush=True)
                    print(f"[VRS-SERVER] MT1005: Position = ({self.vrs_lat:.6f}°, {self.vrs_lon:.6f}°, {self.vrs_height:.1f}m)", flush=True)
                    logger.info(f"Client {client_id}: Sent MT1005 ({len(mt1005)} bytes)")
                    # Give RTKLIB time to process MT1005 before observations arrive
                    import time
                    time.sleep(0.5)
                else:
                    print(f"[VRS-SERVER] WARNING: MT1005 synthesis returned None", flush=True)
            except Exception as e:
                logger.error(f"Failed to send MT1005: {e}")
                print(f"[VRS-SERVER] ERROR sending MT1005: {e}", flush=True)
                import traceback
                traceback.print_exc()
            
            # Add to client list (max_clients check already done in _accept_clients)
            with self.client_lock:
                self.clients.append(client_socket)
                self.clients_connected += 1
            
            logger.info(f"Client {client_id} connected (total: {len(self.clients)})")
            
            # Stream fresh observations to client on-demand
            # Query cache periodically and send updated RTCM messages
            client_socket.settimeout(None)  # Blocking mode
            last_query_time = time.time()
            
            while self.is_running:
                try:
                    # Check if it's time to query cache (100ms interval)
                    current_time = time.time()
                    if current_time - last_query_time >= self.OBSERVATION_QUERY_INTERVAL:
                        last_query_time = current_time
                        
                        # Query observation cache for fresh data
                        cache = get_observation_cache()
                        obs_data = cache.get_all_observations_merged()
                        
                        if obs_data:
                            # Use GPS time from observations (synchronized with generator)
                            gps_week, gps_sow, merged_sats = obs_data
                            
                            # CRITICAL ARCHITECTURE: Use pre-synthesized RTCM messages from cache
                            # Server relay pattern:
                            # 1. Generator computes fresh GPS time
                            # 2. Generator synthesizes RTCM messages (ONE synthesis per cycle)
                            # 3. Generator stores RTCM in cache with GPS time
                            # 4. Server reads pre-synthesized RTCM from cache (NO re-synthesis)
                            # 5. Server sends to client
                            # This eliminates duplicate synthesis calls with different times!
                            
                            # Fetch pre-synthesized RTCM messages from cache (NOT observations)
                            batch_messages = bytearray()
                            messages_sent_this_cycle = 0
                            
                            gps_rtcm = cache.get_rtcm_messages('GPS')
                            if gps_rtcm:
                                # Use cached MT1002 (or MT1001 if MT1002 not available)
                                for msg_type in ['mt1002', 'mt1001']:
                                    if msg_type in gps_rtcm:
                                        batch_messages.extend(gps_rtcm[msg_type])
                                        messages_sent_this_cycle += 1
                                        print(f"[VRS-SERVER-SEND] GPS {msg_type.upper()} from cache: gps_sow={gps_sow:.1f}s", flush=True)
                                        break  # Only send one message type per cycle
                            
                            # GLONASS RTCM (TEMPORARILY DISABLED for GPS-only testing)
                            disable_glonass = os.getenv('DISABLE_GLONASS', '').lower() in ('1', 'true', 'yes')
                            if not disable_glonass:
                                glonass_rtcm = cache.get_rtcm_messages('GLONASS')
                                if glonass_rtcm:
                                    # Use cached MT1012 (or MT1010 if MT1012 not available)
                                    for msg_type in ['mt1012', 'mt1010']:
                                        if msg_type in glonass_rtcm:
                                            batch_messages.extend(glonass_rtcm[msg_type])
                                            messages_sent_this_cycle += 1
                                            print(f"[VRS-SERVER-SEND] GLONASS {msg_type.upper()} from cache: gps_sow={gps_sow:.1f}s", flush=True)
                                            break  # Only send one message type per cycle
                            
                            # Send all batched messages in ONE TCP packet to ensure atomicity
                            if batch_messages:
                                try:
                                    client_socket.sendall(bytes(batch_messages))
                                    self.messages_sent += messages_sent_this_cycle
                                    print(f"[VRS-SERVER-CYCLE] Sent {messages_sent_this_cycle} messages ({len(batch_messages)} bytes) at gps_sow={gps_sow:.1f}s (from cache, NO re-synthesis)", flush=True)
                                except (OSError, socket.error) as e:
                                    # Socket error (closed, bad file descriptor, etc.)
                                    logger.debug(f"Client {client_id} socket error on batch send: {e}")
                                    break
                                except Exception as e:
                                    # Other exceptions (don't disconnect, just skip this message)
                                    logger.error(f"Unexpected error sending batch to {client_id}: {e}")
                            
                            self.query_count += 1

                        
                        # Brief sleep to avoid busy-waiting between queries
                        time.sleep(0.001)
                    else:
                        # Sleep until next query time
                        time.sleep(0.001)
                        
                except socket.error as e:
                    logger.info(f"Client {client_id} disconnected: {e}")
                    break
                except Exception as e:
                    logger.error(f"Client {client_id} error: {e}")
                    break
        
        except Exception as e:
            logger.error(f"Client {client_id} handler error: {e}")
        
        finally:
            # Remove from client list
            with self.client_lock:
                try:
                    self.clients.remove(client_socket)
                    self.clients_disconnected += 1
                except ValueError:
                    pass
            
            try:
                client_socket.close()
            except:
                pass
            
            logger.info(f"Client {client_id} disconnected (total: {len(self.clients)})")
    
    def get_statistics(self) -> dict:
        """
        Get server statistics.
        
        Returns:
            Dictionary with server stats
        """
        with self.client_lock:
            current_clients = len(self.clients)
        
        return {
            'running': self.is_running,
            'current_clients': current_clients,
            'total_connected': self.clients_connected,
            'total_disconnected': self.clients_disconnected,
            'messages_sent': self.messages_sent,
            'cache_queries': self.query_count,
            'vrs_position': {
                'lat': self.vrs_lat,
                'lon': self.vrs_lon,
                'height': self.vrs_height
            }
        }
    
    def print_status(self):
        """Print server status to console."""
        stats = self.get_statistics()
        print(f"\n=== VRS NTRIP Server Status (Decoupled Architecture) ===")
        print(f"Status: {'RUNNING' if stats['running'] else 'STOPPED'}")
        print(f"Mountpoint: {self.mountpoint}")
        print(f"Server: {self.host}:{self.port}")
        print(f"Current Clients: {stats['current_clients']}")
        print(f"Total Connected: {stats['total_connected']}")
        print(f"Total Disconnected: {stats['total_disconnected']}")
        print(f"Messages Sent: {stats['messages_sent']}")
        print(f"Cache Queries: {stats['cache_queries']}")
        print(f"VRS Position: {stats['vrs_position']['lat']:.6f}°, {stats['vrs_position']['lon']:.6f}°, {stats['vrs_position']['height']:.1f}m")
        print(f"========================================================\n")


if __name__ == '__main__':
    # Test the server
    from vrs_geometry import get_default_vrs_position
    
    # Get default VRS position
    vrs_lat, vrs_lon, vrs_height = get_default_vrs_position()
    
    # Create and start server
    server = VRSNTRIPServer(
        host='localhost',
        port=2102,
        vrs_lat=vrs_lat,
        vrs_lon=vrs_lon,
        vrs_height=vrs_height,
        mountpoint='/VRS'
    )
    
    try:
        server.start()
        
        # Simulate message streaming
        test_message = b'\xd3\x00\x10' + b'\x00' * 13  # Fake RTCM3 frame
        
        print("Server running. Press Ctrl+C to stop.")
        print("Connect with: rtkrcv -s -o config.conf (add ntripcli localhost:2102 /VRS to config)")
        
        while True:
            time.sleep(1)
            # Optionally stream test messages
            # server.stream_rtcm_message(test_message)
            server.print_status()
    
    except KeyboardInterrupt:
        print("\nShutting down...")
        server.stop()
