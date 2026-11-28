# Off-By-One Bug Fix - RTCM3 Ephemeris Parser

## Date: 2026-02-06

## Problem Summary

**Critical Bug**: VRS satellite positions were systematically off by one satellite ID.

**Symptom**: VRS G08 contained G07's ephemeris parameters, causing ~50 Megameter ECEF position errors and 60-150° Az/El errors.

**Evidence**:
```
RTKLIB G07: M=-1.3612, e=0.020314, omega0=0.419137
VRS G08:    m0=-1.361179, e=0.0203144, omega0=0.419137
(EXACT MATCH → Off-by-one confirmed)
```

## Root Cause

**RTCM3 Specification**:
- GPS MT1019 Satellite ID (DF009): 6 bits, **encodes PRN directly** (1-32 for G01-G32)
- GLONASS MT1020 Satellite ID (DF038): 6 bits, **encodes slot number directly** (1-24)
- Galileo MT1045/1046 Satellite ID (DF252): 6 bits, **encodes satellite ID directly** (1-36)

**Our Bug**:
```python
sat_id = bs.read_bits(6)        # Reads 7 for G07
self.gps_ephs[sat_id + 1] = eph # Stores at key 8 ❌ BUG!
```

**Expected (RTKLIB reference)**:
```c
prn = getbitu(rtcm->buff, i, 6);    // Reads 7 for G07
sat = satno(SYS_GPS, prn);          // Converts to internal sat number
rtcm->nav.eph[sat-1] = eph;         // Stores correctly
```

## Fix Applied

### GPS MT1019 (`ntrip_ephemeris_client.py` line ~314, 345)

**Before**:
```python
'prn': sat_id + 1,
self.gps_ephs[sat_id + 1] = eph
```

**After**:
```python
'prn': sat_id,  # FIXED: RTCM3 DF009 encodes PRN directly (1-32)
self.gps_ephs[sat_id] = eph  # Store with PRN as key directly
```

### GLONASS MT1020 (`ntrip_ephemeris_client.py` line ~392, 402)

**Before**:
```python
'prn': sat_id + 1,
self.glonass_ephs[sat_id + 1] = eph
```

**After**:
```python
'prn': sat_id,  # FIXED: RTCM3 DF038 encodes slot number directly (1-24)
self.glonass_ephs[sat_id] = eph
```

### Galileo MT1045 (`ntrip_ephemeris_client.py` line ~454, 479)

**Before**:
```python
'prn': sat_id + 1,
self.galileo_ephs[sat_id + 1] = eph
```

**After**:
```python
'prn': sat_id,  # FIXED: RTCM3 DF252 encodes satellite ID directly (1-36)
self.galileo_ephs[sat_id] = eph
```

### Galileo MT1046 (`ntrip_ephemeris_client.py` line ~547, 578)

**Before**:
```python
'prn': sat_id + 1,
self.galileo_ephs[sat_id + 1] = eph
```

**After**:
```python
'prn': sat_id,  # FIXED: RTCM3 DF252 encodes satellite ID directly (1-36)
self.galileo_ephs[sat_id] = eph
```

## Verification

### Compilation Check
```bash
✓ python3 -m py_compile src/ntrip_ephemeris_client.py
```

### Expected Results After Fix

1. **Ephemeris Alignment**:
   - VRS G07 will now contain G07's ephemeris (not G06's)
   - VRS G08 will now contain G08's ephemeris (not G07's)

2. **ECEF Position Accuracy**:
   - Before: ~50 Megameter errors (wrong satellite)
   - After: <1 km errors (correct satellite with proper orbital computation)

3. **Az/El Accuracy**:
   - Before: 60-150° azimuth errors, negative elevations
   - After: <1° errors matching RTKLIB

## Testing Plan

1. **Restart VRS server** to reload corrected parser
2. **Compare ephemeris parameters** for visible satellites: `VRS G07 ≈ RTKLIB G07` (not G08!)
3. **Check ECEF positions**: Should be within 1 km of RTKLIB
4. **Verify Az/El**: Should match RTKLIB within 1-2°

## Related Fixes

This completes the VRS Az/El correction project:

1. ✅ **GLONASS MT1020 fixes** (bit alignment, coordinate scaling) - Session 49
2. ✅ **Galileo MT1046 parser** (492-bit I/NAV) - Session 50
3. ✅ **RAAN formula correction** (Earth rotation term) - Session 51
4. ✅ **Off-by-one bug fix** (RTCM3 satellite ID encoding) - **THIS FIX**

## References

- **RTCM 10403.3 Standard**: DF009 (GPS), DF038 (GLONASS), DF252 (Galileo)
- **RTKLIB src/rtcm3.c**: `decode_type1019()` line ~1545
- **RTKLIB src/ephemeris.c**: `eph2pos()` orbital computation reference

---
**Status**: ✅ FIXED - Ready for testing
**Impact**: CRITICAL - Fixes all satellite position computation
