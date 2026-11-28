# Visual Summary: RTCM Observation Error Analysis

---

## The Error Visualization

```
Expected by RTKLIB                vs              What We're Sending
═══════════════════════════════════════════════════════════════════════════

Real Satellite Geometry           │               Synthetic Geometry
                                  │
GPS at 25,000 km altitude         │               GPS at "20.2M meters"
                                  │
         │                        │                    │
         │                        │                    │
        SAT                       │                   SAT'
       / │                        │                  /│
      /  │ ρ=15.5M               │                 / │ρ'=20.2M
     /   │                        │                /  │
    /    │                        │               /   │
   /     │                        │              /    │
  /      │                        │             /     │
 /       │                        │            /      │
VRS──────┘                        │           VRS─────┘

Geometric Range: 15,556,000 m     │        15,556,000 m + 4,644,000 m error
Phase: 81.7M cycles               │        107.1M cycles (COHERENT!)
Error: 0                           │        4.6M meters

Double-Difference Error           │        Error magnification in RTK
(between two satellites)           │        ambiguity resolution
Residual: ~3-5 cm                 │        Residual: ~10.6M meters ✗
RTK: Converges ✓                  │        RTK: Outlier rejected ✗
```

---

## The Data Structure Gap

```
Sat2Orb Output (Table A.4)                Our VRS (vrs_observations.py)
══════════════════════════════════════════════════════════════════════════

┌─────────────────────────────────┐    ┌──────────────────────────────┐
│ SATELLITE COORDINATES (HAVE)    │    │ SATELLITE COORDINATES        │
├─────────────────────────────────┤    ├──────────────────────────────┤
│ ✓ X_sat (m)                     │    │ ❌ X_sat                     │
│ ✓ Y_sat (m)                     │    │ ❌ Y_sat                     │
│ ✓ Z_sat (m)                     │    │ ❌ Z_sat                     │
│ ✓ Vx_sat (m/s)                  │    │ ❌ Vx_sat                    │
│ ✓ Vy_sat (m/s)                  │    │ ❌ Vy_sat                    │
│ ✓ Vz_sat (m/s)                  │    │ ❌ Vz_sat                    │
└─────────────────────────────────┘    └──────────────────────────────┘
         (Computed)                              (Available but not passed)

┌─────────────────────────────────┐    ┌──────────────────────────────┐
│ GEOMETRY (CRITICAL)             │    │ GEOMETRY                     │
├─────────────────────────────────┤    ├──────────────────────────────┤
│ ✓ Geometric range ρ (m)         │    │ ❌ Geometric range (NOT CALC)│
│ ✓ Signal flight time (s)        │    │ ❌ Signal flight time        │
└─────────────────────────────────┘    └──────────────────────────────┘
         (Fundamental calculation)      (Using synthetic values instead)

┌─────────────────────────────────┐    ┌──────────────────────────────┐
│ OBSERVATIONS (MEASUREMENTS)     │    │ OBSERVATIONS                 │
├─────────────────────────────────┤    ├──────────────────────────────┤
│ ✓ Phase L1 measured (m)         │    │ ❌ Phase L1 (NOT CALCULATED) │
│ ✓ Phase L1 modelled (m)         │    │ ❌ Phase L1 modelled         │
│ ✓ Pseudorange C1 measured (m)   │    │ ✓ Pseudorange L1 (SYNTHETIC)│
│ ✓ Pseudorange C1 modelled (m)   │    │ ❌ Pseudorange modelled      │
└─────────────────────────────────┘    └──────────────────────────────┘
         (Measured vs computed)           (Only synthetic value)

┌─────────────────────────────────┐    ┌──────────────────────────────┐
│ DELAYS                          │    │ DELAYS                       │
├─────────────────────────────────┤    │ (NOT MODELLED)              │
│ ✓ Troposphere delay (m)         │    │                              │
│ ✓ Ionosphere delay (m)          │    │ - iono_delay                 │
│ ✓ TGD (m)                       │    │ - tropo_delay                │
│ ✓ Relativity (m)                │    │ - relativistic               │
└─────────────────────────────────┘    └──────────────────────────────┘

┌─────────────────────────────────┐    ┌──────────────────────────────┐
│ SIGNAL QUALITY                  │    │ SIGNAL QUALITY               │
├─────────────────────────────────┤    ├──────────────────────────────┤
│ ✓ Elevation (°)                 │    │ ✓ Elevation (°)              │
│ ✓ Azimuth (°)                   │    │ ✓ Azimuth (°)                │
│ ✓ CN0 (dB-Hz)                   │    │ ✓ CN0 (dB-Hz)                │
└─────────────────────────────────┘    └──────────────────────────────┘
```

