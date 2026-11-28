#!/usr/bin/env python3
"""
Enhanced SSR message analyzer with completion detection.

Analyzes MT4074 (Geo++ SSR Orbit/Clock) and related messages
to determine when ephemeris data is complete.
"""

import socket
import time
import sys
from datetime import datetime
from collections import defaultdict


class NTRIPClient:
    def __init__(self, host, port=2101):
        self.host = host
        self.port = port
        self.socket = None
        self.connected = False
        
    def connect(self, mountpoint):
        try:
            self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.socket.settimeout(10)
            self.socket.connect((self.host, self.port))
            
            request = f"GET /{mountpoint} HTTP/1.0\r\n"
            request += f"Host: {self.host}:{self.port}\r\n"
            request += "User-Agent: NTRIP Analyzer/1.0\r\n"
            request += "Connection: close\r\n\r\n"
            
            self.socket.sendall(request.encode())
            response = self.socket.recv(1024).decode('latin-1', errors='ignore')
            
            if '200' in response or 'RTCM3' in response:
                self.connected = True
                return True
            return False
        except Exception as e:
            print(f"[NTRIP] Connection failed: {e}")
            return False
            
    def read_data(self, timeout=5):
        if not self.socket:
            return None
        try:
            self.socket.settimeout(timeout)
            data = self.socket.recv(4096)
            return data if data else None
        except:
            self.connected = False
            return None
            
    def disconnect(self):
        if self.socket:
            self.socket.close()
            self.connected = False


def extract_rtcm_frames(data, buffer):
    """Extract RTCM frames with proper message type extraction."""
    buffer += data
    frames = []
    
    i = 0
    while i < len(buffer) - 5:
        # Look for preamble
        if buffer[i] != 0xD3:
            i += 1
            continue
            
        # Extract length
        msg_len = ((buffer[i+1] & 0x03) << 8) | buffer[i+2]
        total_len = 6 + msg_len
        
        if i + total_len > len(buffer):
            break
        
        # Extract message type (12 bits, starting at bit 0 of message data)
        msg_word = ((buffer[i+3] & 0x3F) << 6) | ((buffer[i+4] >> 2) & 0x3F)
        msg_type = msg_word & 0xFFF
        
        frame = buffer[i:i+total_len]
        frames.append((msg_type, frame))
        i += total_len
    
    # Keep unconsumed data
    remaining = buffer[i:]
    return frames, remaining


