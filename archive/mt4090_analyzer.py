#!/usr/bin/env python3
"""
MT4090 BeiDou Ephemeris Message Analyzer
Connects to NTRIP ZSS-EPH stream and analyzes MT4090 (BeiDou ephemeris) messages

Usage:
    python mt4090_analyzer.py [duration_seconds]
    
Example:
    python mt4090_analyzer.py 300  # Run for 5 minutes
"""

import sys
import os
import time
import crcmod
import queue
import threading
import numpy as np
from collections import defaultdict

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

try:
    import ntrip_client
except ImportError:
    print("[ERROR] ntrip_client module not found. Make sure it's in the same directory.")
    sys.exit(1)

# ============================================================================
# Configuration
# ============================================================================
NTRIP_HOST = "caster.gepos.sapos.de"
NTRIP_PORT = 2101
NTRIP_MOUNTPOINT = "ZSS-EPH-DE"  # BeiDou ephemeris stream
NTRIP_USERNAME = None
NTRIP_PASSWORD = None

# RTCM3 configuration
RTCM_PREAMBLE = b'\xd3'
MT4090 = 4090  # BeiDou ephemeris message type

# ============================================================================
# Helper functions
# ============================================================================
def calculate_crc24(data):
    """Calculate CRC24 for RTCM3 message"""
    crc24 = crcmod.mkCrcFun(0x1864CFB, initCrc=0, xorOut=0, rev=False)
    return crc24(data)

def parse_rtcm3_header(data, ii):
    """Parse RTCM3 message header and return (msg_type, msg_len, crc_value, data_end)"""
    if ii + 6 > len(data):
        return None, None, None, None
    
    # RTCM3 header: 1 byte preamble + 1 byte reserved + 2 bytes length (10 bits) + CRC24 (24 bits)
    msg_len = ((data[ii + 1] & 0x03) << 8) | data[ii + 2]
    data_end = ii + 3 + msg_len
    
    if data_end + 3 > len(data):
        return None, None, None, None
    
    # Extract CRC from last 3 bytes
    crc_received = (data[data_end] << 16) | (data[data_end + 1] << 8) | data[data_end + 2]
    
    # Calculate expected CRC (includes header + data, not CRC itself)
    crc_data = data[ii:data_end]
    crc_expected = calculate_crc24(crc_data)
    
    if crc_received != crc_expected:
        return None, None, False, data_end + 3
    
    # Extract message type (12 bits)
    if data_end < ii + 3:
        return None, None, None, None
    msg_type = ((data[ii + 3] << 4) | (data[ii + 4] >> 4)) & 0xFFF
    
    return msg_type, msg_len, True, data_end + 3

class MT4090Analyzer:
    """Analyzer for MT4090 BeiDou ephemeris messages"""
    
    def __init__(self):
        self.stats = {
            'total_messages': 0,
            'mt4090_count': 0,
            'crc_pass': 0,
            'crc_fail': 0,
            'satellites': defaultdict(lambda: {'count': 0, 'last_iode': None}),
            'message_types': defaultdict(int)
        }
        self.start_time = time.time()
        self.last_report = self.start_time
        
    def process_message(self, msg_type, msg_len):
        """Process decoded message"""
        self.stats['total_messages'] += 1
        self.stats['message_types'][msg_type] += 1
        
        if msg_type == MT4090:
            self.stats['mt4090_count'] += 1
    
    def process_crc(self, crc_valid):
        """Track CRC validation"""
        if crc_valid:
            self.stats['crc_pass'] += 1
        else:
            self.stats['crc_fail'] += 1
    
    def print_stats(self, force=False):
        """Print statistics"""
        current_time = time.time()
        elapsed = current_time - self.start_time
        
        if not force and (current_time - self.last_report) < 15:
            return
        
        crc_total = self.stats['crc_pass'] + self.stats['crc_fail']
        crc_error_ppm = (self.stats['crc_fail'] / crc_total * 1e6) if crc_total > 0 else 0
        
        msg_summary = ""
        for msg_type in sorted(self.stats['message_types'].keys()):
            count = self.stats['message_types'][msg_type]
            msg_summary += f" MT{msg_type}[{count}]"
        
        print(f"\n[STATS] [{elapsed:.1f}s] RX: {self.stats['total_messages']} | "
              f"MT4090: {self.stats['mt4090_count']} | "
              f"CRC: {crc_error_ppm:.0f} ppm | "
              f"Satellites: {len(self.stats['satellites'])}{msg_summary}")
        
        self.last_report = current_time

