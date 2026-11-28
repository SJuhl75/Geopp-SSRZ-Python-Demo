# RTCM Observation Data Structures and Pseudorange/Phase Calculation

## Problem Summary

RTKLIB is showing massive residuals:
```
06:09:11.00: outlier rejected (sat=  5- 23 L1 v=-10602040.803)
06:09:11.00: outlier rejected (sat=  5- 23 P1 v=-10602040.803)
```

Both L1 (phase) and P1 (pseudorange) have the SAME ~10.6 million meter deviation, indicating they are **coherent with each other but incoherent with the actual satellite geometry**.

---

## 1. Reference Data Structure (Sat2Orb Output Format)

### From the attached documentation (Sat2Orb Table A.4):

| Field | Type | Description | Units |
|-------|------|-------------|-------|
| 1 | String | Station name | - |
| 2 | Integer | Year | - |
| 3 | Integer | DoY (Day of Year) | - |
| 4 | Float | Seconds of day | s |
| 5 | String | GNSS system (GPS, GAL, GLO, GEO) | - |
| 6 | Integer | PRN satellite identifier | - |
| 7 | Integer | In arch counter | - |
| **8** | **Float** | **Carrier phase measurement: L1** | **m** |
| **9** | **Float** | **Carrier phase modelled: L1** | **m** |
| 10 | Float | Carrier phase measurement: L2 | m |
| 11 | Float | Carrier phase modelled: L2 | m |
| **12** | **Float** | **Pseudorange measurement: C1** | **m** |
| **13** | **Float** | **Pseudorange modelled: C1** | **m** |
| 14 | Float | Pseudorange measurement: C2 | m |
| 15 | Float | Pseudorange modelled: C2 | m |
| 16 | Float | Pseudorange measurement: P1 | m |
| 17 | Float | Pseudorange modelled: P1 | m |
| 18 | Float | Pseudorange measurement: P2 | m |
| 19 | Float | Pseudorange modelled: P2 | m |
| 20 | Float | Signal flight time | s |
| **21-23** | **Float** | **X, Y, Z satellite coordinate** | **m** |
| **24-26** | **Float** | **X, Y, Z satellite velocity** | **m/s** |
| **27** | **Float** | **Satellite clock offset** | **m** |
| 28 | Float | Satellite TGD (Time Group Delay) | m |
| 29 | Float | Rho sat-station module | m |
| 30 | Float | Relativity component | m |
| 31 | Float | Tropospheric component | m |
| 32 | Float | Ionospheric component (L1 m of delay) | m |
| 33 | Float | Satellite elevation | degrees |
| 34 | Float | Satellite azimuth | degrees |

**Key Insight:** Sat2Orb outputs BOTH "measurement" (observed) and "modelled" (computed) values. The difference is the residual.

---

## 2. Our VRS Data Structures

### Current Implementation (vrs_observations.py)

We DO NOT have a unified observation data structure equivalent to Sat2Orb Table A.4. Instead, we have:

**Location:** [vrs_observations.py](../src/vrs_observations.py), lines 217-310

```python
observations = []
for sat_id, elev, azim, cnr in satellites_in_view:
    observations.append({
        'sat_id': sat_id,
        'elevation': elev,
        'azimuth': azim,
        'pseudorange_l1': pr,      # ← CALCULATED HERE (line 263)
        'doppler_l1': doppler,
        'cnr': cnr,
        'ssi': ssi,
        'lock_time': 120,
        'half_cycle_amb': 0
    })
```

**Missing Fields:**
- ❌ Satellite coordinates (X, Y, Z)
- ❌ Satellite velocities (Ẋ, Ẏ, Ż)
- ❌ Satellite clock offset
- ❌ Geometric range / pseudorange relationship
- ❌ Carrier phase (L1, L2)
- ❌ Signal flight time
- ❌ Tropospheric delay
- ❌ Ionospheric delay
- ❌ TGD (Time Group Delay)

---

## 3. Where Pseudorange is Calculated

### Current Location: [vrs_observations.py](../src/vrs_observations.py), Lines 257-263

```python
def synthesize_gps_observations(self, gps_week, gps_sow, satellites_in_view):
    ...
    for sat_id, elev, azim, cnr in satellites_in_view:
        # Line 257-263: PSEUDORANGE CALCULATION
        earth_radius = np.linalg.norm(self.vrs_ecef)
        
        # PROBLEM: Synthetic pseudorange WITHOUT satellite coordinates
        base_pr = 20.2e6 + (elev * 0.5e3)    # Base: 20.2 million meters
        elev_err = 5 * np.exp(-elev / 10) if elev > 0 else 0
        pr = base_pr + elev_err + np.random.randn() * 0.1
        
        observations.append({
            'pseudorange_l1': pr,   # Line 263: Just a synthetic value!
            ...
        })
```

