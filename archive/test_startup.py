#!/usr/bin/env python3
"""
Test script to debug main.py startup issue
"""
import sys
import time
import traceback

print("[TEST] Starting import test...")

try:
    print("[TEST] Importing ntrip_server...")
    from ntrip_server import NTRIPServer
    print("[TEST] ✓ ntrip_server imported")
    
    print("[TEST] Importing rtcm_encoder...")
    from rtcm_encoder import RTCMEncoder
    print("[TEST] ✓ rtcm_encoder imported")
    
    print("[TEST] Creating NTRIPServer object...")
    ntrip_server = NTRIPServer(host='localhost', port=2102)
    print("[TEST] ✓ NTRIPServer created")
    
    print("[TEST] Creating RTCMEncoder object...")
    rtcm_encoder = RTCMEncoder()
    print("[TEST] ✓ RTCMEncoder created")
    
    print("[TEST] Starting server...")
    sys.stdout.flush()
    result = ntrip_server.start()
    print(f"[TEST] ntrip_server.start() returned: {result}")
    sys.stdout.flush()
    
    if result:
        print("[TEST] ✓ Server started successfully")
    else:
        print("[TEST] ✗ Server failed to start")
    
    # Keep server running for a moment
    print("[TEST] Server running for 3 seconds...")
    time.sleep(3)
    
    print("[TEST] Stopping server...")
    ntrip_server.stop()
    print("[TEST] ✓ Server stopped")
    
except Exception as e:
    print(f"[TEST] ✗ ERROR: {e}")
    traceback.print_exc()
    sys.exit(1)

print("[TEST] Test completed successfully")
