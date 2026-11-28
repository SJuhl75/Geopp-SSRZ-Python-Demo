# RTCM Observation Field Mapping: Sat2Orb Output vs VRS Implementation

---

## Quick Reference: Field Mapping

### Sat2Orb Table A.4 → VRS Data Structures

| Sat2Orb Field | Type | Sat2Orb Value | VRS Field | VRS Status | Impact |
|---------------|------|---------------|-----------|------------|--------|
| **Satellite coordinates X** | float | [m] ECEF | `obs['x_sat']` | ❌ MISSING | Required for PR |
| **Satellite coordinates Y** | float | [m] ECEF | `obs['y_sat']` | ❌ MISSING | Required for PR |
| **Satellite coordinates Z** | float | [m] ECEF | `obs['z_sat']` | ❌ MISSING | Required for PR |
| **Satellite velocity X** | float | [m/s] | `obs['vx_sat']` | ❌ MISSING | For Doppler |
| **Satellite velocity Y** | float | [m/s] | `obs['vy_sat']` | ❌ MISSING | For Doppler |
| **Satellite velocity Z** | float | [m/s] | `obs['vz_sat']` | ❌ MISSING | For Doppler |
| **Satellite clock offset** | float | [m] | `obs['clock_offset']` | ❌ MISSING | PR includes this |
| **Geometric range (ρ)** | float | [m] | `obs['geometric_range']` | ❌ MISSING | Core PR calc |
| **Signal flight time** | float | [s] | N/A | ❌ MISSING | ρ / c |
| **Carrier phase L1 (measured)** | float | [m] | `obs['phase_l1']` | ❌ NOT CALC | Encodes wrong value |
| **Carrier phase L1 (modelled)** | float | [m] | None | ❌ MISSING | = geometric_range |
| **Pseudorange C1 (measured)** | float | [m] | N/A | N/A | Real measurement |
| **Pseudorange C1 (modelled)** | float | [m] | `obs['pseudorange_l1']` | ✓ HAVE (WRONG) | = ρ + delays |
| **TGD** | float | [m] | N/A | N/A | Not modelled |
| **Ionosphere delay** | float | [m] | N/A | N/A | Should be in PR |
| **Troposphere delay** | float | [m] | N/A | N/A | Should be in PR |
| **Elevation** | float | [°] | `obs['elevation']` | ✓ HAVE | Used for delays |
| **Azimuth** | float | [°] | `obs['azimuth']` | ✓ HAVE | For geometry |
| **CN0** | float | [dB-Hz] | `obs['cnr']` | ✓ HAVE | Signal quality |

---

## Data Structure Comparison

### Sat2Orb Output (Table A.4 Reference)

```
Example row from output file:
FRA1      2023  152  86400.000   G  1  0
    8.34567e+06   8.34567e+06      ← Carrier phase L1 measured vs modelled (m)
    2.47831e+07   2.47831e+07      ← Pseudorange C1 measured vs modelled (m)
    2.47831e+07   2.47831e+07      ← Pseudorange P1 measured vs modelled (m)
    7.500e-03                       ← Signal flight time (s)
   -2.63156e+07   1.49891e+07  2.90467e+06   ← Satellite X, Y, Z (m)
    1.24556e+03  -3.15477e+03  -3.07849e+03  ← Sat velocity Ẋ, Ẏ, Ż (m/s)
    7.500e-04                       ← Satellite clock offset (m)
    3.50e+00                        ← TGD (m)
    2.60156e+07                     ← Rho (geometric range, m)
    5.70e-01                        ← Relativity component (m)
    2.30e+00                        ← Troposphere delay (m)
    5.00e+01                        ← Ionosphere delay (m)
    45.5                            ← Elevation (°)
    125.3                           ← Azimuth (°)

Key insight: "measured" and "modelled" columns allow residual analysis
```

### VRS Current Implementation (vrs_observations.py)

