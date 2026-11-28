#!/usr/bin/env python3
"""
Analyze MT4090+ SSR message structure to identify message subtypes.

This script connects to ZSS-EPH-DE and extracts the internal structure
of MT4090 (SSR) messages to identify what Geo++ message types (ZM0xx)
are being broadcast.
"""

import socket
import time
import sys
from datetime import datetime, timezone
from collections import defaultdict


class NTRIPClient:
    """Basic NTRIP client."""
    
    def __init__(self, host, port=2101):
        self.host = host
        self.port = port
        self.socket = None
        self.connected = False
        
    def connect(self, mountpoint, username=None, password=None):
        """Connect to NTRIP caster."""
        try:
            self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.socket.settimeout(10)
            self.socket.connect((self.host, self.port))
            
            # Build request
            request = f"GET /{mountpoint} HTTP/1.0\r\n"
            request += f"Host: {self.host}:{self.port}\r\n"
            request += "User-Agent: NTRIP Python Client/1.0\r\n"
            
            if username and password:
                import base64
                auth = base64.b64encode(f"{username}:{password}".encode()).decode()
                request += f"Authorization: Basic {auth}\r\n"
            
            request += "Connection: close\r\n\r\n"
            
            self.socket.sendall(request.encode())
            
            # Read response
            response = self.socket.recv(1024).decode('latin-1', errors='ignore')
            if '200' in response or 'RTCM3' in response:
                self.connected = True
                return True
            return False
            
        except Exception as e:
            print(f"[NTRIP] Connection failed: {e}")
            return False
            
    def read_data(self, timeout=5):
        """Read data from socket."""
        if not self.socket:
            return None
        try:
            self.socket.settimeout(timeout)
            data = self.socket.recv(4096)
            return data if data else None
        except socket.timeout:
            return None
        except Exception:
            self.connected = False
            return None
            
    def disconnect(self):
        """Close connection."""
        if self.socket:
            self.socket.close()
            self.connected = False


def extract_rtcm_frames(data, buffer):
    """Extract RTCM frames from byte stream."""
    buffer += data
    frames = []
    
    while len(buffer) >= 6:  # Minimum frame size
        # Look for preamble
        if buffer[0] != 0xD3:
            buffer = buffer[1:]
            continue
            
        # Extract length
        if len(buffer) < 3:
            break
            
        msg_len = ((buffer[1] & 0x03) << 8) | buffer[2]
        total_len = 6 + msg_len  # preamble + 2 header + msg + 3 CRC
        
        if len(buffer) < total_len:
            break
            
        # Extract frame
        frame = buffer[:total_len]
        
        # Extract message type (bits 0-11 of message data)
        if len(frame) >= 6:
            msg_word = ((frame[3] & 0x3F) << 6) | ((frame[4] >> 2) & 0x3F)
            msg_type = msg_word & 0xFFF
        else:
            msg_type = 0
        
        frames.append((msg_type, frame))
        buffer = buffer[total_len:]
    
    return frames, buffer


def analyze_mt4090_structure(msg_data):
    """Analyze MT4090 SSR message structure.
    
    SSR messages have internal structure:
    - Message type (12 bits)
    - SSR Epoch Time (20 bits)
    - SSR Update Interval (4 bits)
    - Multiple Update Indicator (1 bit)
    - Satellite mask / Signal mask
    - Message-specific data
    
    For Geo++ SSRZ format, the structure includes:
    - Message type identifier (e.g., "ZM001")
    - Timing information
    - Correction data
    """
    
    if len(msg_data) < 4:
        return None
    
    try:
        # Extract message type (first 2 bytes after RTCM header)
        # RTCM structure: [preamble(1) | reserved+length(2) | data...]
        # Skip RTCM header (3 bytes)
        
        if len(msg_data) < 7:
            return None
        
        # Message type is in bits 0-11 after preamble+length
        msg_word = int.from_bytes(msg_data[3:5], 'big')
        msg_type_number = (msg_word >> 4) & 0xFFF
        
        # For SSR (MT 4090-4100 range), check internal message structure
        if 4090 <= msg_type_number <= 4100:
            # Next bytes contain SSR-specific data
            # Byte 5-6: SSR Message Type and Epoch Time
            if len(msg_data) >= 6:
                ssr_msg_type = msg_data[5]  # Could be ZM type identifier
                ssr_epoch = int.from_bytes(msg_data[6:8], 'big') if len(msg_data) >= 8 else 0
                
                return {
                    'rtcm_type': msg_type_number,
                    'ssr_msg_type': ssr_msg_type,
                    'ssr_epoch': ssr_epoch,
                    'raw_bytes': msg_data[:min(20, len(msg_data))]
                }
        
        return None
        
    except Exception as e:
        return None


