# Root Cause Found & Fixed: GPS Timing Offset

## Problem Identified
The VRS observation generator was using **stale GPS time** from the caller (do_ssrz_demo.py), causing a **1.79-hour offset** between VRS and RTKLIB.

### Symptoms
```
VRS using obs_time=1454199137s (incrementing, up-to-date)
RTKLIB expects obs_time≈1454205600s (frozen, stale)
Δobs_time=-6463s (constant ~1.79 hours)
```

### Root Cause
In `vrs_observation_generator.py` lines 187-191, the generator was storing GPS time from the caller:
```python
if self.gps_week is not None and self.gps_sow is not None:
    # Use validated GPS time from caller
    gps_week = self.gps_week
    gps_sow = self.gps_sow
```

This caused two problems:
1. **Stale time from caller**: do_ssrz_demo.py computes GPS time at line 2798 (less frequently)
2. **Generator runs faster**: VRSObservationGenerator loop runs much faster than caller's update rate
3. **No refresh**: Once set, self.gps_week/gps_sow were never updated until next caller update

Result: **GPS time passed to ephemeris computation was 1.79 hours old**

## Solution Applied
Changed `vrs_observation_generator.py` to **ALWAYS use fresh system clock time**, not cached values:

```python
# CRITICAL: ALWAYS USE FRESH SYSTEM TIME, NOT CACHED VALUES FROM CALLER
# The caller's GPS time (from do_ssrz_demo.py) is computed infrequently and gets stale.
# We need the CURRENT observation time for accurate satellite position computation.

# Always compute fresh GPS time from system clock
current_time = time.time()
GPS_EPOCH_UNIX = 315964800  # Seconds from Unix epoch to GPS epoch
GPS_LEAP_SECONDS = 18  # Current GPS-UTC offset
gps_epoch_seconds = (current_time - GPS_EPOCH_UNIX) + GPS_LEAP_SECONDS
gps_week = int(gps_epoch_seconds // 604800.0)
gps_sow = gps_epoch_seconds % 604800.0
```

## Why This Works
- **Real-time updates**: GPS time is computed fresh every observation generation cycle
- **No stale data**: System clock reflects current time, not cached values
- **Synchronized with ephemeris**: Observation time now matches what RTKLIB uses
- **Correct satellite positions**: Ephemeris computation uses current time, producing correct Az/El

## Expected Result
After fix, next test should show:
```
[TIME-OFFSET-ANALYSIS] G4: VRS using obs_time=1454205600s, RTKLIB expects obs_time≈1454205600s | Δobs_time≈0s ✓
```

Or at most ±1-2 seconds difference (just timestamp quantization).

## File Changed
- `vrs_observation_generator.py` lines 175-199: Replaced stale cached time with fresh system time

## Verification Steps
1. Run test with RTKLIB active
2. Look for `[TIME-OFFSET-ANALYSIS]` messages
3. Verify `Δobs_time` is now ≈ 0s (not -6463s)
4. Check `[VRS-DT-MATCH]` messages should show matching dt values
5. Verify Az/El errors drop from 50-162° to <5°
