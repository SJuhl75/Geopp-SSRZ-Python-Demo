# GPS Timing Architecture: Before vs After

## BEFORE (Broken)

```
do_ssrz_demo.py main loop (slow, ~once per visualization update)
    ├─ Line 2798: gps_week_for_vis, gps_sow_for_vis = utc_to_gps_time()
    │             [Gets current GPS time]
    │
    ├─ Line 2853: _compute_satellite_visibility(gps_week_for_vis, gps_sow_for_vis, ...)
    │             [Computes visible satellites at this time]
    │
    └─ Calls vrs_observation_generator.update_satellite_geometry()
        ├─ Line 116: self.gps_week = gps_week  [CACHES TIME]
        └─ Line 117: self.gps_sow = gps_sow    [CACHES TIME]


vrs_observation_generator.py main loop (FAST, every ~0.01s)
    └─ Line 187-191: Uses self.gps_week and self.gps_sow
                     ⚠️ STALE! Only updated when caller calls update_satellite_geometry()
                     ⚠️ Gets older and older as loop runs
                     ⚠️ Results in time being 1.79 hours in the past

RESULT: Ephemeris computation uses WRONG observation time
        ↓
        Wrong satellite positions
        ↓
        Wrong Az/El angles
        ↓
        Huge errors (50-162°)
```

## AFTER (Fixed)

```
do_ssrz_demo.py main loop (slow, ~once per visualization update)
    ├─ Line 2798: gps_week_for_vis, gps_sow_for_vis = utc_to_gps_time()
    │             [Gets current GPS time - for satellite visibility only]
    │
    └─ Calls vrs_observation_generator.update_satellite_geometry()
        ├─ Line 116: self.gps_week = gps_week  [CACHES WEEK for sanity checks only]
        └─ Line 117: self.gps_sow = gps_sow    [NOT USED for observations anymore]


vrs_observation_generator.py main loop (FAST, every ~0.01s)
    └─ Line 179-192: Computes FRESH GPS time from system clock
                     ✓ CURRENT! Updated every observation generation cycle
                     ✓ Always reflects actual current time
                     ✓ Synchronized with ephemeris transmission times

RESULT: Ephemeris computation uses CORRECT observation time
        ↓
        Correct satellite positions
        ↓
        Correct Az/El angles
        ↓
        Small errors (<5°)
```

## Key Insight

The **VRSObservationGenerator runs much faster** than the **do_ssrz_demo.py main loop**:
- do_ssrz_demo: ~1 Hz (satellite visibility update)
- VRSObservationGenerator: ~100 Hz (observation generation)

Caching the GPS time from the slow loop and reusing it in the fast loop causes it to become stale.

## The Fix

**Always compute fresh GPS time in the fast loop** using system clock.
The satellite geometry (which requires do_ssrz_demo's computed visibility) is CACHED and reused.
But the observation TIME is computed fresh each cycle.

## Data Flow Diagram

```
System Clock
     ↓
     ├─→ do_ssrz_demo.py (line 2798)     ← Once per visibility update (slow)
     │   └─→ Visibility computation (ephemeris-based)
     │       └─→ update_satellite_geometry() [CACHES geometry]
     │
     └─→ vrs_observation_generator.py (line 179)  ← Fresh every cycle (fast)
         └─→ Observation synthesis (USES FRESH TIME + CACHED GEOMETRY)
```

The caller provides GEOMETRY (which satellites are visible).
The generator provides TIMING (when to compute those satellites).
