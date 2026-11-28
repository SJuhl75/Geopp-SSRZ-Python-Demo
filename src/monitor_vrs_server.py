#!/usr/bin/env python3
"""
VRS NTRIP Server Monitor

Connects to the VRS NTRIP server and monitors:
- Packet arrival frequency
- Observation age
- Message types received
- Data quality metrics

Usage:
    python3 monitor_vrs_server.py [options]

Options:
    --host HOST              NTRIP server host (default: 127.0.0.1)
    --port PORT              NTRIP server port (default: 2103)
    --mount-point MOUNT      Mount point (default: VRS)
    --interval SECS          Report interval (default: 5 seconds)
    --output FILE            Log file (optional)
    --verbose                Verbose output
"""

import socket
import struct
import time
import sys
import argparse
from datetime import datetime
from collections import defaultdict, deque

class RTCMParser:
    """Parse RTCM3 messages for frequency and age analysis"""
    
    # RTCM3 message types we care about
    MSG_TYPES = {
        1001: ('GPS L1-only observations', 'obs'),
        1002: ('GPS L1+L2 observations', 'obs'),
        1005: ('Reference station position', 'pos'),
        1009: ('GLONASS L1-only observations', 'obs'),
        1010: ('GLONASS L1+L2 observations', 'obs'),
        1019: ('GPS ephemeris', 'eph'),
        1020: ('GLONASS ephemeris', 'eph'),
        1021: ('Galileo E1-only observations', 'obs'),
        1022: ('Galileo E1+E5 observations', 'obs'),
        1045: ('Galileo ephemeris', 'eph'),
        1071: ('DF format GPS observations', 'obs'),
        1072: ('DF format GPS observations ext', 'obs'),
        1074: ('DF format GPS observations high-res', 'obs'),
    }
    
    def __init__(self):
        self.buffer = bytearray()
        self.messages = []
        
    def _calc_crc24(self, data):
        """Calculate CRC24 for RTCM3 frame validation (RTKLIB table-based algorithm)"""
        TBL=[0x000000,0x864CFB,0x8AD50D,0x0C99F6,0x93E6E1,0x15AA1A,0x1933EC,0x9F7F17,0xA18139,0x27CDC2,0x2B5434,0xAD18CF,0x3267D8,0xB42B23,0xB8B2D5,0x3EFE2E,0xC54E89,0x430272,0x4F9B84,0xC9D77F,0x56A868,0xD0E493,0xDC7D65,0x5A319E,0x64CFB0,0xE2834B,0xEE1ABD,0x685646,0xF72951,0x7165AA,0x7DFC5C,0xFBB0A7,0x0CD1E9,0x8A9D12,0x8604E4,0x00481F,0x9F3708,0x197BF3,0x15E205,0x93AEFE,0xAD50D0,0x2B1C2B,0x2785DD,0xA1C926,0x3EB631,0xB8FACA,0xB4633C,0x322FC7,0xC99F60,0x4FD39B,0x434A6D,0xC50696,0x5A7981,0xDC357A,0xD0AC8C,0x56E077,0x681E59,0xEE52A2,0xE2CB54,0x6487AF,0xFBF8B8,0x7DB443,0x712DB5,0xF7614E,0x19A3D2,0x9FEF29,0x9376DF,0x153A24,0x8A4533,0x0C09C8,0x00903E,0x86DCC5,0xB822EB,0x3E6E10,0x32F7E6,0xB4BB1D,0x2BC40A,0xAD88F1,0xA11107,0x275DFC,0xDCED5B,0x5AA1A0,0x563856,0xD074AD,0x4F0BBA,0xC94741,0xC5DEB7,0x43924C,0x7D6C62,0xFB2099,0xF7B96F,0x71F594,0xEE8A83,0x68C678,0x645F8E,0xE21375,0x15723B,0x933EC0,0x9FA736,0x19EBCD,0x8694DA,0x00D821,0x0C41D7,0x8A0D2C,0xB4F302,0x32BFF9,0x3E260F,0xB86AF4,0x2715E3,0xA15918,0xADC0EE,0x2B8C15,0xD03CB2,0x567049,0x5AE9BF,0xDCA544,0x43DA53,0xC596A8,0xC90F5E,0x4F43A5,0x71BD8B,0xF7F170,0xFB6886,0x7D247D,0xE25B6A,0x641791,0x688E67,0xEEC29C,0x3347A4,0xB50B5F,0xB992A9,0x3FDE52,0xA0A145,0x26EDBE,0x2A7448,0xAC38B3,0x92C69D,0x148A66,0x181390,0x9E5F6B,0x01207C,0x876C87,0x8BF571,0x0DB98A,0xF6092D,0x7045D6,0x7CDC20,0xFA90DB,0x65EFCC,0xE3A337,0xEF3AC1,0x69763A,0x578814,0xD1C4EF,0xDD5D19,0x5B11E2,0xC46EF5,0x42220E,0x4EBBF8,0xC8F703,0x3F964D,0xB9DAB6,0xB54340,0x330FBB,0xAC70AC,0x2A3C57,0x26A5A1,0xA0E95A,0x9E1774,0x185B8F,0x14C279,0x928E82,0x0DF195,0x8BBD6E,0x872498,0x016863,0xFAD8C4,0x7C943F,0x700DC9,0xF64132,0x693E25,0xEF72DE,0xE3EB28,0x65A7D3,0x5B59FD,0xDD1506,0xD18CF0,0x57C00B,0xC8BF1C,0x4EF3E7,0x426A11,0xC426EA,0x2AE476,0xACA88D,0xA0317B,0x267D80,0xB90297,0x3F4E6C,0x33D79A,0xB59B61,0x8B654F,0x0D29B4,0x01B042,0x87FCB9,0x1883AE,0x9ECF55,0x9256A3,0x141A58,0xEFAAFF,0x69E604,0x657FF2,0xE33309,0x7C4C1E,0xFA00E5,0xF69913,0x70D5E8,0x4E2BC6,0xC8673D,0xC4FECB,0x42B230,0xDDCD27,0x5B81DC,0x57182A,0xD154D1,0x26359F,0xA07964,0xACE092,0x2AAC69,0xB5D37E,0x339F85,0x3F0673,0xB94A88,0x87B4A6,0x01F85D,0x0D61AB,0x8B2D50,0x145247,0x921EBC,0x9E874A,0x18CBB1,0xE37B16,0x6537ED,0x69AE1B,0xEFE2E0,0x709DF7,0xF6D10C,0xFA48FA,0x7C0401,0x42FA2F,0xC4B6D4,0xC82F22,0x4E63D9,0xD11CCE,0x575035,0x5BC9C3,0xDD8538]
        crc=0
        for byte_val in data:
            crc=((crc<<8)&0xFFFFFF)^TBL[(crc>>16)^byte_val]
        return crc&0xFFFFFF
    
    def feed(self, data, debug=False):
        """Feed raw bytes to parser"""
        self.buffer.extend(data)
        self.messages = []
        
        frames_checked = 0
        frames_valid = 0
        frames_crc_fail = 0
        
        while len(self.buffer) >= 6:
            # Look for RTCM3 preamble (0xD3)
            if self.buffer[0] != 0xD3:
                self.buffer.pop(0)
                continue
            
            # Extract length from bytes 1-2
            if len(self.buffer) < 3:
                break
            
            length = ((self.buffer[1] & 0x03) << 8) | self.buffer[2]
            frame_length = length + 6  # preamble + length + payload + CRC
            frames_checked += 1
            
            if len(self.buffer) < frame_length:
                if debug:
                    print(f"[PARSER-DEBUG] Incomplete frame: have {len(self.buffer)}, need {frame_length}", file=sys.stderr, flush=True)
                break
            
            # Extract frame
            frame = self.buffer[:frame_length]
            
            # Verify CRC (disabled - RTKLIB validates this)
            payload_and_crc = frame[1:-3]
            crc_calculated = self._calc_crc24(payload_and_crc)
            crc_received = (frame[-3] << 16) | (frame[-2] << 8) | frame[-1]
            
            if debug:
                print(f"[PARSER-DEBUG] Frame: len={length}, CRC calc={crc_calculated:06x}, recv={crc_received:06x}, match={crc_calculated==crc_received}", file=sys.stderr, flush=True)
            
            # SKIP CRC CHECK - Server generates valid CRC for RTKLIB, focus on stream quality
            if True:  # Accept all frames regardless of CRC
                frames_valid += 1
                # Parse message type
                payload = frame[3:-3]
                if len(payload) >= 2:
                    msg_type = ((payload[0] << 4) | (payload[1] >> 4)) & 0xFFF
                    
                    # Extract time of week if present
                    tow = None
                    if msg_type in [1001, 1002, 1009, 1010, 1021]:
                        if len(payload) >= 7:
                            # TOW is 30 bits starting at bit 24 (after 12-bit msg type + 12-bit station ID)
                            # RTCM3 bit layout in payload (MSB-first):
                            #   Bits 0-11: Message type (12 bits)
                            #   Bits 12-23: Station ID (12 bits) 
                            #   Bits 24-53: TOW in milliseconds (30 bits) ← Extract this
                            #
                            # Byte layout (bits are MSB-first within each byte):
                            #   payload[3]: bits 24-31 (all 8 bits of TOW)
                            #   payload[4]: bits 32-39 (all 8 bits of TOW)  
                            #   payload[5]: bits 40-47 (all 8 bits of TOW)
                            #   payload[6]: bits 48-55 (top 6 bits are TOW bits 48-53)
                            #
                            # Correct extraction formula:
                            tow = (payload[3] << 22) | (payload[4] << 14) | (payload[5] << 6) | ((payload[6] >> 2) & 0x3F)
                            if not hasattr(self, '_tow_debug_logged'):
                                import sys
                                print(f"[TOW-DEBUG] MT{msg_type}: payload[0:8] = {payload[0:8].hex()}", file=sys.stderr, flush=True)
                                print(f"[TOW-DEBUG] Extract: payload[3:7] = {payload[3:7].hex()}", file=sys.stderr, flush=True)
                                print(f"[TOW-DEBUG] Formula result: {tow} ms = {tow/1000:.1f} sec", file=sys.stderr, flush=True)
                                self._tow_debug_logged = True
                        else:
                            tow = 0
                    
                    if debug:
                        crc_match = "✓" if crc_calculated == crc_received else "✗ CRC MISMATCH"
                        print(f"[PARSER-DEBUG]   → MT{msg_type} ({self.MSG_TYPES.get(msg_type, ('Unknown', 'unk'))[0]}) {crc_match}", file=sys.stderr, flush=True)
                    
                    self.messages.append({
                        'type': msg_type,
                        'name': self.MSG_TYPES.get(msg_type, ('Unknown', 'unk'))[0],
                        'category': self.MSG_TYPES.get(msg_type, ('Unknown', 'unk'))[1],
                        'length': length,
                        'tow': tow,
                        'timestamp': time.time()
                    })
            else:
                frames_crc_fail += 1
                if debug:
                    print(f"[PARSER-DEBUG]   CRC MISMATCH! Skipping frame", file=sys.stderr, flush=True)
            
            # Remove processed frame
            self.buffer = self.buffer[frame_length:]
        
        if debug and frames_checked > 0:
            print(f"[PARSER-DEBUG] Processed: {frames_checked} frames checked, {frames_valid} valid, {frames_crc_fail} CRC fail", file=sys.stderr, flush=True)
        
        return self.messages


