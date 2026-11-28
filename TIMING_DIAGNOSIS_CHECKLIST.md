# Timing Diagnosis Checklist

## Problem Summary

VRS is using observation time ~1.71 hours in the past:
- VRS obs_time: 1454199424s (incrementing slowly)
- RTKLIB expects: 1454205600s (frozen)
- Δobs_time: -6176s (constant 1.71 hour offset)

The issue should be fixed by vrs_observation_generator.py computing fresh GPS time from system clock (not using cached values from caller).

## Diagnostics Added (Current Session)

### 1. vrs_observation_generator.py (Lines 185-199)

**Fresh GPS time computation:**
```
[VRS-GEN-TIME] Using FRESH GPS time from system clock: week=2404 sow=260426.1s (not cached from caller)
[VRS-GEN-ABSOLUTE-TIME] Computed fresh GPS absolute time=1454205626s (Unix_time=1770164408.0)
```

Prints every 100 loop iterations (so roughly every 20 seconds at 5 Hz).

**What to look for:**
- Absolute time should match current system time (converted to GPS)
- Should NOT be frozen at 1454199424s
- Should INCREMENTALLY ADVANCE by ~0.2s per cycle (5 Hz × 100 iterations = 20 seconds of output per message)

### 2. vrs_observation_generator.py (Lines 257-260)

**Time passed to synthesizer:**
```
[VRS-CALLING-SYNTH] About to call synthesize_gps_observations with gps_week=2404, gps_sow_precise=260426.1s (abs_time=1454205626s)
```

Prints every 20 GPS synthesis calls (roughly every 4 seconds at 5 Hz).

**What to look for:**
- Should match the [VRS-GEN-ABSOLUTE-TIME] values (same GPS week and SOW)
- abs_time should be CURRENT (not 1454199424s)
- Should be different from [VRS-GEN-ABSOLUTE-TIME] only by the time between fresh computation and synthesis call (milliseconds)

### 3. vrs_observations.py (Lines 1013-1015)

**Time received by synthesizer:**
```
[VRS-SYNTH-RECEIVED] synthesize_gps_observations received gps_week=2404 gps_sow=260426.149s (abs_time=1454205626s) with 10 satellites
```

Prints every time synthesize_gps_observations() is called.

**What to look for:**
- Should match [VRS-CALLING-SYNTH] values (should be almost identical)
- abs_time should be CURRENT (not 1454199424s)
- If this shows 1454199424s, then FRESH TIME IS NOT BEING PASSED THROUGH

### 4. Existing vrs_observations.py diagnostics (Line 812)

**Time offset analysis:**
```
[TIME-OFFSET-ANALYSIS] G4: VRS using obs_time=1454205626s, RTKLIB expects obs_time≈1454205600s | Δobs_time=26s
```

**What to look for:**
- **CURRENT (BROKEN):** Δobs_time≈-6176s (stale)
- **AFTER FIX:** Δobs_time≈0s to ±5s (should match RTKLIB's observation time)
- If still -6176s, then the fresh time computation is not working

## Test Procedure

### Run Test with Enhanced Diagnostics

```bash
cd /home/stefan/DEV/Geopp-SSRZ-Python-Demo/src
python3 main.py 2>&1 | grep -E "VRS-GEN|VRS-CALLING|VRS-SYNTH-RECEIVED|TIME-OFFSET" | head -100
```

### Expected Output (AFTER FIX)

```
[VRS-GEN-ABSOLUTE-TIME] Computed fresh GPS absolute time=1454205626s (Unix_time=1770164408.0)
[VRS-CALLING-SYNTH] About to call synthesize_gps_observations with gps_week=2404, gps_sow_precise=260426.1s (abs_time=1454205626s)
[VRS-SYNTH-RECEIVED] synthesize_gps_observations received gps_week=2404 gps_sow=260426.149s (abs_time=1454205626s) with 10 satellites
[TIME-OFFSET-ANALYSIS] G4: VRS using obs_time=1454205626s, RTKLIB expects obs_time≈1454205600s | Δobs_time=26s
```

**Key indicators:**
- All [VRS-GEN-ABSOLUTE-TIME] values should be CURRENT (similar to each other, advancing ~20s each message)
- All [VRS-CALLING-SYNTH] values should match [VRS-GEN-ABSOLUTE-TIME]
- All [VRS-SYNTH-RECEIVED] values should match [VRS-CALLING-SYNTH]
- [TIME-OFFSET-ANALYSIS] should show **Δobs_time≈0s** (not -6176s)

### Expected Output (IF BROKEN)

```
[VRS-GEN-ABSOLUTE-TIME] Computed fresh GPS absolute time=1454205626s (Unix_time=1770164408.0)
[VRS-CALLING-SYNTH] About to call synthesize_gps_observations with gps_week=2404, gps_sow_precise=260426.1s (abs_time=1454205626s)
[VRS-SYNTH-RECEIVED] synthesize_gps_observations received gps_week=2404 gps_sow=260224.149s (abs_time=1454199624s) with 10 satellites  ← WRONG TIME!
[TIME-OFFSET-ANALYSIS] G4: VRS using obs_time=1454199624s, RTKLIB expects obs_time≈1454205600s | Δobs_time=-5976s
```

**Problem indicators:**
- [VRS-SYNTH-RECEIVED] abs_time differs from [VRS-CALLING-SYNTH] by large amount (NOT milliseconds)
- [TIME-OFFSET-ANALYSIS] still shows large negative offset
- This would mean fresh time is computed but NOT actually passed to synthesizer

## Diagnostic Decision Tree

```
1. Does output show [VRS-GEN-ABSOLUTE-TIME] messages?
   ├─ YES: vrs_observation_generator.py is running
   │   └─ 2. Do [VRS-GEN-ABSOLUTE-TIME] values show CURRENT time (1454205600s area)?
   │       ├─ YES: Fresh time computation is working
   │       │   └─ 3. Do [VRS-SYNTH-RECEIVED] values match [VRS-GEN-ABSOLUTE-TIME]?
   │       │       ├─ YES: FIX IS WORKING! Timing should now be correct
   │       │       └─ NO:  Fresh time is being lost between generator and synthesizer
   │       └─ NO:  Fresh time computation is BROKEN (wrong formula or caching still happening)
   └─ NO:  vrs_observation_generator.py is not running at all
       └─ Check if VRSObservationGenerator.start() was called in main.py
```

## Files Modified

1. **vrs_observation_generator.py** (Lines 185-199)
   - Added [VRS-GEN-ABSOLUTE-TIME] diagnostic
   - Fresh GPS time should be computed here

2. **vrs_observation_generator.py** (Lines 257-260)
   - Added [VRS-CALLING-SYNTH] diagnostic
   - Shows what time is passed to synthesizer

3. **vrs_observations.py** (Lines 1013-1015)
   - Added [VRS-SYNTH-RECEIVED] diagnostic
   - Shows what time synthesizer actually receives

4. **vrs_observations.py** (Line 812 - existing)
   - [TIME-OFFSET-ANALYSIS] already exists
   - Should show ~0s offset after fix

## Next Steps

1. **Run test** with new diagnostics
2. **Capture output** with grep filter showing timing messages
3. **Compare values** using diagnostic decision tree above
4. **If [TIME-OFFSET-ANALYSIS] is FIXED**: Mission accomplished! Done.
5. **If still broken**: Run full trace and send all three diagnostic families

