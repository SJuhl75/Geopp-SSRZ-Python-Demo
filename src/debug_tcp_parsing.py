#!/usr/bin/env python3
"""Debug TCP stream parsing"""

import socket
import re
import time

def test_parsing():
    # Connect
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(5.0)
    sock.connect(('127.0.0.1', 2107))
    
    # Read raw data
    data = sock.recv(8192).decode('utf-8', errors='ignore')
    sock.close()
    
    print("RAW DATA LENGTH:", len(data))
    print("\nFIRST 500 CHARS:")
    print(repr(data[:500]))
    
    # Clean it
    data_clean = data.replace('\n', ' ').replace('\r', ' ').replace('$', ' ')
    
    print("\n\nCLEANED FIRST 500 CHARS:")
    print(repr(data_clean[:500]))
    
    # Test SAT-DATA parsing
    print("\n\n=== SAT-DATA PARSING ===")
    sat_matches = list(re.finditer(r'\[SAT-DATA\][^[]*?\|([^[]*?)(?:\[|$)', data_clean))
    print(f"Found {len(sat_matches)} SAT-DATA blocks")
    
    for i, match in enumerate(sat_matches[:2]):
        print(f"\nMatch {i}:")
        print(repr(match.group(0)[:200]))
        print(f"Group 1: {repr(match.group(1)[:150])}")
    
    # Test Az/El extraction
    print("\n\n=== AZ/EL EXTRACTION ===")
    test_line = "G01 Az=139.3 El=45.4 vs=OK | G02 Az=142.8 El=15.9 vs=OK"
    sat_entries = re.findall(r'(G\d{2}|R\d{2})\s+Az=([\d.]+)\s+El=([\d.-]+)\s+vs=(\w+)', test_line)
    print(f"Test line satellites found: {sat_entries}")
    
    # Test ECEF parsing
    print("\n\n=== ECEF DATA PARSING ===")
    ecef_matches = list(re.finditer(r'\[RTKRCV-SAT-ECEF\](.*?)(?:\[|$)', data_clean))
    print(f"Found {len(ecef_matches)} ECEF blocks")
    
    for i, match in enumerate(ecef_matches[:1]):
        print(f"\nECEF Match {i}:")
        ecef_text = match.group(1)[:300]
        print(repr(ecef_text))
        
        # Try to parse it
        sat_pattern = r'(G\d{2}|R\d{2}):\s+x=([\d.-]+)Mm\s+y=([\d.-]+)Mm\s+z=([\d.-]+)Mm'
        sats = re.findall(sat_pattern, ecef_text)
        print(f"Satellites found in ECEF: {sats}")

test_parsing()