def ntrip_reader_thread(ssrz_file, data_queue, no_data_timeout=60):
    """NTRIP reader thread - reads data and puts chunks in queue"""
    try:
        ntrip_cli = ntrip_client.NTRIPClient(
            host=NTRIP_HOST,
            port=NTRIP_PORT,
            mountpoint=NTRIP_MOUNTPOINT,
            username=NTRIP_USERNAME,
            password=NTRIP_PASSWORD,
            verbose=False
        )
        
        ntrip_cli.connect()
        print(f"[NTRIP] Connected to {NTRIP_HOST}:{NTRIP_PORT}/{NTRIP_MOUNTPOINT}")
        
        bytes_received = 0
        chunks_sent = 0
        thread_start_time = time.time()
        last_data_time = thread_start_time
        
        while True:
            chunk = ntrip_cli.read()
            if chunk:
                bytes_received += len(chunk)
                chunks_sent += 1
                last_data_time = time.time()
                
                if chunks_sent % 10 == 0:
                    elapsed = time.time() - thread_start_time
                    mb_received = bytes_received / (1024*1024)
                    print(f"[NTRIP] [{elapsed:.1f}s] Chunk #{chunks_sent}: {len(chunk)} bytes ({mb_received:.2f} MB total)")
                
                data_queue.put(chunk)
            else:
                # Check timeout
                elapsed_since_data = time.time() - last_data_time
                if elapsed_since_data > no_data_timeout:
                    elapsed = time.time() - thread_start_time
                    print(f"[NTRIP] [{elapsed:.1f}s] No data for {no_data_timeout}s, closing")
                    break
        
        ntrip_cli.disconnect()
        data_queue.put(None)  # Signal end of stream
        
    except KeyboardInterrupt:
        print("[NTRIP] Interrupted by user")
        data_queue.put(None)
    except Exception as e:
        print(f"[NTRIP] Error: {e}")
        data_queue.put(None)

def main():
    """Main analysis loop"""
    duration = int(sys.argv[1]) if len(sys.argv) > 1 else 300
    
    print(f"[INIT] MT4090 BeiDou Ephemeris Analyzer")
    print(f"[INIT] Target: {NTRIP_HOST}:{NTRIP_PORT}/{NTRIP_MOUNTPOINT}")
    print(f"[INIT] Duration: {duration}s")
    print(f"[INIT] Starting at {time.strftime('%Y-%m-%d %H:%M:%S')}")
    
    # Initialize analyzer
    analyzer = MT4090Analyzer()
    
    # Start NTRIP reader thread
    data_queue = queue.Queue(maxsize=100)
    reader_thread = threading.Thread(
        target=ntrip_reader_thread,
        args=(None, data_queue, 60),
        daemon=False
    )
    reader_thread.start()
    
    # Main processing loop
    data = b''
    ii = 0
    queue_exhausted = False
    start_time = time.time()
    
    preamble = b'\xd3'
    
    while True:
        # Check timeout
        elapsed = time.time() - start_time
        if elapsed > duration:
            print(f"\n[DONE] Duration limit reached ({duration}s)")
            break
        
        # Try to fetch more data from queue
        if ii + 6 > len(data) and not queue_exhausted:
            try:
                while True:
                    chunk = data_queue.get(timeout=0.5)
                    if chunk is None:
                        queue_exhausted = True
                        break
                    data += chunk
            except queue.Empty:
                pass
        
        # Check if we have enough data
        if ii + 6 > len(data):
            if queue_exhausted:
                print(f"\n[DONE] Stream ended at {elapsed:.1f}s")
                break
            time.sleep(0.01)
            continue
        
        # Look for preamble
        if data[ii:ii + 1] == preamble:
            msg_type, msg_len, crc_valid, data_end = parse_rtcm3_header(data, ii)
            
            if crc_valid is not None:
                analyzer.process_crc(crc_valid)
                
                if crc_valid and msg_type is not None:
                    analyzer.process_message(msg_type, msg_len)
                    
                    if msg_type == MT4090:
                        elapsed = time.time() - start_time
                        print(f"[MT4090] [{elapsed:.1f}s] Message received (len={msg_len} bytes)")
                
                ii = data_end
            else:
                ii += 1
        else:
            ii += 1
        
        # Cleanup buffer if it gets too long
        if ii > 100000:
            data = data[ii:]
            ii = 0
        
        # Print stats periodically
        analyzer.print_stats()
    
    # Final stats
    print("\n" + "="*80)
    print("FINAL STATISTICS")
    print("="*80)
    elapsed = time.time() - start_time
    print(f"Duration: {elapsed:.1f}s")
    print(f"Total messages: {analyzer.stats['total_messages']}")
    print(f"MT4090 messages: {analyzer.stats['mt4090_count']}")
    print(f"CRC passes: {analyzer.stats['crc_pass']}")
    print(f"CRC failures: {analyzer.stats['crc_fail']}")
    
    if analyzer.stats['message_types']:
        print(f"\nMessage type distribution:")
        for msg_type in sorted(analyzer.stats['message_types'].keys()):
            count = analyzer.stats['message_types'][msg_type]
            pct = 100 * count / analyzer.stats['total_messages']
            print(f"  MT{msg_type}: {count} ({pct:.1f}%)")
    
    print("\n[DONE] Analysis complete")

if __name__ == '__main__':
    main()
