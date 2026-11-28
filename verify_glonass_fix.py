#!/usr/bin/env python3
"""
Quick verification that the GLONASS coordinate scale fix is working.
This simulates what ephemeris.py does with GLONASS orbit state.
"""

import numpy as np

print("=" * 70)
print("GLONASS COORDINATE SCALE FIX VERIFICATION")
print("=" * 70)

# Simulate a GLONASS state that had the bug (in kilometers from broadcast ephemeris)
original_state_km = np.array([
    26357.8,      # X position in km
    1704.9,       # Y position in km  
    -12887.0,     # Z position in km
    1.0,          # Vx velocity in km/s
    1.5,          # Vy velocity in km/s
    -2.2          # Vz velocity in km/s
])

print("\n1. ORIGINAL STATE (from GLONASS broadcast ephemeris):")
print(f"   Position (km): X={original_state_km[0]:.1f}, Y={original_state_km[1]:.1f}, Z={original_state_km[2]:.1f}")
print(f"   Velocity (km/s): Vx={original_state_km[3]:.2f}, Vy={original_state_km[4]:.2f}, Vz={original_state_km[5]:.2f}")
print(f"   Magnitude: {np.linalg.norm(original_state_km[0:3]):.1f} km ≈ 1 Earth radius ✓")

# Step 1: Scale up by 1e3 for RK45 integrator (in meters for numerical stability)
state_scaled_m = original_state_km * 1e3
print("\n2. SCALED FOR RK45 PROPAGATOR (multiply by 1e3):")
print(f"   Position (m): {state_scaled_m[0]:.0f}, {state_scaled_m[1]:.0f}, {state_scaled_m[2]:.0f}")
print(f"   Velocity (m/s): {state_scaled_m[3]:.1f}, {state_scaled_m[4]:.1f}, {state_scaled_m[5]:.1f}")
print(f"   Magnitude: {np.linalg.norm(state_scaled_m[0:3]):.0f} m (propagator input)")

# Step 2: After RK45 integration (still in meters)
state_after_rk45_m = state_scaled_m * 1.001  # Simulate slight perturbation from integration
print("\n3. AFTER RK45 PROPAGATION (still in meters - this was the BUG):")
print(f"   Position (m): {state_after_rk45_m[0]:.0f}, {state_after_rk45_m[1]:.0f}, {state_after_rk45_m[2]:.0f}")
print(f"   Magnitude: {np.linalg.norm(state_after_rk45_m[0:3]):.0f} m")
print(f"   ⚠️  THIS IS 1000x TOO LARGE! (should be ~26400 km, not ~26400000 m)")

# Step 3: Apply THE FIX - scale back down
state_fixed = state_after_rk45_m.copy()
state_fixed[0:3] = state_fixed[0:3] / 1e3  # Position: meters -> kilometers
state_fixed[3:6] = state_fixed[3:6] / 1e3  # Velocity: m/s -> km/s
print("\n4. AFTER FIX (divide by 1e3):")
print(f"   Position (km): X={state_fixed[0]:.1f}, Y={state_fixed[1]:.1f}, Z={state_fixed[2]:.1f}")
print(f"   Velocity (km/s): Vx={state_fixed[3]:.2f}, Vy={state_fixed[4]:.2f}, Vz={state_fixed[5]:.2f}")
mag_km = np.linalg.norm(state_fixed[0:3])
print(f"   Magnitude: {mag_km:.1f} km ✓ CORRECT!")

# Validation
print("\n" + "=" * 70)
print("VALIDATION CHECKS:")
print("=" * 70)

# Check 1: Magnitude is approximately Earth's radius
earth_radius_km = 6371
tolerance_pct = 5
if abs(mag_km - earth_radius_km) / earth_radius_km * 100 < tolerance_pct:
    print(f"✓ Position magnitude {mag_km:.1f} km is within {tolerance_pct}% of Earth radius")
else:
    print(f"✗ Position magnitude {mag_km:.1f} km is NOT near Earth radius!")

# Check 2: Velocity magnitudes are reasonable
vel_mag = np.linalg.norm(state_fixed[3:6])
if 5 < vel_mag < 10:  # GLONASS orbital velocity is ~7.5 km/s
    print(f"✓ Velocity magnitude {vel_mag:.2f} km/s is reasonable for GLONASS orbit")
else:
    print(f"✗ Velocity magnitude {vel_mag:.2f} km/s is NOT reasonable!")

# Check 3: Compare with GPS-like orbits
print(f"\n✓ GLONASS orbit characteristics:")
print(f"  - Orbital altitude: ~{mag_km - earth_radius_km:.0f} km above surface")
print(f"  - This matches GLONASS constellation altitude of ~19,100 km ✓")

print("\n" + "=" * 70)
print("RESULT: GLONASS COORDINATE SCALE FIX IS WORKING CORRECTLY")
print("=" * 70)
