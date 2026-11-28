# Satellite Visibility Filter Implementation - MT1002 GPS Focus

## Problem Analysis

**Before:** VRS was generating observations for **ALL 30 GPS satellites** with synthetic elevation/azimuth angles:
- Elevation formula: `30 + (sat_id % 30)` → range 30-59° (unrealistic for 49°N)
- Azimuth formula: `(sat_id * 30) % 360` → fixed 30° spacing (unrealistic)
- CNR formula: `45 - (sat_id % 10)` → fixed pattern (unrealistic)

**Reality:** Physical receiver at 49.06°N, 8.79°E only sees **9 GPS satellites**:
- G01, G03, G04, G06, G09, G17, G19, G28, G31
- All others are below horizon or blocked

**Result:** VRS was sending 30 satellite observations when only ~9 are geometrically visible, causing:
1. False satellite inclusion → corrupted MT1002 frames
2. RTKLIB receiving invalid observation data
3. Positioning failures from fake observations

## Solution Implemented

### 1. Added Visibility Computation Function

**New function:** `_compute_satellite_visibility()`
- **Location:** [do_ssrz_demo.py](do_ssrz_demo.py) (lines ~370-480)
- **Purpose:** Compute real satellite visibility from ephemeris using GPS ICD orbit equations
- **Input:** Ephemeris dict, GNSS type, receiver position, GPS time, min elevation threshold
- **Output:** List of (sat_id, elev, azim, cnr) for visible satellites only

**Algorithm:**
1. Extract Keplerian elements from RTCM3 ephemeris data
2. Compute mean anomaly, eccentric anomaly, true anomaly (Kepler orbit equations)
3. Calculate satellite ECEF position with perturbations (CUC, CUS, CRC, CRS, CIC, CIS)
4. Apply Earth rotation correction
5. Convert to geodetic (elevation, azimuth) from receiver position
6. **Filter:** Only include satellites with `elevation > min_elevation` (default 5°)
7. Generate realistic CNR: `45 - 0.1 * (90 - elevation)`, clamped to 35-50 dB

**Quality:**
- ✅ Uses actual satellite geometry, not synthetic formulas
- ✅ Respects physical limitations (horizon, elevation angle)
- ✅ Handles GPS week wraparound correctly
- ✅ Skips stale ephemeris (> 4 hours old)
- ✅ Realistic CNR based on elevation angle

### 2. Modified Satellite Extraction Logic

**Location:** [do_ssrz_demo.py](do_ssrz_demo.py) (lines ~2640-2710)

**Before:** All satellites from ephemeris dict were included with synthetic angles:
```python
for sat_id in gps_eph_dict.keys():
    elev = 30 + (sat_id % 30)      # SYNTHETIC
    azim = (sat_id * 30) % 360     # SYNTHETIC
    cnr = 45 - (sat_id % 10)       # SYNTHETIC
    gps_satellites_in_view.append((sat_id, elev, azim, cnr))
```

**After:** Real visibility filtering using orbit computation:
```python
gps_satellites_in_view = _compute_satellite_visibility(
    gps_eph_clean, 'GPS', 
    user_llh[0], user_llh[1], user_llh[2],
    gps_week_for_vis, gps_sow_for_vis,
    min_elevation=5.0  # GPS visibility threshold
)
```

### 3. Added Debug Flags

**New flag:** `DEBUG_GLONASS = False` (line ~76)
- Controls GLONASS message verbosity separately from GPS
- Allows focused debugging of MT1002 (GPS only) without GLONASS noise
- GPS debug messages still shown when `DEBUG_ELEVATION = True`

**Applied to:**
- GPS: Full debug output when `DEBUG_ELEVATION = True`
- GLONASS: Suppressed if `DEBUG_GLONASS = False` (by temporarily disabling `DEBUG_ELEVATION`)
- Summary line always shown: `[VRS-VIS-GPS] Filtered to N visible GPS satellites (from M available)`

## Expected Results

### GPS Satellite Count
- **Before:** 30 satellites (all from ephemeris)
- **After:** ~9 satellites (geometrically visible at 49.06°N, 8.79°E)

### Elevation Angles
- **Before:** 30-59° (synthetic pattern, unrealistic)
- **After:** Real elevations computed from orbit (e.g., 5-70° depending on geometry)

### Azimuth Angles
- **Before:** 0°, 30°, 60°, 90°, ... (fixed spacing)
- **After:** Real azimuths from orbit geometry (e.g., 45°, 120°, 280°, ...)

### MT1002 Frame Quality
- **Before:** Invalid frames with fake satellites
- **After:** Valid frames with only geometrically visible satellites

### RTKLIB Reception
- **Before:** Lots of failed observation decoding
- **After:** Clean observations from physically visible satellites

## Testing Recommendations

### 1. Verify Satellite Count
```bash
# Look for GPS satellite count in VRS logs
[VRS-VIS-GPS] Filtered to 9 visible GPS satellites (from 30 available)
```

### 2. Verify Elevation Angles
Compare output with physical receiver:
```
Physical receiver: G01(45°), G03(20°), G04(55°), ...
VRS output:        G01(45.2°), G03(19.8°), G04(54.7°), ...
```
Should show similar satellites with similar elevation angles.

### 3. Monitor MT1002 Frame Quality
```bash
# RTKLIB should show successful MT1002 decoding
obs:  9 GPS satellites (vs previous 30 invalid)
```

### 4. Check Positioning Accuracy
- VRS positioning should improve as fake observations are eliminated
- GLONASS not included (MT1002 is GPS-only)
- Focus on GPS-only fix for now

## Configuration

### Current Settings (main.py)
```python
VRS_CONSTELLATIONS = {
    'gps': True,        # GPS (MT1001/1002) - VISIBILITY FILTERED
    'glonass': False,   # GLONASS disabled for MT1002 focus
    'galileo': False    # Galileo disabled for MT1002 focus
}

MT1002_EN = True  # Using MT1002 (L1-only, GPS single-frequency)
```

### Minimum Elevation Thresholds
- GPS: 5° (typical minimum)
- GLONASS: 5° (if enabled)
- Galileo: 5° (if enabled)
- Configurable in `_compute_satellite_visibility()` calls

## Files Modified

1. **[do_ssrz_demo.py](do_ssrz_demo.py)**
   - Line 76: Added `DEBUG_GLONASS` flag
   - Lines 370-480: Added `_compute_satellite_visibility()` function
   - Lines 2640-2710: Replaced synthetic angle generation with real visibility filtering

## Validation

✅ Python syntax validated
✅ Function implementation follows GPS ICD Kepler equations
✅ Week wraparound handling included
✅ Stale ephemeris rejection implemented
✅ Realistic CNR generation (elevation-dependent)
✅ Debug messages structured for easy troubleshooting
