#!/usr/bin/env python3
"""
MT4078 Frame Reception Debugger - Diagnose why MT4078 frames are not being captured.

This diagnostic script validates the frame extraction logic and identifies
why MT4078 messages might not be reaching our decoder.
"""

import socket
import time
import sys


class NTRIPClient:
    """Basic NTRIP client for stream access."""
    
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
            request += "User-Agent: MT4078 Debugger/1.0\r\n"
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


def extract_rtcm_frames_verbose(data, buffer):
    """Extract RTCM frames from byte stream with verbose output."""
    buffer += data
    frames = []
    
    i = 0
    syncs_found = 0
    frames_found = 0
    
    while i < len(buffer) - 5:
        if buffer[i] != 0xD3:
            i += 1
            continue
        
        syncs_found += 1
        
        # Extract length
        msg_len = ((buffer[i+1] & 0x03) << 8) | buffer[i+2]
        total_len = 6 + msg_len
        
        if i + total_len > len(buffer):
            print(f"  [SYNC] Found 0xD3 at offset {i}, but incomplete frame (need {total_len} bytes, have {len(buffer) - i})")
            break
        
        # Extract message type
        msg_word = ((buffer[i+3] & 0x3F) << 6) | ((buffer[i+4] >> 2) & 0x3F)
        msg_type = msg_word & 0xFFF
        
        frame = buffer[i:i+total_len]
        frames.append((msg_type, frame))
        frames_found += 1
        
        if msg_type == 4078:
            print(f"  [FOUND MT4078] at offset {i}, length {total_len} bytes")
        
        i += total_len
    
    remaining = buffer[i:]
    return frames, remaining, syncs_found, frames_found


def main():
    """Main diagnostic loop."""
    
    print("""
╔════════════════════════════════════════════════════════════════╗
║    MT4078 Frame Reception Debugger                             ║
║    Diagnose RTCM frame extraction issues                        ║
╚════════════════════════════════════════════════════════════════╝
    """)
    
    host = 'caster.gepos.sapos.de'
    port = 2101
    mountpoint = 'ZSS-EPH-DE'
    
    print(f"Connecting to {host}:{port}/{mountpoint}\n")
    
    client = NTRIPClient(host, port)
    if not client.connect(mountpoint):
        print("[ERROR] Failed to connect")
        return False
    
    print("[MAIN] Connected, analyzing frame stream...\n")
    
    start_time = time.time()
    buffer = b''
    
    message_type_counts = {}
    mt4078_count = 0
    total_syncs = 0
    total_frames = 0
    
    try:
        while time.time() - start_time < 60:  # 60 seconds
            chunk = client.read_data(timeout=2)
            if not chunk:
                if time.time() - start_time > 30:
                    print(f"[TIMEOUT] No data for 2 seconds at {time.time() - start_time:.1f}s")
                continue
            
            print(f"\n[CHUNK] Received {len(chunk)} bytes at T={time.time() - start_time:.1f}s")
            print(f"  First 20 bytes (hex): {chunk[:20].hex()}")
            
            frames, buffer, syncs, found = extract_rtcm_frames_verbose(chunk, buffer)
            
            total_syncs += syncs
            total_frames += found
            
            print(f"  Frame extraction: {syncs} sync marks, {found} complete frames")
            
            for msg_type, frame_data in frames:
                message_type_counts[msg_type] = message_type_counts.get(msg_type, 0) + 1
                
                if msg_type == 4078:
                    mt4078_count += 1
                    print(f"    ✓ MT{msg_type} (frame {mt4078_count})")
                else:
                    print(f"    MT{msg_type}")
    
    except KeyboardInterrupt:
        print("\n[MAIN] Interrupted by user")
    
    finally:
        client.disconnect()
    
    elapsed = time.time() - start_time
    
    # Print diagnostics
    print(f"\n{'='*70}")
    print(f"Frame Reception Diagnostics ({elapsed:.1f}s)")
    print(f"{'='*70}\n")
    
    print(f"Sync marks detected:        {total_syncs}")
    print(f"Frames extracted:           {total_frames}")
    print(f"Buffer remaining:           {len(buffer)} bytes")
    
    print(f"\nMessage Type Breakdown:")
    for msg_type in sorted(message_type_counts.keys()):
        count = message_type_counts[msg_type]
        print(f"  MT{msg_type:4d}: {count:4d} frames")
    
    if mt4078_count == 0:
        print(f"\n⚠️  MT4078 not received!")
        print(f"\nDiagnostic checks:")
        print(f"  [1] Is the stream sending MT4078? (Check ZSS-EPH-DE mountpoint)")
        print(f"  [2] Is the message type check working? (Testing extraction logic)")
        print(f"  [3] Are we receiving other SSR messages? (MT4074, 4076, etc.)")
        
        if total_frames > 0:
            print(f"\n  ✓ Frame extraction is working ({total_frames} frames)")
            if 4074 in message_type_counts:
                print(f"  ✓ SSR messages present (MT4074 found)")
            print(f"  ⚠️  But MT4078 not in this stream")
            print(f"\n  Possible reasons:")
            print(f"    - ZSS-EPH-DE may not include grid correction messages")
            print(f"    - Or grid correction messages arrive less frequently")
            print(f"    - Try extending analysis duration or switching mountpoint")
        else:
            print(f"\n  ✗ No frames extracted - check NTRIP connection")
    else:
        print(f"\n✓ MT4078 successfully received ({mt4078_count} frames)")
    
    return True


if __name__ == '__main__':
    success = main()
    sys.exit(0 if success else 1)
