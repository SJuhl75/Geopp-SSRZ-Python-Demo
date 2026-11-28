#!/usr/bin/env python3
"""
NTRIP Ephemeris Stream Scanner
Scans available caster mountpoints for ephemeris and SSR data
"""

import socket
import sys

def get_caster_sourcetable(host, port):
    """
    Request SOURCETABLE from NTRIP caster
    """
    print(f"[SCANNER] Connecting to {host}:{port}")
    
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(10)
        sock.connect((host, port))
        
        # Request SOURCETABLE
        request = "GET / HTTP/1.0\r\nUser-Agent: NTRIP Scanner\r\n\r\n"
        sock.sendall(request.encode())
        
        response = b''
        while True:
            try:
                chunk = sock.recv(4096)
                if not chunk:
                    break
                response += chunk
            except socket.timeout:
                break
        
        sock.close()
        
        # Parse SOURCETABLE
        text = response.decode('utf-8', errors='ignore')
        lines = text.split('\n')
        
        print(f"\n[SCANNER] Available mountpoints at {host}:{port}:")
        print("-" * 80)
        
        eph_streams = []
        ssr_streams = []
        
        for line in lines:
            line = line.strip()
            
            if line.startswith('STR;'):
                # Parse STR line
                parts = line.split(';')
                if len(parts) >= 3:
                    mountpoint = parts[1]
                    description = parts[3] if len(parts) > 3 else ""
                    
                    # Check if ephemeris or SSR stream
                    if any(x in mountpoint.upper() or x in description.upper() 
                           for x in ['EPH', 'NAV', 'BROADCAST', 'EPHEMERIS']):
                        eph_streams.append(mountpoint)
                        print(f"  ✓ EPH: {mountpoint:<30} {description}")
                    
                    if any(x in mountpoint.upper() or x in description.upper() 
                           for x in ['SSR', 'CORRECTIONS', 'CLK', 'ORBIT']):
                        ssr_streams.append(mountpoint)
                        print(f"  ✓ SSR: {mountpoint:<30} {description}")
        
        print("\n" + "="*80)
        print(f"SUMMARY: {len(eph_streams)} EPH streams, {len(ssr_streams)} SSR streams")
        print("="*80)
        
        if eph_streams:
            print("\nAvailable Ephemeris Streams:")
            for m in eph_streams:
                print(f"  - {m}")
        
        if ssr_streams:
            print("\nAvailable SSR Streams:")
            for m in ssr_streams:
                print(f"  - {m}")
    
    except Exception as e:
        print(f"[ERROR] Failed to connect: {e}")
        return

if __name__ == '__main__':
    if len(sys.argv) > 1:
        casters = sys.argv[1:]
    else:
        casters = [
            ('caster.gepos.sapos.de', 2101),
            ('euref-ip.bkg.bund.de', 2101),
        ]
    
    for caster in casters:
        if isinstance(caster, str):
            caster = (caster, 2101)
        
        try:
            get_caster_sourcetable(caster[0], caster[1])
        except Exception as e:
            print(f"[ERROR] {caster[0]}: {e}\n")
