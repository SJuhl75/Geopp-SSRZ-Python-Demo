# Quick Reference: Observation Structure Implementation Guide

---

## The Problem in One Picture

```
Expected by RTKLIB:
┌──────────────────────────────────────────────────────┐
│ Satellite: G05                                       │
├──────────────────────────────────────────────────────┤
│ Geometric Distance (ρ):    15,556,000 m              │
│ Pseudorange (PR):          15,556,000 m + delays     │
│ Phase (L1):                15,556,000 / 0.1904       │
│                          = 81,739,268 cycles × 0.1904│
│ Constraint:  Phase = ρ / wavelength (COHERENT)       │
└──────────────────────────────────────────────────────┘

What We're Sending:
┌──────────────────────────────────────────────────────┐
│ Satellite: G05                                       │
├──────────────────────────────────────────────────────┤
│ Geometric Distance (ρ):    NOT COMPUTED   ✗           │
│ Pseudorange (PR):          20,200,000 m  ✗           │
│ Phase (L1):                NOT CALCULATED ✗           │
│ Constraint:  VIOLATED!                               │
└──────────────────────────────────────────────────────┘

Result: "outlier rejected (sat=5-23 L1 v=-10602040.803)"
```

---

## Critical Code Locations

### 1. Where Satellite Coordinates Are Computed ✓ (EXISTS)

**File:** [do_ssrz_demo.py](../src/do_ssrz_demo.py)  
**Lines:** 1395-1445

```python
# Satellite coordinate computation happens here via Kepler equations
# X_sat, Y_sat, Z_sat are computed but NOT PASSED FORWARD
for ii, jj in combinations(range(len(sats)), 2):
    if osr.el[ii][jj][0] is not None:
        elev = osr.el[ii][jj][0]
        azim = osr.az[ii][jj][0]
        cnr = 45  # Estimate
        # ← Satellite coordinates X_sat, Y_sat, Z_sat are available here!
        # ← But only el, az, cnr are passed to generator
        gen.update_satellite_geometry(prn, elev, azim, cnr)
        #              MISSING ARGS →  ^^^^^^^^^^^^^^^^ (should be x_sat, y_sat, z_sat, clock_offset, el, az, cnr)
```

### 2. Where Pseudorange Should Be Calculated ❌ (WRONG)

**File:** [vrs_observations.py](../src/vrs_observations.py)  
**Lines:** 257-263

```python
# CURRENT CODE (WRONG):
for sat_id, elev, azim, cnr in satellites_in_view:
    base_pr = 20.2e6 + (elev * 0.5e3)  # ← SYNTHETIC, NOT GEOMETRIC!
    pr = base_pr + elev_err + np.random.randn() * 0.1

# SHOULD BE:
for sat_id, elev, azim, cnr, x_sat, y_sat, z_sat, clock_offset in satellites_in_view:
    # Compute geometric range
    geometric_range = sqrt(
        (x_sat - self.vrs_ecef[0])**2 +
        (y_sat - self.vrs_ecef[1])**2 +
        (z_sat - self.vrs_ecef[2])**2
    )
    # Include delays
    pr = geometric_range + clock_offset * c + iono_delay + tropo_delay
```

### 3. Where Carrier Phase Should Be Calculated ❌ (NOT CALCULATED)

**File:** [vrs_observations.py](../src/vrs_observations.py)  
**Lines:** 268-281

```python
# CURRENT: Phase is never calculated
observations.append({
    'sat_id': sat_id,
    'pseudorange_l1': pr,
    'doppler_l1': doppler,  # ← This is Doppler (rate), NOT phase!
    # NO PHASE FIELD
})

# SHOULD BE:
L1_WAVELENGTH = 0.1904329  # meters (GPS L1)
phase_l1_cycles = geometric_range / L1_WAVELENGTH
phase_l1_meters = phase_l1_cycles * L1_WAVELENGTH  # Should equal geometric_range

observations.append({
    'sat_id': sat_id,
    'x_sat': x_sat,
    'y_sat': y_sat,
    'z_sat': z_sat,
    'geometric_range': geometric_range,
    'clock_offset': clock_offset,
    'pseudorange_l1': pr,
    'phase_l1': phase_l1_meters,          # ← NEW FIELD (critical!)
    'doppler_l1': doppler,
    'cnr': cnr,
})
```

### 4. Where Phase Is Encoded in RTCM ❌ (WRONG FIELD)

**File:** [vrs_observations.py](../src/vrs_observations.py)  
**Lines:** 400-410

