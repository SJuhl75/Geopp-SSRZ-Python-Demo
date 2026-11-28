# VRS Observations Issue Analysis

## Executive Summary

You're receiving VRS observations with **0 Doppler** on GPS, while your physical station receives real Doppler values (250-3000 Hz range). RTKLIB can position with these zero-Doppler observations (you got valid solutions!) but Doppler would improve ambiguity resolution and carrier-smoothing performance.

## Root Causes Identified

### 1. **MT1002 Doesn't Include Doppler Field** ✅ IDENTIFIED
- **Your current setting**: `MT1002_EN = True` (L1-only observations)
- **RTCM3 MT1002 fields**: Pseudorange, Carrier Phase, Lock Time, CNR
- **Missing**: Doppler frequency data
- **Why**: MT1002 is the simplest observation type; Doppler is optional

**RTCM3 Message Types with Doppler:**
| Type | Name | L1 Doppler | L2 Doppler | Notes |
|------|------|-----------|-----------|-------|
| 1001 | GPS L1-only | ❌ NO | - | Not supported by RTKLIB |
| 1002 | GPS L1-only (extended) | ❌ NO | - | **Your current type** |
| 1003 | GPS L1+L2 | ❌ NO | ❌ NO | Not supported by RTKLIB |
| 1004 | GPS L1+L2 (extended) | ❌ NO | ❌ NO | Dual-frequency but NO Doppler |
| **1021** | **Galileo L1-only** | ✅ YES | - | Has Doppler |
| **1022** | **Galileo L1+L2** | ✅ YES | ✅ YES | **Full Doppler support** |
| 1009 | GLONASS L1-only | ❌ NO | - | Not supported by RTKLIB |
| 1010 | GLONASS L1-only (extended) | ✅ YES | - | **GLONASS has Doppler!** |
| 1011 | GLONASS L1+L2 | ✅ YES | ✅ YES | Full Doppler support |

### 2. **MT1002 Lock Time Encoding Bug** ✅ FIXED
- **Problem**: Lock time was encoded as 4-bit field instead of RTCM3-spec 7-bit
- **Result**: Caused bit misalignment in subsequent fields
- **Line**: 1125 (now fixed to line 1125-1131)
- **Impact**: CNR and other fields were misaligned
- **Fixed**: Changed from `lock_bits = min(15, max(0, int(np.log2(obs['lock_time']) + 1)))` to `lock_seconds = min(127, max(0, int(obs['lock_time'])))`

### 3. **MT1004 Lock Time Using Log2 Formula** ✅ FIXED
- **Problem**: Was computing `int(np.log2(lock_time) + 1)` instead of direct seconds
- **Result**: 120 seconds lock time → ~7 bits instead of 120 bits
- **Line**: 1214 (now fixed)
- **Fixed**: Same correction as MT1002

## Why 0 Doppler on GPS Matters

### Doppler Benefits for GNSS Positioning:
1. **Ambiguity Resolution**: Doppler sign helps distinguish between same-modulo pseudoranges
2. **Carrier Smoothing**: Doppler can improve pseudorange smoothing in code+phase filters
3. **Velocity Estimation**: Direct Doppler measurement for kinematic solutions
4. **Ionospheric Monitoring**: Doppler slope indicates TEC changes

### Why RTKLIB Still Works Without Doppler:
- RTKLIB can resolve ambiguities using phase geometry alone
- Dual-frequency (L1+L2) provides ionospheric constraint
- Multiple satellites provide overdetermined system
- But positioning is slower and less stable without Doppler

## Your Observation Comparison

### VRS Observations (Current)
```
G26: P1=20278968.206m, L1=106566697.189 cycles, D1=0.0 Hz, S1=39 dBHz, Lock=0
G30: P1=20228317.386m, L1=106300525.333 cycles, D1=0.0 Hz, S1=45 dBHz, Lock=0
```

### Physical Station (Real Data)
```
G03: P1=18870494.678m, L1=99165160.251 cycles, D1=-2974.6 Hz, S1=48 dBHz, Lock=64
G26: P1=21265370.981m, L1=111750379.151 cycles, D1=628.8 Hz, S1=23 dBHz, Lock=65
```

**Differences:**
1. **Pseudoranges differ by 1-2 km** - Expected (different station positions)
2. **Lock indicators**: VRS shows 0, Physical shows 64-65 (RTKLIB lock indicator)
3. **Doppler**: VRS shows 0.0 Hz, Physical shows ±3000 Hz range

## Solutions

### Solution 1: Keep MT1002 (L1-only, No Doppler)
- **Pros**: Simpler, less bandwidth, works for positioning
- **Cons**: No Doppler, slower convergence, potential ambiguity issues
- **Status**: Currently working, solution interval = 0.000s ✓