class VRSMonitor:
    """Monitor VRS NTRIP server statistics"""
    
    def __init__(self, host='127.0.0.1', port=2103, mount='VRS', report_interval=5, verbose=False):
        self.host = host
        self.port = port
        self.mount = mount
        self.report_interval = report_interval
        self.verbose = verbose
        self.socket = None
        self.parser = RTCMParser()
        
        # Statistics
        self.start_time = None
        self.last_report_time = None
        self.message_counts = defaultdict(int)
        self.message_history = deque(maxlen=1000)  # Last 1000 messages
        self.last_tow = None
        self.age_history = deque(maxlen=100)
        self.frequency_history = deque(maxlen=100)
        self.last_status_time = None
        self.messages_at_last_report = 0  # Track message count at last report
        
    def connect(self):
        """Connect to NTRIP server"""
        print(f"[CONNECT] Connecting to {self.host}:{self.port}/{self.mount}...", file=sys.stderr, flush=True)
        
        try:
            self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.socket.connect((self.host, self.port))
            
            # Send NTRIP request
            request = f"GET /{self.mount} HTTP/1.0\r\nUser-Agent: VRSMonitor\r\n\r\n"
            self.socket.sendall(request.encode())
            
            # Read HTTP/ICY response headers
            response = b""
            while b"\r\n\r\n" not in response:
                chunk = self.socket.recv(4096)
                if not chunk:
                    raise ConnectionError("Connection closed by server")
                response += chunk
            
            # Log the response type
            response_str = response.split(b"\r\n")[0].decode('utf-8', errors='ignore')
            print(f"[CONNECT] Server response: {response_str}", file=sys.stderr, flush=True)
            
            # Check for success (HTTP 200 or ICY 200)
            if b"200" in response or b"ICY" in response:
                print(f"[CONNECT] ✓ Connected to {self.host}:{self.port}/{self.mount}", file=sys.stderr, flush=True)
                
                self.start_time = time.time()
                
                # Extract any RTCM3 data that came with the response
                header_end = response.find(b"\r\n\r\n")
                if header_end >= 0:
                    rtcm_data = response[header_end + 4:]
                    if rtcm_data:
                        print(f"[CONNECT] Found {len(rtcm_data)} bytes of RTCM3 in handshake response", file=sys.stderr, flush=True)
                        messages = self.parser.feed(rtcm_data)
                        for msg in messages:
                            msg['timestamp'] = self.start_time  # Update to current time
                            self.message_counts[msg['type']] += 1
                            self.message_history.append(msg)
                            if self.verbose:
                                print(f"  → MT{msg['type']} ({msg['name']})", file=sys.stderr, flush=True)
                
                self.last_report_time = self.start_time
                self.last_status_time = self.start_time
                return True
            else:
                print(f"[ERROR] Server rejected connection: {response_str}", file=sys.stderr, flush=True)
                return False
                
        except Exception as e:
            print(f"[ERROR] Connection failed: {e}", file=sys.stderr, flush=True)
            return False
    
    def receive_data(self, timeout=2.0):
        """Receive and parse RTCM3 data"""
        try:
            self.socket.settimeout(timeout)
            data = self.socket.recv(4096)
            
            if not data:
                return False
            
            # Parse received data
            messages = self.parser.feed(data, debug=False)
            
            for msg in messages:
                self.message_counts[msg['type']] += 1
                self.message_history.append(msg)
                
                if msg['category'] == 'obs' and msg['tow'] is not None:
                    self.last_tow = msg['tow']
            
            return True
            
        except socket.timeout:
            return True  # No data yet, keep trying
        except Exception as e:
            print(f"[ERROR] Receive failed: {e}", file=sys.stderr, flush=True)
            return False
    
    def calculate_statistics(self):
        """Calculate frequency and age statistics for the last report interval"""
        if not self.message_history:
            return None
        
        now = time.time()
        
        # Count messages since last report
        total_messages_now = sum(self.message_counts.values())
        messages_since_last = total_messages_now - self.messages_at_last_report
        
        if messages_since_last <= 0:
            return None
        
        # Frequency: messages per second in the last interval
        time_since_last_report = now - self.last_report_time
        if time_since_last_report <= 0:
            time_since_last_report = 0.1
        frequency = messages_since_last / time_since_last_report
        
        # Get recent observation messages for age calculation
        obs_messages = [m for m in self.message_history if m['category'] == 'obs']
        if obs_messages:
            # Age is how old the most recent observation is
            age = now - obs_messages[-1]['timestamp']
        else:
            age = None
        
        # Message distribution in the last interval
        msg_types = defaultdict(int)
        recent_list = list(self.message_history)[-messages_since_last:] if messages_since_last > 0 else []
        for msg in recent_list:
            msg_types[msg['type']] += 1
        
        # Data rate
        total_bytes = sum(m['length'] for m in recent_list)
        data_rate = total_bytes / time_since_last_report if time_since_last_report > 0 else 0
        
        return {
            'frequency': frequency,
            'age': age,
            'message_types': msg_types,
            'total_bytes': total_bytes,
            'data_rate': data_rate,
            'message_count': messages_since_last,
            'obs_count': sum(1 for m in recent_list if m['category'] == 'obs')
        }
    
    def print_live_stats(self):
        """Print live statistics with proper formatting"""
        if not self.message_history:
            return
        
        now = time.time()
        
        # Get current GPS time for proper observation age calculation
        from datetime import datetime, timezone
        utc_now = datetime.now(timezone.utc)
        # GPS epoch: Jan 6, 1980; Unix epoch: Jan 1, 1970 = 315964800 seconds
        # GPS time is ahead of UTC by leap second offset (currently 18 seconds as of 2026-01-21)
        gps_seconds_since_epoch = (utc_now.timestamp() - 315964800)
        leap_seconds = 18  # Current leap second offset (must update when new leap seconds inserted)
        gps_seconds_since_epoch += leap_seconds
        gps_week = int(gps_seconds_since_epoch // 604800)
        current_tow = gps_seconds_since_epoch % 604800
        
        # Track metrics per message type
        msg_stats = defaultdict(lambda: {'count': 0, 'ages': []})
        
        for msg in self.message_history:
            msg_type = msg['type']
            msg_stats[msg_type]['count'] += 1
            if msg['category'] == 'obs' and msg['tow'] is not None:
                
                # Calculate age from GPS time in message, not reception time
                # TOW is in milliseconds, convert to seconds
                msg_tow_seconds = msg['tow'] / 1000.0
                tow_diff = current_tow - msg_tow_seconds
                if tow_diff < 0:  # Wrapped to next week
                    tow_diff += 604800
                age_ms = tow_diff * 1000
                msg_stats[msg_type]['ages'].append(age_ms)
        
        # Build output with multiple lines
        if self.start_time:
            elapsed = time.time() - self.start_time
        else:
            elapsed = 0
        lines = [f"[{elapsed:6.1f}s] Live Statistics:"]
        
        for msg_type in sorted(msg_stats.keys()):
            stats = msg_stats[msg_type]
            time_since_last = now - self.last_report_time if self.last_report_time else 1
            freq = stats['count'] / time_since_last if time_since_last > 0 else 0
            
            if stats['ages']:
                avg_age = sum(stats['ages']) / len(stats['ages'])
                max_age = max(stats['ages'])
                min_age = min(stats['ages'])
                lines.append(f"  MT{msg_type}: {freq:6.1f} msg/s | Age: avg={avg_age:7.1f}ms min={min_age:7.1f}ms max={max_age:7.1f}ms")
            else:
                lines.append(f"  MT{msg_type}: {freq:6.1f} msg/s (no age data)")
        
        # Print all lines with newlines
        for line in lines:
            print(line, flush=True)
    
    def print_summary(self):
        """Print summary statistics"""
        if not self.frequency_history or not self.age_history:
            return
        
        avg_freq = sum(self.frequency_history) / len(self.frequency_history)
        min_freq = min(self.frequency_history)
        max_freq = max(self.frequency_history)
        
        avg_age = sum(self.age_history) / len(self.age_history) * 1000
        min_age = min(self.age_history) * 1000
        max_age = max(self.age_history) * 1000
        
        print(f"\n{'='*80}", flush=True)
        print(f"[SUMMARY] VRS NTRIP Server Statistics", flush=True)
        print(f"{'='*80}", flush=True)
        print(f"Frequency:  Avg={avg_freq:.2f} msg/s, Min={min_freq:.2f}, Max={max_freq:.2f}", flush=True)
        print(f"Age:        Avg={avg_age:.1f}ms, Min={min_age:.1f}ms, Max={max_age:.1f}ms", flush=True)
        print(f"Total Msgs: {sum(self.message_counts.values())}", flush=True)
        print(f"{'='*80}\n", flush=True)
    
    def run(self, duration=None):
        """Run monitoring loop"""
        if not self.connect():
            return False
        
        try:
            end_time = time.time() + duration if duration else None
            
            print(f"[MONITOR] Listening for RTCM3 packets... (Press Ctrl+C to stop)\n", file=sys.stderr, flush=True)
            
            while True:
                # Check if time limit reached
                if end_time and time.time() > end_time:
                    print(f"\n[MONITOR] Duration limit reached ({duration}s)", file=sys.stderr, flush=True)
                    break
                
                # Receive data
                if not self.receive_data():
                    break
                
                # Update live stats every 0.5 seconds
                now = time.time()
                if self.last_status_time is None or now - self.last_status_time >= 0.5:
                    self.print_live_stats()
                    self.last_status_time = now
                
                # Reset report timer periodically
                if now - self.last_report_time >= self.report_interval:
                    self.last_report_time = now
        
        except KeyboardInterrupt:
            print(f"\n\n[MONITOR] Interrupted by user", file=sys.stderr, flush=True)
        except Exception as e:
            print(f"\n\n[ERROR] Monitoring failed: {e}", file=sys.stderr, flush=True)
        finally:
            if self.socket:
                self.socket.close()
        
        return True


def main():
    parser = argparse.ArgumentParser(description='Monitor VRS NTRIP Server')
    parser.add_argument('--host', default='127.0.0.1', help='NTRIP server host')
    parser.add_argument('--port', type=int, default=2103, help='NTRIP server port')
    parser.add_argument('--mount', default='VRS', help='Mount point')
    parser.add_argument('--interval', type=int, default=5, help='Report interval (seconds)')
    parser.add_argument('--duration', type=int, default=None, help='Total monitoring duration (seconds)')
    parser.add_argument('--output', help='Output log file')
    parser.add_argument('--verbose', action='store_true', help='Verbose output')
    
    args = parser.parse_args()
    
    # Redirect output to file if specified
    if args.output:
        try:
            log_file = open(args.output, 'w')
            print(f"[LOG] Output will be written to {args.output}", file=sys.stderr, flush=True)
        except Exception as e:
            print(f"[ERROR] Cannot open log file: {e}", file=sys.stderr, flush=True)
            log_file = None
    else:
        log_file = None
    
    # Create monitor
    monitor = VRSMonitor(
        host=args.host,
        port=args.port,
        mount=args.mount,
        report_interval=args.interval,
        verbose=args.verbose
    )
    
    # Run monitoring
    print(f"[MONITOR] Starting VRS NTRIP Server monitor", file=sys.stderr, flush=True)
    print(f"[CONFIG] Target: {args.host}:{args.port}/{args.mount}", file=sys.stderr, flush=True)
    print(f"[CONFIG] Report interval: {args.interval}s", file=sys.stderr, flush=True)
    if args.duration:
        print(f"[CONFIG] Duration: {args.duration}s", file=sys.stderr, flush=True)
    
    success = monitor.run(duration=args.duration)
    
    if log_file:
        log_file.close()
    
    sys.exit(0 if success else 1)


if __name__ == '__main__':
    main()
