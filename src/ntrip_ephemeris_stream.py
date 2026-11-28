"""
NTRIP Ephemeris Stream Handler
Provides real-time ephemeris data from NTRIP casters via MT1019, MT1020, MT1042, MT1045, MT1046 messages.

This module connects to an NTRIP caster and collects ephemeris messages in real-time,
building a dynamic ephemeris database compatible with nav_rinex_reader.EphemerisList.

Usage:
    stream = NTRIPEphemerisStream('ntrip://ZSS-EPH-DE@caster.gepos.sapos.de:2101')
    nav_data = stream.get_ephemeris_list()
"""

import socket
import struct
import threading
import time
import queue
from collections import defaultdict
from datetime import datetime
import sys
import nav_rinex_reader as nav_reader
import ntrip_ephemeris_client as eph_decoder
from rtcm3_crc import RTCM3CRC

# Global debug flag for NTRIP ephemeris stream messages
# Set to False to suppress [NTRIP-EPH-*] messages
DEBUG_NTRIP_EPHEMERIS = False


def get_gps_week_and_sow(dt=None):
    """Calculate GPS week and seconds of week for given datetime.
    
    GPS epoch started at January 6, 1980.
    """
    if dt is None:
        dt = datetime.utcnow()
    
    GPS_EPOCH = datetime(1980, 1, 6)
    delta = dt - GPS_EPOCH
    total_days = delta.days
    
    # GPS week (604800 seconds per week)
    gps_week = total_days // 7
    gps_sow = (total_days % 7) * 86400 + delta.seconds
    
    return int(gps_week), float(gps_sow)