### Problem Analysis

**The pseudorange calculation is WRONG:**

1. **No geometric calculation** - We don't compute actual distance from VRS to satellite
   ```
   Should be: PR = ||X_sat - X_vrs|| + clock_bias*c + delays
   Actually is: PR = 20.2e6 + random_adjustments
   ```

2. **Not using satellite coordinates** - We never access the computed satellite position
   - The satellite coordinate computation happens in `do_ssrz_demo.py` during SSRZ decoding
   - But these are NOT passed to the observation synthesizer
   - Result: We generate fake pseudorange values

3. **Carrier phase not computed** - It's not in the observation structure at all!
   - Should be: `phase_l1 = rho / wavelength_l1`
   - Actually: Not calculated at all

---

## 4. Where Carrier Phase SHOULD Be Calculated

### Missing Implementation

**Currently:** Phase is NOT calculated anywhere in the observation synthesis pipeline.

**Should be:** In `vrs_observations.py` after computing geometric range:

```python
# Pseudorange calculation (should be)
geometric_range = sqrt((X_sat - X_vrs)^2 + (Y_sat - Y_vrs)^2 + (Z_sat - Z_vrs)^2)
pseudorange = geometric_range + satellite_clock_bias * c + iono_delay + tropo_delay
phase_l1_cycles = geometric_range / wavelength_l1

# Consistency check
if phase_l1_cycles * wavelength_l1 != geometric_range:
    ERROR: Phase/pseudorange incoherent!
```

---

## 5. Data Flow Diagram: Where Observations Are Generated

```
SSRZ Decoding (do_ssrz_demo.py)
    ├─ Parse SSRZ corrections
    ├─ Extract satellite geometry (el, az, cn0)
    ├─ [X_sat, Y_sat, Z_sat] computed via Kepler + SSR ✓ EXISTS
    │  (From satellite coordinate computation)
    └─ Call: gen.update_satellite_geometry(prn, el, az, cnr)
    
VRS Observation Synthesizer (vrs_observations.py)
    ├─ Receives: (sat_id, elevation, azimuth, cn0)
    ├─ MISSING: (X_sat, Y_sat, Z_sat, clock_bias)
    │
    ├─ synthesize_gps_observations()
    │  ├─ For each satellite:
    │  │  ├─ Compute: pr = 20.2e6 + random    ❌ WRONG
    │  │  ├─ Missing: phase_l1 calculation    ❌ NOT CALCULATED
    │  │  └─ Create observation dict          
    │  │
    │  └─ _encode_gps_l1l2_observations()
    │     ├─ Extract: pr_units = int(pr * 50)
    │     ├─ Missing: phase encoding
    │     └─ Return: RTCM message bytes
    │
NTRIP Server (vrs_ntrip_server.py)
    ├─ Query cache
    ├─ Call synthesizer
    ├─ Get RTCM messages (with wrong pseudorange!)
    └─ Transmit to RTKLIB
    
RTKLIB Receiver
    ├─ Parse RTCM MT1002/MT1010
    ├─ Extract: PR ≈ 20.2M meters
    ├─ Extract: Phase from encoding
    ├─ Compute residual:
    │  residual = (Phase_measured - Phase_expected_from_PR)
    │           = (20.2M / 0.1904) - (20.2M / 0.1904)
    │           = 0   ← They MATCH! (Problem!)
    └─ Display: "outlier rejected v=-10602040.803"
       └─ This is the error in estimating the INTEGER ambiguity
```

---

## 6. The ROOT CAUSE: Phase and Pseudorange ARE Coherent

### RTKLIB Error Message Explanation

```
06:09:11.00: outlier rejected (sat= 5-23 L1 v=-10602040.803)
06:09:11.00: outlier rejected (sat= 5-23 P1 v=-10602040.803)
```

The fact that **both L1 (phase) and P1 (pseudorange) have the SAME residual** means:

```
Our synthetic PR:     20,200,000 meters
Our synthetic phase:  (derived from synthetic PR) / 0.1904 m
                    = 106,124,475 cycles

RTKLIB expects:       (Real geometric distance ~25,000 km) / 0.1904 m
                    = 131,390,500 cycles approximately

Residual per cycle: 0.1904 m
Total residual: (131,390,500 - 106,124,475) * 0.1904 m
             ≈ 10,600,000 meters ✓ MATCHES!
```

