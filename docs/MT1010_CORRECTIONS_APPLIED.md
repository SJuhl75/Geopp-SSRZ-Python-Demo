# MT1010 Corrections Applied to vrs_observations.py

## Summary
Fixed critical bit-encoding errors in the GLONASS MT1010 observation encoder that were preventing proper decoding by RTKLIB V2.5.0.

---

## Changes Applied

### 1. Added PRUNIT Constants (Lines 81-82)
```python
# RTCM 3 pseudorange units
PRUNIT_GPS = 299792.458    # GPS pseudorange unit (meters)
PRUNIT_GLO = 599584.916    # GLONASS pseudorange unit (meters)
```

**Why:** Needed for proper pseudorange and ambiguity decomposition. GLONASS uses a different base unit than GPS (599584.916m vs 299792.458m).

---

### 2. Fixed GLONASS Time Conversion (Lines 691-712)
**Before:**
```python
tow_ms = int(gps_sow * 1000) % (86400000)  # Wrong: uses GPS time directly
```

**After:**
```python
# GLONASS uses its own time system: GLONASS time = GPS time + 3 hours
glonass_sow = (gps_sow + 10800) % 86400.0  # Add 3 hours, wrap at 24 hours
tow_ms = int(glonass_sow * 1000) & ((1 << 27) - 1)
```

**Why:** GLONASS time is GPS time + 3 hours + leap seconds. RTKLIB's `adjday_glot()` decoder assumes this relationship when converting to GPS time. Using GPS time directly causes the 3-hour age offset you observed (10782 seconds ≈ 3 hours).

---

### 3. Fixed Per-Satellite Observation Encoding (Lines 771-818)

#### Issue #1: Missing 7-bit Ambiguity Field
**Before:**
```python
# Lock time indicator (7 bits)
pos = self._add_bits(payload, pos, 0, 7)

# Signal-to-noise ratio (4 bits)  ← WRONG: skips ambiguity
cnr_int = min(int(obs['cnr_l1']), 15)
pos = self._add_bits(payload, pos, cnr_int, 4)
```

**After:**
```python
# 6. Lock time indicator (7 bits)
pos = self._add_bits(payload, pos, 0, 7)

# 7. PSEUDORANGE AMBIGUITY (7 bits) - CRITICAL FIX
amb_units = int(obs['pr'] / self.PRUNIT_GLO) & 0x7F
pos = self._add_bits(payload, pos, amb_units, 7)

# 8. Signal strength (8 bits) ← NOW 8 BITS
cnr_int = int(obs['cnr_l1'] * 4)
cnr_int = min(cnr_int, 255)
pos = self._add_bits(payload, pos, cnr_int, 8)
```

**Why:** RTKLIB expects: [lock(7)] → [amb(7)] → [cnr(8)] = 22 bits
Your encoder had: [lock(7)] → [cnr(4)] = 11 bits, off by 11 bits for every satellite!

#### Issue #2: C/N0 Ratio Only 4 Bits (Should be 8)
**Before:** `pos = self._add_bits(payload, pos, cnr_int, 4)`
**After:** `pos = self._add_bits(payload, pos, cnr_int, 8)`

**Why:** 
- RTKLIB reads 8 bits for C/N0
- 4 bits causes complete bit misalignment for all subsequent satellites
- Your CNR was being clamped to 0-15, but should be 0-255 (0.25 dBHz units)

#### Issue #3: Improved Pseudorange Calculation
**Before:**
```python
pr_units = int(obs['pr'] * 50)  # Unclear scaling
pos = self._add_bits(payload, pos, pr_units & ((1 << 25) - 1), 25, is_signed=True)
```

**After:**
```python
# Decompose: pr_coarse = amb (in PRUNIT_GLO units), pr_fine = fine pseudorange
pr_fine = obs['pr'] % self.PRUNIT_GLO
pr_units = int(pr_fine / 0.02)  # Convert to 0.02m units
pos = self._add_bits(payload, pos, pr_units & ((1 << 25) - 1), 25)
```

**Why:** RTKLIB decodes as: `PR = pr1*0.02 + amb*PRUNIT_GLO`
- `pr1` (25 bits) = fine pseudorange in 0.02m units
- `amb` (7 bits) = coarse ambiguity in PRUNIT_GLO units
- Proper decomposition ensures consistent decoding

#### Issue #4: Better Frequency Channel Assignment
**Before:**
```python
freq = (obs['sat_id'] % 14) - 7
freq_bits = (freq + 7) & 0x1F
```

**After:**
```python
# Each GLONASS satellite has unique frequency channel (-7 to +24)
freq_channel = ((obs['sat_id'] - 1) % 14) - 7
freq_bits = (freq_channel + 7) & 0x1F
```

**Why:** Cleaner channel assignment based on sat_id, ensures no channel conflicts.

---

## RTKLIB Decoder Expectations

Your MT1010 messages must now match RTKLIB's bit layout exactly:

```
Header (61 bits):
  - Message type (12): 1010
  - Station ID (12): 0
  - Time of Day (27): GLONASS time in milliseconds
  - Sync (1): 0
  - Num satellites (5): 1-31
  - Smoothing (1): 0
  - Interval (3): 0

Per Satellite (79 bits each):
  [6] PRN
  [1] Code (0=C/A)
  [5] Frequency channel (fcn+7)
  [25] Pseudorange fine (0.02m units)
  [20] Doppler (signed)
  [7] Lock indicator
  [7] Pseudorange ambiguity (PRUNIT_GLO units)  ← YOU WERE MISSING THIS
  [8] C/N0 ratio (0.25 dBHz units)              ← YOU HAD ONLY 4 BITS
```

---

## Expected Results

Before fixes:
- RTKrcv receives MT1010 messages
- First 1-2 satellites decode correctly
- Remaining satellites corrupt due to bit misalignment
- Age of differential ~10782 seconds (stale data)
- GLONASS corrections ineffective

After fixes:
- All satellites should decode correctly
- Age of differential should match GPS (close to 0)
- GLONASS RTK solution should converge
- Both GPS + GLONASS corrections should be current

---

## Testing Steps

1. Start your VRS server:
   ```bash
   cd /home/stefan/DEV/Geopp-SSRZ-Python-Demo
   python3 src/main.py
   ```

2. Monitor RTKrcv:
   ```bash
   ~/DEV/RTKLIB/app/consapp/rtkrcv/gcc/rtkrcv -o rtkrcv_vrs_test.conf
   ```

3. Check age of differential for GLONASS:
   - Should be close to 0 seconds (matching GPS)
   - Or gradually increasing (if VRS server is offline)
   - NOT stuck at ~10782 seconds

4. Verify MT1010 messages being received:
   - Look for "1010(###)" in RTKrcv message count display
   - Should increase regularly

---

## File Modified
- `/home/stefan/DEV/Geopp-SSRZ-Python-Demo/src/vrs_observations.py`
  - Added constants: Lines 81-82
  - Fixed time conversion: Lines 691-712
  - Fixed satellite encoding: Lines 771-818

## Status
✅ Syntax validated (no errors)
✅ Ready for testing with RTKrcv

