#!/usr/bin/env python3
"""
Quick test: Verify NTRIP server is working by checking message output

Run this FIRST before connecting RTKLIB to verify the server is producing messages
"""

import subprocess
import time
import sys
import os

def main():
    print("="*70)
    print("SSRZ NTRIP Server - Quick Verification Test")
    print("="*70)
    print()
    
    # Check if server is already running
    print("[1] Checking if NTRIP server is already running...")
    result = subprocess.run(
        "lsof -i :2102 2>/dev/null | grep python",
        shell=True,
        capture_output=True,
        text=True
    )
    
    if result.stdout:
        print("    ✓ Server appears to be running on port 2102")
        server_running = True
    else:
        print("    ✗ Server not found on port 2102")
        print()
        print("    To start the server, open a terminal and run:")
        print("    $ cd /home/stefan/DEV/Geopp-SSRZ-Python-Demo/src")
        print("    $ python3 main.py")
        print()
        print("    Then come back and run this script again.")
        return 1
    
    # Connect with monitor
    print()
    print("[2] Connecting to NTRIP server and capturing messages...")
    print("    (Wait 10-30 seconds for messages, or Ctrl+C to stop)")
    print()
    
    try:
        subprocess.run([
            "python3",
            os.path.join(os.path.dirname(__file__), "ntrip_message_monitor.py"),
            "--host", "localhost",
            "--port", "2102",
            "--mountpoint", "SSRZ-SSR",
            "--count", "50"
        ])
    except KeyboardInterrupt:
        print("\n[*] Stopped by user")
    
    print()
    print("="*70)
    print("Verification complete!")
    print("="*70)
    print()
    print("If you saw messages above, the server is working correctly!")
    print()
    print("Next steps:")
    print("  1. Make sure server is still running (check Terminal 1)")
    print("  2. Open another terminal and start RTKLIB:")
    print("     $ rtklib")
    print("  3. Configure Input Stream → NTRIP → localhost:2102/SSRZ-SSR")
    print("  4. Load rover RINEX file and process")
    print()

if __name__ == '__main__':
    sys.exit(main())
