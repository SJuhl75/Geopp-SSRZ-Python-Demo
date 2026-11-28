#!/usr/bin/env python3
"""
Diagnostic tool to identify why NTRIP messages aren't being streamed
"""

import sys
import traceback
import os

def diagnose():
    """Run diagnostic checks"""
    
    print("="*70)
    print("SSRZ NTRIP Server - Diagnostic Check")
    print("="*70)
    print()
    
    # Check 1: Required files exist
    print("[1] Checking required files...")
    required_files = [
        'main.py',
        'do_ssrz_demo.py',
        'rtcm_encoder.py',
        'ntrip_server.py',
    ]
    
    all_exist = True
    for fname in required_files:
        if os.path.exists(fname):
            size = os.path.getsize(fname)
            print(f"    ✓ {fname} ({size} bytes)")
        else:
            print(f"    ✗ {fname} NOT FOUND")
            all_exist = False
    
    if not all_exist:
        print("\n[!] Missing required files!")
        return False
    
    # Check 2: Can import main modules
    print("\n[2] Checking imports...")
    try:
        from rtcm_encoder import RTCMEncoder
        print("    ✓ rtcm_encoder imports OK")
    except Exception as e:
        print(f"    ✗ rtcm_encoder import failed: {e}")
        return False
    
    try:
        from ntrip_server import NTRIPServer
        print("    ✓ ntrip_server imports OK")
    except Exception as e:
        print(f"    ✗ ntrip_server import failed: {e}")
        return False
    
    try:
        import do_ssrz_demo
        print("    ✓ do_ssrz_demo imports OK")
    except Exception as e:
        print(f"    ✗ do_ssrz_demo import failed: {e}")
        traceback.print_exc()
        return False
    
    # Check 3: Can create objects
    print("\n[3] Creating objects...")
    try:
        encoder = RTCMEncoder()
        print("    ✓ RTCMEncoder() created")
    except Exception as e:
        print(f"    ✗ RTCMEncoder() failed: {e}")
        return False
    
    try:
        server = NTRIPServer(host='localhost', port=2102)
        print("    ✓ NTRIPServer() created")
    except Exception as e:
        print(f"    ✗ NTRIPServer() failed: {e}")
        return False
    
    # Check 4: Check main.py configuration
    print("\n[4] Checking main.py configuration...")
    try:
        with open('main.py', 'r') as f:
            content = f.read()
            
        if 'ENABLE_NTRIP_SERVER' in content:
            print("    ✓ ENABLE_NTRIP_SERVER defined")
        else:
            print("    ✗ ENABLE_NTRIP_SERVER not found")
            return False
        
        if 'ntrip_server.start()' in content:
            print("    ✓ ntrip_server.start() call found")
        else:
            print("    ✗ ntrip_server.start() not found")
            return False
        
        if 'rtcm_encoder=rtcm_encoder' in content:
            print("    ✓ rtcm_encoder passed to demo")
        else:
            print("    ✗ rtcm_encoder not passed to demo")
            return False
        
        if 'ntrip_server=ntrip_server' in content:
            print("    ✓ ntrip_server passed to demo")
        else:
            print("    ✗ ntrip_server not passed to demo")
            return False
    
    except Exception as e:
        print(f"    ✗ Error reading main.py: {e}")
        return False
    
    # Check 5: Check do_ssrz_demo.py has RTCM integration
    print("\n[5] Checking RTCM integration in do_ssrz_demo.py...")
    try:
        with open('do_ssrz_demo.py', 'r') as f:
            content = f.read()
        
        if 'ntrip_server' in content and 'rtcm_encoder' in content:
            print("    ✓ RTCM streaming code found")
        else:
            print("    ✗ RTCM streaming code not found")
            print("    → Need to add RTCM streaming integration")
            return False
        
        if 'if ntrip_server and rtcm_encoder:' in content:
            print("    ✓ NTRIP/RTCM condition check found")
        else:
            print("    ✗ NTRIP/RTCM condition missing")
            return False
    
    except Exception as e:
        print(f"    ✗ Error reading do_ssrz_demo.py: {e}")
        return False
    
    # Check 6: Test server start/stop
    print("\n[6] Testing server startup...")
    try:
        server = NTRIPServer(host='localhost', port=12102)  # Different port to avoid conflict
        server.start()
        print("    ✓ Server started successfully")
        
        import time
        time.sleep(1)
        
        if server.running:
            print("    ✓ Server is running")
            server.stop()
            print("    ✓ Server stopped gracefully")
        else:
            print("    ✗ Server not in running state")
            server.stop()
            return False
    
    except Exception as e:
        print(f"    ✗ Server startup test failed: {e}")
        traceback.print_exc()
        return False
    
    print("\n" + "="*70)
    print("DIAGNOSIS COMPLETE")
    print("="*70)
    print()
    print("✓ All checks passed!")
    print()
    print("If main.py still doesn't work, check:")
    print("  1. Network connectivity (SSRZ NTRIP stream available?)")
    print("  2. Console output of main.py for [SSRZ-DEMO] errors")
    print("  3. Do you need to add missing SSRZ stream credentials?")
    print()
    
    return True

if __name__ == '__main__':
    try:
        success = diagnose()
        sys.exit(0 if success else 1)
    except Exception as e:
        print(f"\n[!] Unexpected error: {e}")
        traceback.print_exc()
        sys.exit(1)
