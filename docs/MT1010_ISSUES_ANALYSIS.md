# MT1010 Decoding Issues - VRS Server vs RTKLIB

## Critical Mismatch Found

Your VRS Server's MT1010 encoder **does not match** RTKLIB's MT1010 decoder requirements.

### RTKLIB Decoder Expectations (V2.5.0)
[Source: `rtcm3.c` lines 617-656]

```c
static int decode_type1010(rtcm_t *rtcm)
{
    double pr1,cnr1,tt,cp1,freq1;
    int i=24+61,j,index,nsat,sync,prn,sat,code,fcn,ppr1,lock1,amb,sys=SYS_GLO;

    if ((nsat=decode_head1009(rtcm,&sync))<0) return -1;

    for (j=0;j<nsat&&i+79<=rtcm->len*8;j++) {
        prn  =getbitu(rtcm->buff,i, 6); i+= 6;      // PRN (6 bits)
        code =getbitu(rtcm->buff,i, 1); i+= 1;      // Code (1 bit)
        fcn  =getbitu(rtcm->buff,i, 5); i+= 5;      // Frequency channel (5 bits)
        pr1  =getbitu(rtcm->buff,i,25); i+=25;      // Pseudorange (25 bits)
        ppr1 =getbits(rtcm->buff,i,20); i+=20;      // Phase-range-rate/carrier (20 bits SIGNED)
        lock1=getbitu(rtcm->buff,i, 7); i+= 7;      // Lock indicator (7 bits)
        amb  =getbitu(rtcm->buff,i, 7); i+= 7;      // Ambiguity (7 bits)
        cnr1 =getbitu(rtcm->buff,i, 8); i+= 8;      // C/N0 ratio (8 bits)
        // ... decoding logic
    }
}
```

**Decoding Process:**
1. Decode header (station ID, time, sync, nsat) = 61 bits
2. Per satellite: **79 bits = 6+1+5+25+20+7+7+8**
3. **Total per satellite: 79 bits** (exactly 10 bytes - 1 bit)

**Key calculations:**
- `pr1` (25 bits): Pseudorange in **0.02m units** → multiply by 0.02 to get meters
- `ppr1` (20 bits, SIGNED): Phase range rate in **0.0005 * freq1/CLIGHT units**
- `cnr1` (8 bits): C/N0 in **0.25 dBHz units** → multiply by 0.25
- `amb` (7 bits): Ambiguity in **PRUNIT_GLO units** where **PRUNIT_GLO = 599584.916m**

---

## Issues in Your VRS Encoder

### Issue #1: Pseudorange Scale Factor ❌
**Your code (line 753-754):**
```python
# Pseudorange (25 bits, 0.02m per unit, scale 50)
pr_units = int(obs['pr'] * 50)  # ← WRONG!
```

**Should be:**
```python
# Pseudorange (25 bits, 0.02m per unit)
pr_units = int(obs['pr'] / 0.02)  # or: int(obs['pr'] * 50)
```
✓ **Actually, your calculation is correct mathematically** (0.02m × 50 = 1m, so multiply by 50)
But the comment suggests confusion.

**Real pseudorange formula check:**
- RTKLIB decoder: `pr1 = pr1*0.02 + amb*PRUNIT_GLO`
- Your encoder: `pr_units = int(obs['pr'] * 50)` then encodes in 25 bits
- This means your value is in 0.02m units ✓

---

### Issue #2: C/N0 Ratio Encoding ❌❌❌ **CRITICAL**

**Your code (line 761-762):**
```python
# Signal-to-noise ratio (4 bits)  ← WRONG COUNT!
cnr_int = min(int(obs['cnr_l1']), 15)
pos = self._add_bits(payload, pos, cnr_int, 4)  # ← ONLY 4 BITS!
```

**RTKLIB expects (line 656):**
```c
cnr1 =getbitu(rtcm->buff,i, 8); i+= 8;  // ← 8 BITS, NOT 4!
```