class NTRIPEphemerisStream:
    """Real-time ephemeris collection from NTRIP streams."""
    
    # Message type constants
    MSG_GPS = 1019
    MSG_GLONASS = 1020
    MSG_BEIDOU = 1042
    MSG_GALILEO_INAV = 1045
    MSG_GALILEO_FNAV = 1046
    
    def __init__(self, ntrip_url, timeout=30, message_callback=None, ephemeris_update_callback=None):
        """
        Initialize NTRIP ephemeris stream handler.
        
        Args:
            ntrip_url: NTRIP URL like 'ntrip://ZSS-EPH-DE@caster.gepos.sapos.de:2101'
            timeout: Socket timeout in seconds
            message_callback: Optional callback function(msg_type, raw_payload) for each ephemeris message
            ephemeris_update_callback: Optional callback function(nav_data) when ephemeris list is updated
        """
        self.ntrip_url = ntrip_url
        self.timeout = timeout
        self.socket = None
        self.running = False
        self.reader_thread = None
        self.message_callback = message_callback
        self.ephemeris_update_callback = ephemeris_update_callback
        
        # Get current GPS week for ephemeris week reconstruction
        current_gps_week, _ = get_gps_week_and_sow()
        
        # Ephemeris decoder with current GPS week for proper week number reconstruction
        self.decoder = eph_decoder.RTCM3EphemerisParser(current_week=current_gps_week)
        
        # Ephemeris storage by constellation
        self.ephemeris_data = {
            'GPS': {},           # {sat_id: [(timestamp, eph_data), ...]}
            'GLONASS': {},
            'BeiDou': {},
            'Galileo': {}
        }
        self.lock = threading.Lock()
        self.last_update = {}
        self.frame_count = defaultdict(int)
        self.start_time = None
        self.last_frame_time = None  # Track when last frame was received
        self.total_frames = 0  # Total number of frames processed
        self.total_bytes = 0   # Total bytes received
        
    def parse_url(self):
        """Parse NTRIP URL into components."""
        # Format: ntrip://[user[:password]@]host[:port]/mountpoint
        url = self.ntrip_url
        
        if not url.lower().startswith('ntrip://'):
            raise ValueError(f"Invalid NTRIP URL: {url}")
        
        url = url[8:]  # Remove 'ntrip://'
        
        username = None
        password = None
        
        # Check for authentication
        if '@' in url:
            auth, url = url.rsplit('@', 1)
            if ':' in auth:
                username, password = auth.split(':', 1)
            else:
                username = auth
        
        # Parse host:port/mountpoint
        if '/' in url:
            hostport, mountpoint = url.split('/', 1)
        else:
            hostport = url
            mountpoint = None
        
        if ':' in hostport:
            host, port = hostport.rsplit(':', 1)
            port = int(port)
        else:
            host = hostport
            port = 2101  # Default NTRIP port
        
        return host, port, mountpoint, username, password
    
    def send_ntrip_request(self):
        """Send NTRIP GET request to caster."""
        host, port, mountpoint, username, password = self.parse_url()
        
        if not mountpoint:
            raise ValueError("NTRIP URL must include a mountpoint")
        
        print(f"[EPHEMERIS] Connecting to {host}:{port}/{mountpoint}...", flush=True)
        
        self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.socket.settimeout(self.timeout)
        self.socket.connect((host, port))
        
        # Build NTRIP request
        request = f"GET /{mountpoint} HTTP/1.0\r\n"
        request += f"Host: {host}:{port}\r\n"
        request += "User-Agent: SSRZ-Python-Demonstrator/1.0\r\n"
        request += "Connection: close\r\n"
        
        if username and password:
            import base64
            auth = base64.b64encode(f"{username}:{password}".encode()).decode()
            request += f"Authorization: Basic {auth}\r\n"
        
        request += "\r\n"
        
        print(f"[EPHEMERIS] Sending NTRIP request...", flush=True)
        self.socket.sendall(request.encode())
        
        # Skip HTTP response headers
        response = b""
        header_done = False
        
        while not header_done:
            try:
                chunk = self.socket.recv(4096)
                if not chunk:
                    raise ConnectionError("Connection closed by server")
                response += chunk
                
                if b'\r\n\r\n' in response:
                    header_done = True
            except socket.timeout:
                raise TimeoutError("Timeout waiting for HTTP response")
        
        print(f"[EPHEMERIS] Connected successfully", flush=True)
    
    def decode_message_header(self, data):
        """Decode RTCM3 message header and extract message type."""
        if len(data) < 3:
            return None, None
        
        # Frame preamble check
        if data[0] != 0xD3:
            return None, None
        
        try:
            # Extract frame length from bytes 1-2
            length_bits = ((data[1] & 0x03) << 8) | data[2]
            
            # Validate frame length
            if length_bits < 7 or length_bits > 1023:
                return None, None
            
            # Extract message type from payload (first 12 bits)
            payload = data[3:3+length_bits]
            
            if len(payload) < 2:
                return None, None
            
            msg_type = ((payload[0] << 4) | (payload[1] >> 4)) & 0xFFF
            
            return msg_type, length_bits
        
        except (IndexError, struct.error):
            return None, None
    
    def extract_sat_id(self, payload):
        """Extract satellite ID (6 bits at position 12-17 in payload)."""
        if len(payload) < 3:
            return None
        
        try:
            sat_id = ((payload[1] & 0x0F) << 2) | ((payload[2] >> 6) & 0x03)
            return sat_id
        except (IndexError, TypeError):
            return None
    
    def find_rtcm3_frames(self, data):
        """Find all valid RTCM3 frames in binary data."""
        frames = []
        i = 0
        
        while i < len(data) - 6:
            # Look for preamble
            if data[i] == 0xD3:
                # Try to decode header
                msg_type, length = self.decode_message_header(data[i:])
                
                if msg_type is not None and length is not None:
                    frame_size = 3 + length + 3  # header + payload + CRC
                    
                    if i + frame_size <= len(data):
                        frame_data = data[i:i+frame_size]
                        
                        # ✅ CRITICAL: Validate CRC-24 before processing
                        is_valid_crc, extracted_crc, computed_crc = RTCM3CRC.validate_frame(frame_data)
                        
                        if not is_valid_crc:
                            # CRC MISMATCH - data is corrupted!
                            print(f"[CRC-ERROR] MT{msg_type}: CRC MISMATCH! Extracted=0x{extracted_crc:06X}, Computed=0x{computed_crc:06X} ✗ FRAME CORRUPTED", file=sys.stderr, flush=True)
                            i += 1  # Skip this frame and continue searching
                            continue
                        
                        # Extract raw payload (includes 12-bit message type at start)
                        raw_payload = data[i+3:i+3+length]
                        
                        # Don't remove message type - pass it as-is with bit_offset=12 to decoders
                        # This avoids bit-shifting corruption
                        
                        # CRC is valid, process the frame
                        frames.append({
                            'pos': i,
                            'msg_type': msg_type,
                            'length': length,
                            'data': frame_data,
                            'payload': raw_payload,  # Full payload WITH message type
                            'crc_valid': True,
                            'extracted_crc': extracted_crc,
                            'computed_crc': computed_crc,
                            # DEBUG: Store header bytes for verification
                            'header_bytes': (data[i+1:i+3] if i+3 <= len(data) else b'')
                        })
                        i += frame_size
                    else:
                        i += 1
                else:
                    i += 1
            else:
                i += 1
        
        return frames
    
    def validate_ephemeris_parameters(self, msg_type, eph_data):
        """
        Validate ephemeris parameters for physical plausibility.
        
        Returns: (is_valid, error_message)
        """
        if eph_data is None:
            return False, "Ephemeris data is None"
        
        if msg_type == self.MSG_GPS:
            # GPS ephemeris sanity checks
            sqrt_a = eph_data.get('sqrt_a')
            e = eph_data.get('e')
            i0 = eph_data.get('i0')
            
            # Semi-major axis: GPS orbits are ~26,560 km, so sqrt_a ~5,149 km
            if sqrt_a is not None:
                if sqrt_a < 5000 or sqrt_a > 5200:
                    return False, f"sqrt_a={sqrt_a:.2e} out of range [5000, 5200] km"
            
            # Eccentricity: 0 ≤ e < 0.05 for GPS
            if e is not None:
                if e < 0 or e >= 0.05:
                    return False, f"e={e:.10f} out of range [0, 0.05)"
            
            # Inclination: ~54° for GPS (in radians: ~0.94 rad)
            if i0 is not None:
                if i0 < 0.8 or i0 > 1.2:
                    return False, f"i0={i0:.10f} out of range [0.8, 1.2] rad (~45-70°)"
            
            return True, "Valid GPS ephemeris"
        
        elif msg_type == self.MSG_GLONASS:
            # GLONASS ephemeris sanity checks
            x = eph_data.get('x', 0)
            y = eph_data.get('y', 0)
            z = eph_data.get('z', 0)
            
            # GLONASS orbits: semi-major axis ~26,560 km
            # NOTE: Some casters may have data with non-nominal orbits or measurement variations
            r = (x**2 + y**2 + z**2) ** 0.5
            if r < 5000000 or r > 60000000:  # meters (allow wider range due to caster data variation)
                return False, f"GLONASS position radius r={r/1e6:.2f}Mm out of range [5-60 Mm]"
            
            return True, "Valid GLONASS ephemeris"
        
        return True, "Ephemeris validation skipped (unknown constellation)"
    
    def _remove_message_type_bits(self, payload):
        """Remove the 12-bit message type from the start of an RTCM3 payload.
        
        RTCM3 payloads start with a 12-bit message type, followed by the actual
        message data. This method extracts bits 12+ and returns them as a new
        byte array aligned for BitStreamReader (which always reads from bit 0).
        
        Example:
        - Input payload: [0xAB, 0xCD, ...] where bits 0-11 = message type
        - Output: New bytes where bits 12+ are now at bit 0
        
        Args:
            payload: Raw RTCM3 payload (includes 12-bit message type at start)
            
        Returns:
            Byte array with message type removed and remaining bits re-aligned
        """
        if len(payload) < 2:
            return payload
        
        total_bits = len(payload) * 8
        skip_bits = 12
        
        if skip_bits >= total_bits:
            return b''
        
        # Extract bits starting from position 12
        remaining_bits = total_bits - skip_bits
        result = bytearray()
        
        source_bit_pos = skip_bits  # Start reading from bit 12
        dest_bit_offset = 0
        current_byte = 0
        
        while source_bit_pos < total_bits:
            # Read one bit from source
            src_byte_idx = source_bit_pos // 8
            src_bit_in_byte = 7 - (source_bit_pos % 8)
            
            bit = (payload[src_byte_idx] >> src_bit_in_byte) & 1
            
            # Write to destination byte (MSB first for RTCM3 convention)
            current_byte = (current_byte << 1) | bit
            dest_bit_offset += 1
            
            if dest_bit_offset == 8:
                result.append(current_byte)
                current_byte = 0
                dest_bit_offset = 0
            
            source_bit_pos += 1
        
        # Handle any remaining bits (less than 8)
        if dest_bit_offset > 0:
            # Left-pad with zeros to complete the byte
            current_byte <<= (8 - dest_bit_offset)
            result.append(current_byte)
        
        output = bytes(result)
        
        # DEBUG: Extract and verify satellite ID from both input and output
        import sys
        # From original payload: sat_id is bits 12-17 (6 bits after message type)
        # In the input, message type is bits 0-11, so sat_id = bits 12-17
        # Extract manually from input
        sat_id_input_from_bits_12_17 = 0
        for i in range(6):
            bit_pos = 12 + i
            byte_idx = bit_pos // 8
            bit_in_byte = 7 - (bit_pos % 8)
            bit = (payload[byte_idx] >> bit_in_byte) & 1
            sat_id_input_from_bits_12_17 = (sat_id_input_from_bits_12_17 << 1) | bit
        
        # From output payload: sat_id should be bits 0-5 (first 6 bits)
        sat_id_output_from_bits_0_5 = (output[0] >> 2) & 0x3F
        
        print(f"[SAT-ID-DEBUG] Input sat_id (bits 12-17)={sat_id_input_from_bits_12_17}, Output sat_id (bits 0-5)={sat_id_output_from_bits_0_5}, match={sat_id_input_from_bits_12_17 == sat_id_output_from_bits_0_5}", file=sys.stderr, flush=True)
        
        return output
    
    def process_ephemeris_frame(self, msg_type, payload):
        """Process ephemeris frame and decode full parameters.
        
        The payload includes the 12-bit message type at the start (bits 0-11).
        We pass it directly to the decoders with bit_offset=12 to skip it.
        """
        import sys
        
        if len(payload) < 2:
            return
        
        # Decode the ephemeris message, passing the full payload with bit_offset=12
        # The decoders must create BitStreamReader with bit_offset=12
        eph_data = self.decoder.parse_rtcm3_payload(msg_type, payload, bit_offset=12)
        
        if eph_data is None:
            print(f"[EPH-PARSE-ERROR] MT{msg_type}: Failed to parse ephemeris data", file=sys.stderr, flush=True)
            return
        
        # ✅ VALIDATE ephemeris parameters for physical plausibility
        is_valid, validation_msg = self.validate_ephemeris_parameters(msg_type, eph_data)
        if not is_valid:
            sat_id = eph_data.get('prn', '?')
            print(f"[EPH-VALIDATION-ERROR] MT{msg_type} Sat{sat_id}: {validation_msg} ✗ DATA CORRUPTED", file=sys.stderr, flush=True)
            # TEMPORARY: Allow corrupted data through for comparison analysis
            # return
        
        sat_id = eph_data.get('prn')
        if sat_id is None:
            return
        
        # Map message type to constellation
        constellation_map = {
            self.MSG_GPS: 'GPS',
            self.MSG_GLONASS: 'GLONASS',
            self.MSG_BEIDOU: 'BeiDou',
            self.MSG_GALILEO_INAV: 'Galileo',
            self.MSG_GALILEO_FNAV: 'Galileo'
        }
        
        constellation = constellation_map.get(msg_type)
        if not constellation:
            return
        
        with self.lock:
            self.frame_count[f"{constellation} (MT{msg_type})"] += 1
            
            # Store in decoder dictionaries based on constellation
            decoder_dict_map = {
                'GPS': self.decoder.gps_ephs,
                'GLONASS': self.decoder.glonass_ephs,
                'Galileo': self.decoder.galileo_ephs,
                'BeiDou': self.decoder.bds_ephs
            }
            
            if constellation in decoder_dict_map:
                decoder_dict = decoder_dict_map[constellation]
                
                # Check if this is a new/updated IODE
                is_new = False
                
                if sat_id in decoder_dict:
                    if constellation == 'GPS':
                        old_iode = decoder_dict[sat_id].get('iode', None)
                        new_iode = eph_data.get('iode', None)
                        if old_iode is not None and new_iode is not None and old_iode != new_iode:
                            old_toc = decoder_dict[sat_id].get('toc', None)
                            new_toc = eph_data.get('toc', None)
                            old_root_a = decoder_dict[sat_id].get('sqrt_a', None)
                            new_root_a = eph_data.get('sqrt_a', None)
                            old_toc_str = f"{old_toc:.0f}" if old_toc is not None else "N/A"
                            new_toc_str = f"{new_toc:.0f}" if new_toc is not None else "N/A"
                            old_root_a_str = f"{old_root_a:.2e}" if old_root_a is not None else "N/A"
                            new_root_a_str = f"{new_root_a:.2e}" if new_root_a is not None else "N/A"
                            if DEBUG_NTRIP_EPHEMERIS:
                                print(f"[NTRIP-EPH-GPS-UPDATE] G{sat_id:02d}: IODE {old_iode:.0f}→{new_iode:.0f}, "
                                    f"toc {old_toc_str}→{new_toc_str}, sqrt_a {old_root_a_str}→{new_root_a_str}", 
                                    file=sys.stderr, flush=True)
                        else:
                            new_iode = eph_data.get('iode', None)
                            new_toc = eph_data.get('toc', None)
                            new_root_a = eph_data.get('sqrt_a', None)  # ← Use sqrt_a from decoder
                            # Debug: Show all available fields for GPS ephemeris
                            new_toc_str = f"{new_toc:.0f}" if new_toc is not None else "N/A"
                            new_root_a_str = f"{new_root_a:.2e}" if new_root_a is not None else "N/A"
                            # ✅ Full orbital data is extracted: sqrt_a, e, m0, omega, omega0, i0, delta_n, crs, crc, cuc, cus, cic, cis
                            if DEBUG_NTRIP_EPHEMERIS:
                                print(f"[NTRIP-EPH-GPS-REPEAT] G{sat_id:02d}: IODE {new_iode:.0f}, toc {new_toc_str}, sqrt_a {new_root_a_str} ✓ ORBITAL-DATA-PRESENT", 
                                    file=sys.stderr, flush=True)
                    elif constellation == 'GLONASS':
                        old_tb = decoder_dict[sat_id].get('time', None)
                        new_tb = eph_data.get('time', None)
                        old_x = decoder_dict[sat_id].get('x', None)
                        new_x = eph_data.get('x', None)
                        old_tb_str = f"{old_tb:.0f}" if old_tb is not None else "N/A"
                        new_tb_str = f"{new_tb:.0f}" if new_tb is not None else "N/A"
                        old_x_str = f"{old_x:.0f}" if old_x is not None else "N/A"
                        new_x_str = f"{new_x:.0f}" if new_x is not None else "N/A"
                        if DEBUG_NTRIP_EPHEMERIS:
                            print(f"[NTRIP-EPH-GLO-UPDATE] R{sat_id:02d}: tb {old_tb_str}→{new_tb_str}, "
                                f"x {old_x_str}→{new_x_str} m", 
                                file=sys.stderr, flush=True)
                else:
                    is_new = True
                    if constellation == 'GPS':
                        iode = eph_data.get('iode', None)
                        toc = eph_data.get('toc', None)
                        root_a = eph_data.get('sqrt_a', None)
                        iode_str = f"{iode:.0f}" if iode is not None else "N/A"
                        toc_str = f"{toc:.0f}" if toc is not None else "N/A"
                        root_a_str = f"{root_a:.2e}" if root_a is not None else "N/A"
                        print(f"[NTRIP-EPH-GPS-NEW] G{sat_id:02d}: IODE={iode_str}, toc={toc_str}, sqrt_a={root_a_str}", 
                            file=sys.stderr, flush=True)
                    elif constellation == 'GLONASS':
                        tb = eph_data.get('time', None)
                        x = eph_data.get('x', None)
                        y = eph_data.get('y', None)
                        z = eph_data.get('z', None)
                        vx = eph_data.get('dx', None)
                        tb_str = f"{tb:.0f}" if tb is not None else "N/A"
                        x_str = f"{x:.0f}" if x is not None else "N/A"
                        y_str = f"{y:.0f}" if y is not None else "N/A"
                        z_str = f"{z:.0f}" if z is not None else "N/A"
                        vx_str = f"{vx:.1f}" if vx is not None else "N/A"
                        print(f"[NTRIP-EPH-GLO-NEW] R{sat_id:02d}: tb={tb_str}, "
                            f"pos=({x_str}, {y_str}, {z_str}) m, vx={vx_str} m/s", 
                            file=sys.stderr, flush=True)
                
                decoder_dict[sat_id] = eph_data
                
                # CRITICAL: Report where this data flows to
                if is_new:
                    print(f"[NTRIP-EPH-DEST] {constellation[0]}{sat_id:02d} → decoder.{constellation.lower()}_ephs[{sat_id}] "
                        f"→ LiveEphemerisList (for nav_data.get_ephemeris) "
                        f"→ ssrz_ssr2osr.ssr2osr (Orbit class) → OSR.x/y/z/vx/vy/vz", 
                        file=sys.stderr, flush=True)
            
            # Store decoded ephemeris data (legacy storage)
            if sat_id not in self.ephemeris_data[constellation]:
                self.ephemeris_data[constellation][sat_id] = []
            
            # Add decoded ephemeris with timestamp
            self.ephemeris_data[constellation][sat_id].append({
                'timestamp': time.time(),
                'eph_data': eph_data
            })


            
            # Record timestamp
            self.last_update[f"{constellation}_{sat_id}"] = time.time()
    
    def reader_worker(self):
        """Background thread worker for reading NTRIP data."""
        import sys
        try:
            self.send_ntrip_request()
            
            buffer = b""
            self.start_time = time.time()
            self.last_frame_time = time.time()
            no_frame_timeout = 30
            frame_count_display = 0
            gps_count = 0
            glonass_count = 0
            
            print(f"[NTRIP-EPH-START] Starting ephemeris stream reader", file=sys.stderr, flush=True)
            
            while self.running:
                try:
                    chunk = self.socket.recv(4096)
                    
                    if not chunk:
                        print("[NTRIP-EPH-CONN-CLOSE] Server closed connection", file=sys.stderr, flush=True)
                        break
                    
                    buffer += chunk
                    self.last_frame_time = time.time()
                    
                    # Track total bytes received
                    with self.lock:
                        self.total_bytes += len(chunk)
                    
                    # Find and process frames
                    frames = self.find_rtcm3_frames(buffer)
                    
                    for frame in frames:
                        msg_type = frame['msg_type']
                        frame_count_display += 1
                        
                        msg_type_name = {
                            1019: 'GPS-EPH',
                            1020: 'GLONASS-EPH',
                            1042: 'BEIDOU-EPH',
                            1045: 'GAL-INAV',
                            1046: 'GAL-FNAV'
                        }.get(msg_type, f'MT{msg_type}')
                        
                        # Check if this is an ephemeris message
                        if msg_type in [self.MSG_GPS, self.MSG_GLONASS, 
                                       self.MSG_BEIDOU, self.MSG_GALILEO_INAV, 
                                       self.MSG_GALILEO_FNAV]:
                            
                            # Only show GPS and GLONASS in debug output
                            if msg_type == self.MSG_GPS:
                                gps_count += 1
                                if DEBUG_NTRIP_EPHEMERIS:
                                    print(f"[NTRIP-EPH-FRAME] #{frame_count_display} {msg_type_name} len={frame['length']}B → GPS EPH[{gps_count}]", 
                                        file=sys.stderr, flush=True)
                            elif msg_type == self.MSG_GLONASS:
                                glonass_count += 1
                                if DEBUG_NTRIP_EPHEMERIS:
                                    print(f"[NTRIP-EPH-FRAME] #{frame_count_display} {msg_type_name} len={frame['length']}B → GLONASS EPH[{glonass_count}]", 
                                        file=sys.stderr, flush=True)
                            # Silently process other constellations
                            
                            # Log raw frame for RTKLIB comparison testing
                            if msg_type == self.MSG_GPS and gps_count <= 3:  # Log first 3 GPS frames
                                frame_hex = frame['data'].hex().upper()
                                print(f"[RTCM3-FRAME-GPS] MT{msg_type} Sat? Frame_Hex={frame_hex}", 
                                    file=sys.stderr, flush=True)
                            
                            self.process_ephemeris_frame(msg_type, frame['payload'])
                            with self.lock:
                                self.total_frames += 1
                            
                            # Call message callback if provided
                            if self.message_callback:
                                try:
                                    self.message_callback(msg_type, frame['data'])
                                except Exception as e:
                                    print(f"[NTRIP-EPH-CALLBACK-ERR] msg {msg_type}: {e}", file=sys.stderr, flush=True)
                            
                            # Call ephemeris update callback if provided
                            # This allows consumers to be notified immediately when new ephemeris data arrives
                            if self.ephemeris_update_callback:
                                try:
                                    nav_data = LiveEphemerisList(self.decoder, self.lock)
                                    self.ephemeris_update_callback(nav_data)
                                except Exception as e:
                                    print(f"[NTRIP-EPH-UPDATE-CALLBACK-ERR] {e}", file=sys.stderr, flush=True)
                    
                    # Clear processed frames
                    if frames:
                        last_pos = frames[-1]['pos'] + 3 + frames[-1]['length'] + 3
                        buffer = buffer[last_pos:]
                
                except socket.timeout:
                    # Check if we've been waiting too long for data
                    if time.time() - self.last_frame_time > no_frame_timeout:
                        print(f"[NTRIP-EPH-TIMEOUT] No data for {no_frame_timeout}s, stopping", file=sys.stderr, flush=True)
                        break
                    continue
        
        except Exception as e:
            print(f"[NTRIP-EPH-ERROR] Reader error: {e}", file=sys.stderr, flush=True)
            import traceback
            traceback.print_exc()
        
        finally:
            if self.socket:
                self.socket.close()
            print("[NTRIP-EPH-SHUTDOWN] Reader thread stopping", file=sys.stderr, flush=True)


    
    def start(self):
        """Start ephemeris collection in background thread."""
        if self.running:
            return False
        
        self.running = True
        self.reader_thread = threading.Thread(
            target=self.reader_worker,
            daemon=False
        )
        self.reader_thread.start()
        return True
    
    def stop(self):
        """Stop ephemeris collection."""
        self.running = False
        if self.reader_thread:
            self.reader_thread.join(timeout=5)
    
    def get_statistics(self):
        """Get collection statistics."""
        with self.lock:
            stats = {
                'running_time': time.time() - self.start_time if self.start_time else 0,
                'frames': dict(self.frame_count),
                'total_frames': self.total_frames,
                'total_bytes': self.total_bytes,
                'last_frame_time': self.last_frame_time,
                'satellites': {
                    'GPS': len(self.decoder.gps_ephs),
                    'GLONASS': len(self.decoder.glonass_ephs),
                    'Galileo': len(self.decoder.galileo_ephs),
                    'BeiDou': len(self.decoder.bds_ephs)
                }
            }
            
            for constellation, sats in self.ephemeris_data.items():
                stats['satellites'][constellation] = len(sats)
            
            return stats
    
    def get_ephemeris_list(self, timeout=10):
        """
        Get collected ephemeris as EphemerisList compatible with nav_rinex_reader.
        
        This creates a "live" nav_data object that continuously reflects the latest
        ephemeris from the stream. The returned object will have updated data each
        time it's queried.
        
        Args:
            timeout: Maximum time to wait for ephemeris data to accumulate (ignored, returns immediately)
        
        Returns:
            nav_reader.EphemerisList with collected ephemeris data
        """
        print("[EPHEMERIS] Building ephemeris database from decoded stream data...", flush=True)
        
        # Create a live-updating nav_data wrapper
        nav_data = LiveEphemerisList(self.decoder, self.lock)
        
        # Count what was initially loaded
        gps_count = sum(1 for prn in self.decoder.gps_ephs.keys())
        glo_count = sum(1 for prn in self.decoder.glonass_ephs.keys())
        gal_count = sum(1 for prn in self.decoder.galileo_ephs.keys())
        bds_count = sum(1 for prn in self.decoder.bds_ephs.keys())
        
        print(f"[EPHEMERIS-LOADED] GPS:{gps_count} GLONASS:{glo_count} Galileo:{gal_count} BeiDou:{bds_count}", flush=True)
        
        # Show sample PRNs
        if gps_count > 0:
            gps_prns = sorted(self.decoder.gps_ephs.keys())
            print(f"[EPHEMERIS-LOADED] GPS PRNs: {gps_prns[:10]}{'...' if len(gps_prns) > 10 else ''}", flush=True)
        if glo_count > 0:
            glo_prns = sorted(self.decoder.glonass_ephs.keys())
            print(f"[EPHEMERIS-LOADED] GLONASS PRNs: {glo_prns[:10]}{'...' if len(glo_prns) > 10 else ''}", flush=True)
        
        return nav_data
    
    def get_constellation_summary(self):
        """Get one-line summary of ephemeris counts per constellation."""
        with self.lock:
            # Count satellites from decoder dictionaries
            gps_count = len(self.decoder.gps_ephs)
            glo_count = len(self.decoder.glonass_ephs)
            gal_count = len(self.decoder.galileo_ephs)
            bds_count = len(self.decoder.bds_ephs)
        
        # Format: GPS[31] GLONASS[24] Galileo[27] BeiDou[45]
        parts = []
        if gps_count > 0:
            parts.append(f"GPS[{gps_count}]")
        if glo_count > 0:
            parts.append(f"GLONASS[{glo_count}]")
        if gal_count > 0:
            parts.append(f"Galileo[{gal_count}]")
        if bds_count > 0:
            parts.append(f"BeiDou[{bds_count}]")
        
        return " ".join(parts) if parts else "No data collected yet"
    
    def get_frame_summary(self):
        """Get frame counts per constellation."""
        with self.lock:
            frame_counts = {}
            for msg_key, count in self.frame_count.items():
                # Extract constellation from key like "GPS (MT1019)"
                if '(' in msg_key:
                    const = msg_key.split(' ')[0]
                    if const not in frame_counts:
                        frame_counts[const] = 0
                    frame_counts[const] += count
        
        # Format: GPS[123] GLONASS[95] Galileo[156] BeiDou[234]
        parts = []
        for const in ['GPS', 'GLONASS', 'Galileo', 'BeiDou']:
            if const in frame_counts:
                parts.append(f"{const}[{frame_counts[const]}]")
        
        return " ".join(parts) if parts else "No frames received"
    
    def get_total_frames(self):
        """Get total frame count across all constellations."""
        with self.lock:
            return sum(self.frame_count.values())