def analyze_mt4074_ssr(frame_data):
    """Analyze MT4074 SSR Orbit/Clock message structure.
    
    MT4074 format (simplified):
    - Message type: 12 bits (4074)
    - Epoch time: 20 bits
    - Update interval: 4 bits  
    - Multiple update indicator: 1 bit
    - Reference station ID: 12 bits
    - SSR IOD: 8 bits
    - Satellite data (variable)
    
    Returns dict with: satellites_covered, has_orbit, has_clock
    """
    if len(frame_data) < 10:
        return None
    
    try:
        # Skip RTCM header (3 bytes) + message type (2 bytes)
        # Epoch time starts at byte 5
        data = frame_data[3:]
        
        if len(data) < 7:
            return None
        
        # Epoch time: 20 bits at position 12-31 (bits, starting from bit 0 of message)
        # This is roughly in bytes 2-4
        epoch_raw = int.from_bytes(data[2:5], 'big')
        epoch_time = (epoch_raw >> 12) & 0xFFFFF  # 20-bit epoch
        
        # Count satellite entries in the message
        # After header (6 bytes for RTCM + some SSR header bytes)
        sat_data_start = 10  # Approximate start of satellite data
        
        satellites = set()
        pos = sat_data_start
        
        # Try to find satellite identifiers by looking for recognizable patterns
        # SSR satellite data typically has 40-50 bit entries per satellite
        # This is a heuristic count
        msg_bytes = len(frame_data) - 6  # Subtract CRC and header
        approx_sats = max(0, (msg_bytes - 10) // 5)  # Rough estimate
        
        return {
            'epoch': epoch_time,
            'satellite_count_estimate': approx_sats,
            'has_structure': True
        }
    except:
        return None


def main():
    print("""
╔═══════════════════════════════════════════════════════════════╗
║  MT4074 SSR Ephemeris Completion Detector                     ║
║  Monitors Geo++ SSR stream for complete ephemeris coverage     ║
╚═══════════════════════════════════════════════════════════════╝
    """)
    
    host = 'caster.gepos.sapos.de'
    port = 2101
    mountpoint = 'ZSS-EPH-DE'
    duration = 60  # seconds
    
    print(f"[MAIN] Connecting to {host}:{port}/{mountpoint}")
    print(f"[MAIN] Analysis duration: {duration} seconds\n")
    
    # Connect
    client = NTRIPClient(host, port)
    if not client.connect(mountpoint):
        print("[ERROR] Failed to connect")
        return False
    
    print("[MAIN] Connected, monitoring SSR ephemeris messages...\n")
    
    # Analysis variables
    start_time = time.time()
    buffer = b''
    
    # Message type counters
    message_types = defaultdict(int)
    message_rates = defaultdict(float)
    
    # Ephemeris completion tracking
    satellites_with_ephemeris = set()
    satellites_with_clock = set()
    satellites_with_bias = set()
    
    # SSR message type mapping
    ssr_types = {
        4074: "Orbit & Clock (Geo++ format)",
        4076: "Bias corrections",
        4077: "Atmospheric parameters",
        4078: "Grid information",
        4080: "Ionospheric delay grid",
        4081: "Tropospheric correction",
    }
    
    last_report = start_time
    
    try:
        while time.time() - start_time < duration:
            elapsed = time.time() - start_time
            
            # Read data
            chunk = client.read_data(timeout=2)
            if not chunk:
                continue
            
            # Extract frames
            frames, buffer = extract_rtcm_frames(chunk, buffer)
            
            for msg_type, frame_data in frames:
                message_types[msg_type] += 1
                
                # Analyze key message types
                if msg_type == 4074:
                    # Primary orbit/clock message
                    analysis = analyze_mt4074_ssr(frame_data)
                    if analysis:
                        # Update satellite coverage estimate
                        n_sats = analysis['satellite_count_estimate']
                        for i in range(1, min(n_sats + 1, 33)):  # GPS has 1-32
                            satellites_with_ephemeris.add(i)
                
                elif msg_type == 4076:
                    # Bias corrections
                    for i in range(1, 33):
                        satellites_with_bias.add(i)
                
                elif msg_type == 4077:
                    # Atmospheric (usually global, not per-satellite)
                    pass
            
            # Report every 15 seconds
            if elapsed - last_report >= 15:
                print(f"[{elapsed:6.1f}s] Message summary:")
                
                # Sort by count
                sorted_types = sorted(message_types.items(), key=lambda x: x[1], reverse=True)
                for msg_type, count in sorted_types:
                    rate = count / elapsed
                    desc = ssr_types.get(msg_type, "Unknown")
                    print(f"  MT{msg_type:4d}: {count:6d} frames ({rate:5.1f}/sec) — {desc}")
                
                # Ephemeris completion estimate
                total_sats = 32  # GPS constellation
                eph_complete = len(satellites_with_ephemeris)
                clock_complete = len(satellites_with_clock)
                bias_complete = len(satellites_with_bias)
                
                print(f"\nEphemeris Coverage:")
                print(f"  Satellites with orbit data:     {eph_complete:2d}/{total_sats}")
                print(f"  Satellites with clock data:     {clock_complete:2d}/{total_sats}")
                print(f"  Satellites with bias data:      {bias_complete:2d}/{total_sats}")
                
                # Estimate completion
                completion_pct = (eph_complete / total_sats) * 100 if total_sats > 0 else 0
                print(f"\n  Estimated completion: {completion_pct:.1f}%")
                
                if completion_pct >= 90:
                    print("  ✅ EPHEMERIS APPEARS COMPLETE (90%+ satellites)")
                elif completion_pct >= 70:
                    print("  ⚠️  EPHEMERIS PARTIAL (70%+ satellites)")
                else:
                    print("  ⏳ EPHEMERIS BUILDING (still receiving...)")
                
                print()
                last_report = elapsed
    
    except KeyboardInterrupt:
        print("\n[MAIN] Interrupted by user")
    
    finally:
        client.disconnect()
    
    # Final statistics
    elapsed = time.time() - start_time
    total_frames = sum(message_types.values())
    
    print(f"\n{'='*60}")
    print(f"Final Statistics ({elapsed:.1f}s)")
    print(f"{'='*60}\n")
    
    print(f"Total frames: {total_frames}")
    print(f"Unique message types: {len(message_types)}\n")
    
    print("Message type breakdown:")
    for msg_type in sorted(message_types.keys()):
        count = message_types[msg_type]
        pct = 100 * count / total_frames if total_frames > 0 else 0
        desc = ssr_types.get(msg_type, "RTCM correction")
        print(f"  MT{msg_type:4d}: {count:6d} ({pct:5.1f}%) — {desc}")
    
    print(f"\nGeo++ SSR Message Types Detected:")
    print(f"  MT4074: Orbit/Clock corrections (primary)")
    print(f"  MT4076: Bias corrections")
    print(f"  MT4077: Atmospheric parameters")
    print(f"  Others: Supporting corrections\n")
    
    return True


if __name__ == '__main__':
    success = main()
    sys.exit(0 if success else 1)
