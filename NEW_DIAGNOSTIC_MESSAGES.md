# New Diagnostic Messages for Timing Analysis

## Summary
Added detailed timing offset diagnostics to identify 1.86-hour systematic offset between VRS and RTKLIB.

## Messages (in order of appearance in logs)

### 1. Input Time Logging
```
[VRS-ENHANCE-CALL] GPS: gps_week=2306, gps_sow=12:34:56, n_sats=10
[VRS-OBS-TIME-ABSOLUTE] Observation time: GPS gps_week=2306, gps_sow=12345.123s → absolute_gps_time=1401345345s
[VRS-TIMING-REFERENCE] Call timestamp: Unix_time=1738705200.0 | VRS using GPS_time=1401345345s
```

### 2. Enhanced Timing Mismatch Detection
```
[VRS-DT-TIMING-MISMATCH] G4: VRS_dt=-6705.3s vs RTKLIB_dt=0.0s | Δdt=-6705.3s (1.86 hours) (NOT a week boundary issue)
```

### 3. Detailed Debugging (Satellite G04 only, to avoid spam)
```
[VRS-INPUT-TIME-DEBUG] G4: gps_week=2306, gps_sow=12345.123s, gps_time_absolute=1401345345s
[VRS-EPH-TIME-DEBUG] G4: eph_week=2306, toe=43200.000s, toe_absolute=1401388545s
[RTKLIB-TIMING-DEBUG] G4: RTKLIB reports dt=0.0s, so RTKLIB's obs_time - toe_time = 0.0s
[RTKLIB-OBS-TIME-ESTIMATE] G4: toe_absolute=1401388545s + RTKLIB_dt=0.0s = 1401388545s
[TIME-OFFSET-ANALYSIS] G4: VRS using obs_time=1401345345s, RTKLIB expects obs_time≈1401388545s | Δobs_time=-43200s
```

### 4. Success Case (if timing matches)
```
[VRS-DT-MATCH] G01: VRS_dt=0.5s matches RTKLIB_dt=0.5s ✓
```

## Key Interpretation

### The Smoking Gun
`[TIME-OFFSET-ANALYSIS]` shows:
- **VRS using obs_time**: The GPS time passed to VRS synthesizer
- **RTKLIB expects obs_time**: What RTKLIB thinks the observation time should be
- **Δobs_time**: The difference (should be ≤ ±10 seconds for correct timing)

If Δobs_time = -6705 seconds, it means:
- VRS is using an observation time from **6705 seconds ago**
- This is **1.86 hours in the past**
- RTKLIB is computing satellite positions for an observation time 1.86 hours in the future

## How to Use in Testing

1. **Run the test**
2. **Grep for [TIME-OFFSET-ANALYSIS]** in the output
3. **Look at the Δobs_time value**:
   - If near 0: Timing is correct ✓
   - If -6705 (or similar): Input GPS time is old
   - If other value: Different offset pattern

4. **Trace the offset**:
   - If Δobs_time ≈ 1.86 hours, the problem is in input time handling
   - Check `[VRS-INPUT-TIME-DEBUG]` vs RTKLIB's internal observation time
   - Trace back to `do_ssrz_demo.py` for the source of `gps_week_for_vis` and `gps_sow_for_vis`

## Notes

- Only detailed debugging (lines 3) is printed for G04 to avoid excessive output
- Other satellites still report [VRS-DT-TIMING-MISMATCH] summary
- The diagnostic shows **Δdt in hours** for easier interpretation
- All timestamps are in **GPS seconds** (not Unix time, which is different)
