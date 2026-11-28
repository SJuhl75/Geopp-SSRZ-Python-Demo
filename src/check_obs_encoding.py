#!/usr/bin/env python3
"""
Verify RTCM3 observation values are realistic.
GPS L1 wavelength: 0.1903 meters
L1 frequency: 1575.42 MHz
"""

import numpy as np

# GPS constants
L1_WAVELENGTH = 299792458 / 1575.42e6  # meters

def check_observation_encoding():
    """Check if observation encoding is correct."""
    
    # Test values
    pseudorange_m = 25e6  # 25,000 km from Earth center
    
    # RTCM3 encoding: pseudorange in 0.02m units
    pr_encoded = int(pseudorange_m * 50)
    pr_decoded = pr_encoded / 50.0
    
    print(f"Pseudorange test:")
    print(f"  Input: {pseudorange_m} meters = {pseudorange_m/1e6:.1f} million meters")
    print(f"  Encoded: {pr_encoded} units")
    print(f"  Decoded: {pr_decoded} meters")
    print(f"  Scale error: {abs(pr_decoded - pseudorange_m):.6f} meters")
    print()
    
    # Phase observations should be consistent with pseudorange
    # Phase is in units of L1 wavelength
    # Typical phase ambiguity cycles: 0 to 2^20 cycles (for RTCM3)
    phase_cycles = 1000  # arbitrary test value
    phase_meters = phase_cycles * L1_WAVELENGTH
    
    print(f"Phase test:")
    print(f"  Phase: {phase_cycles} cycles = {phase_meters:.2f} meters")
    print(f"  L1 wavelength: {L1_WAVELENGTH:.4f} meters")
    print()
    
    # The issue: our pseudorange (25 million meters) corresponds to 
    # about 131 million cycles of L1 phase
    expected_phase_cycles = pseudorange_m / L1_WAVELENGTH
    print(f"Expected phase from pseudorange:")
    print(f"  {pseudorange_m} m / {L1_WAVELENGTH:.4f} m = {expected_phase_cycles:.0f} cycles")
    print(f"  That's {expected_phase_cycles / 1e6:.1f} million cycles!")
    print()
    
    # RTCM3 phase encoding: 32 bits (can represent 0 to 2^32-1 millicycles)
    # At L1 wavelength, 2^32 millicycles = 2^32 * 0.001 * 0.1903 meters
    max_phase_m = (2**32) * 0.001 * L1_WAVELENGTH
    print(f"RTCM3 phase range:")
    print(f"  Max encodable: 2^32 = {2**32} millicycles")
    print(f"  In meters: {max_phase_m:.0f} meters = {max_phase_m/1e6:.1f} million meters")
    print(f"  Our pseudorange ({pseudorange_m/1e6:.1f}M m) requires {expected_phase_cycles/1e6:.1f}M cycles")
    print(f"  -> OVERFLOW! Phase wraps around!")

if __name__ == '__main__':
    check_observation_encoding()
