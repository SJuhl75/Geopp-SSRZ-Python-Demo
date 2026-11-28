#!/usr/bin/env python3
"""
NTRIP Message Monitor - Real-time RTCM3 message analyzer

Connects to local NTRIP server and displays incoming RTCM3 messages
with type, size, and statistics.

Usage:
    python3 ntrip_message_monitor.py [--host localhost] [--port 2102] [--mountpoint SSRZ-SSR] [--count 100]
"""

import socket
import sys
import time
import argparse
from collections import defaultdict, deque

class RTCMMessageParser:
    """Parse RTCM3 message headers"""
    
    # Message type names
    MESSAGE_TYPES = {
        # GPS
        1057: 'GPS Orbit',
        1058: 'GPS Clock',
        1059: 'GPS Code Bias',
        1060: 'GPS Orbit+Clock',
        1061: 'GPS URA',
        1062: 'GPS HR-Clock',
        11: 'GPS Phase Bias',
        
        # GLONASS
        1063: 'GLONASS Orbit',
        1064: 'GLONASS Clock',
        1065: 'GLONASS Code Bias',
        1066: 'GLONASS Orbit+Clock',
        1067: 'GLONASS URA',
        1068: 'GLONASS HR-Clock',
        
        # Galileo
        1240: 'Galileo Orbit',
        1241: 'Galileo Clock',
        1242: 'Galileo Code Bias',
        1243: 'Galileo Orbit+Clock',
        1244: 'Galileo URA',
        1245: 'Galileo HR-Clock',
        12: 'Galileo Phase Bias',
        
        # QZSS
        1246: 'QZSS Orbit',
        1247: 'QZSS Clock',
        1248: 'QZSS Code Bias',
        1249: 'QZSS Orbit+Clock',
        1250: 'QZSS URA',
        1251: 'QZSS HR-Clock',
        
        # BeiDou
        1258: 'BeiDou Orbit',
        1259: 'BeiDou Clock',
        1260: 'BeiDou Code Bias',
        1261: 'BeiDou Orbit+Clock',
        1262: 'BeiDou URA',
        1263: 'BeiDou HR-Clock',
        14: 'BeiDou Phase Bias',
        
        # Tropospheric Slant Range (multi-constellation)
        1268: 'Tropospheric Slant Range',
        1269: 'Tropospheric Grid',
    }
    
    @staticmethod
    def parse_message(data):
        """
        Parse RTCM3 message header
        
        Returns:
            (msg_type, msg_len) or (None, None) if invalid
        """
        if len(data) < 3:
            return None, None
        
        # Check preamble
        if data[0] != 0xd3:
            return None, None
        
        # Extract length (bits 6-15: 6 bits reserved + 10 bits length)
        length = ((data[1] & 0x03) << 8) | data[2]
        
        # Extract message type (12 bits starting at bit 24)
        # Bit 24 = byte 3, bit 0
        # Byte 3 gives us bits 24-31 (8 bits)
        # Byte 4 bits 4-7 give us bits 32-35, but we only need 4 bits (32-35)
        if len(data) < 5:
            return None, None
        
        msg_type = (data[3] << 4) | ((data[4] >> 4) & 0x0F)
        msg_type = msg_type & 0xFFF  # Mask to 12 bits
        
        # Total message length: 1 (preamble) + 2 (length) + length + 3 (CRC)
        total_len = 1 + 2 + length + 3
        
        return msg_type, total_len
    
    @staticmethod
    def get_type_name(msg_type):
        """Get human-readable name for message type"""
        return RTCMMessageParser.MESSAGE_TYPES.get(msg_type, f'Unknown ({msg_type})')


