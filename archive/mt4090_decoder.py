#!/usr/bin/env python3
"""
MT4090 SSRZ Message Decoder
Analyzes Geo++ proprietary SSRZ (State Space Representation - Zentraler) messages
from the ZSS-EPH-DE stream.
"""

import socket
import sys
from collections import defaultdict
import time


class MT4090Decoder:
    """Decode and analyze MT4090 (Geo++ SSRZ) messages"""
    
    # SSRZ Message Type mapping (from documentation)
    SSRZ_TYPES = {
        1: "ZM001 - Metadata: Satellite Group Definition",
        2: "ZM002 - Low-Rate Corrections (Orbit, Clock, Code/Phase Bias)",
        3: "ZM003 - Gridded Ionosphere Correction",
        4: "ZM004 - Satellite-Dependent Regional Ionosphere",
        5: "ZM005 - Satellite-Dependent Regional Iono (continued)",
        6: "ZM006 - Global VTEC Ionosphere Correction",
        7: "ZM007 - Gridded Troposphere Correction",
        8: "ZM008 - Satellite-Dependent Regional Troposphere",
        9: "ZM009 - Satellite-Dependent Regional Tropo (continued)",
        11: "ZM011 - Satellite Group Definition",
        12: "ZM012 - GNSS Signal and Tracking Status",
        13: "ZM013 - Regional Satellite-Dependent Correction",
        14: "ZM014 - Earth Rotation and Polar Motion",
        15: "ZM015 - HR Satellite Clock Correction",
        16: "ZM016 - High-Rate Code/Phase Bias",
        24: "ZM024 - SSRZ Metadata",
    }
    
    GNSS_SYSTEMS = {
        0: "GPS",
        1: "GLONASS",
        2: "Galileo",
        3: "BeiDou",
        4: "QZSS",
        5: "SBAS",
        6: "NAVIC",
    }
    
    def __init__(self, verbose=False):
        self.verbose = verbose
        self.mt4090_messages = defaultdict(int)  # ZM type -> count
        self.subtypes = defaultdict(int)  # Subtype (4 bits) -> count
        self.frame_sizes = []
        self.stats = {
            'total_mt4090': 0,
            'total_frames_analyzed': 0,
            'parse_errors': 0,
            'subtype_7_count': 0,
            'other_subtypes': 0,
        }
    
    def parse_mt4090_frame(self, frame_data):
        """Parse a single MT4090 frame
        
        Frame structure:
        Byte 0: 0xD3 (preamble)
        Bytes 1-2: Reserved(2) + Frame Length(10)
        Bytes 3+: Payload
          Bytes 0-1 of payload: Message Type (12 bits) = 4090
          Bits 12-15: Message Subtype (4 bits)
          Bits 16+: Message content
        """
        if len(frame_data) < 9:
            return None
        
        if frame_data[0] != 0xD3:
            return None
        
        try:
            # Extract RTCM3 header
            length = ((frame_data[1] & 0x3F) << 8) | frame_data[2]
            
            if length + 6 != len(frame_data):
                return None
            
            # Extract payload
            payload = frame_data[3:3 + length]
            if len(payload) < 2:
                return None
            
            # Extract message type (12 bits)
            msg_type = ((payload[0] << 4) | (payload[1] >> 4)) & 0xFFF
            
            if msg_type != 4090:
                return None
            
            # Extract message subtype (4 bits)
            msg_subtype = payload[1] & 0x0F
            
            # Extract SSRZ message type (next 5 bits after subtype)
            # Bit layout: [MsgType(12)][SubType(4)][ZDF002(5-bit SSRZ type)]
            if len(payload) >= 3:
                # ZDF002 starts at bit 16 (within payload[2])
                zdf002 = (payload[2] >> 3) & 0x1F  # 5 bits
            else:
                zdf002 = None
            
            return {
                'msg_type': msg_type,
                'subtype': msg_subtype,
                'zdf002': zdf002,
                'frame_size': len(frame_data),
                'payload_size': length,
                'payload': payload,
            }
        except Exception as e:
            self.stats['parse_errors'] += 1
            if self.verbose:
                print(f"[ERROR] Parse error in MT4090 frame: {e}")
            return None
    
    def find_rtcm3_frames(self, data):
        """Find and extract RTCM3 frames from binary stream"""
        frames = []
        pos = 0
        
        while pos < len(data) - 5:
            if data[pos] == 0xD3:
                try:
                    length = ((data[pos+1] & 0x3F) << 8) | data[pos+2]
                    frame_size = length + 6
                    
                    if 6 <= frame_size <= 1500 and pos + frame_size <= len(data):
                        frames.append(data[pos:pos + frame_size])
                        pos += frame_size
                    else:
                        pos += 1
                except:
                    pos += 1
            else:
                pos += 1
        
        return frames
    
    def process_frame(self, frame):
        """Process a single frame and extract MT4090 if present"""
        result = self.parse_mt4090_frame(frame)
        
        if result is None:
            return False
        
        self.stats['total_mt4090'] += 1
        self.stats['total_frames_analyzed'] += 1
        
        # Track subtype distribution
        self.subtypes[result['subtype']] += 1
        
        if result['subtype'] == 7:
            self.stats['subtype_7_count'] += 1
            
            # Track SSRZ message types (ZDF002)
            if result['zdf002'] is not None:
                self.mt4090_messages[result['zdf002']] += 1
        elif result['subtype'] == 8:
            # Subtype 8: Unknown Geo++ proprietary format (possibly SSRZ-related)
            self.stats['subtype_7_count'] += 1
            
            # Try to extract ZDF002-like field for analysis
            if result['zdf002'] is not None:
                self.mt4090_messages[result['zdf002']] += 1
        else:
            self.stats['other_subtypes'] += 1
        
        # Track frame size
        self.frame_sizes.append(result['frame_size'])
        
        return True
    
    def print_summary(self):
        """Print analysis summary"""
        print("\n" + "="*80)
        print("MT4090 GEO++ SSRZ DECODER ANALYSIS")
        print("="*80)
        
        print(f"\nTotal MT4090 frames found: {self.stats['total_mt4090']}")
        print(f"Total frames analyzed: {self.stats['total_frames_analyzed']}")
        print(f"Parse errors: {self.stats['parse_errors']}")
        
        print(f"\nSubtype distribution:")
        print(f"  Subtype 7 (SSRZ): {self.stats['subtype_7_count']} ({100*self.stats['subtype_7_count']/max(1, self.stats['total_mt4090']):.1f}%)")
        print(f"  Other subtypes:   {self.stats['other_subtypes']} ({100*self.stats['other_subtypes']/max(1, self.stats['total_mt4090']):.1f}%)")
        
        if self.subtypes:
            print(f"\nSubtype breakdown:")
            for subtype in sorted(self.subtypes.keys()):
                print(f"  Subtype {subtype}: {self.subtypes[subtype]} frames")
        
        if self.mt4090_messages:
            print(f"\nSSRZ Message Types (ZDF002) distribution:")
            print(f"{'ZDF':<5} {'Type':<5} {'Description':<50} {'Count':<6} {'%':<6}")
            print("-" * 80)
            
            total = sum(self.mt4090_messages.values())
            for zdf002 in sorted(self.mt4090_messages.keys()):
                count = self.mt4090_messages[zdf002]
                percentage = 100 * count / total
                
                # ZDF002 value + 1 = ZM message type
                zm_num = zdf002 + 1
                description = self.SSRZ_TYPES.get(zm_num, "Unknown")
                
                print(f"{zdf002:<5} {zm_num:<5} {description:<50} {count:<6} {percentage:<6.1f}%")
        
        if self.frame_sizes:
            print(f"\nFrame size statistics:")
            print(f"  Min: {min(self.frame_sizes)} bytes")
            print(f"  Max: {max(self.frame_sizes)} bytes")
            print(f"  Avg: {sum(self.frame_sizes)/len(self.frame_sizes):.1f} bytes")
            print(f"  Total: {sum(self.frame_sizes)} bytes")
        
        print("\n" + "="*80)