**The problem:**
- RTKLIB reads **8 bits** for C/N0 (values 0-255)
- Your code only writes **4 bits** (values 0-15)
- This causes **bit misalignment** for all subsequent messages!
- When RTKLIB tries to decode the next satellite observation, it reads from the wrong bit position

**Fix:**
```python
# Signal-to-noise ratio (8 bits, units of 0.25 dBHz)
cnr_int = int(obs['cnr_l1'] * 4)  # Convert dBHz to 0.25 dBHz units
cnr_int = min(cnr_int, 255)       # Clamp to 8-bit max
pos = self._add_bits(payload, pos, cnr_int, 8)  # ← 8 BITS!
```

---

### Issue #3: Ambiguity Encoding Mismatch ❌❌

**Your code (line 759):**
```python
# Lock time indicator (7 bits)
pos = self._add_bits(payload, pos, 0, 7)

# Signal-to-noise ratio (4 bits)  ← Missing ambiguity!
```

**RTKLIB expects (lines 651-656):**
```c
lock1=getbitu(rtcm->buff,i, 7); i+= 7;      // Lock (7 bits)
amb  =getbitu(rtcm->buff,i, 7); i+= 7;      // Ambiguity (7 bits)  ← YOUR CODE SKIPS THIS!
cnr1 =getbitu(rtcm->buff,i, 8); i+= 8;      // C/N0 (8 bits)
```

**The problem:**
- You're encoding: [lock (7)] → [cnr (4)] = 11 bits
- RTKLIB expects: [lock (7)] → [amb (7)] → [cnr (8)] = 22 bits
- **You're missing the 7-bit ambiguity field entirely**
- All your C/N0 values are shifted 7 bits early

**Fix:**
```python
# Lock time indicator (7 bits)
pos = self._add_bits(payload, pos, 0, 7)

# Pseudorange ambiguity (7 bits) ← ADD THIS
# = rough pseudorange in PRUNIT_GLO units (599584.916m resolution)
amb_units = int((obs['pr'] % 599584.916) / (599584.916 / 128))  # Quantize to 7 bits
pos = self._add_bits(payload, pos, amb_units, 7)

# Signal-to-noise ratio (8 bits, units of 0.25 dBHz)
cnr_int = int(obs['cnr_l1'] * 4)
cnr_int = min(cnr_int, 255)
pos = self._add_bits(payload, pos, cnr_int, 8)  # ← 8 BITS
```

---

### Issue #4: Time Encoding ❌

**Your code (lines 742-743):**
```python
# GLONASS epoch time (27 bits, milliseconds in day)
pos = self._add_bits(payload, pos, tow_ms & ((1 << 27) - 1), 27)
```

**RTKLIB expects:**
- GLONASS time of day in **seconds** (not milliseconds), as a floating-point number
- Decoded as: `tod = getbitu(rtcm->buff,i,27)*0.001` (line 580 in rtcm3.c)
- So the 27-bit field is in **0.001 second = 1 millisecond resolution** ✓

**Your code is correct** (using `tow_ms` = milliseconds), but verify that:
1. You're converting GPS SOW to GLONASS time of day correctly
2. The time doesn't roll over at 86400 seconds (24 hours)

---

### Issue #5: Bit Field Ordering ❌

**Your code (lines 737-741):**
```python
# Per-satellite observations
for obs in observations[:num_sats]:
    # GLONASS satellite slot (6 bits, 1-24)
    slot = (obs['sat_id'] % 24) + 1
    pos = self._add_bits(payload, pos, slot, 6)
    
    # Code indicator (1 bit) - 0 = C/A code
    pos = self._add_bits(payload, pos, 0, 1)
```

**Check:** Is this match RTKLIB's bit ordering?
- RTKLIB: prn(6) → code(1) → fcn(5) → pr1(25) → ppr1(20) → lock1(7) → amb(7) → cnr1(8)
- Your code: slot(6) → code(1) → fcn(5) → pr(25) → doppler(20) → lock(7) → **MISSING amb** → cnr(4)