class NTRIPMonitor:
    """Monitor NTRIP server messages"""
    
    def __init__(self, host='localhost', port=2102, mountpoint='SSRZ-SSR', timeout=10, 
                 rover_lat=None, rover_lon=None, rover_alt=100.0, send_nmea=False, nmea_interval=10):
        self.host = host
        self.port = port
        self.mountpoint = mountpoint
        self.timeout = timeout
        self.socket = None
        self.stats = defaultdict(int)
        self.message_queue = deque(maxlen=100)
        self.start_time = None
        
        # Rover position (for NMEA transmission)
        self.rover_lat = rover_lat or 52.3756  # Hannover, Germany (default)
        self.rover_lon = rover_lon or 9.7320
        self.rover_alt = rover_alt
        self.send_nmea = send_nmea
        self.nmea_interval = nmea_interval
        self.last_nmea_send = 0
        
        self.data_flags = {
            'ssr_orbit': False,      # MT1057/1063/1240/1258
            'ssr_clock': False,      # MT1058/1064/1241/1259
            'ssr_code_bias': False,  # MT1059/1065/1242/1260
            'ssr_obt_clk': False,    # MT1060/1066/1243/1261
            'ssr_ura': False,        # MT1061/1067/1244/1262
            'ssr_hr_clock': False,   # MT1062/1068/1245/1263
            'phase_bias': False,     # MT11/12/14
            'stec': False,           # MT1264/1265 (ionospheric)
            'tropo': False           # MT1268/1269 (tropospheric)
        }
    
    def connect(self):
        """Connect to NTRIP server"""
        print(f"[*] Connecting to NTRIP server at {self.host}:{self.port}...")
        
        try:
            self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.socket.settimeout(self.timeout)
            self.socket.connect((self.host, self.port))
            
            # Send NTRIP GET request
            request = f"GET /{self.mountpoint} HTTP/1.0\r\nUser-Agent: RTCM-Monitor/1.0\r\n\r\n"
            self.socket.sendall(request.encode())
            
            # Read HTTP response
            response = b''
            while True:
                chunk = self.socket.recv(4096)
                if not chunk:
                    break
                response += chunk
                # Look for end of HTTP headers (empty line)
                if b'\r\n\r\n' in response:
                    break
            
            # Check for HTTP 200
            if b'200' not in response:
                print(f"[!] Server returned non-200 response:")
                print(response[:200].decode(errors='ignore'))
                return False
            
            print(f"[✓] Connected! Receiving messages on /{self.mountpoint}")
            self.start_time = time.time()
            return True
            
        except socket.timeout:
            print(f"[✗] Connection timeout after {self.timeout}s")
            return False
        except ConnectionRefusedError:
            print(f"[✗] Connection refused. Is server running on {self.host}:{self.port}?")
            return False
        except Exception as e:
            print(f"[✗] Connection error: {e}")
            return False
    
    def _calculate_nmea_checksum(self, sentence):
        """Calculate NMEA sentence checksum (XOR of all chars between $ and *)"""
        checksum = 0
        for char in sentence:
            checksum ^= ord(char)
        return f"{checksum:02X}"
    
    def _generate_gprmc(self):
        """Generate GPRMC sentence (Recommended Minimum Navigation Information)
        Format: $GPRMC,time,status,lat,N/S,lon,E/W,speed,course,date,magvar,E/W*checksum
        """
        from datetime import datetime
        now = datetime.utcnow()
        
        # Format time as hhmmss.ss
        time_str = now.strftime("%H%M%S.00")
        
        # Convert latitude to DDMM.MMMM format
        lat_deg = int(abs(self.rover_lat))
        lat_min = (abs(self.rover_lat) - lat_deg) * 60
        lat_str = f"{lat_deg:02d}{lat_min:07.4f}"
        lat_ns = 'N' if self.rover_lat >= 0 else 'S'
        
        # Convert longitude to DDDMM.MMMM format
        lon_deg = int(abs(self.rover_lon))
        lon_min = (abs(self.rover_lon) - lon_deg) * 60
        lon_str = f"{lon_deg:03d}{lon_min:07.4f}"
        lon_ew = 'E' if self.rover_lon >= 0 else 'W'
        
        # Date in DDMMYY format
        date_str = now.strftime("%d%m%y")
        
        # Build sentence without $ and *checksum
        sentence = f"GPRMC,{time_str},A,{lat_str},{lat_ns},{lon_str},{lon_ew},0.0,0.0,{date_str},,"
        checksum = self._calculate_nmea_checksum(sentence)
        
        return f"${sentence}*{checksum}\r\n"
    
    def _generate_gpgga(self):
        """Generate GPGGA sentence (Global Positioning System Fix Data)
        Format: $GPGGA,time,lat,N/S,lon,E/W,fixquality,numsats,hdop,alt,M,geoidheight,M*checksum
        """
        from datetime import datetime
        now = datetime.utcnow()
        
        # Format time as hhmmss.ss
        time_str = now.strftime("%H%M%S.00")
        
        # Convert latitude to DDMM.MMMM format
        lat_deg = int(abs(self.rover_lat))
        lat_min = (abs(self.rover_lat) - lat_deg) * 60
        lat_str = f"{lat_deg:02d}{lat_min:07.4f}"
        lat_ns = 'N' if self.rover_lat >= 0 else 'S'
        
        # Convert longitude to DDDMM.MMMM format
        lon_deg = int(abs(self.rover_lon))
        lon_min = (abs(self.rover_lon) - lon_deg) * 60
        lon_str = f"{lon_deg:03d}{lon_min:07.4f}"
        lon_ew = 'E' if self.rover_lon >= 0 else 'W'
        
        # Build sentence: fix quality=1 (GPS), 8 satellites, HDOP=0.9, altitude in meters
        sentence = f"GPGGA,{time_str},{lat_str},{lat_ns},{lon_str},{lon_ew},1,08,0.9,{self.rover_alt:.1f},M,47.0,M"
        checksum = self._calculate_nmea_checksum(sentence)
        
        return f"${sentence}*{checksum}\r\n"
    
    def send_rover_position(self, force=False):
        """Send rover position as NMEA sentences to server
        
        Args:
            force: If True, send immediately. If False, respect nmea_interval.
        """
        now = time.time()
        
        # Check if enough time has passed
        if not force and (now - self.last_nmea_send) < self.nmea_interval:
            return
        
        if not self.socket:
            return
        
        try:
            # Send GPRMC and GPGGA sentences
            gprmc = self._generate_gprmc()
            gpgga = self._generate_gpgga()
            
            self.socket.sendall(gprmc.encode('utf-8'))
            self.socket.sendall(gpgga.encode('utf-8'))
            
            self.last_nmea_send = now
            elapsed = time.time() - self.start_time if self.start_time else 0
            print(f"[{elapsed:7.1f}s] [NMEA] Sent rover position: {self.rover_lat:.4f}, {self.rover_lon:.4f}, {self.rover_alt:.1f}m", 
                  flush=True)
        except Exception as e:
            print(f"[!] Failed to send NMEA: {e}", flush=True)
    
    def receive_messages(self, max_count=None):
        """Receive and analyze messages"""
        if not self.socket:
            print("[!] Not connected")
            return False
        
        print("\n" + "="*70)
        print("RTCM3 MESSAGE MONITOR - Press Ctrl+C to stop")
        print("="*70 + "\n")
        
        buffer = b''
        msg_count = 0
        line_count = 0
        max_lines = 50  # Display limit
        
        try:
            while True:
                try:
                    chunk = self.socket.recv(4096)
                    if not chunk:
                        print("[!] Server disconnected")
                        break
                    
                    buffer += chunk
                    
                    # Parse messages from buffer
                    while len(buffer) >= 6:
                        # Look for preamble
                        idx = buffer.find(b'\xd3')
                        if idx == -1:
                            buffer = b''
                            break
                        
                        if idx > 0:
                            buffer = buffer[idx:]
                        
                        # Try to parse message
                        msg_type, msg_len = RTCMMessageParser.parse_message(buffer)
                        
                        if msg_type is None:
                            # Not enough data or invalid
                            break
                        
                        if len(buffer) < msg_len:
                            # Wait for more data
                            break
                        
                        # Extract message
                        msg_data = buffer[:msg_len]
                        buffer = buffer[msg_len:]
                        
                        # Record statistics
                        self.stats[msg_type] += 1
                        msg_count += 1
                        
                        # Update data availability flags
                        if msg_type in [1057, 1063, 1240, 1258]:
                            self.data_flags['ssr_orbit'] = True
                        elif msg_type in [1058, 1064, 1241, 1259]:
                            self.data_flags['ssr_clock'] = True
                        elif msg_type in [1059, 1065, 1242, 1260]:
                            self.data_flags['ssr_code_bias'] = True
                        elif msg_type in [1060, 1066, 1243, 1261]:
                            self.data_flags['ssr_obt_clk'] = True
                        elif msg_type in [1061, 1067, 1244, 1262]:
                            self.data_flags['ssr_ura'] = True
                        elif msg_type in [1062, 1068, 1245, 1263]:
                            self.data_flags['ssr_hr_clock'] = True
                        elif msg_type in [11, 12, 14]:
                            self.data_flags['phase_bias'] = True
                        elif msg_type in [1264, 1265]:
                            self.data_flags['stec'] = True
                        elif msg_type in [1268, 1269]:
                            self.data_flags['tropo'] = True
                        
                        type_name = RTCMMessageParser.get_type_name(msg_type)
                        
                        # Display message
                        if line_count < max_lines:
                            elapsed = time.time() - self.start_time
                            print(f"[{elapsed:7.1f}s] MT{msg_type:4d}: {type_name:25s} ({msg_len:3d} bytes)")
                            line_count += 1
                        
                        self.message_queue.append((msg_type, msg_len, time.time()))
                        
                        # Check if we've reached max count
                        if max_count and msg_count >= max_count:
                            return True
                        
                        # Send rover position periodically if enabled
                        if self.send_nmea:
                            self.send_rover_position()
                
                except socket.timeout:
                    # Timeout is OK, just means no data
                    # But still send NMEA if enabled
                    if self.send_nmea:
                        self.send_rover_position()
                    pass
                
        except KeyboardInterrupt:
            print("\n\n[*] Stopped by user")
            return True
        except Exception as e:
            print(f"\n[!] Error during reception: {e}")
            return False
    
    def print_statistics(self):
        """Print message statistics"""
        if not self.stats:
            print("[!] No messages received")
            return
        
        elapsed = time.time() - self.start_time if self.start_time else 0
        total_msgs = sum(self.stats.values())
        
        print("\n" + "="*70)
        print("MESSAGE STATISTICS")
        print("="*70)
        print(f"\nTotal messages received: {total_msgs}")
        print(f"Elapsed time: {elapsed:.1f}s")
        if elapsed > 0:
            print(f"Message rate: {total_msgs/elapsed:.2f} msg/s")
        
        # Print RX data availability flags
        print("\n" + "-"*70)
        print("RX DATA AVAILABILITY")
        print("-"*70)
        flags_line = "RX: "
        flags_list = []
        if self.data_flags['ssr_orbit']:
            flags_list.append("ORBIT✓")
        if self.data_flags['ssr_clock']:
            flags_list.append("CLOCK✓")
        if self.data_flags['ssr_code_bias']:
            flags_list.append("CB✓")
        if self.data_flags['ssr_ura']:
            flags_list.append("URA✓")
        if self.data_flags['ssr_hr_clock']:
            flags_list.append("HRCLOCK✓")
        if self.data_flags['phase_bias']:
            flags_list.append("PBIAS✓")
        if self.data_flags['stec']:
            flags_list.append("STEC✓")
        else:
            flags_list.append("STEC✗")
        if self.data_flags['tropo']:
            flags_list.append("TROPO✓")
        else:
            flags_list.append("TROPO✗")
        
        flags_line += " ".join(flags_list)
        print(flags_line)
        
        print("\nLegend:")
        print("  ORBIT = Orbit corrections present")
        print("  CLOCK = Clock corrections present")
        print("  CB = Code Bias corrections present")
        print("  URA = User Range Accuracy indicators present")
        print("  HRCLOCK = High-Rate Clock corrections present")
        print("  PBIAS = Phase Bias corrections present")
        print("  STEC = Slant TEC (ionospheric) available [NOT used by RTKLIB]")
        print("  TROPO = Tropospheric slant range available [NOT used by RTKLIB]")
        
        print("\n" + "-"*70)
        print("Message Type Breakdown:")
        print("-" * 70)
        print(f"{'Type':>6} {'Name':<30} {'Count':>8} {'Bytes':>10}")
        print("-" * 70)
        
        # Calculate total bytes
        total_bytes = 0
        
        # Group by system
        systems = {
            'GPS': [1057, 1058, 1059, 1060, 1061, 1062],
            'GLONASS': [1063, 1064, 1065, 1066, 1067, 1068],
            'Galileo': [1240, 1241, 1242, 1243, 1244, 1245],
            'QZSS': [1246, 1247, 1248, 1249, 1250, 1251],
            'BeiDou': [1258, 1259, 1260, 1261, 1262, 1263],
        }
        
        for system, types in systems.items():
            system_msgs = 0
            system_bytes = 0
            
            for msg_type in types:
                if msg_type in self.stats:
                    count = self.stats[msg_type]
                    
                    # Estimate average message size from queue
                    avg_size = 0
                    matching_msgs = [size for mtype, size, _ in self.message_queue if mtype == msg_type]
                    if matching_msgs:
                        avg_size = sum(matching_msgs) / len(matching_msgs)
                    
                    total_bytes_type = count * avg_size if avg_size else 0
                    
                    type_name = RTCMMessageParser.get_type_name(msg_type)
                    print(f"MT{msg_type:4d} {type_name:<30} {count:>8} {int(total_bytes_type):>10}")
                    
                    system_msgs += count
                    system_bytes += total_bytes_type
            
            if system_msgs > 0:
                print(f"  {system} subtotal: {system_msgs} messages, ~{int(system_bytes)} bytes")
            
            total_bytes += system_bytes
        
        print("-" * 70)
        print(f"Total estimated bytes: {int(total_bytes)}")
        
        # Show recent messages
        if self.message_queue:
            print("\nRecent Messages (last 10):")
            print("-" * 70)
            for msg_type, msg_len, timestamp in list(self.message_queue)[-10:]:
                type_name = RTCMMessageParser.get_type_name(msg_type)
                elapsed_msg = time.time() - timestamp
                print(f"  MT{msg_type:4d}: {type_name:25s} ({msg_len:3d} bytes, {elapsed_msg:.1f}s ago)")
    
    def close(self):
        """Close connection"""
        if self.socket:
            try:
                self.socket.close()
            except:
                pass