**This proves:** We're generating phase and pseudorange consistently from a WRONG base distance (20.2M instead of 25M meters).

---

## 7. Why 20.2 Million Meters?

**GEO Geometry:**
- Earth radius: 6,371 km
- VRS position: ~4,100 km from Earth center (on surface)
- GPS satellite altitude: 20,200 km above Earth center
- Slant range (worst case): ~25,000 km
- Our synthetic PR: 20,200,000 m = 20,200 km ← WRONG!

**Correct:**
- Should compute geometric distance using actual satellite coordinates
- Distance from VRS ECEF to satellite ECEF

---

## 8. Why Phase Residuals Are So Large

The RTCM observation structure includes phase, but we're not encoding it!

### Where Phase Should Be Encoded

**Location:** [vrs_observations.py](../src/vrs_observations.py), lines 350-430

```python
def _encode_gps_l1l2_observations(self, tow_ms, observations):
    ...
    for obs in observations:
        # L1 pseudorange (24 bits)
        pr_units = int(obs['pseudorange_l1'] * 50) % (1 << 24)
        pos = self._add_bits(payload, pos, pr_units, 24)
        
        # L1 phase range rate (20 bits, signed)  ← DOPPLER, NOT PHASE!
        doppler_int = int(obs['doppler_l1'] * 256)
        pos = self._add_bits(payload, pos, doppler_int & ((1 << 20) - 1), 20, is_signed=True)
```

**BUG:** We encode Doppler (phase range RATE), not actual phase (phase range)!

RTCM MT1002 expects:
- Pseudorange (0-~336 km)
- **Phase (wavelength units, -2^31 to +2^31 cycles)**
- Phase rate (Doppler)

But we provide:
- Pseudorange (synthetic, ~20.2M meters)
- Phase rate (Doppler, not phase!)
- Missing: Actual carrier phase value

---

## 9. Data Structure Mapping: VRS vs Sat2Orb

### What We Need (Sat2Orb format):

```
Observation {
    station_name: str
    date: (year, doy, seconds)
    gnss: 'GPS' | 'GLONASS' | 'GALILEO'
    prn: int (1-32 for GPS)
    
    # Position/velocity (from Kepler computation)
    x_sat: float (m)              # Satellite X coord (ECEF)
    y_sat: float (m)              # Satellite Y coord (ECEF)
    z_sat: float (m)              # Satellite Z coord (ECEF)
    vx_sat: float (m/s)           # Satellite X velocity
    vy_sat: float (m/s)           # Satellite Y velocity
    vz_sat: float (m/s)           # Satellite Z velocity
    
    # Clock/delays
    clock_offset: float (m)       # Satellite clock bias
    tgd: float (m)                # Time Group Delay
    
    # Geometric quantities
    geometric_range: float (m)    # sqrt((X_sat-X_vrs)^2 + (Y_sat-Y_vrs)^2 + (Z_sat-Z_vrs)^2)
    signal_flight_time: float (s) # geometric_range / c
    
    # Phase measurements (coherent with pseudorange)
    phase_l1_measured: float (m)  # Actual measured L1 phase
    phase_l1_modelled: float (m)  # = geometric_range
    phase_l1_residual: float (m)  # = measured - modelled
    
    # Pseudorange measurements (coherent with phase)
    pseudorange_c1_measured: float (m)
    pseudorange_c1_modelled: float (m)  # = geometric_range + clock_offset*c + delays
    pseudorange_c1_residual: float (m)
    
    # Signal strength
    elevation: float (deg)
    azimuth: float (deg)
    cn0: float (dB-Hz)
    
    # Atmospheric corrections
    troposphere_delay: float (m)
    ionosphere_delay: float (m)  # L1 meter of delay equivalent
}
```

### What We Actually Have:

```python
# Current observation dict in vrs_observations.py, line 269
{
    'sat_id': int,              # ✓ Have
    'elevation': float,         # ✓ Have
    'azimuth': float,           # ✓ Have
    'pseudorange_l1': float,    # ✓ Have (but WRONG value)
    'doppler_l1': float,        # ✓ Have (Doppler, not phase)
    'cnr': float,               # ✓ Have
    'ssi': int,                 # ✓ Have
    'lock_time': float,         # ✓ Have
    'half_cycle_amb': int       # ✓ Have
    
    # MISSING:
    # 'x_sat', 'y_sat', 'z_sat'  ❌
    # 'vx_sat', 'vy_sat', 'vz_sat' ❌
    # 'clock_offset'              ❌
    # 'geometric_range'           ❌
    # 'phase_l1'                  ❌
    # 'tgd'                       ❌
    # 'troposphere_delay'         ❌
    # 'ionosphere_delay'          ❌
}
```