class NTRIPClient:
    """Simple NTRIP client"""
    
    def __init__(self, host, port, mountpoint, timeout=30):
        self.host = host
        self.port = port
        self.mountpoint = mountpoint
        self.timeout = timeout
        self.socket = None
        self.connected = False
    
    def connect(self):
        """Connect to NTRIP caster"""
        try:
            print(f"[NTRIP] Connecting to {self.host}:{self.port}/{self.mountpoint}...")
            self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.socket.settimeout(self.timeout)
            self.socket.connect((self.host, self.port))
            
            # Send NTRIP request
            request = f"GET /{self.mountpoint} HTTP/1.0\r\nUser-Agent: MT4090Analyzer/1.0\r\n\r\n"
            self.socket.sendall(request.encode())
            
            # Skip HTTP headers
            response = b""
            while b"\r\n\r\n" not in response:
                chunk = self.socket.recv(4096)
                if not chunk:
                    raise ConnectionError("Connection closed while reading headers")
                response += chunk
            
            self.connected = True
            print(f"[NTRIP] ✓ Connected")
            return True
        except Exception as e:
            print(f"[NTRIP] ✗ Connection failed: {e}")
            return False
    
    def read_data(self, size=4096):
        """Read data from stream"""
        if not self.connected:
            return None
        try:
            return self.socket.recv(size)
        except:
            return None
    
    def close(self):
        """Close connection"""
        if self.socket:
            self.socket.close()
            self.connected = False


def main():
    import argparse
    
    parser = argparse.ArgumentParser(description='MT4090 Geo++ SSRZ Decoder')
    parser.add_argument('--duration', type=int, default=60, help='Duration in seconds')
    parser.add_argument('--verbose', action='store_true', help='Verbose output')
    parser.add_argument('--host', default='caster.gepos.sapos.de', help='NTRIP host')
    parser.add_argument('--port', type=int, default=2101, help='NTRIP port')
    parser.add_argument('--mountpoint', default='ZSS-EPH-DE', help='NTRIP mountpoint')
    
    args = parser.parse_args()
    
    # Create decoder
    decoder = MT4090Decoder(verbose=args.verbose)
    
    # Connect to NTRIP
    client = NTRIPClient(args.host, args.port, args.mountpoint)
    if not client.connect():
        sys.exit(1)
    
    print(f"[SCAN] Analyzing MT4090 messages for {args.duration} seconds...")
    
    start_time = time.time()
    buffer = b""
    
    try:
        while time.time() - start_time < args.duration:
            # Read data
            chunk = client.read_data(4096)
            if not chunk:
                break
            
            buffer += chunk
            
            # Extract frames
            frames = decoder.find_rtcm3_frames(buffer)
            
            # Process frames
            for frame in frames:
                decoder.process_frame(frame)
            
            # Keep unprocessed data
            if frames:
                last_frame_end = 0
                for frame in frames:
                    frame_end = buffer.find(frame) + len(frame)
                    last_frame_end = max(last_frame_end, frame_end)
                buffer = buffer[last_frame_end:]
    
    except KeyboardInterrupt:
        print("\n[SCAN] Interrupted by user")
    
    finally:
        client.close()
    
    # Print summary
    decoder.print_summary()


if __name__ == "__main__":
    main()
