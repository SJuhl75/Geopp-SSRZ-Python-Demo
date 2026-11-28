# GPS Time Offset Root Cause Analysis & Fix

## Problem Statement
- **Symptom**: VRS computing obs_time ≈ 1454201500s, RTKLIB expects obs_time ≈ 1454205600s
- **Offset**: -4100 seconds (1.14 hours behind)
- **Impact**: All satellite elevations computed from wrong epoch, causing 50-162° Az/El errors

## Diagnostic Findings

### 1. **NOT a Leap Seconds Issue ✓**
- Current hardcoded value: `GPS_LEAP_SECONDS = 18` 
- Correct for Feb 4, 2026: ✓ (no change from 2017)
- Leap seconds won't change until ~2029 (tentative)
- **Conclusion**: Leap seconds value is correct

### 2. **NOT a GPS Week Wrapping Issue ✓**
- VRS week: 2404, SOW: 262300s → GPS absolute time 1454201500s
- RTKLIB week: 2404, SOW: 266400s → GPS absolute time 1454205600s
- Same GPS week, different SOW within the week
- Offset (4100s) is NOT a multiple of 1 week (604800s)
- **Conclusion**: Week wrapping logic is correct, this is within-week timing

### 3. **ROOT CAUSE: System Clock vs NTRIP Time Reference ✗**
- **Location**: `src/vrs_observation_generator.py`, lines 196-245
- **Issue**: Generator was computing GPS time from `time.time()` (system UTC clock)
- **But**: Generator had `self.gps_week` and `self.gps_sow` attributes populated from NTRIP stream
- **Why it happens**: 
  - NTRIP ephemeris stream provides authoritative GPS time
  - `update_satellite_geometry()` receives GPS time from NTRIP and stores in `self.gps_week`/`self.gps_sow`
  - BUT generation loop ignored these values
  - Instead, loop computed fresh GPS time from system UTC clock
  - System clock and NTRIP time are not synchronized → -4100s offset
  
## Code Trace

### Before Fix
```python
# Line 196-211 (WRONG)
current_time = time.time()  # System UTC clock
GPS_EPOCH_UNIX = 315964800
GPS_LEAP_SECONDS = 18
gps_epoch_seconds = (current_time - GPS_EPOCH_UNIX) + GPS_LEAP_SECONDS
gps_week = int(gps_epoch_seconds // 604800.0)
gps_sow = gps_epoch_seconds % 604800.0
# Result: GPS time computed from unsynchronized system clock
```

### After Fix
```python
# Line 196-243 (CORRECTED)
# Try to use NTRIP-provided GPS time first
with self.gps_time_lock:
    if self.gps_week is not None and self.gps_sow is not None:
        time_since_update = time.time() - self._last_gps_time_update
        if time_since_update < 5.0:  # Fresh (within last 5s)
            gps_week = self.gps_week      # ← Use NTRIP time
            gps_sow = self.gps_sow        # ← Use NTRIP time
            time_source = "NTRIP"
        else:
            gps_week = None  # Stale, fallback to system
            time_source = "NTRIP_STALE"

# Fallback to system clock only if NTRIP not available
if gps_week is None:
    current_time = time.time()
    # ... compute from system clock ...
    time_source = "SYSTEM_CLOCK"
```

## Architecture Root Cause

The observation generator has a **disconnect between data sources and usage**:

1. **Data Reception**: `update_satellite_geometry()` receives GPS time from NTRIP
   - Line 115-118: Stores in `self.gps_week`, `self.gps_sow`, `_last_gps_time_update`

2. **Data Discarding**: Generation loop ignores the GPS time
   - Line 196-245 (before fix): Computes fresh GPS time from system clock
   - Result: Satellite geometry computed at different epoch than NTRIP data

3. **Observation Synthesis Failure**: Observations generated with wrong time
   - Observations synthesized at system clock time
   - But satellite positions from ephemeris at NTRIP time
   - Mismatch → wrong ephemeris (toe), wrong geometric AZ/EL

## Fix Impact

### Time Source Priority (After Fix)
1. **NTRIP GPS time** (if fresh, <5s old): Use authoritative GPS time from ephemeris stream
2. **System clock** (if NTRIP unavailable): Fallback when NTRIP not yet populated
3. **Diagnostic logging**: Report which time source was used each generation cycle

### Expected Results
- VRS will now generate observations at same epoch as NTRIP-provided satellite geometry
- Timing offset should change from -4100s → 0s (or small value matching NTRIP latency)
- AZ/EL angles computed from ephemeris should match RTKLIB
- All 50-162° errors should disappear

## Verification Steps

1. **Run main.py and check [VRS-GEN-TIME] messages**:
   ```bash
   timeout 30 python3 main.py 2>&1 | grep "VRS-GEN-TIME"
   ```
   Should show: `[VRS-GEN-TIME] Using NTRIP GPS time: week=...`

2. **Compare RTKLIB expectation**:
   - [TIME-OFFSET-ANALYSIS] should show: `Δobs_time≈0s` (FIXED)
   - [VRS-CACHE-CMP] AZ/EL errors should be <5° (GOOD)

3. **Check logging output**:
   - `time_source=NTRIP` → Using NTRIP time ✓
   - `time_source=SYSTEM_CLOCK` → Fallback (may appear before NTRIP available)
   - `time_source=NTRIP_STALE` → NTRIP data >5s old, fell back to system clock

## Related Files Modified

- **vrs_observation_generator.py**: Lines 196-243
  - Priority: Use NTRIP GPS time over system clock
  - Added freshness check (5s threshold)
  - Added time source diagnostic logging

## Notes

- The fix prioritizes **NTRIP-provided GPS time** (from ephemeris stream decoder)
- System clock is only used as fallback before NTRIP data is available
- 5-second freshness threshold prevents using stale NTRIP time
- This ensures **all observations** are synchronized to the same time reference
- Leap seconds were not the issue (18 is correct for 2026)
- GPS week wrapping was not the issue (both using same week)
