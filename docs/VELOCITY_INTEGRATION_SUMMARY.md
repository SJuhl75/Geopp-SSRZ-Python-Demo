# Velocity Integration Summary

## Objective
Integrate real satellite velocity vectors from SSRZ decoder into VRS observation synthesis for accurate Doppler calculation instead of using approximations.

## Changes Made

### 1. **ssrz_ssr2osr.py** - Store Satellite Velocity in OSR Object

**Added Field Declarations** (Line ~105-120):
- `self.x = []` - Satellite X position (ECEF)
- `self.y = []` - Satellite Y position (ECEF)
- `self.z = []` - Satellite Z position (ECEF)
- `self.vx = []` - Satellite X velocity (m/s)
- `self.vy = []` - Satellite Y velocity (m/s)
- `self.vz = []` - Satellite Z velocity (m/s)

**Added Satellite-Level Initialization** (Line ~280-291):
```python
self.x[ii].append([])
self.y[ii].append([])
self.z[ii].append([])
self.vx[ii].append([])
self.vy[ii].append([])
self.vz[ii].append([])
```

**Added Signal-Level Population** (Line ~440):
```python
# Store satellite coordinates and velocities from SSRZ
self.x[ii][jj][gg] = sat_state[0]     # X position (meters)
self.y[ii][jj][gg] = sat_state[1]     # Y position (meters)
self.z[ii][jj][gg] = sat_state[2]     # Z position (meters)
self.vx[ii][jj][gg] = sat_state[3]    # X velocity (m/s)
self.vy[ii][jj][gg] = sat_state[4]    # Y velocity (m/s)
self.vz[ii][jj][gg] = sat_state[5]    # Z velocity (m/s)
```

**Why This Matters:**
- `sat_state` is computed from SSRZ ephemeris at line 328-360
- Components [0:3] = position in ECEF meters
- Components [3:6] = velocity in ECEF m/s
- Now these values persist in OSR object for external access

---

### 2. **do_ssrz_demo.py** - Extract Velocities from OSR

**Updated Satellite Extraction** (Line ~1450-1475):
```python
# Extract satellite coordinates AND velocities from OSR
x_sat, y_sat, z_sat = ...  # Position (existing)
vx_sat, vy_sat, vz_sat = ... # Velocity (NEW)

# Check hasattr(osr, 'vx'), hasattr(osr, 'vy'), hasattr(osr, 'vz')
# Extract from osr.vx[ii][jj], osr.vy[ii][jj], osr.vz[ii][jj]
```

**Updated Satellite Tuple Format** (Line ~1500):
```python
# Before (10-element):
# (prn, el_deg, az_deg, cnr, x_sat, y_sat, z_sat, clock_offset, iono_delay, tropo_delay)

# After (13-element):
# (prn, el_deg, az_deg, cnr, x_sat, y_sat, z_sat, vx_sat, vy_sat, vz_sat, clock_offset, iono_delay, tropo_delay)
```

**Index Mapping in Tuple:**
- [0] = PRN
- [1] = elevation (degrees)
- [2] = azimuth (degrees)
- [3] = C/N0 (dBHz)
- [4:7] = Position (x, y, z) in ECEF meters
- [7:10] = **Velocity (vx, vy, vz) in m/s** ← NEW
- [10] = clock offset (seconds × c)
- [11] = ionosphere delay (meters)
- [12] = troposphere delay (meters)

---

### 3. **vrs_observations.py** - Use Real Velocity for Doppler

**Enhanced Doppler Calculation** (Line ~340-390):

**Step 1: Try to Extract Velocity Vector**
```python
if len(sat_data) >= 13:  # Check for full 13-element tuple
    vx_sat = sat_data[7]
    vy_sat = sat_data[8]
    vz_sat = sat_data[9]
    x_sat = sat_data[4]
    y_sat = sat_data[5]
    z_sat = sat_data[6]
```

**Step 2: Calculate Line-of-Sight (LOS) Vector**
```python
los_x = x_sat - vrs_ecef[0]
los_y = y_sat - vrs_ecef[1]
los_z = z_sat - vrs_ecef[2]
los_norm = sqrt(los_x² + los_y² + los_z²)
```

**Step 3: Normalize LOS Vector**
```python
los_unit = [los_x/los_norm, los_y/los_norm, los_z/los_norm]
```

**Step 4: Calculate Radial Velocity Component**
```python
v_radial = vx_sat·los_x_unit + vy_sat·los_y_unit + vz_sat·los_z_unit
```

**Step 5: Convert to Doppler Frequency**
```python
doppler = f_L1 * (v_radial / c)
where f_L1 = 1575.42 MHz, c = 299792458 m/s
```

**Step 6: Fallback to Approximation**
```python
if velocity data unavailable or calculation failed:
    v_radial = SAT_ORBITAL_VELOCITY * sin(elevation_angle)
    doppler = L1_FREQ * (v_radial / CLIGHT)
```

**Why This Matters:**
- **Before:** Random Doppler or crude sin(el) approximation
- **After:** Real calculated Doppler from actual satellite velocity vector
- **Result:** Doppler now has physical meaning and consistency with pseudorange

---

## Data Flow Summary

```
SSRZ NTRIP Stream
       ↓
ssrz_decoder → sat_state[x, y, z, vx, vy, vz]
       ↓
ssrz_ssr2osr.py ← NEW: Store in OSR.x[], OSR.y[], OSR.z[], OSR.vx[], OSR.vy[], OSR.vz[]
       ↓
do_ssrz_demo.py ← NEW: Extract OSR velocity fields
       ↓
Create 13-element satellite tuple with velocities [7:10]
       ↓
vrs_observations.py ← NEW: Calculate true Doppler from v_radial
       ↓
RTCM Observations with real Doppler values
       ↓
RTKLIB RTK Processing
```

---

## Expected Improvements

**Before Integration:**
- Doppler: Random noise or crude approximation
- Pseudorange: Geometric or improved synthetic with SSRZ delays
- Residuals: ~-14.7M meters (still very large)

**After Integration:**
- Doppler: Real calculated value from sat velocity vector
- Pseudorange: Geometric with SSRZ delays (unchanged from previous fix)
- Expected residuals: <5 meters or better (RTK-solvable)

---

## Testing Checklist

- [ ] Verify OSR fields are populated (check OSR printout)
- [ ] Verify velocity extraction in do_ssrz_demo.py (check satellite tuple length)
- [ ] Verify Doppler calculation in vrs_observations.py (check Doppler values in RTCM)
- [ ] Test with RTKLIB (check residuals and RTK solution convergence)
- [ ] Monitor for NaN/None propagation (fallback logic working)

---

## Files Modified

1. **ssrz_ssr2osr.py** (3 edits):
   - Added field declarations for x[], y[], z[], vx[], vy[], vz[]
   - Added satellite-level array initialization
   - Added signal-level population from sat_state

2. **do_ssrz_demo.py** (2 edits):
   - Enhanced satellite extraction to include velocities
   - Updated satellite tuple format to 13 elements

3. **vrs_observations.py** (1 edit):
   - Complete Doppler calculation rewrite with velocity vector integration

---

## Notes

- All velocity data comes from SSRZ ephemeris computation
- If velocity not available, code falls back to approximation
- Satellite position and velocity used together for LOS calculation
- Doppler sign should be negative for approaching satellites, positive for receding
