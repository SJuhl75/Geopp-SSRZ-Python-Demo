# Troubleshooting: Age of Differential Errors

## Problem Statement

Age of differential is growing continuously:
```
16:03:31.00: age of differential error (age=65.4)
16:03:32.00: age of differential error (age=66.4)
...
16:03:57.00: age of differential error (age=57.5)
```

Also seeing:
```
slip detected forward (sat=29 rcv=2 F=1 LLI=1)
outlier rejected (sat=5-29 L1 v=-6334298.111)
not enough double-differenced residual, n=0
```

## Root Causes (in order of likelihood)

### 1. Observations Not Fresh (Immediate Fix)

**Problem**: Observations are being resent from file-based SSRZ epochs, but RTKLIB needs real-time fresh data.

**Solution**: Use aggressive resend interval:

```python
ssrz_demo(..., enable_vrs=True, vrs_obs_interval=1.0)
```

This sends observations every 1 second instead of waiting for new epochs.

**Expected Result**:
```
[VRS-OBS-SENT] [X.Xs] Sent 1001+1002 for 9 satellites [NEW_EPOCH]
[VRS-OBS-SENT] [X+1.0s] Sent 1001+1002 for 9 satellites [INTERVAL_1.0s]
[VRS-OBS-SENT] [X+2.0s] Sent 1001+1002 for 9 satellites [INTERVAL_1.0s]
```

Age of differential should stay < 5 seconds.

---

### 2. Synthetic Observations Quality

**Problem**: Ephemeris errors causing large residuals in double-differences.

**Evidence**: 
```
outlier rejected (sat=5-29 L1 v=-6334298.111)
not enough double-differenced residual, n=0
```

Large residuals (6+ million) indicate bad ephemeris or position errors.

**Solution**: Check ephemeris debug output:

```python
ssrz_demo(..., enable_vrs=True, eph_debug=True, eph_json_file='eph.json')
```

**What to look for**:
- Are GPS satellites showing up? (Should see [EPH] G ✓✓✓...)
- Do satellite IDs make sense? (G01-G32 valid range)
- Is position correct? (ant2-pos1/2/3 in RTKLIB config)

**Check base position**:
```properties
# In rtkrcv_vrs_test.conf:
ant2-pos1=4137615.549   # Should match your VRS position
ant2-pos2=640536.729
ant2-pos3=4795495.101
```

---

### 3. RTKLIB Configuration Issues

**Problem**: RTKLIB settings incompatible with synthetic observations.

**Check these settings**:

```properties
# Input streams
inpstr1-type=tcpcli             # Rover data input
inpstr1-format=ubx              # Rover format
inpstr1-path=192.168.178.48:5001

inpstr2-type=ntripcli           # VRS base input
inpstr2-format=rtcm3            # Must be rtcm3
inpstr2-path=127.0.0.1:2103/VRS # Must match VRS server

# Processing mode
pos1-posmode=2                  # Kinematic (correct for RTK)
pos1-freqopt=1                  # L1+L2 (dual frequency)
pos1-armode=1                   # Integer ambiguity (continuous)
pos1-elmask=10                  # Elevation mask
```

**Fix Connection Issues**:

If RTKLIB shows `# of input data rover: obs(0)` or `# of rtcm messages rover: 0`:
- VRS observations not reaching rover
- Check firewall: `sudo ufw allow 2103/tcp`
- Test connectivity: `ncat -l 127.0.0.1 2103` (in separate terminal)
- Run SSRZ demo and verify `[NTRIP-SERVER]` log messages

---

### 4. Double-Difference Formation Problems

**Problem**: Not enough satellites for proper double-difference calculation.

**Evidence**:
```
not enough double-differenced residual, n=0
```

**Requirement**: Need at least 4+ common satellites between rover and base.

**Current Status**:
```
# of satellites rover: 9
# of satellites base: 3          # TOO FEW!
# of valid satellites: 0
```

**Solution**: Ensure base station (VRS) has more satellites.