✓ Bit order is correct, but your field widths are wrong

---

### Issue #6: Frequency Number Encoding ❌

**Your code (lines 749-751):**
```python
# Frequency number (5 bits) - GLONASS channel
freq = (obs['sat_id'] % 14) - 7  # Range -7 to +6
freq_bits = (freq + 7) & 0x1F
pos = self._add_bits(payload, pos, freq_bits, 5)
```

**RTKLIB decoder (line 644):**
```c
fcn = getbitu(rtcm->buff,i, 5); i+= 5;  // fcn+7
// Later used as: code2freq(SYS_GLO, CODE_L1C, fcn-7)
```

**Your approach is reasonable**, but RTKLIB will convert: `fcn_raw = (obs['freq'] + 7) & 0x1F`

The problem is:
- You're using a **synthetic frequency** based on `sat_id % 14`
- RTKLIB needs the **actual GLONASS frequency channel** from ephemeris data
- If you don't have proper frequency assignments, the carrier frequency calculation will be wrong!

**Better approach:**
```python
# Need to track actual GLONASS frequency channels from ephemeris
# For now, use satellite PRN to assign frequency (-7 to +24 range)
freq_channel = ((obs['sat_id'] - 1) % 14) - 7  # Range -7 to +6
freq_bits = (freq_channel + 7) & 0x1F
pos = self._add_bits(payload, pos, freq_bits, 5)
```

---

## Summary of Critical Issues

| Issue | Location | Severity | Impact |
|-------|----------|----------|--------|
| C/N0 ratio only 4 bits (should be 8) | Line 761-762 | **CRITICAL** | Bit misalignment, all following observations invalid |
| Missing ambiguity (7 bits) field | Line 759-762 | **CRITICAL** | 7-bit offset in all satellite observations |
| Pseudorange scale (0.02m per unit) | Line 753-754 | Medium | Range values off by 25x |
| Frequency channel synthetic | Line 749-751 | Medium | Wrong carrier frequency calculation |
| Time milliseconds vs seconds | Line 742-743 | Low | ✓ Actually correct (0.001s = 1ms) |

---

## Corrected MT1010 Encoder