---

## The Error Propagation Chain

```
DATA FLOW:
═════════

SSRZ Decoding (do_ssrz_demo.py)
    ├─ ✓ Computes: X_sat, Y_sat, Z_sat via Kepler + SSR
    ├─ ✓ Computes: Vx_sat, Vy_sat, Vz_sat (satellite velocity)
    ├─ ✓ Computes: clock_offset (from SSR correction)
    ├─ ✓ Derives: elevation, azimuth from coordinates
    ├─ ✓ Estimates: cn0 (signal strength)
    │
    └─ ❌ FAILS TO PASS: X_sat, Y_sat, Z_sat, clock_offset
                        to observation generator!
                        
    Only passes: (prn, elevation, azimuth, cnr)
                       ↓
OBSERVATION SYNTHESIZER (vrs_observations.py)
    ├─ ❌ CANNOT compute: geometric_range (missing coordinates!)
    │
    ├─ WORKAROUND: Use synthetic pseudorange
    │  └─ pr = 20.2e6 + random_adjustments
    │     ERROR: 4.6 million meters!
    │
    ├─ ❌ CANNOT compute: phase_l1 (derived from synthetic PR)
    │  └─ phase = pr / wavelength
    │     ERROR: 24.3 million cycles (coherent with wrong PR)
    │
    └─ ENCODES: RTCM message with wrong PR and no phase
                       ↓
NTRIP SERVER (vrs_ntrip_server.py)
    └─ Streams wrong observations to RTKLIB
                       ↓
RTKLIB RTK RECEIVER
    ├─ Receives: MT1002/MT1010 messages
    ├─ Parses: PR = 20.2M meters (synthetic)
    ├─ Parses: Phase = derived from 20.2M meters
    │
    ├─ EXPECTED: PR = 15.5M meters (real)
    │             Phase = derived from 15.5M meters
    │
    ├─ RESIDUAL: (20.2M - 15.5M) = 4.6M meters
    │             Magnified by ambiguity resolution
    │
    └─ RESULT: "outlier rejected (sat=5-23 L1 v=-10602040.803)"
               RTK FAILS ✗
```

---

## Root Cause Hierarchy

```
                         RTKLIB ERROR
                   "outlier rejected ×10.6M"
                              │
                              │
                     DOUBLE-DIFFERENCE RESIDUAL
                 (Both L1 and P1 show same error)
                              │
                              │
                  INTEGER AMBIGUITY RESOLUTION
               (RTK tries to find integer cycles)
                              │
                              │
                         PHASE ERROR = PR ERROR
                      (Both derived from same synthetic PR)
                              │
                              │
                    SYNTHETIC PSEUDORANGE
                    PR = 20.2M meters (WRONG)
                              │
                              │
                      MISSING SATELLITE COORDINATES
                   (Can't compute geometric distance)
                              │
                              │
                  BLOCKED DATA FLOW
              (Coordinates computed but not passed)
                              │
                              │
               ┌──────────────────────────────┐
               │  ROOT CAUSE: Architecture     │
               │  Mismatch in data interfaces  │
               │                              │
               │  Satellite coordinates EXIST │
               │  in SSRZ decoder             │
               │  but NOT PASSED to           │
               │  observation generator       │
               └──────────────────────────────┘
```

---

## The Fix (Visual)

```
CURRENT CODE (BROKEN):
═════════════════════

SSRZ Decoder                    OBSERVATION GENERATOR
┌──────────────────┐            ┌──────────────────────────┐
│ X_sat, Y_sat,    │   LOST!    │ Receives ONLY:           │
│ Z_sat, clock_off │─────X─────>│ (prn, el, az, cnr)       │
│                  │            │                          │
└──────────────────┘            │ Computes:                │
                                │ pr = 20.2e6 (SYNTHETIC)  │
                                │ phase = NOT CALCULATED   │
                                │                          │
                                └──────────────────────────┘

FIXED CODE (WORKING):
════════════════════

SSRZ Decoder                    OBSERVATION GENERATOR
┌──────────────────┐            ┌──────────────────────────┐
│ X_sat, Y_sat,    │            │ Receives:                │
│ Z_sat, clock_off │───────────>│ (prn, x_sat, y_sat,      │
│ Vx, Vy, Vz       │  PASSED!   │  z_sat, clock_off,       │
│                  │            │  el, az, cnr)            │
└──────────────────┘            │                          │
                                │ Computes:                │
                                │ ρ = sqrt(...) (REAL)     │
                                │ pr = ρ + delays          │
                                │ phase = ρ / wavelength   │
                                │                          │
                                └──────────────────────────┘
                                        ↓
                                   Correct RTCM
                                        ↓
                                  RTKLIB Converges! ✓
```