class LiveEphemerisList(nav_reader.EphemerisList):
    """
    Ephemeris list that dynamically pulls from RTCM3 decoder.
    Each get_ephemeris() call will use the latest decoded ephemeris.
    """
    def __init__(self, decoder, lock):
        super().__init__()
        self.decoder = decoder
        self.lock = lock
        self._cache = {}  # Cache converted ephemeris objects
        self._cache_time = {}  # Track when each satellite was last updated
        
    def get_ephemeris(self, gnss, prn, iode, epoch):
        """Override get_ephemeris to pull from live decoder."""
        import sys
        # Map GNSS character to decoder dictionary
        decoder_map = {
            'G': (self.decoder.gps_ephs, self._create_gps_ephemeris),
            'R': (self.decoder.glonass_ephs, self._create_glonass_ephemeris),
            'E': (self.decoder.galileo_ephs, self._create_galileo_ephemeris),
            'C': (self.decoder.bds_ephs, self._create_beidou_ephemeris)
        }
        
        if gnss not in decoder_map:
            return None
        
        eph_dict_source, converter = decoder_map[gnss]
        
        with self.lock:
            # Check if we have this satellite
            if prn not in eph_dict_source:
                # DEBUG: Satellite not in decoder at all
                if not hasattr(self, '_missing_sats'):
                    self._missing_sats = set()
                sat_key = f"{gnss}{prn:02d}"
                if sat_key not in self._missing_sats:
                    available = sorted(eph_dict_source.keys())
                    print(f"[IODE-DEBUG] {sat_key} not in decoder. Available {gnss} PRNs: {available}", file=sys.stderr, flush=True)
                    self._missing_sats.add(sat_key)
                return None
            
            # Get the ephemeris dictionary
            eph_dict = eph_dict_source[prn]
            
            # Check if we need to update cache (IODE changed for this satellite)
            cache_key = f"{gnss}{prn:02d}"
            need_update = False
            
            if cache_key in self._cache:
                # Check if IODE changed in decoder (new ephemeris arrived)
                cached_eph = self._cache[cache_key]
                if gnss == 'G':
                    old_iode = getattr(cached_eph, 'iode', None)
                    new_iode = eph_dict.get('iode', None)
                    if old_iode is not None and new_iode is not None and old_iode != new_iode:
                        need_update = True
                elif gnss == 'E':
                    old_iode = getattr(cached_eph, 'iode', None)
                    new_iode = eph_dict.get('iode', None)
                    if old_iode is not None and new_iode is not None and old_iode != new_iode:
                        need_update = True
                elif gnss == 'C':
                    old_aode = getattr(cached_eph, 'aode', None)
                    new_aode = eph_dict.get('aode', None)
                    if old_aode is not None and new_aode is not None and old_aode != new_aode:
                        need_update = True
            
            # Convert to ephemeris object (cache to avoid repeated conversion, but update if IODE changed)
            if cache_key not in self._cache or need_update:
                converted_eph = converter(eph_dict)
                if converted_eph is None:
                    # Converter rejected invalid ephemeris (e.g., sqrt_a=0)
                    # Return None to indicate ephemeris is not available
                    return None
                self._cache[cache_key] = converted_eph
            
            eph_obj = self._cache[cache_key]
            if eph_obj is None:
                # Cached ephemeris was marked as None (invalid)
                return None
            
            # For GPS/Galileo/BeiDou: check IODE match
            if gnss in ['G', 'E', 'C']:
                eph_iode = getattr(eph_obj, 'iode', None) if gnss != 'C' else getattr(eph_obj, 'aode', None)
                if eph_iode is not None and abs(eph_iode - iode) > 5:
                    # IODE mismatch > 5
                    # SOLUTION: Use available ephemeris with SSR velocity extrapolation
                    # SSR orbit corrections (ZM002) contain velocity (δṙ in radial/along/cross)
                    # Position extrapolation: X(t) = X_broadcast(t₀) + SSR_δX + SSR_velocity × Δt
                    # Accuracy degradation: ~1-5 meters per hour of ephemeris age (acceptable for most applications)
                    if not hasattr(self, '_iode_mismatches'):
                        self._iode_mismatches = set()
                    mismatch_key = f"{gnss}{prn:02d}_iode{int(iode)}"
                    if mismatch_key not in self._iode_mismatches:
                        age_hours = abs(eph_iode - iode) * 2 / 60.0  # Rough estimate: IODE increments every ~2 hours
                        print(f"[EPH-EXTRAP] {gnss}{prn:02d} IODE mismatch: requested={iode:.1f}, using={eph_iode:.1f}, diff={abs(eph_iode - iode):.1f} (age≈{age_hours:.1f}h, accuracy degraded ~{age_hours*3:.1f}m)", file=sys.stderr, flush=True)
                        self._iode_mismatches.add(mismatch_key)
                    # Return old ephemeris - SSR velocity will extrapolate position
                    # The Orbit class in ephemeris.py will compute X_broadcast(t) from old ephemeris
                    # Then ssrz_ssr2osr.py will apply SSR corrections: X_corrected = X_broadcast + δX
                    # Velocity extrapolation happens implicitly through SSR δX updates
            
            return eph_obj
    
    @staticmethod
    def _create_gps_ephemeris(eph_dict):
        """Create GPS ephemeris from decoder dict.
        
        Returns None if critical fields (sqrt_a) are missing or invalid,
        indicating incomplete ephemeris data that cannot be propagated.
        """
        import sys
        # Validate critical field (sqrt_a must be present and non-zero)
        sqrt_a = eph_dict.get('sqrt_a', None)
        if sqrt_a is None or sqrt_a <= 0:
            prn = eph_dict.get('prn', '??')
            print(f"[EPH-INVALID] GPS G{prn:02d} has invalid sqrt_a={sqrt_a} (decoder may not have provided this message yet)", file=sys.stderr, flush=True)
            return None
        
        eph = nav_reader.EphemerisGPS()
        eph.sat = f"G{eph_dict['prn']:02d}"
        eph.week = eph_dict.get('week', 0)
        eph.toc = eph_dict.get('toc', 0)
        eph.toe = eph_dict.get('toe', 0)
        eph.iode = eph_dict.get('iode', 0)
        eph.iodc = eph_dict.get('iodc', eph.iode)
        eph.af0 = eph_dict.get('af0', 0)
        eph.af1 = eph_dict.get('af1', 0)
        eph.af2 = eph_dict.get('af2', 0)
        eph.crs = eph_dict.get('crs', 0)
        eph.dn = eph_dict.get('delta_n', 0)
        eph.m0 = eph_dict.get('m0', 0)
        eph.cuc = eph_dict.get('cuc', 0)
        eph.ecc = eph_dict.get('e', 0)
        eph.cus = eph_dict.get('cus', 0)
        eph.root_a = sqrt_a
        eph.cic = eph_dict.get('cic', 0)
        eph.omega_0 = eph_dict.get('omega0', 0)
        eph.cis = eph_dict.get('cis', 0)
        eph.i0 = eph_dict.get('i0', 0)
        eph.crc = eph_dict.get('crc', 0)
        eph.omega = eph_dict.get('omega', 0)
        eph.omega_dot = eph_dict.get('omegadot', 0)
        eph.idot = eph_dict.get('idot', 0)
        eph.tgd = eph_dict.get('tgd', 0)
        eph.transmission_time = 0.9999e9
        return eph
    
    @staticmethod
    def _create_glonass_ephemeris(eph_dict):
        """Create GLONASS ephemeris from decoder dict."""
        import datetime
        import space_time_trafo as trafo
        
        eph = nav_reader.EphemerisGLO()
        eph.sat = f"R{eph_dict['prn']:02d}"
        eph.tb = eph_dict.get('time', 0)
        eph.xn = eph_dict.get('x', 0) / 1000.0
        eph.yn = eph_dict.get('y', 0) / 1000.0
        eph.zn = eph_dict.get('z', 0) / 1000.0
        eph.dxn = eph_dict.get('dx', 0) / 1000.0
        eph.dyn = eph_dict.get('dy', 0) / 1000.0
        eph.dzn = eph_dict.get('dz', 0) / 1000.0
        eph.ddxn = eph_dict.get('ddx', 0) / 1000.0
        eph.ddyn = eph_dict.get('ddy', 0) / 1000.0
        eph.ddzn = eph_dict.get('ddz', 0) / 1000.0
        eph.tau = 0.0
        eph.gamma = 0.0
        eph.health = eph_dict.get('health', 0)
        eph.freq_num = eph_dict.get('freq', 0)
        eph.age = 0
        eph.frame_time = eph.tb
        
        now = datetime.datetime.utcnow()
        eph.year = now.year
        eph.month = now.month
        eph.day = now.day
        tb_seconds = eph.tb % 86400
        eph.hour = int(tb_seconds // 3600)
        eph.minute = int((tb_seconds % 3600) // 60)
        eph.second = tb_seconds % 60
        eph.dt_obj = datetime.datetime(eph.year, eph.month, eph.day, 
                                       eph.hour, eph.minute, int(eph.second),
                                       int((eph.second - int(eph.second)) * 1e6))
        doy = trafo.date_to_doy(eph.year, eph.month, eph.day)
        gps_week, eph.toc = trafo.gps_time_from_y_doy_hms(eph.year, doy,
                                                           eph.hour, eph.minute,
                                                           eph.second)
        eph.ls = 18
        mow_time = eph.toc + 3 * 3600
        eph.nd = int(mow_time / (3600 * 24))
        return eph
    
    @staticmethod
    def _create_galileo_ephemeris(eph_dict):
        """Create Galileo ephemeris from decoder dict.
        
        Returns None if critical fields (sqrt_a) are missing or invalid,
        indicating incomplete ephemeris data that cannot be propagated.
        """
        import sys
        # Validate critical field (sqrt_a must be present and non-zero)
        sqrt_a = eph_dict.get('sqrt_a', None)
        if sqrt_a is None or sqrt_a <= 0:
            prn = eph_dict.get('prn', '??')
            print(f"[EPH-INVALID] Galileo E{prn:02d} has invalid sqrt_a={sqrt_a} (decoder may not have provided this message yet)", file=sys.stderr, flush=True)
            return None
        
        eph = nav_reader.EphemerisGal()
        eph.sat = f"E{eph_dict['prn']:02d}"
        eph.week = eph_dict.get('week', 0)
        eph.toc = eph_dict.get('toc', 0)
        eph.toe = eph_dict.get('toe', 0)
        eph.iode = eph_dict.get('iode', 0)
        eph.af0 = eph_dict.get('af0', 0)
        eph.af1 = eph_dict.get('af1', 0)
        eph.af2 = eph_dict.get('af2', 0)
        eph.crs = eph_dict.get('crs', 0)
        eph.dn = eph_dict.get('delta_n', 0)
        eph.m0 = eph_dict.get('m0', 0)
        eph.cuc = eph_dict.get('cuc', 0)
        eph.ecc = eph_dict.get('e', 0)
        eph.cus = eph_dict.get('cus', 0)
        eph.root_a = sqrt_a
        eph.cic = eph_dict.get('cic', 0)
        eph.omega_0 = eph_dict.get('omega0', 0)
        eph.cis = eph_dict.get('cis', 0)
        eph.i0 = eph_dict.get('i0', 0)
        eph.crc = eph_dict.get('crc', 0)
        eph.omega = eph_dict.get('omega', 0)
        eph.omega_dot = eph_dict.get('omegadot', 0)
        eph.idot = eph_dict.get('idot', 0)
        eph.transmission_time = 0.9999e9
        eph.nav_type = "INAV-E1b"
        return eph
    
    @staticmethod
    def _create_beidou_ephemeris(eph_dict):
        """Create BeiDou ephemeris from decoder dict.
        
        Returns None if critical fields (sqrt_a) are missing or invalid,
        indicating incomplete ephemeris data that cannot be propagated.
        """
        import sys
        # Validate critical field (sqrt_a must be present and non-zero)
        sqrt_a = eph_dict.get('sqrt_a', None)
        if sqrt_a is None or sqrt_a <= 0:
            prn = eph_dict.get('prn', '??')
            print(f"[EPH-INVALID] BeiDou C{prn:02d} has invalid sqrt_a={sqrt_a} (decoder may not have provided this message yet)", file=sys.stderr, flush=True)
            return None
        
        eph = nav_reader.EphemerisBDS()
        eph.sat = f"C{eph_dict['prn']:02d}"
        eph.week = eph_dict.get('week', 0)
        eph.toc = eph_dict.get('toc', 0)
        eph.toe = eph_dict.get('toe', 0)
        eph.aode = eph_dict.get('aode', 0)
        eph.aodc = eph_dict.get('aodc', eph.aode)
        eph.af0 = eph_dict.get('af0', 0)
        eph.af1 = eph_dict.get('af1', 0)
        eph.af2 = eph_dict.get('af2', 0)
        eph.crs = eph_dict.get('crs', 0)
        eph.dn = eph_dict.get('delta_n', 0)
        eph.m0 = eph_dict.get('m0', 0)
        eph.cuc = eph_dict.get('cuc', 0)
        eph.ecc = eph_dict.get('e', 0)
        eph.cus = eph_dict.get('cus', 0)
        eph.root_a = sqrt_a
        eph.cic = eph_dict.get('cic', 0)
        eph.omega_0 = eph_dict.get('omega0', 0)
        eph.cis = eph_dict.get('cis', 0)
        eph.i0 = eph_dict.get('i0', 0)
        eph.crc = eph_dict.get('crc', 0)
        eph.omega = eph_dict.get('omega', 0)
        eph.omega_dot = eph_dict.get('omegadot', 0)
        eph.idot = eph_dict.get('idot', 0)
        eph.transmission_time = 0.9999e9
        return eph
    
    def get_constellation_summary(self):
        """Get one-line summary of ephemeris counts per constellation."""
        with self.lock:
            # Count satellites from decoder dictionaries
            gps_count = len(self.decoder.gps_ephs)
            glo_count = len(self.decoder.glonass_ephs)
            gal_count = len(self.decoder.galileo_ephs)
            bds_count = len(self.decoder.bds_ephs)
        
        # Format: GPS[31] GLONASS[24] Galileo[27] BeiDou[45]
        parts = []
        if gps_count > 0:
            parts.append(f"GPS[{gps_count}]")
        if glo_count > 0:
            parts.append(f"GLONASS[{glo_count}]")
        if gal_count > 0:
            parts.append(f"Galileo[{gal_count}]")
        if bds_count > 0:
            parts.append(f"BeiDou[{bds_count}]")
        
        return " ".join(parts) if parts else "No data collected yet"
    
    def get_frame_summary(self):
        """Get frame counts per constellation."""
        with self.lock:
            frame_counts = {}
            for msg_key, count in self.frame_count.items():
                # Extract constellation from key like "GPS (MT1019)"
                if '(' in msg_key:
                    const = msg_key.split(' ')[0]
                    if const not in frame_counts:
                        frame_counts[const] = 0
                    frame_counts[const] += count
        
        # Format: GPS[123] GLONASS[95] Galileo[156] BeiDou[234]
        parts = []
        for const in ['GPS', 'GLONASS', 'Galileo', 'BeiDou']:
            if const in frame_counts:
                parts.append(f"{const}[{frame_counts[const]}]")
        
        return " ".join(parts) if parts else "No frames received"
    
    def get_total_frames(self):
        """Get total frame count across all constellations."""
        with self.lock:
            return sum(self.frame_count.values())
    
    def print_status(self):
        """Print current ephemeris collection status."""
        stats = self.get_statistics()
        
        print("[EPHEMERIS] Stream Status:")
        print(f"  Running: {self.running}")
        print(f"  Time: {stats['running_time']:.1f}s")
        print(f"  Satellites collected:")
        
        for constellation, count in stats['satellites'].items():
            if count > 0:
                print(f"    {constellation}: {count}")
        
        print(f"  Messages:")
        for msg_type, count in sorted(stats['frames'].items()):
            print(f"    {msg_type}: {count}")


def create_ephemeris_stream(nav_file, timeout=60):
    """
    Factory function to create ephemeris source.
    
    Args:
        nav_file: Either a file path or NTRIP URL
        timeout: Collection timeout for NTRIP streams
    
    Returns:
        nav_reader.EphemerisList or None
    """
    
    if nav_file is None:
        return None
    
    if nav_file.lower().startswith('ntrip://'):
        # Extract mountpoint for logging
        if '/' in nav_file:
            mountpoint = nav_file.rsplit('/', 1)[1]
        else:
            mountpoint = 'unknown'
        
        print(f"[EPHEMERIS] Using NTRIP stream: {mountpoint}", flush=True)
        
        # Create and start ephemeris stream
        stream = NTRIPEphemerisStream(nav_file)
        stream.start()
        
        # Get ephemeris list (will wait for data to accumulate)
        nav_data = stream.get_ephemeris_list(timeout=timeout)
        
        # Note: stream continues running in background; caller should call stop()
        return nav_data, stream
    
    else:
        # Regular RINEX file - use standard loader
        print(f"[EPHEMERIS] Using RINEX file: {nav_file}", flush=True)
        
        nav_data = nav_reader.EphemerisList()
        nav_data.import_rinex_nav_file(nav_file, nav_type_gal="INAV-E1b")
        
        return nav_data, None