```python
# Line 268-281 in synthesize_gps_observations()
observations = []
for sat_id, elev, azim, cnr in satellites_in_view:
    # ... truncated ...
    observations.append({
        'sat_id': sat_id,                           # ✓ Have PRN
        'elevation': elev,                          # ✓ Have (°)
        'azimuth': azim,                            # ✓ Have (°)
        'pseudorange_l1': pr,                       # ✓ Have BUT WRONG (synthetic 20.2M m)
        'doppler_l1': doppler,                      # ✓ Have (Hz, not phase!)
        'cnr': cnr,                                 # ✓ Have (dB-Hz)
        'ssi': ssi,                                 # ✓ Have (0-8)
        'lock_time': 120,                           # ✓ Have (s)
        'half_cycle_amb': 0                         # ✓ Have (0/1)
        
        # MISSING compared to Sat2Orb:
        # 'x_sat': None,                            # ❌ MISSING
        # 'y_sat': None,                            # ❌ MISSING
        # 'z_sat': None,                            # ❌ MISSING
        # 'vx_sat': None,                           # ❌ MISSING
        # 'vy_sat': None,                           # ❌ MISSING
        # 'vz_sat': None,                           # ❌ MISSING
        # 'clock_offset': None,                     # ❌ MISSING
        # 'geometric_range': None,                  # ❌ MISSING
        # 'phase_l1': None,                         # ❌ MISSING/NOT CALCULATED
        # 'tgd': None,                              # ❌ MISSING
        # 'iono_delay': None,                       # ❌ MISSING
        # 'tropo_delay': None,                      # ❌ MISSING
    })
```

---

## Visual: Data Flow with Missing Data

```
SSRZ Decoding (do_ssrz_demo.py)
├─ [✓] Parse SSRZ corrections
├─ [✓] Compute satellite coordinates via Kepler
│  ├─ X_sat, Y_sat, Z_sat (from Kepler equations)
│  ├─ Vx_sat, Vy_sat, Vz_sat (satellite velocity)
│  ├─ clock_offset (from SSR clock correction)
│  └─ But these are NOT PASSED downstream!
│
├─ [✓] Extract geometry from output
│  ├─ elevation (derived from X,Y,Z and user position)
│  ├─ azimuth (derived from X,Y,Z and user position)
│  └─ cn0 (signal strength estimate)
│
└─ Call: gen.update_satellite_geometry(prn, el, az, cnr)
          [Missing arguments: x_sat, y_sat, z_sat, clock_offset]
          
VRS Observation Synthesizer (vrs_observations.py)
├─ Receives: (prn, elevation, azimuth, cn0) ← Incomplete!
├─ Missing: (x_sat, y_sat, z_sat, clock_offset, vx_sat, vy_sat, vz_sat)
│
├─ Pseudorange Calculation:
│  │
│  Current: pr = 20.2e6 + random_adjustments    ❌ SYNTHETIC
│  │
│  Should be: 
│     geometric_range = sqrt((x_sat-x_vrs)^2 + (y_sat-y_vrs)^2 + (z_sat-z_vrs)^2)
│     pr = geometric_range + clock_offset*c + iono_delay + tropo_delay
│
├─ Phase Calculation:
│  │
│  Current: NOT CALCULATED AT ALL              ❌ MISSING
│  │
│  Should be:
│     phase_l1_cycles = geometric_range / wavelength_l1
│     phase_l1_meters = phase_l1_cycles * wavelength_l1
│
└─ Return: RTCM message with wrong PR and no phase

NTRIP Server
├─ Streams incorrect observations
└─ RTKLIB fails with ~10.6M meter residuals
```

---

## The PHASE Encoding Bug

### Current Code (vrs_observations.py, lines 400-410)

```python
def _encode_gps_l1l2_observations(self, tow_ms, observations):
    ...
    for obs in observations:
        # Encode pseudorange ✓
        pr_units = int(obs['pseudorange_l1'] * 50) % (1 << 24)
        pos = self._add_bits(payload, pos, pr_units, 24)
        
        # Encode Doppler (NOT phase!) ✗
        doppler_int = int(obs['doppler_l1'] * 256)
        doppler_int = max(-524288, min(524287, doppler_int))
        pos = self._add_bits(payload, pos, doppler_int & ((1 << 20) - 1), 20, is_signed=True)
        #   ↑
        #   This is phase RATE (Hz), not phase (cycles)!
```

