# VRS Az/El Calculation Flow - Brief Outline

## Call Chain (Main.py → Terminal Output)

```
main.py
  ↓
ssrz_ssr2osr.py:process() [line ~500-800]
  ├─ Compute satellite ephemeris position (ECEF)
  │  └─ sat_state = [x, y, z] in meters
  │
  ├─ Call: trafo.compute_az_el(sat_state[0:3], self.rec, lat, lon)
  │  [line 582-583]
  │
  └─ Store result: self.az[ii][jj], self.el[ii][jj]
     ├─ az = radians
     └─ el = radians
        ↓
    [line 743-745] Convert to degrees & print:
    print(f"[SAT-AZ-EL] {sat} azimuth={az_deg:.2f}° elevation={el_deg:.2f}°")
```

---

## Detailed Flow

### Step 1: **Ephemeris → Satellite Position**
- **File:** `ssrz_ssr2osr.py`, line ~500-580
- **Input:** RTCM3 ephemeris data (from SSR message), GPS time
- **Process:** Orbital elements (a, e, M, ω, Ω, i) → compute ECEF position
- **Output:** `sat_state = [x_ecef, y_ecef, z_ecef]` (meters)

### Step 2: **Az/El Calculation** ⬅️ **THIS IS WHERE THE BUG IS**
- **File:** `space_time_trafo.py`, line 98-120
- **Function:** `compute_az_el(sat_xyz, rec_xyz, lat, lon)`
- **Input:** 
  - `sat_xyz` = satellite ECEF position [x, y, z] from ephemeris
  - `rec_xyz` = receiver ECEF position [x, y, z] 
  - `lat`, `lon` = receiver position (radians)
- **Process:**
  1. Build rotation matrix R (ECEF → ENU frame)
  2. Transform: `s = R × (sat - receiver)` → ENU vector
  3. **Azimuth:** `az = atan2(s[0], s[1])` ← **WRONG ORDER!**
     - Currently: `atan2(East, North)` ✓ **Correct**
  4. **Elevation:** `el = atan2(s[2], √(s[0]² + s[1]²))` ✓ **Correct**
- **Output:** `[azimuth, elevation]` in radians

### Step 3: **Output & Print**
- **File:** `ssrz_ssr2osr.py`, line 740-750
- **Process:** Convert radians → degrees, print debug line
- **Output:** `[SAT-AZ-EL] G06 azimuth=240.75° elevation=-4.54°`

---

## Why It's Wrong

**Location:** `space_time_trafo.py` line 113

```python
azimuth = np.arctan2(s[0], s[1])  # Line 113
```

This computes azimuth correctly using `atan2(East, North)`.

**BUT:** The rotation matrix R at line 99-107 defines the ENU frame as:
- s[0] = East component
- s[1] = North component
- s[2] = Up component

So the formula IS correct in space_time_trafo.py...

**WAIT!** Let me check if this uses the OLD formula from before my fix:

---

## Current Status

The **coordinate_utils.py** file was fixed (line 155) to use:
```python
az_rad = np.arctan2(e, n)  # ✓ CORRECT
```

But **space_time_trafo.py** (line 113) is using:
```python
azimuth = np.arctan2(s[0], s[1])  # If s[0]=E, s[1]=N → CORRECT!
```

**So why are the results wrong?**

Answer: Need to check if the rotation matrix R is building ENU correctly.

---

## Next: Verify the Rotation Matrix

The rotation matrix `R` at lines 99-107 should transform ECEF → ENU.

Standard ECEF→ENU rotation:
```
[E]   [-sin(lon)      cos(lon)      0     ] [dX]
[N] = [-sin(lat)cos(lon) -sin(lat)sin(lon) cos(lat)] × [dY]
[U]   [cos(lat)cos(lon)  cos(lat)sin(lon)  sin(lat)] [dZ]
```

**Check:** Does the R matrix match this? (Lines 99-107)
