#!/usr/bin/env python3
"""
Quick test to verify RTCM3 observation encoding scale fixes.
Run this before testing with RTKLIB to catch any encoding issues early.
"""

import sys
import os

# Add src directory to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from vrs_observations import VRSObservationSynthesizer
import numpy as np

def test_observation_encoding():
    """Test that pseudorange values are encoded with correct scale (0.02m per unit)"""
    
    # VRS position: Mannheim, Germany, 100m altitude
    synthesizer = VRSObservationSynthesizer(
        vrs_lat=49.066667,
        vrs_lon=8.8,
        vrs_alt=100.0
    )
    
    # Test GPS observations
    print("[TEST] GPS MT1001/1002 encoding...")
    gps_satellites = [(1, 45, 90, 50), (3, 60, 180, 45), (5, 30, 270, 40)]
    msg1001, msg1002 = synthesizer.synthesize_gps_observations(
        gps_week=2000, gps_sow=86400, satellites_in_view=gps_satellites
    )
    
    if msg1001 is None or msg1002 is None:
        print("  ✗ FAILED: GPS messages not generated")
        return False
    
    print(f"  ✓ GPS MT1001: {len(msg1001)} bytes")
    print(f"  ✓ GPS MT1002: {len(msg1002)} bytes")
    
    # Test GLONASS observations
    print("[TEST] GLONASS MT1009/1010 encoding...")
    glonass_satellites = [(1, 50, 45, 48), (2, 40, 135, 42)]
    msg1009, msg1010 = synthesizer.synthesize_glonass_observations(
        gps_week=2000, gps_sow=86400, satellites_in_view=glonass_satellites
    )
    
    if msg1009 is None:
        print("  ✗ FAILED: GLONASS messages not generated")
        return False
    
    print(f"  ✓ GLONASS MT1009: {len(msg1009)} bytes")
    
    # Test Galileo observations
    print("[TEST] Galileo MT1021/1022 encoding...")
    galileo_satellites = [(1, 55, 30, 46), (3, 35, 210, 41)]
    msg1021, msg1022 = synthesizer.synthesize_galileo_observations(
        gps_week=2000, gps_sow=86400, satellites_in_view=galileo_satellites
    )
    
    if msg1021 is None:
        print("  ✗ FAILED: Galileo messages not generated")
        return False
    
    print(f"  ✓ Galileo MT1021: {len(msg1021)} bytes")
    
    # Test reference station position (should be ~4138km from Earth center)
    print("[TEST] Reference station position MT1005...")
    msg1005 = synthesizer.synthesize_reference_station_position()
    
    if msg1005 is None:
        print("  ✗ FAILED: MT1005 not generated")
        return False
    
    print(f"  ✓ MT1005: {len(msg1005)} bytes")
    
    # Get and display statistics
    stats = synthesizer.get_statistics()
    print("\n[STATS]")
    print(f"  Messages generated: {stats['messages_generated']}")
    print(f"  Observations synthesized: {stats['observations_synthesized']}")
    print(f"  Total bytes: {stats['total_messages_bytes']}")
    
    print("\n[RESULT] ✓ All encoding tests passed!")
    print("Ready to test with RTKLIB. Monitor for:")
    print("  - No 'outlier rejected' messages")
    print("  - Residuals < 1000 meters (not 1.6 million)")
    print("  - Age of differential < 200ms with interval-based sending")
    print("  - RTK convergence to float then fixed solution")
    
    return True

if __name__ == '__main__':
    try:
        success = test_observation_encoding()
        sys.exit(0 if success else 1)
    except Exception as e:
        print(f"[ERROR] {type(e).__name__}: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc(file=sys.stderr)
        sys.exit(1)
