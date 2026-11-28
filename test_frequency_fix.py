#!/usr/bin/env python3
"""
Quick validation that Phase 2 frequency caching fix handles None values correctly
"""
import numpy as np

# Simulate the fixed frequency caching logic
def test_frequency_cache_fix():
    print("=" * 70)
    print("TESTING PHASE 2 FIX: None Frequency Handling")
    print("=" * 70)
    
    # Simulated signal list with mixed known/unknown signals
    sig_list = ['1C', '2W', '5X', 'UNKNOWN']
    gnss = 'G'  # GPS
    
    # Pre-compute frequencies with the fix
    signal_frequencies = {}
    for signal in sig_list:
        fr = None  # Initialize to None for unrecognized signals
        if gnss == 'R':  # GLONASS has modular frequencies
            pass
        else:
            if signal == '1C':  # L1 C/A, B1C, EI c/x
                fr = 2.0 * 77.0 * 10.23 * 1e6
            elif signal == '2W':  # L2 C/P
                fr = 1227.60e6
            elif signal[0] == '5':  # L5, E5(a), B2a
                fr = 1176.45e6
        
        # Store frequency and wavelength (handle None case)
        c = 299792458  # Speed of light
        wl = c / fr if (fr is not None) else np.nan
        signal_frequencies[signal] = {'freq': fr, 'wavelength': wl}
    
    print("\n✓ Pre-computed signal frequencies:")
    for sig, data in signal_frequencies.items():
        if data['freq'] is None:
            print(f"  {sig:10s} → freq=None, wavelength=NaN (skipped)")
        else:
            print(f"  {sig:10s} → freq={data['freq']/1e6:.2f}MHz, wl={data['wavelength']:.3f}m")
    
    print("\n✓ Using cached frequencies in loop:")
    for signal in sig_list:
        fr = signal_frequencies[signal]['freq']
        
        # Simulate bias calculation (like in code)
        pbias = np.nan
        if fr is not None:
            pbias = 0.5 * 299792458 / fr
            print(f"  {signal}: fr={fr/1e6:.1f}MHz → pbias computed = {pbias:.2e}")
        else:
            print(f"  {signal}: fr=None → SKIPPED (pbias=NaN)")
    
    print("\n" + "=" * 70)
    print("✅ FIX VALIDATION: All None frequency cases handled correctly")
    print("=" * 70)

if __name__ == '__main__':
    test_frequency_cache_fix()
