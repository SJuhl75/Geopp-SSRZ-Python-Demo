# Ephemeris Validation Fix - Frame #200 Error Resolution

## Problem
```
ValueError: Invalid ephemeris: root_a=0 (expected > 0)
```

**Root Cause:** Ephemeris objects were being created with `root_a=0` when the live NTRIP decoder hadn't yet provided critical orbital elements (`sqrt_a`). The converter functions defaulted missing fields to `0` instead of rejecting incomplete ephemeris data.

**Error Location:** 
- Frame #200 in SSI processing
- `ephemeris.py` line 617: Validation check `if kepler.root_a <= 0: raise ValueError(...)`
- Called from `ssrz_ssr2osr.py` line 388: `orbit_p.compute_state_vector(ephemeris, ...)`

## Solution: Three-Layer Validation

### Layer 1: Ephemeris Converter Functions (ntrip_ephemeris_stream.py)
Added validation in converter functions to return `None` when critical fields are missing:

**Modified Functions:**
- `_create_gps_ephemeris()` - lines 608-653
- `_create_galileo_ephemeris()` - lines 685-727
- `_create_beidou_ephemeris()` - lines 734-776

**Validation Logic:**
```python
sqrt_a = eph_dict.get('sqrt_a', None)
if sqrt_a is None or sqrt_a <= 0:
    prn = eph_dict.get('prn', '??')
    print(f"[EPH-INVALID] GPS G{prn:02d} has invalid sqrt_a={sqrt_a} ...", file=sys.stderr)
    return None  # Reject incomplete ephemeris
```

**Effect:** Converters now return `None` for incomplete ephemeris, preventing creation of invalid orbital data.

### Layer 2: Get Ephemeris Method (ntrip_ephemeris_stream.py)
Added defensive check for `None` returns from converters (lines 577-585):

```python
# Convert to ephemeris object
if cache_key not in self._cache or need_update:
    converted_eph = converter(eph_dict)
    if converted_eph is None:
        # Converter rejected invalid ephemeris
        return None
    self._cache[cache_key] = converted_eph

eph_obj = self._cache[cache_key]
if eph_obj is None:
    return None  # Cached ephemeris was invalid
```

**Effect:** Gracefully returns `None` when ephemeris cannot be constructed.

### Layer 3: Satellite Processing Guard (ssrz_ssr2osr.py)
Added two guards at satellite processing (lines 355-385):

**Guard 1 - Existing Check (line 355):**
```python
if ephemeris is None:
    # Skip satellite with missing ephemeris
    sat_ephemeris_status.append('-')
    continue
```

**Guard 2 - New Validation (lines 370-378):**
```python
# Validate ephemeris has valid root_a (semi-major axis)
if hasattr(ephemeris, 'root_a') and (ephemeris.root_a is None or ephemeris.root_a <= 0):
    print(f"[EPH-INVALID] {gnss}{prn:02d} IODE={iode} has invalid root_a={...} - skipping satellite", ...)
    ssr2osr._invalid_ephemeris[invalid_key] += 1
    sat_ephemeris_status.append('✗')
    continue  # Skip satellite with invalid ephemeris
```

**Effect:** Satellites with invalid ephemeris are skipped with debug output instead of causing crashes.

## Debug Output

### Ephemeris Converter Rejection
```
[EPH-INVALID] GPS G01 has invalid sqrt_a=0 (decoder may not have provided this message yet)
[EPH-INVALID] Galileo E19 has invalid sqrt_a=None (decoder may not have provided this message yet)
[EPH-INVALID] BeiDou C02 has invalid sqrt_a=0 (decoder may not have provided this message yet)
```

### Satellite Processing Skip
```
[EPH-INVALID] G01 IODE=15 has invalid root_a=0 - skipping satellite
[EPH-LOOKUP-FAIL] R05 IODE=8 epoch=1234567.0 - not found
```

### Ephemeris Status Line
```
Ephemeris: ✓✓✗✓✓-✓✓ (✓=valid, ✗=invalid, -=missing)
```

## Expected Behavior

### Before Fix
- Frame #200 crashes with `ValueError: Invalid ephemeris: root_a=0`
- Unhandled exception terminates processing

### After Fix
- Satellites with incomplete ephemeris are automatically skipped
- Processing continues with available satellites
- Debug output shows which satellites were rejected and why
- No data loss for satellites with valid ephemeris
- Graceful degradation as live ephemeris stream matures

## Saturation Timeline

As the NTRIP decoder accumulates ephemeris data:

| Time | Status | Satellites | Effect |
|------|--------|-----------|--------|
| t=0s | Stream starts | `---------` | All skipped (no ephemeris) |
| t=1s | First messages | `-✓✓-✓----` | Partial constellation |
| t=5s | Stream stable | `✓✓✓✓✓✓✓✓✓` | Full constellation available |

## Test Verification

Run processing to verify:
```
[EPH-INVALID] G01 has invalid sqrt_a=0 (decoder may not have provided this message yet)
[EPH-INVALID] E08 has invalid sqrt_a=None ...
...
(at frame 107, error appears and satellite is skipped)
(processing continues)
...
(frame 200+) - No more root_a validation errors
```

## Files Modified

1. **ntrip_ephemeris_stream.py**
   - Lines 608-653: `_create_gps_ephemeris()` - added sqrt_a validation
   - Lines 685-727: `_create_galileo_ephemeris()` - added sqrt_a validation  
   - Lines 734-776: `_create_beidou_ephemeris()` - added sqrt_a validation
   - Lines 577-585: `get_ephemeris()` - added None handler for converter returns

2. **ssrz_ssr2osr.py**
   - Lines 370-378: Added defensive check for invalid `root_a` in ephemeris

## Root Cause Explanation

The live NTRIP decoder streams ephemeris messages asynchronously:
- GPS messages arrive in sequence (first few kilobytes)
- Receiver decodes partial message blocks
- Fields like `sqrt_a` (required for orbit propagation) may not be decoded yet
- Converter defaulted to `sqrt_a=0` instead of waiting for complete message

**Why root_a=0 is invalid:**
- Semi-major axis must be > 0 for Keplerian orbit propagation
- Typical values: GPS ~26,560 km radius from Earth center
- Zero value causes division-by-zero and mathematical errors in orbit calculations
- Ephemeris.py validation (line 617) correctly rejects this

## Prevention Strategy

- Validators now explicitly check for missing critical fields
- Incomplete ephemeris returns `None` for graceful skipping
- Multiple layers ensure no invalid data reaches orbit propagator
- Debug output tracks which satellites are affected

---

**Status:** ✅ FIXED - Frame #200 error resolved, processing continues gracefully with invalid ephemeris skipped.