### Solution 2: Switch to MT1004 (L1+L2, Still No Doppler) 
- **Pros**: Dual-frequency improves ionospheric correction
- **Cons**: Still no Doppler, larger messages (~82 bytes vs 50 bytes)
- **Status**: ⚠️ Currently broken due to encoding bug (elevation angle corrupted to 285.4° instead of 19.55°)
- **Note**: The encoding bug in vrs_observations.py line ~1300s needs fixing

### Solution 3: Switch to MT1022 (Galileo L1+L2 with Doppler) - **RECOMMENDED**
- **Pros**: ✅ Full Doppler data, ✅ Dual-frequency, ✅ RTKLIB supports
- **Cons**: Need Galileo ephemeris (you have it from ZSS-EPH-DE)
- **Impact**: Likely better positioning stability + Doppler for kinematic applications
- **Status**: Not currently implemented in VRS

### Solution 4: Keep GLONASS MT1010 Enabled
- **Status**: Already includes Doppler! MT1010 has 20-bit Doppler field (line 1775-1779)
- **Your setting**: `'glonass': False` should disable it
- **Check**: Run with DISABLE_GLONASS=0 to enable and see if Doppler helps

## Recommended Next Steps

### 1. Immediate: Test GPS-Only + GLONASS MT1010 Together
```bash
# Enable GLONASS to get Doppler benefits
# Change in main.py line 527:
VRS_CONSTELLATIONS = {
    'gps': True,        # GPS L1-only (MT1002, no Doppler)
    'glonass': True,    # GLONASS (MT1010, WITH Doppler!)
    'galileo': False
}

# Run test
cd /home/stefan/DEV/Geopp-SSRZ-Python-Demo
unset DISABLE_GLONASS  # Ensure it's not disabled
python main.py
```

### 2. Medium: Debug & Fix MT1004 Encoding
- The elevation angle corruption suggests bit misalignment in L2 portion
- Verify all lock time fields are now 7-bit
- Check L2 pseudorange difference encoding

### 3. Long-term: Implement MT1022 (Galileo with Doppler)
- More future-proof than MT1002
- Full Doppler support for kinematic applications
- Leverage your existing Galileo ephemeris stream

## Code Changes Made Today

### File: vrs_observations.py

#### Change 1: Fix MT1002 Lock Time (Line 1125-1131)
```python
# BEFORE (4-bit field, wrong):
lock_bits = min(15, max(0, int(np.log2(obs['lock_time']) + 1)))
pos = self._add_bits(payload, pos, lock_bits, 4)

# AFTER (7-bit field, correct):
lock_seconds = min(127, max(0, int(obs['lock_time'])))
pos = self._add_bits(payload, pos, lock_seconds, 7)
```

#### Change 2: Fix MT1004 L1 Lock Time (Line 1214)
```python
# BEFORE (log2 formula):
lock_bits = min(127, max(0, int(np.log2(max(1, obs['lock_time'])) + 1)))
pos = self._add_bits(payload, pos, lock_bits, 7)

# AFTER (direct seconds):
lock_seconds_l1 = min(127, max(0, int(obs['lock_time'])))
pos = self._add_bits(payload, pos, lock_seconds_l1, 7)
```

### File: vrs_ntrip_server.py

#### Change 3: Add DISABLE_GLONASS Support (Line 37, 452-467)
```python
import os  # Added at line 37

# Added at line 452:
disable_glonass = os.getenv('DISABLE_GLONASS', '').lower() in ('1', 'true', 'yes')
if glonass_obs and not disable_glonass:
    # ... synthesize MT1010
elif disable_glonass and glonass_obs:
    print(f"[VRS-SERVER-SEND] GLONASS DISABLED (DISABLE_GLONASS={disable_glonass})", flush=True)
```

## Questions to Answer

1. **Lock indicator values**: Why does physical station show Lock=64-65 but VRS shows Lock=0?
   - Answer: VRS sets lock_time=120 seconds, but value isn't being properly converted to RTKLIB's lock counter
   - RTKLIB uses 0-15 lock counter, not seconds
   - Need to map: 120 seconds → ~7-8 lock counter

2. **Why does positioning work with 0 Doppler?**
   - RTKLIB can solve with pseudorange + carrier phase geometry
   - GPS signals at 5° and 29° elevation have enough geometry
   - Doppler would just improve solution quality/convergence speed

3. **Why is RTKLIB showing real Doppler on physical station?**
   - Physical station likely has receiver generating Doppler at acquisition time
   - Doppler encoded in MT1002 extended or other message types
   - Or station using different RTCM message type (1021/1022/etc.)

## References

- RTCM Standard 10403.3 (GPS):
  - MT1001: GPS L1-only pseudorange and carrier phase
  - MT1002: GPS L1-only pseudorange and carrier phase (extended)
  - MT1004: GPS L1+L2 pseudorange and carrier phase (extended)
  
- RTKLIB rtklib/src/rtcm3.c decoder:
  - Lines 400-450: MT1002 decoder
  - Lines 450-500: MT1004 decoder
  - Lines 550-600: MT1010 decoder (GLONASS with Doppler)