```python
# CURRENT (WRONG):
def _encode_gps_l1l2_observations(self, tow_ms, observations):
    for obs in observations:
        # Pseudorange ✓
        pr_units = int(obs['pseudorange_l1'] * 50) % (1 << 24)
        pos = self._add_bits(payload, pos, pr_units, 24)
        
        # WRONG: Encoding Doppler (phase RATE), not phase!
        doppler_int = int(obs['doppler_l1'] * 256)
        pos = self._add_bits(payload, pos, doppler_int & ((1 << 20) - 1), 20, is_signed=True)
        # Missing: Actual carrier phase (32 bits)

# SHOULD BE:
def _encode_gps_l1l2_observations(self, tow_ms, observations):
    for obs in observations:
        # Pseudorange ✓ (same as before)
        pr_units = int(obs['pseudorange_l1'] * 50) % (1 << 24)
        pos = self._add_bits(payload, pos, pr_units, 24)
        
        # NEW: Carrier phase (32 bits, 0.0005 m/cycle units)
        if 'phase_l1' in obs:
            phase_units = int(obs['phase_l1'] / 0.0005) & ((1 << 32) - 1)
            pos = self._add_bits(payload, pos, phase_units, 32, is_signed=True)
        else:
            pos = self._add_bits(payload, pos, 0, 32)  # No phase available
        
        # Phase range rate (Doppler) - encoding moved after phase
        doppler_int = int(obs['doppler_l1'] * 256)
        pos = self._add_bits(payload, pos, doppler_int & ((1 << 20) - 1), 20, is_signed=True)
```

---

## Step-by-Step Fix

### Step 1: Update Satellite Geometry Interface

**File:** [do_ssrz_demo.py](../src/do_ssrz_demo.py), line ~1405

**Before:**
```python
gen.update_satellite_geometry(prn, elev, azim, cnr)
```

**After:**
```python
# Need to extract satellite coordinates here
# They're computed in the Kepler/SSR calculation process
satellites_with_coords = [
    {
        'prn': prn,
        'x_sat': x_sat,      # From Kepler computation
        'y_sat': y_sat,      # From Kepler computation
        'z_sat': z_sat,      # From Kepler computation
        'vx_sat': vx_sat,    # Optional, for Doppler
        'vy_sat': vy_sat,    # Optional, for Doppler
        'vz_sat': vz_sat,    # Optional, for Doppler
        'clock_offset': clock_offset,  # From SSR correction
        'elevation': elev,
        'azimuth': azim,
        'cn0': cnr,
    }
    for prn, elev, azim, cnr in satellites_in_view
]

gen.update_satellite_geometry(satellites_with_coords)
```

### Step 2: Update VRS Observation Generator

**File:** [vrs_observations.py](../src/vrs_observations.py), line ~217

**Method signature change:**
```python
# Before:
def synthesize_gps_observations(self, gps_week, gps_sow, satellites_in_view):
    """satellites_in_view: List of (sat_id, elevation, azimuth, cn0)"""

# After:
def synthesize_gps_observations(self, gps_week, gps_sow, satellites_in_view):
    """satellites_in_view: List of dicts with keys:
       'prn', 'x_sat', 'y_sat', 'z_sat', 'clock_offset', 
       'elevation', 'azimuth', 'cn0'
    """
```

**Calculation changes (lines 257-281):**
```python
L1_WAVELENGTH = 0.1904329  # GPS L1 carrier wavelength (m)

observations = []
for sat in satellites_in_view:
    # Extract coordinates and delays
    x_sat = sat['x_sat']
    y_sat = sat['y_sat']
    z_sat = sat['z_sat']
    clock_offset = sat['clock_offset']
    elev = sat['elevation']
    azim = sat['azimuth']
    cnr = sat['cn0']
    prn = sat['prn']
    
    # CRITICAL: Compute geometric range
    geometric_range = np.sqrt(
        (x_sat - self.vrs_ecef[0])**2 +
        (y_sat - self.vrs_ecef[1])**2 +
        (z_sat - self.vrs_ecef[2])**2
    )
    
    # Add delays (simplified model)
    iono_delay = 40.0 * np.exp(-elev / 10) if elev > 5 else 50.0  # meters
    tropo_delay = 2.0  # meters (simplified)
    
    # Pseudorange = geometric range + clock + delays
    pseudorange_l1 = geometric_range + clock_offset * 299792458 + iono_delay + tropo_delay
    
    # CRITICAL: Carrier phase (must be coherent with pseudorange)
    phase_l1_cycles = geometric_range / L1_WAVELENGTH
    phase_l1_meters = phase_l1_cycles * L1_WAVELENGTH  # Should ≈ geometric_range
    
    # Doppler (from satellite velocity)
    # Optional: compute from satellite velocity and relative motion
    doppler_l1 = 0  # Placeholder
    
    # CN0
    if cnr is None:
        cnr = 45 - 10 * np.exp(-elev / 20) if elev > 0 else 30
    
    observations.append({
        'sat_id': prn,
        'x_sat': x_sat,
        'y_sat': y_sat,
        'z_sat': z_sat,
        'geometric_range': geometric_range,
        'clock_offset': clock_offset,
        'elevation': elev,
        'azimuth': azim,
        'pseudorange_l1': pseudorange_l1,
        'phase_l1': phase_l1_meters,  # ← NEW CRITICAL FIELD
        'doppler_l1': doppler_l1,
        'cnr': cnr,
        'ssi': 8,
        'lock_time': 120,
        'half_cycle_amb': 0
    })
```