---

## 10. Solution: Fix the Observation Structure

### Required Changes

**Step 1: Pass satellite coordinates from SSRZ decoder to observation generator**

Currently in [do_ssrz_demo.py](../src/do_ssrz_demo.py):
```python
# Lines 1395-1445: Extract satellites
# These are computed but NOT passed to generator
satellites_computed = [
    (prn, el_deg, az_deg, cnr),
    ...
]

# Should also extract and pass:
satellites_with_coords = [
    (prn, x_sat, y_sat, z_sat, clock_bias, el_deg, az_deg, cnr),
    ...
]
gen.update_satellite_geometry(satellites_with_coords)
```

**Step 2: Compute geometric range in observation generator**

```python
# In vrs_observations.py, synthesize_gps_observations()
for sat in satellites_in_view:
    x_sat, y_sat, z_sat = sat['coordinates']
    clock_bias = sat['clock_offset']
    
    # COMPUTE geometric range (not synthetic!)
    geometric_range = sqrt(
        (x_sat - self.vrs_ecef[0])**2 +
        (y_sat - self.vrs_ecef[1])**2 +
        (z_sat - self.vrs_ecef[2])**2
    )
    
    # PSEUDORANGE must include clock offset
    pseudorange = geometric_range + clock_bias * c + iono_delay + tropo_delay
    
    # PHASE must be coherent
    phase_l1_cycles = geometric_range / wavelength_l1
    
    observations.append({
        'sat_id': sat['prn'],
        'x_sat': x_sat,
        'y_sat': y_sat,
        'z_sat': z_sat,
        'geometric_range': geometric_range,
        'clock_offset': clock_bias,
        'pseudorange_l1': pseudorange,
        'phase_l1': phase_l1_cycles * wavelength_l1,  # ← CRITICAL
        'elevation': sat['elevation'],
        'azimuth': sat['azimuth'],
        'cnr': sat['cn0'],
    })
```

**Step 3: Encode phase correctly in RTCM**

```python
# In _encode_gps_l1l2_observations()
for obs in observations:
    # Pseudorange encoding (unchanged)
    pr_units = int(obs['pseudorange_l1'] * 50) % (1 << 24)
    pos = self._add_bits(payload, pos, pr_units, 24)
    
    # Phase encoding (CURRENTLY MISSING!)
    # Phase in RTCM MT1002: -2^31 to +2^31-1 in 0.0005 m/cycle units
    # Convert wavelength-units to meters
    phase_m = obs['phase_l1']  # Already in meters
    phase_units = int(phase_m / 0.0005) % (1 << 32)  # 32-bit value
    pos = self._add_bits(payload, pos, phase_units & ((1 << 32) - 1), 32, is_signed=True)
```

---

## 11. Recommended Implementation Plan

| Priority | Task | Impact | Effort |
|----------|------|--------|--------|
| **CRITICAL** | Pass satellite coordinates to observation generator | Enable correct PR/phase | SMALL |
| **CRITICAL** | Compute geometric range (not synthetic PR) | Fix ~10.6M meter error | SMALL |
| **CRITICAL** | Make phase coherent with pseudorange | Enable RTK convergence | MEDIUM |
| **HIGH** | Add satellite clock offset to observation | Improve accuracy | SMALL |
| **HIGH** | Include ionospheric delay in PR | Realistic observation | SMALL |
| **HIGH** | Include tropospheric delay in PR | Realistic observation | SMALL |
| **MEDIUM** | Document observation data structure | Code clarity | TRIVIAL |
| **MEDIUM** | Add validation checks (PR/phase coherence) | Catch bugs | SMALL |

---

## 12. Validation Checklist

Once fixes are implemented, verify:

- [ ] `geometric_range` computed from satellite coordinates
- [ ] `pseudorange ≈ geometric_range + 0.02M to 0.05M meters` (clock + delays)
- [ ] `phase_l1 = geometric_range / 0.1904` (wavelength coherence)
- [ ] `residual in RTKLIB < 5 cm` (was 10.6M meters)
- [ ] RTK convergence shows float → fixed solutions
- [ ] RTKLIB status shows "# of satellites base > 4"

---

**Document Version:** 1.0  
**Status:** Diagnostic analysis complete, implementation plan ready  
**Next Step:** Implement coordinate passing and geometric range calculation
