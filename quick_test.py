#!/usr/bin/env python3
import sys
sys.path.insert(0, 'src')

# Quick test to see if new clock bias calculation reduces residuals

from vrs_observations import VRS_SynthesizedObservations
from ephemeris_rtcm3_decoder import EphemerisRTCM3Decoder
from rtklib_interface import RTKLIBCommandInterface
import time

# Initialize
decoder = EphemerisRTCM3Decoder()
synth = VRS_SynthesizedObservations(
    vrs_lat=49.058900,
    vrs_lon=8.791000, 
    vrs_alt=253.8,
    rtklib_cache=None
)
synth.set_ephemeris_decoder(decoder)

# Simulate a few observations
gps_week = 2404
gps_sow = 517200.0  # ~23:40:00

print(f"[TEST] Starting with gps_week={gps_week}, gps_sow={gps_sow:.1f}", file=sys.stderr, flush=True)
print(f"[TEST] Testing GPS observation generation with clock bias fix...", file=sys.stderr, flush=True)

# Just try to synthesize - see if it crashes or produces reasonable output
try:
    satellites_in_view = [(1, 45.0, 0.0, 40.0)]  # Dummy sat data
    result = synth.synthesize_gps_observations(gps_week, gps_sow, satellites_in_view)
    if result:
        print(f"[TEST] ✓ Successfully synthesized observations", file=sys.stderr, flush=True)
    else:
        print(f"[TEST] ✗ No observations generated (expected if no ephemeris available)", file=sys.stderr, flush=True)
except Exception as e:
    print(f"[TEST] ✗ Error: {e}", file=sys.stderr, flush=True)
    import traceback
    traceback.print_exc(file=sys.stderr)

print("[TEST] Done", file=sys.stderr, flush=True)