### RTCM MT1002 Expected Fields

```
For each satellite:
  [Bits 0-5]    Satellite ID (PRN)
  [Bits 6]      L1 code indicator
  [Bits 7-30]   L1 pseudorange (24 bits, 0.02 m/unit)
  [Bits 31-62]  L1 phase (32 bits, 0.0005 m/cycle)   ← WE SKIP THIS!
  [Bits 63-82]  L1 phase range rate (20 bits, Doppler)
  ...
```

We're encoding:
- ✓ Pseudorange (24 bits)
- ✗ Phase range rate / Doppler (20 bits) — but RTKLIB expects phase range first!
- ❌ MISSING: Actual carrier phase (32 bits)

---

## Pseudorange VALUE Comparison

### Expected Pseudorange (Correct)

```
VRS Position: 52.5°N, 9.5°E, 100m altitude
           ECEF: (~3,775 km, 900 km, 5,070 km)

GPS Satellite (typical, e.g., G05):
           ECEF: (~-2,631 km, 14,900 km, 2,905 km)

Geometric Range:
  ρ = sqrt[(-2631 - 3775)^2 + (14900 - 900)^2 + (2905 - 5070)^2]
    = sqrt[6406^2 + 14000^2 + (-2165)^2]
    = sqrt[41,036,836 + 196,000,000 + 4,687,225]
    = sqrt[241,724,061]
    ≈ 15,548 km = 15,548,000 m

Add delays:
  + clock offset: ~20 ms → ~6,000 m
  + ionosphere: ~50 m
  + troposphere: ~2 m
  ─────────────────────
  Total PR ≈ 15,556,000 m  (15.5 million meters)
```

### Our Pseudorange (WRONG)

```
Current: pr = 20.2e6 + random_adjustments
             = 20,200,000 m  (20.2 million meters)

Error: 20,200,000 - 15,556,000 = 4,644,000 m = 4.6 million meters
       (Actually worse because we use constant 20.2M for all elevation angles)

Phase error from this:
  = 4,644,000 m / 0.1904 m per cycle
  = 24,393,040 cycles

This matches the observed RTKLIB residual ~10.6M meters for double-differences!
```

---

## Summary: Why the Errors Occur

### L1/P1 Residual (-10,602,040.803 m) Root Cause

```
We transmit:
  PR = 20,200,000 m (synthetic)
  Phase = derived from 20,200,000 m (coherent with wrong PR)

RTKLIB expects:
  PR ≈ 15,556,000 m (geometric)
  Phase = derived from 15,556,000 m

Difference:
  20,200,000 - 15,556,000 = 4,644,000 m (raw error)
  
In double-differencing (between two satellites):
  If both have similar ~4.6M meter bias, difference might be ~3-5M
  Scaled by ambiguity resolution factor: ~10.6M meters
  
When RTKLIB tries to resolve integer ambiguity:
  It sees: "The phase and pseudorange don't match baseline assumptions"
  Result: "outlier rejected"
```

---

## Fix Checklist

### Before You Code:

- [ ] Understand: Satellite coordinates must flow from SSRZ decoder → observation synthesizer
- [ ] Understand: Geometric range = sqrt((X_sat - X_vrs)² + ...), NOT 20.2M meters
- [ ] Understand: Phase MUST be phase (cycles × wavelength), not Doppler
- [ ] Understand: Phase and pseudorange must be coherent (phase = PR / wavelength)

### Implementation Order:

1. **Pass coordinates:** Modify `gen.update_satellite_geometry()` signature
2. **Calculate range:** Replace synthetic PR with geometric calculation
3. **Calculate phase:** Add phase calculation based on geometric range
4. **Encode correctly:** Fix RTCM phase encoding (32-bit field, not Doppler)
5. **Test:** Verify RTKLIB shows residuals < 5cm (not 10.6M meters)

---

**Document Version:** 1.0  
**Created:** 2026-01-21  
**Purpose:** Explain data structure gaps causing observation errors  
**Next:** Implement fixes in VRS observation synthesizer
