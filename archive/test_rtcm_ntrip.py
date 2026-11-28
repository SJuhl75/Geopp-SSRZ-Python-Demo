#!/usr/bin/env python3
"""
Test RTCM encoder and NTRIP server integration
"""

import sys
import time
from rtcm_encoder import RTCMEncoder
from ntrip_server import NTRIPServer

def test_rtcm_encoder():
    """Test RTCM encoder with sample data"""
    print("[TEST] RTCM Encoder Test")
    encoder = RTCMEncoder()
    
    # Create sample corrections dict matching the OSR data structure
    sample_corrections = {
        1: {'gnss': 'GPS', 'orb': 0.05, 'clk': -0.02, 'clk_hr': 0.001, 'cbias': 0.1, 'pbias': 0.2, 'iode': 42, 'epoch': 300000, 'week': 2200},
        2: {'gnss': 'GPS', 'orb': -0.03, 'clk': 0.01, 'clk_hr': -0.0005, 'cbias': 0.05, 'pbias': 0.15, 'iode': 42, 'epoch': 300000, 'week': 2200},
        3: {'gnss': 'GPS', 'orb': 0.02, 'clk': 0.005, 'clk_hr': 0.0003, 'cbias': 0.08, 'pbias': 0.18, 'iode': 42, 'epoch': 300000, 'week': 2200},
    }
    
    try:
        # Test GPS orbit encoding
        msg_orbit = encoder.encode_gps_orbit(300000, sample_corrections)
        print(f"  ✓ GPS Orbit (MT1057): {len(msg_orbit)} bytes")
        
        # Test GPS clock encoding
        msg_clock = encoder.encode_gps_clock(300000, sample_corrections)
        print(f"  ✓ GPS Clock (MT1058): {len(msg_clock)} bytes")
        
        # Test GPS code bias encoding
        msg_cbias = encoder.encode_gps_code_bias(300000, sample_corrections)
        print(f"  ✓ GPS Code Bias (MT1059): {len(msg_cbias)} bytes")
        
        # Test GPS combined orbit+clock
        msg_obt_clk = encoder.encode_gps_obt_clk(300000, sample_corrections)
        print(f"  ✓ GPS Orbit+Clock (MT1060): {len(msg_obt_clk)} bytes")
        
        # Test GPS URA
        msg_ura = encoder.encode_gps_ura(300000, sample_corrections)
        print(f"  ✓ GPS URA (MT1061): {len(msg_ura)} bytes")
        
        # Test GPS HR clock
        msg_hr_clk = encoder.encode_gps_hr_clock(300000, sample_corrections)
        print(f"  ✓ GPS HR Clock (MT1062): {len(msg_hr_clk)} bytes")
        
        # Test GLONASS orbit
        msg_glo_orb = encoder.encode_glonass_orbit(300000, sample_corrections)
        print(f"  ✓ GLONASS Orbit (MT1063): {len(msg_glo_orb)} bytes")
        
        # Test GLONASS clock
        msg_glo_clk = encoder.encode_glonass_clock(300000, sample_corrections)
        print(f"  ✓ GLONASS Clock (MT1064): {len(msg_glo_clk)} bytes")
        
        # Test GLONASS combined
        msg_glo_comb = encoder.encode_glonass_obt_clk(300000, sample_corrections)
        print(f"  ✓ GLONASS Orbit+Clock (MT1066): {len(msg_glo_comb)} bytes")
        
        print("[✓] All RTCM encoding tests passed\n")
        return True
    except Exception as e:
        print(f"[✗] RTCM encoder test failed: {e}\n")
        return False

def test_ntrip_server():
    """Test NTRIP server startup and message streaming"""
    print("[TEST] NTRIP Server Test")
    
    server = NTRIPServer(host='localhost', port=12102, max_clients=5)
    
    try:
        # Start server
        server.start()
        print("  ✓ Server started on localhost:12102")
        time.sleep(0.5)
        
        # Stream test message
        test_msg = b'\xd3\x00\x24\x41\x9a\xb6\xb1\x30\xf8\x0b\xfe\xd9\xb6\xfe\x06\x8d\xc4\x8e\xb5\xea\xdf\x03\xb6\xff\xff\xfe\xb9\xff\xfd\xff\xff\xff\xff\xfe\xfe\xfd\xff\xff\xfd\xfe\xff'
        server.stream_message(1057, test_msg)
        print("  ✓ Test message streamed")
        
        # Check stats
        stats = server.get_stats()
        print(f"  ✓ Server running: {stats['running']}, Clients: {stats['clients']}")
        
        # Stop server
        server.stop()
        print("  ✓ Server stopped gracefully")
        
        print("[✓] All NTRIP server tests passed\n")
        return True
    except Exception as e:
        print(f"[✗] NTRIP server test failed: {e}\n")
        server.stop()
        return False

if __name__ == '__main__':
    print("=" * 60)
    print("RTCM Encoder and NTRIP Server Integration Tests")
    print("=" * 60 + "\n")
    
    encoder_ok = test_rtcm_encoder()
    server_ok = test_ntrip_server()
    
    if encoder_ok and server_ok:
        print("=" * 60)
        print("All tests PASSED ✓")
        print("=" * 60)
        sys.exit(0)
    else:
        print("=" * 60)
        print("Some tests FAILED ✗")
        print("=" * 60)
        sys.exit(1)
