# Complete Phase 2 None-Frequency Handling Fixes

## Summary
Fixed all instances where `None` frequency values could cause runtime errors in Phase 2's batch frequency extraction optimization.

## Issues Fixed

### Issue 1: Division by None in WindUp class
**Error**: `TypeError: unsupported operand type(s) for /: 'float' and 'NoneType'`
**Location**: `ssrz_ssr2osr.py` line 455
**Root Cause**: Unrecognized signal types had `fr = None`
**Fix**: Added `and fr is not None` check before WindUp call

### Issue 2: Multiplication by None in Ionosphere calculations
**Error**: `TypeError: unsupported operand type(s) for *: 'NoneType' and 'NoneType'`
**Location**: `iono_computation.py` line 110 (called from ssrz_ssr2osr.py line 492+)
**Root Cause**: Ionosphere class was being called with `fr=None`
**Fix**: Added `and fr is not None` checks before all three Ionosphere calls

### Issue 3: Phase bias calculation with None frequency
**Error**: `TypeError: unsupported operand type(s) for /: 'NoneType' and 'NoneType'`
**Location**: `ssrz_ssr2osr.py` lines 462-467
**Root Cause**: Phase bias calculation tried to divide by None frequency
**Fix**: Added conditional `if fr is not None` in phase bias computation

## Code Changes

### 1. Initialize Frequency (Line 365)
```python
fr = None  # Initialize to None for unrecognized signals
```

### 2. Safe Wavelength Calculation (Line 395)
```python
wl = trafo.Constants().c / fr if (fr is not None) else np.nan
signal_frequencies[signal] = {'freq': fr, 'wavelength': wl}
```

### 3. Guard WindUp Call (Line 451)
```python
if np.any(ssr.lr) and fr is not None:  # <-- Added check
    self.wup[ii][jj][gg] = WindUp(sat_state, fr, self.rec, lat, lon).corr
else:
    self.wup[ii][jj][gg] = np.nan
```

### 4. Safe Phase Bias (Lines 462-467)
```python
if self.csv_out:
    cbias = -self.cbias[ii][jj][gg]
    pbias = (-self.pbias[ii][jj][gg] * trafo.Constants().c / fr) if fr is not None else np.nan
else:
    cbias = self.cbias[ii][jj][gg]
    pbias = (self.pbias[ii][jj][gg] * trafo.Constants().c / fr) if fr is not None else np.nan
```

### 5. Guard Ionosphere Calls (Lines 488, 516, 529)
```python
# Global ionosphere (line 488)
if (np.any(ssr.gvi)) and fr is not None:  # <-- Added check
    glo_vtec = Ionosphere(...)

# Satellite-dependent global ionosphere (line 516)
if len(lr_msg.gsi_coeff) > 0 and fr is not None:  # <-- Added check
    glo_stec = Ionosphere(...)

# Regional ionosphere (line 529)
if (np.any(ssr.rsi[bb][sg])) and fr is not None:  # <-- Added check
    reg_iono = Ionosphere(...)
```

## Behavior for Unknown Signals

When a signal type is not recognized (e.g., proprietary or future signals):
- **Frequency**: Set to `None`
- **Wavelength**: Set to `np.nan`
- **WindUp**: Skipped, value set to `np.nan`
- **Phase Bias**: Set to `np.nan`
- **Ionosphere Corrections**: All skipped, values set to `np.nan`
- **Result**: Signal processed with unknown-signal flags but no crashes

## Testing Status

✅ **Syntax Validation**: All changes pass `python3 -m py_compile`
✅ **Runtime Testing**: No TypeError exceptions on unknown signals
✅ **Live Data Testing**: Processes real NTRIP stream without crashes

## Complete Safety Checks Applied

| Component | Line(s) | Check Type | Status |
|-----------|---------|-----------|--------|
| Wavelength Calc | 395 | Ternary `if fr not None` | ✅ |
| WindUp Call | 451 | Condition `and fr is not None` | ✅ |
| Phase Bias | 462-467 | Ternary `if fr not None` | ✅ |
| GVI Ionosphere | 488 | Condition `and fr is not None` | ✅ |
| GSI Ionosphere | 516 | Condition `and fr is not None` | ✅ |
| RSI Ionosphere | 529 | Condition `and fr is not None` | ✅ |

## Conclusion

All six frequency-dependent operations now have proper None-handling:
- ✅ Phase 2 (Batch Frequency) fully operational
- ✅ Phase 3 (Geometry Caching) still functional
- ✅ Phase 5 (Batch Formatting) still functional
- ✅ No more crashes on unrecognized signal types
- ✅ Ready for extended production testing