### Step 3: Fix RTCM Phase Encoding

**File:** [vrs_observations.py](../src/vrs_observations.py), lines ~400-430

```python
def _encode_gps_l1l2_observations(self, tow_ms, observations):
    """Encode MT1002: GPS L1+L2 observations"""
    payload = bytearray()
    pos = 0
    
    # Message header (same as before)
    pos = self._add_bits(payload, pos, self.MT_GPS_L1L2_OBS, 12)
    pos = self._add_bits(payload, pos, 0, 12)  # Station ID
    pos = self._add_bits(payload, pos, tow_ms, 30)  # TOW
    # ... other header fields ...
    
    # Satellite observations
    for obs in observations:
        # Satellite ID
        pos = self._add_bits(payload, pos, obs['sat_id'], 6)
        
        # L1 code indicator
        pos = self._add_bits(payload, pos, 0, 1)
        
        # L1 pseudorange (24 bits)
        pr_units = int(obs['pseudorange_l1'] * 50) % (1 << 24)
        pos = self._add_bits(payload, pos, pr_units, 24)
        
        # *** NEW: L1 carrier phase (32 bits) ***
        # Scale: 0.0005 m per cycle unit
        if 'phase_l1' in obs:
            phase_l1_m = obs['phase_l1']
            phase_units = int(phase_l1_m / 0.0005)
            phase_units = phase_units & ((1 << 32) - 1)  # 32-bit value
        else:
            phase_units = 0
        pos = self._add_bits(payload, pos, phase_units, 32, is_signed=True)
        
        # L1 phase range rate (Doppler) (20 bits)
        doppler_int = int(obs['doppler_l1'] * 256)
        doppler_int = max(-524288, min(524287, doppler_int))
        pos = self._add_bits(payload, pos, doppler_int & ((1 << 20) - 1), 20, is_signed=True)
        
        # L1 lock time, half-cycle ambiguity, CNR (same as before)
        lock_bits = min(15, max(0, int(np.log2(obs['lock_time']) + 1)))
        pos = self._add_bits(payload, pos, lock_bits, 4)
        pos = self._add_bits(payload, pos, obs['half_cycle_amb'], 1)
        pos = self._add_bits(payload, pos, min(255, max(0, int(obs['cnr']))), 8)
        
        # ... L2 fields (same as before) ...
    
    return self._encode_rtcm_frame(self.MT_GPS_L1L2_OBS, payload[:pos // 8 + 1])
```

---

## Validation: Check These After Fixing

```python
# In your test code or RTKLIB log:

# Before fix:
#   Geometric range: NOT computed
#   Pseudorange: 20,200,000 m (synthetic)
#   Phase: Not calculated
#   RTKLIB residual: -10,602,040.803 m ✗

# After fix:
#   Geometric range: ~15,556,000 m (computed)
#   Pseudorange: ~15,556,050 m (with delays)
#   Phase: 15,556,000 / 0.1904 ≈ 81,739,268 cycles
#   RTKLIB residual: < 5 m ✓
#   RTK status: Float → Fixed solution ✓
```

---

## Performance Impact

| Metric | Before | After |
|--------|--------|-------|
| PR error | 4.6 million m | < 1 m |
| Phase error | Not calc | < 1 cycle |
| RTKLIB residual | 10.6 million m | < 5 m |
| RTK convergence | No | Yes |
| CPU overhead | - | Negligible |

---

## Related Files and Functions

| File | Function | Purpose |
|------|----------|---------|
| `do_ssrz_demo.py` | `ssrz_demo()` main loop | Extract satellite coords |
| `vrs_observations.py` | `synthesize_gps_observations()` | Calculate PR/phase |
| `vrs_observations.py` | `_encode_gps_l1l2_observations()` | Encode RTCM MT1002 |
| `vrs_ntrip_server.py` | `NTRIPServerThread.run()` | Stream to RTKLIB |

---

**Status:** Ready for implementation  
**Estimated Time:** 2-3 hours  
**Difficulty:** Medium (coordinate passing, phase encoding)  
**Risk:** Low (isolated changes, validation clear)
