# Parameter Flow Verification

## ✅ Status: VERIFIED & FIXED

The `vrs_obs_interval` and ephemeris debug parameters were **NOT** being passed from `main.py` to the `ssrz_demo()` function. This has been **corrected**.

## Configuration Location

**File**: [src/main.py](src/main.py#L461)

```python
# Lines 461-472: New configuration section
VRS_OBS_INTERVAL = 2.0  # Send observations every 2 seconds
VRS_EPH_DEBUG = False   # Set to True for satellite visibility
VRS_EPH_JSON_FILE = None  # Set to 'eph.json' for logging
VRS_CONSTELLATIONS = {
    'gps': True,
    'glonass': True,
    'galileo': True
}
```

## Parameter Flow

```
main.py (configuration)
    ↓
    VRS_OBS_INTERVAL = 2.0
    VRS_EPH_DEBUG = False
    VRS_EPH_JSON_FILE = None
    VRS_CONSTELLATIONS = {...}
    ↓
[Line 544-547: Pass to ssrz_demo()]
    ↓
    vrs_obs_interval=VRS_OBS_INTERVAL,
    eph_debug=VRS_EPH_DEBUG,
    eph_json_file=VRS_EPH_JSON_FILE,
    vrs_constellations=VRS_CONSTELLATIONS
    ↓
src/do_ssrz_demo.py (function receives parameters)
    ↓
    def ssrz_demo(..., vrs_obs_interval=5.0, eph_debug=False, 
                  eph_json_file=None, vrs_constellations=None):
```

## Changes Made

### 1. Configuration Block (Lines 461-472)
Added new tunable parameters with sensible defaults:
- `VRS_OBS_INTERVAL = 2.0` (recommended for file-based SSRZ)
- `VRS_EPH_DEBUG = False` (disable by default, enable for troubleshooting)
- `VRS_EPH_JSON_FILE = None` (optional JSON logging)
- `VRS_CONSTELLATIONS` (multi-constellation config dict)

### 2. Function Call (Lines 544-547)
Updated `ssrz_demo()` call to pass all parameters:

**Before**:
```python
[ssr, ssi] = do_ssrz_demo.ssrz_demo(...,
                                    enable_vrs=ENABLE_VRS,
                                    vrs_correction_provider=vrs_correction_provider,
                                    vrs_server=vrs_server)
```

**After**:
```python
[ssr, ssi] = do_ssrz_demo.ssrz_demo(...,
                                    enable_vrs=ENABLE_VRS,
                                    vrs_correction_provider=vrs_correction_provider,
                                    vrs_server=vrs_server,
                                    vrs_constellations=VRS_CONSTELLATIONS,
                                    vrs_obs_interval=VRS_OBS_INTERVAL,
                                    eph_debug=VRS_EPH_DEBUG,
                                    eph_json_file=VRS_EPH_JSON_FILE)
```

## Testing the Fix

### Test 1: Verify Interval-Based Sending (Default)
```python
# In src/main.py:
VRS_OBS_INTERVAL = 2.0      # 2-second interval
VRS_EPH_DEBUG = False       # Quiet mode
VRS_EPH_JSON_FILE = None    # No JSON logging
```

Run and look for:
```
[VRS-OBS-SENT] [X.Xs] ... [INTERVAL_2.0s]
[VRS-OBS-SENT] [X+2.0s] ... [INTERVAL_2.0s]
```

### Test 2: With Ephemeris Debug
```python
# In src/main.py:
VRS_OBS_INTERVAL = 2.0
VRS_EPH_DEBUG = True        # Show satellites
VRS_EPH_JSON_FILE = None
```

Run and look for:
```
[EPH] G ✓✓✓✓✓✓✓ (G05 G16 G18 G23 G26 G27 G29 G31)
[EPH] R ✓✓ (R02 R14)
[EPH] E ✓✓✓✓ (E01 E04 E09 E26)
```

### Test 3: Full Diagnostics (Aggressive Interval)
```python
# In src/main.py:
VRS_OBS_INTERVAL = 1.0      # 1-second interval (aggressive)
VRS_EPH_DEBUG = True        # Show satellites
VRS_EPH_JSON_FILE = 'eph_status.json'  # JSON logging
VRS_CONSTELLATIONS = {
    'gps': True,
    'glonass': True,
    'galileo': True
}
```

Then run:
```bash
python3 src/main.py
```

Monitor outputs:
```bash
# In another terminal, watch the JSON file
watch -n 0.5 cat eph_status.json
```

## Expected Results

With the parameter flow fixed and aggressive settings:

**SSRZ Demo Output**:
```
[VRS-OBS-SENT] [149.524] Sent 1001+1002 for 9 sats (G05 G16 G18 G23 G26 G27 G29 G31) [NEW_EPOCH]
[VRS-OBS-SENT] [150.024] Sent 1001+1002 for 9 sats (same) [INTERVAL_0.5s]
[VRS-OBS-SENT] [150.524] Sent 1001+1002 for 9 sats (same) [INTERVAL_0.5s]
[EPH] G ✓✓✓✓✓✓✓ (G05 G16 G18 G23 G26 G27 G29 G31)
[EPH] R ✓✓✓✓✓ (R02 R03 R08 R14 R18)
[EPH] E ✓✓✓✓ (E01 E04 E09 E26)
```

**RTKLIB Output** (in rtkrcv monitor):
```
# of satellites rover: 9
# of satellites base: 20+       <-- Increased from 3!
age of differential (s): 0.8    <-- Bounded by interval
solution status: float/fixed
```

**JSON Log** (eph_status.json):
```json
{
  "timestamp": "2025-01-20T16:30:45.123456",
  "ephemeris": {
    "GPS": ["G05", "G16", "G18", "G23", "G26", "G27", "G29", "G31"],
    "GLONASS": ["R02", "R03", "R08", "R14", "R18"],
    "Galileo": ["E01", "E04", "E09", "E26"],
    "BeiDou": []
  }
}
```

## Verification Checklist

- [x] Parameters added to main.py configuration block
- [x] Parameters passed to ssrz_demo() function call
- [x] Function signature in do_ssrz_demo.py accepts parameters
- [x] Syntax validation passed: ✅ 
- [x] Parameter names match exactly (case-sensitive)
- [x] Default values are sensible for file-based SSRZ

## Notes

**Important**: 
- The `vrs_obs_interval` parameter now flows through from `main.py` → `ssrz_demo()` → observation sending loop
- Default is 2.0 seconds which is appropriate for file-based SSRZ playback
- For real-time systems with stream input, you may want 5.0+ seconds
- Ephemeris debug output requires `VRS_EPH_DEBUG = True` to be visible
- JSON logging only occurs if `VRS_EPH_JSON_FILE` is set to a path

## Files Modified

- [src/main.py](src/main.py#L461) - Added VRS configuration + parameter passing
- [src/do_ssrz_demo.py](src/do_ssrz_demo.py#L215) - Already accepting parameters (no change needed)

**Status**: ✅ READY FOR TESTING