def main():
    """Main analysis loop."""
    
    print("""
╔═══════════════════════════════════════════════════════════════╗
║  MT4090+ SSR Message Structure Analyzer                       ║
║  Analyzes Geo++ ZSS-EPH-DE stream for message subtypes        ║
╚═══════════════════════════════════════════════════════════════╝
    """)
    
    # Connection parameters
    host = 'caster.gepos.sapos.de'
    port = 2101
    mountpoint = 'ZSS-EPH-DE'
    duration = 30  # seconds
    
    print(f"[MAIN] Connecting to {host}:{port}/{mountpoint}")
    print(f"[MAIN] Analysis duration: {duration} seconds\n")
    
    # Connect
    client = NTRIPClient(host, port)
    if not client.connect(mountpoint):
        print("[ERROR] Failed to connect")
        return False
    
    print("[MAIN] Connected, analyzing SSR messages...\n")
    
    # Analysis variables
    start_time = time.time()
    buffer = b''
    frame_count = 0
    mt4090_count = 0
    message_types = defaultdict(int)
    ssr_subtypes = defaultdict(int)
    sample_structures = {}
    
    try:
        while time.time() - start_time < duration:
            # Read data
            chunk = client.read_data(timeout=2)
            if not chunk:
                continue
            
            # Extract frames
            frames, buffer = extract_rtcm_frames(chunk, buffer)
            
            for msg_type, frame_data in frames:
                frame_count += 1
                message_types[msg_type] += 1
                
                # Analyze SSR messages
                if 4090 <= msg_type <= 4100:
                    mt4090_count += 1
                    
                    # Try to extract structure
                    structure = analyze_mt4090_structure(frame_data)
                    if structure:
                        subtype = structure.get('ssr_msg_type', 0)
                        ssr_subtypes[subtype] += 1
                        
                        # Store sample of each subtype
                        if subtype not in sample_structures:
                            sample_structures[subtype] = structure
    
    except KeyboardInterrupt:
        print("\n[MAIN] Interrupted by user")
    
    finally:
        client.disconnect()
    
    # Print results
    elapsed = time.time() - start_time
    
    print(f"\n{'='*60}")
    print(f"Analysis Results ({elapsed:.1f}s)")
    print(f"{'='*60}\n")
    
    print(f"Total frames analyzed: {frame_count}")
    print(f"MT4090+ frames found: {mt4090_count} ({100*mt4090_count/frame_count:.1f}%)\n")
    
    print("All message types in stream:")
    for msg_type in sorted(message_types.keys()):
        count = message_types[msg_type]
        pct = 100 * count / frame_count
        print(f"  MT{msg_type}: {count:5d} frames ({pct:5.1f}%)")
    
    print(f"\nSSR Message Subtypes (internal structure):")
    print(f"  Found {len(ssr_subtypes)} unique subtypes\n")
    
    for subtype in sorted(ssr_subtypes.keys()):
        count = ssr_subtypes[subtype]
        pct = 100 * count / mt4090_count if mt4090_count > 0 else 0
        
        # Try to map to Geo++ ZM type
        zm_name = f"ZM{subtype:03d}" if isinstance(subtype, int) else f"0x{subtype:02X}"
        
        print(f"  Subtype {subtype:3d} ({zm_name}): {count:5d} frames ({pct:5.1f}%)")
    
    print(f"\nStructure samples:")
    for subtype, struct in sorted(sample_structures.items()):
        print(f"  Subtype {subtype}:")
        print(f"    RTCM Type: {struct['rtcm_type']}")
        print(f"    SSR Epoch: {struct['ssr_epoch']}")
        print(f"    First bytes: {' '.join(f'{b:02X}' for b in struct['raw_bytes'][:12])}")
    
    print(f"\n{'='*60}")
    print("Message Type Reference (Geo++ SSRZ):")
    print(f"{'='*60}")
    print("""
Common ZM message types:
  ZM000: Metadata/grid information
  ZM001: Ephemeris parameters
  ZM002: Clock corrections
  ZM003: Orbit/clock combination
  ZM004: Bias corrections
  ZM005: High-rate clock updates
  ZM006: Ionosphere grid
  ZM007: Troposphere model
  ...
    """)
    
    return True


if __name__ == '__main__':
    success = main()
    sys.exit(0 if success else 1)