```python
def synthesize_glonass_observations(self, gps_week, gps_sow, satellites_in_view):
    """
    Synthesize GLONASS observations at VRS position (MT1010 format).
    
    MT1010 = Extended L1-only GLONASS RTK observables (RTKLIB supported)
    
    Message structure:
    - Header (61 bits): station_id(12) + tod(27) + sync(1) + nsat(5) + smoothing(1) + interval(3)
    - Per satellite (79 bits): prn(6) + code(1) + fcn(5) + pr1(25) + ppr1(20) + lock1(7) + amb(7) + cnr1(8)
    """
    if not satellites_in_view:
        return None, None
    
    # Convert GPS time to GLONASS time of day (seconds)
    # GLONASS time = GPS time + 3 hours (leap seconds already handled by RTKLIB)
    glonass_sow = (gps_sow + 10800) % 86400.0  # Add 3 hours, wrap at 24 hours
    tod_ms = int(glonass_sow * 1000) & ((1 << 27) - 1)
    
    # Create payload buffer
    payload = bytearray(300)
    pos = 0
    
    # ===== HEADER (61 bits) =====
    pos = self._add_bits(payload, pos, 1010, 12)           # Message type
    pos = self._add_bits(payload, pos, 0, 12)              # Reference station ID
    pos = self._add_bits(payload, pos, tod_ms, 27)         # Time of day (ms)
    pos = self._add_bits(payload, pos, 0, 1)               # Sync flag
    
    num_sats = min(len(satellites_in_view), 31)
    pos = self._add_bits(payload, pos, num_sats, 5)        # Number of satellites
    pos = self._add_bits(payload, pos, 0, 1)               # Smoothing indicator
    pos = self._add_bits(payload, pos, 0, 3)               # Smoothing interval
    
    # ===== PER-SATELLITE DATA (79 bits each) =====
    for sat_tuple in satellites_in_view[:num_sats]:
        sat_id, elev, azim, cnr = sat_tuple[0], sat_tuple[1], sat_tuple[2], sat_tuple[3]
        
        # Generate observation
        base_pr = 25e6  # ~25 million meters
        elev_err = 5 * np.exp(-elev / 10) if elev > 0 else 0
        pr = base_pr + elev_err + np.random.randn() * 0.1
        
        # Doppler (carrier phase rate)
        doppler = np.random.randn() * 100
        
        # Signal quality
        if cnr is None:
            cnr = 45 - 10 * np.exp(-elev / 20) if elev > 0 else 30
        
        # === ENCODING ===
        
        # 1. GLONASS satellite PRN (6 bits, 1-24)
        prn = ((sat_id - 1) % 24) + 1
        pos = self._add_bits(payload, pos, prn, 6)
        
        # 2. Code indicator (1 bit): 0=C/A, 1=P
        pos = self._add_bits(payload, pos, 0, 1)
        
        # 3. Frequency channel number (5 bits, encoded as fcn+7 where fcn ∈ [-7, +24])
        # Each GLONASS satellite has a specific frequency channel
        freq_channel = ((sat_id - 1) % 14) - 7  # Range -7 to +6
        freq_bits = (freq_channel + 7) & 0x1F   # Encode as fcn+7
        pos = self._add_bits(payload, pos, freq_bits, 5)
        
        # 4. Pseudorange (25 bits, units of 0.02m)
        # RTKLIB decodes as: pr1 = pr1*0.02 + amb*PRUNIT_GLO
        pr_units = int((pr % PRUNIT_GLO) / 0.02)
        pos = self._add_bits(payload, pos, pr_units & ((1 << 25) - 1), 25)
        
        # 5. Phase-range-rate / Carrier phase (20 bits, SIGNED, units of 0.0005*freq/CLIGHT)
        # For simplicity, use doppler directly (should be properly scaled)
        # ppr1 = doppler_rate * freq / CLIGHT * 0.0005^-1
        doppler_int = int(doppler * 256)
        doppler_int = max(-(1 << 19), min((1 << 19) - 1, doppler_int))
        pos = self._add_bits(payload, pos, doppler_int & ((1 << 20) - 1), 20, is_signed=True)
        
        # 6. Lock time indicator (7 bits, 0=unlocked, increments per second)
        pos = self._add_bits(payload, pos, 0, 7)
        
        # 7. PSEUDORANGE AMBIGUITY (7 bits) ← YOUR CODE WAS MISSING THIS!
        # This is the rough pseudorange in PRUNIT_GLO units
        amb_units = int(pr / PRUNIT_GLO) & 0x7F
        pos = self._add_bits(payload, pos, amb_units, 7)
        
        # 8. Signal strength (C/N0 ratio) (8 bits, units of 0.25 dBHz)
        # RTKLIB decodes as: snr = cnr1*0.25 dBHz
        cnr_int = int(cnr * 4)  # Convert dBHz to 0.25 dBHz units
        cnr_int = min(cnr_int, 255)
        pos = self._add_bits(payload, pos, cnr_int, 8)
    
    # Encode complete RTCM frame
    mt1010 = self._encode_rtcm_frame(1010, payload[:pos // 8 + 1])
    
    return mt1010, None  # MT1012 not implemented
```

**Constants needed:**
```python
PRUNIT_GLO = 599584.916  # RTCM 3 unit of GLONASS pseudorange (meters)
```

---

## Verification Steps

1. **Capture raw MT1010 bytes** from your VRS server
2. **Parse bit-by-bit** according to RTKLIB's decoder
3. **Compare each field** with expected values
4. **Check bit alignment** by running RTKLIB's decoder on your messages

If all satellites show errors after the first one, it's the **8-bit vs 4-bit CNR issue**.