def main():
    parser = argparse.ArgumentParser(
        description='Monitor NTRIP server RTCM3 messages in real-time'
    )
    parser.add_argument('--host', default='localhost', help='NTRIP server host (default: localhost)')
    parser.add_argument('--port', type=int, default=2102, help='NTRIP server port (default: 2102)')
    parser.add_argument('--mountpoint', default='SSRZ-SSR', help='NTRIP mountpoint (default: SSRZ-SSR)')
    parser.add_argument('--timeout', type=int, default=10, help='Connection timeout (default: 10s)')
    parser.add_argument('--count', type=int, default=None, help='Stop after N messages (default: run until Ctrl+C)')
    
    # Rover position (NMEA) options
    parser.add_argument('--send-nmea', action='store_true', help='Send rover position as NMEA to server')
    parser.add_argument('--lat', type=float, default=52.3756, help='Rover latitude (default: 52.3756 = Hannover)')
    parser.add_argument('--lon', type=float, default=9.7320, help='Rover longitude (default: 9.7320 = Hannover)')
    parser.add_argument('--alt', type=float, default=100.0, help='Rover altitude in meters (default: 100m)')
    parser.add_argument('--nmea-interval', type=int, default=10, help='NMEA send interval in seconds (default: 10s)')
    
    args = parser.parse_args()
    
    monitor = NTRIPMonitor(
        host=args.host,
        port=args.port,
        mountpoint=args.mountpoint,
        timeout=args.timeout,
        rover_lat=args.lat,
        rover_lon=args.lon,
        rover_alt=args.alt,
        send_nmea=args.send_nmea,
        nmea_interval=args.nmea_interval
    )
    
    # Connect
    if not monitor.connect():
        sys.exit(1)
    
    # Receive messages
    success = monitor.receive_messages(max_count=args.count)
    
    # Print statistics
    monitor.print_statistics()
    
    # Close
    monitor.close()
    
    sys.exit(0 if success else 1)


if __name__ == '__main__':
    main()
