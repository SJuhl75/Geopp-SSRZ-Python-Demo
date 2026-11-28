#!/usr/bin/env python3
"""
Debug VRS observation values being synthesized.
Helps identify why RTKLIB is rejecting observations as outliers.
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import cbitstruct as bitstruct
from do_ssrz_demo import VRSObservationSynthesizer

# Create synthesizer
synth = VRSObservationSynthesizer(
    lat_deg=49.066667,
    lon_deg=8.8,
    alt_m=100.0,
    reference_station_id=4001,
    gps_enabled=True,
    glonass_enabled=False
)

# Example: Create observations for a few GPS satellites
print("VRS Observation Synthesis Diagnostic")
print("="*70)
print()

# Create test corrections (would come from SSRZ in real use)
print("Testing observation synthesis with dummy satellite data...")
print()

# Test with GPS satellite 1 at typical position
test_satellites = {
    'G': {
        '1': {  # GPS PRN 1
            'radial': 0.5,
            'along': -0.3,
            'cross': 0.2,
            'clock': 0.1
        },
        '5': {  # GPS PRN 5
            'radial': -0.4,
            'along': 0.2,
            'cross': -0.1,
            'clock': -0.05
        }
    }
}

print("Test satellite corrections (meters/seconds):")
for const, sats in test_satellites.items():
    print(f"  {const}: {sats}")
print()

# Try to generate observations
try:
    # This would need actual correction data from SSRZ
    print("Note: Full observation synthesis requires SSRZ correction data")
    print()
    print("To debug live observations:")
    print("  1. Add logging to VRSObservationSynthesizer.synthesize()")
    print("  2. Print pseudorange and phase values before RTCM encoding")
    print("  3. Verify satellite positions are reasonable")
    print("  4. Check RTCM message structure and field widths")
    print()
    print("Typical problems causing large residuals:")
    print("  ✗ Pseudorange scale: Should be 0.02m per unit")
    print("  ✗ Phase scale: Should be 0.0005 cycles per unit")
    print("  ✗ Satellite PRN: Must match rover's expectations")
    print("  ✗ Reference station ID: Should match base station config")
    print("  ✗ Ambiguity: Phase ambiguity must be consistent")
    
except Exception as e:
    print(f"Error: {e}")
    import traceback
    traceback.print_exc()