---

## Code Change Locations

```
File: do_ssrz_demo.py
Line: ~1405
┌──────────────────────────────────────────┐
│ CURRENT:                                 │
│ gen.update_satellite_geometry(            │
│     prn, elev, azim, cnr                 │
│ )                                        │
│                                          │
│ SHOULD BE:                               │
│ gen.update_satellite_geometry({           │
│     'prn': prn,                          │
│     'x_sat': x_sat,       ← ADD          │
│     'y_sat': y_sat,       ← ADD          │
│     'z_sat': z_sat,       ← ADD          │
│     'clock_offset': clock_offset,  ← ADD │
│     'elevation': elev,                   │
│     'azimuth': azim,                     │
│     'cn0': cnr                           │
│ })                                       │
└──────────────────────────────────────────┘

File: vrs_observations.py
Line: 257-263
┌──────────────────────────────────────────┐
│ CURRENT:                                 │
│ base_pr = 20.2e6 + (elev * 0.5e3)        │
│ pr = base_pr + ... (SYNTHETIC)           │
│                                          │
│ SHOULD BE:                               │
│ geometric_range = sqrt(                  │
│     (x_sat - x_vrs)^2 +                 │
│     (y_sat - y_vrs)^2 +                 │
│     (z_sat - z_vrs)^2                   │
│ )                                        │
│ pr = geometric_range + clock*c + delays  │
│     (REAL, GEOMETRIC)                    │
└──────────────────────────────────────────┘

File: vrs_observations.py
Line: 268-281
┌──────────────────────────────────────────┐
│ CURRENT:                                 │
│ observations.append({                    │
│     'sat_id': sat_id,                    │
│     'pseudorange_l1': pr,                │
│     'doppler_l1': doppler,               │
│     ...                                  │
│ })                                       │
│                                          │
│ SHOULD BE:                               │
│ observations.append({                    │
│     'sat_id': sat_id,                    │
│     'pseudorange_l1': pr,                │
│     'phase_l1': phase_l1_meters,   ← ADD │
│     'doppler_l1': doppler,               │
│     ...                                  │
│ })                                       │
└──────────────────────────────────────────┘

File: vrs_observations.py
Line: 400-430
┌──────────────────────────────────────────┐
│ CURRENT:                                 │
│ pos = self._add_bits(payload,            │
│     payload, pos, pr_units, 24)          │
│ # SKIP: Phase encoding                   │
│ pos = self._add_bits(payload,            │
│     payload, pos, doppler, 20)           │
│                                          │
│ SHOULD BE:                               │
│ pos = self._add_bits(payload,            │
│     payload, pos, pr_units, 24)          │
│ # ADD: Phase encoding                    │
│ phase_units = int(phase / 0.0005)        │
│ pos = self._add_bits(payload,            │
│     payload, pos, phase_units, 32)  ← ADD│
│ pos = self._add_bits(payload,            │
│     payload, pos, doppler, 20)           │
└──────────────────────────────────────────┘
```

---

## Expected Results After Fix

```
BEFORE FIX:                          AFTER FIX:
═════════════════════════════════════════════════════════════════

Geometric Range:
  NOT COMPUTED ✗                      15,556,000 m ✓

Pseudorange:
  20,200,000 m (synthetic) ✗          15,556,050 m (real) ✓

Phase:
  NOT CALCULATED ✗                    81,739,268 cycles ✓

RTKLIB Residual:
  -10,602,040.803 m ✗                 < 5 m ✓

RTKLIB Status:
  "# of satellites base : 0"          "# of satellites base : 4" ✓

RTK Position:
  FAILS (no solution) ✗                CONVERGES (float, then fixed) ✓

Double-Difference Float:
  FAILS ✗                              Works, ~50cm std ✓

Double-Difference Fixed:
  FAILS ✗                              Works (after convergence) ✓
```

---

## Timeline to Fix

```
Read Documentation:     15 min  |████|
Implement Changes:      90 min  |████████████████████████|
Test & Validate:        30 min  |████████|
Total:                 135 min  |█████████████████████████████|
                                (about 2.25 hours)
```

---

**Key Insight:** Both L1 (phase) and P1 (pseudorange) residuals are identical (-10,602,040.803 m) because **we derive phase from pseudorange**. When pseudorange is synthetic, phase is also synthetic. The fix is simple: compute both from actual satellite coordinates.

**Status:** Documentation complete, ready for implementation.