**Why few?**: Synthetic observations use simplified satellite selection.

**Fix**: Use multi-constellation:

```python
ssrz_demo(..., enable_vrs=True,
           vrs_constellations={'gps':True, 'glonass':True, 'galileo':True},
           vrs_obs_interval=1.0)
```

This should show:
```
# of satellites base: 20-25    # Much better!
# of valid satellites: 15-20
```

---

## Quick Diagnosis Script

```python
# Check current status
ssrz_demo(..., enable_vrs=True,
           vrs_obs_interval=1.0,           # Aggressive sending
           eph_debug=True,                  # Show satellites
           eph_json_file='eph_status.json') # Log to file
```

Then monitor:
1. Console: Look for `[EPH] G ✓✓✓...` (shows available satellites)
2. Console: Look for `[INTERVAL_1.0s]` (shows resend working)
3. RTKLIB: Check `# of satellites base` (should increase)
4. RTKLIB: Check `age of differential` (should stay < 10s)

---

## Testing Progression

### Test 1: Basic Interval Tuning (5 minutes)
```python
ssrz_demo(..., enable_vrs=True, vrs_obs_interval=2.0)
```
- Expected: Age of differential < 20 seconds

### Test 2: With Ephemeris Debug (5 minutes)
```python
ssrz_demo(..., enable_vrs=True, vrs_obs_interval=2.0, eph_debug=True)
```
- Expected: See `[EPH] G ...` output showing GPS satellites
- Expected: Age of differential < 15 seconds

### Test 3: Multi-Constellation (5 minutes)
```python
ssrz_demo(..., enable_vrs=True,
           vrs_constellations={'gps':True, 'glonass':True, 'galileo':True},
           vrs_obs_interval=2.0,
           eph_debug=True)
```
- Expected: `[EPH]` lines for G, R, E (20+ satellites total)
- Expected: Age of differential < 10 seconds
- Expected: More valid satellites in RTKLIB

### Test 4: Maximum Frequency (If needed)
```python
ssrz_demo(..., enable_vrs=True,
           vrs_constellations={'gps':True, 'glonass':True, 'galileo':True},
           vrs_obs_interval=0.5,  # Ultra-aggressive: every 500ms
           eph_debug=True)
```
- Expected: Age of differential < 5 seconds
- Expected: Frequent `[INTERVAL_0.5s]` messages

---

## Verification Checklist

- [ ] RTKLIB `# of satellites rover` >= 4
- [ ] RTKLIB `# of satellites base` >= 4
- [ ] RTKLIB `# of valid satellites` > 0
- [ ] RTKLIB `age of differential` < 60 seconds (ideally < 10)
- [ ] Console shows `[VRS-OBS-SENT]` messages with `[INTERVAL_X.Xs]`
- [ ] Console shows `[EPH] G ✓✓✓...` (if eph_debug=True)
- [ ] RTKLIB shows `solution status: -` (initializing) or `float` (converging)

---

## Common Error Messages & Fixes

| Error | Cause | Fix |
|-------|-------|-----|
| `age of differential error (age=60+)` | Observations stale | Reduce `vrs_obs_interval` to 1.0-2.0 |
| `outlier rejected ... v=-6334298` | Large residuals | Check base position, increase satellites |
| `not enough double-differenced residual` | Too few common sats | Enable multi-constellation |
| `# of valid satellites: 0` | No solution forming | All above |

---

## Next Steps

1. **Immediate**: Try `vrs_obs_interval=1.0`
2. **If still failing**: Enable `eph_debug=True` to verify satellites
3. **If few satellites**: Enable multi-constellation support
4. **If issues persist**: Check RTKLIB firewall/connectivity

See also:
- `VRS_OBSERVATION_INTERVAL.md` - Interval tuning details
- `VRS_QUICK_FIX.md` - One-paragraph solution
- `EPH_DEBUG_LOGGING.md` - Ephemeris debugging
- `MULTI_CONSTELLATION_VRS.md` - Multi-constellation setup
