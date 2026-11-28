# Timing Offset Analysis: VRS vs RTKLIB

## Current Symptom

```
[VRS-DT-TIMING-MISMATCH] G4: VRS_dt=-6705.3s vs RTKLIB_dt=0.0s | Δdt=-6705.3s (NOT a week boundary issue)
```

**6705.3 seconds = 1.86 hours**

This indicates a **systematic timing offset** where:
- VRS observation time is **1.86 hours in the PAST** compared to RTKLIB
- This is NOT a week boundary issue (would be ±604800s = ±7 days)
- It's a consistent ~1.86 hour offset across all observations

## Root Cause Hypothesis

### Most Likely: Input GPS Time is Wrong

The `gps_week` and `gps_sow` values passed to `VRSObservationSynthesizer.synthesize_gps_observations()` may be:
1. **1.86 hours in the past** compared to the actual current observation time
2. Coming from a cached/stale timestamp in `do_ssrz_demo.py`
3. Not being updated frequently enough to track real-time

### Key Diagnostic Lines to Watch

```
[VRS-ENHANCE-CALL] GPS: gps_week=2306, gps_sow=XXX:YY:ZZ, n_sats=10
[VRS-OBS-TIME-ABSOLUTE] Observation time: GPS gps_week=2306, gps_sow=12345.123s → absolute_gps_time=1401345345s
[VRS-TIMING-REFERENCE] Call timestamp: Unix_time=1738705200.0 | VRS using GPS_time=1401345345s
```

## What to Look For

When you run the next test, capture these new diagnostic messages:

### 1. **[VRS-INPUT-TIME-DEBUG]** (for G04)
```
[VRS-INPUT-TIME-DEBUG] G4: gps_week=XXXX, gps_sow=YYYYY.YYYs, gps_time_absolute=ZZZZZZZZZZ.0s
```
- Shows the GPS time **passed to VRS** from the caller

### 2. **[VRS-EPH-TIME-DEBUG]** (for G04)
```
[VRS-EPH-TIME-DEBUG] G4: eph_week=XXXX, toe=YYYYY.YYYs, toe_absolute=ZZZZZZZZZZ.0s
```
- Shows the ephemeris **time of emission** (toe) from ZSS-EPH stream

### 3. **[RTKLIB-TIMING-DEBUG]** (for G04)
```
[RTKLIB-TIMING-DEBUG] G4: RTKLIB reports dt=0.0s, so RTKLIB's obs_time - toe_time = 0.0s
```
- Shows what RTKLIB computed for the time offset

### 4. **[TIME-OFFSET-ANALYSIS]** (for G04)
```
[TIME-OFFSET-ANALYSIS] G4: VRS using obs_time=1401345345s, RTKLIB expects obs_time≈1401352050s | Δobs_time=-6705s
```
- **THIS IS THE KEY LINE** - shows the time offset between VRS and RTKLIB

## Expected Values

If VRS is working correctly:
```
[VRS-DT-MATCH] G01: VRS_dt=0.5s matches RTKLIB_dt=0.5s ✓
[VRS-DT-MATCH] G03: VRS_dt=1.2s matches RTKLIB_dt=1.2s ✓
[VRS-DT-MATCH] G04: VRS_dt=2.1s matches RTKLIB_dt=2.1s ✓
```

Or at least small matches (within ±10 seconds):
```
[VRS-DT-MATCH] G01: VRS_dt=5.3s matches RTKLIB_dt=5.2s ✓
```

## How to Fix (Once Root Cause Identified)

### If Input Time is Wrong
- **Location**: `do_ssrz_demo.py` where `gps_week_for_vis` and `gps_sow_for_vis` are passed
- **Fix**: Ensure these are updated in real-time from RTKLIB or system clock, not cached values
- **Check**: These timestamps should match the **current observation time**, not a time from 1.86 hours ago

### If Ephemeris toe is Wrong
- **Location**: RTCM3 ephemeris decoder in the ZSS-EPH stream
- **Issue**: toe values might be parsed incorrectly
- **Check**: Compare [VRS-EPH-TIME-DEBUG] toe value against RTKLIB's expected toe

### If Week Calculation is Different
- **Location**: Ephemeris week field reconstruction
- **Issue**: Different interpretation of 10-bit week field
- **Check**: Verify eph_week calculation matches RTKLIB's internal week handling

## Action Items

1. **Run the test with diagnostics enabled**
2. **Capture the [VRS-INPUT-TIME-DEBUG] and [TIME-OFFSET-ANALYSIS] lines**
3. **Check if the VRS input time is consistently 1.86 hours behind RTKLIB**
4. **If yes, trace back to do_ssrz_demo.py to find where gps_week/gps_sow are set**
5. **Verify they're being updated in real-time, not from a cached/stale timestamp**
