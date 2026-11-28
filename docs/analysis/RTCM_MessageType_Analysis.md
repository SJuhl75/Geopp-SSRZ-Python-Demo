# RTCM Message Type Handling Analysis

## Executive Summary

This analysis compares RTCM message type handling between RTKLIB (C decoder) and SSRZ (Python encoder) for SSR correction messages. The analysis covers 24 primary message types across 4 constellations (GPS, GLONASS, Galileo, BeiDou) plus phase bias and atmospheric correction variants.

---

## Part 1: RTKLIB Decoder Analysis

### Overview
RTKLIB implements message decoding through 6 core SSR decoder functions:
- `decode_ssr1()` - Orbit corrections
- `decode_ssr2()` - Clock corrections  
- `decode_ssr3()` - Code biases
- `decode_ssr4()` - Combined orbit+clock
- `decode_ssr5()` - URA (User Range Accuracy)
- `decode_ssr6()` - High-rate clock
- `decode_ssr7()` - Phase biases

Each function is called for different constellations using the same decoder logic but with constellation-specific parameters.

### Core Data Structure: `ssr_t` (rtklib.h lines 874-883)

```c
typedef struct {        /* SSR correction type */
    gtime_t t0[6];      /* epoch time {eph,clk,hrclk,ura,bias,pbias} */
    double udi[6];      /* SSR update interval (s) */
    int iod[6];         /* iod ssr {eph,clk,hrclk,ura,bias,pbias} */
    int iode;           /* issue of data */
    int iodcrc;         /* issue of data crc for beidou/sbas */
    int ura;            /* URA indicator */
    int refd;           /* sat ref datum (0:ITRF,1:regional) */
    double deph [3];    /* delta orbit {radial,along,cross} (m) */
    double ddeph[3];    /* dot delta orbit {radial,along,cross} (m/s) */
    double dclk [3];    /* delta clock {c0,c1,c2} (m,m/s,m/s^2) */
    double hrclk;       /* high-rate clock correction (m) */
    float  cbias[MAXCODE]; /* code biases (m) */
    double pbias[MAXCODE]; /* phase biases (m) */
    float  stdpb[MAXCODE]; /* std-dev of phase biases (m) */
    double yaw_ang,yaw_rate; /* yaw angle and yaw rate (deg,deg/s) */
    uint8_t update;     /* update flag */
} ssr_t;
```

---

## Message Type Comparison Table

### GPS Messages (MT1057-1062)

| MT | Type | RTKLIB Decoder | Parameters Extracted | ssr_t Fields | SSRZ Encoder | Encoded Parameters | Match | Notes |
|---|---|---|---|---|---|---|---|---|
| 1057 | Orbit | `decode_ssr1(sys=SYS_GPS)` | PRN, IODE, ΔX/ΔY/ΔZ (radial/along/cross), dΔX/dΔY/dΔZ (velocity) | `deph[3]`, `ddeph[3]`, `iode` | `encode_gps_orbit()` | PRN, IODE, ΔX (radial only), zeros for along/cross/velocity | ⚠️ PARTIAL | SSRZ only encodes radial component; RTKLIB captures 3D orbit |
| 1058 | Clock | `decode_ssr2(sys=SYS_GPS)` | PRN, dC0 (clock bias), dC1 (drift), dC2 (acceleration) | `dclk[3]` | `encode_gps_clock()` | PRN, dC0, dC1 (as clock_hr), dC2=0 | ⚠️ PARTIAL | SSRZ missing dC2 encoding |
| 1059 | Code Bias | `decode_ssr3(sys=SYS_GPS)` | PRN, code signal modes (5-bit), code bias per signal (14-bit) | `cbias[MAXCODE]` | `encode_gps_code_bias()` | PRN, nbias=0 (stub) | ❌ MISSING | SSRZ not implemented, returns empty |
| 1060 | Orbit+Clock | `decode_ssr4(sys=SYS_GPS)` | PRN, IODE, ΔX/Y/Z, dΔX/Y/Z, dC0/C1/C2 | `deph[3]`, `ddeph[3]`, `dclk[3]`, `iode` | `encode_gps_obt_clk()` | PRN, IODE, ΔX, zeros for others | ⚠️ PARTIAL | SSRZ only encodes radial; missing velocity and all clock components |
| 1061 | URA | `decode_ssr5(sys=SYS_GPS)` | PRN, URA (6-bit) | `ura` | `encode_gps_ura()` | PRN, ura value | ✓ MATCH | Both encode URA indicator |
| 1062 | HR Clock | `decode_ssr6(sys=SYS_GPS)` | PRN, hrclk (22-bit, 0.0001m scale) | `hrclk` | `encode_gps_hr_clock()` | PRN, clk_hr (29-bit, 0.0001m scale) | ⚠️ PARTIAL | Bit widths differ (22 vs 29 bits); scaling differs |

### GLONASS Messages (MT1063-1068)

| MT | Type | RTKLIB Decoder | Parameters Extracted | ssr_t Fields | SSRZ Encoder | Encoded Parameters | Match | Notes |
|---|---|---|---|---|---|---|---|---|
| 1063 | Orbit | `decode_ssr1(sys=SYS_GLO)` | PRN (5-bit for GLO), IODE, ΔX/Y/Z, dΔX/Y/Z | `deph[3]`, `ddeph[3]`, `iode` | `encode_glonass_orbit()` | PRN, IODE (8-bit, not tb), ΔX only | ⚠️ PARTIAL | RTKLIB: 5-bit PRN; SSRZ: 6-bit. SSRZ missing velocity |
| 1064 | Clock | `decode_ssr2(sys=SYS_GLO)` | PRN, dC0, dC1, dC2 | `dclk[3]` | `encode_glonass_clock()` | PRN, dC0, dC1=0, dC2=0 | ❌ MISSING | SSRZ missing clock drift and acceleration |
| 1065 | Code Bias | `decode_ssr3(sys=SYS_GLO)` | PRN, signal modes, code biases | `cbias[MAXCODE]` | `encode_glonass_code_bias()` | (stub) | ❌ MISSING | Not implemented in SSRZ |
| 1066 | Orbit+Clock | `decode_ssr4(sys=SYS_GLO)` | PRN, IODE, ΔX/Y/Z, dΔX/Y/Z, dC0/C1/C2 | All orbit/clock fields | `encode_glonass_obt_clk()` | PRN, IODE, ΔX, dC0 | ⚠️ PARTIAL | Missing velocity and clock drift/acceleration |
| 1067 | URA | `decode_ssr5(sys=SYS_GLO)` | PRN, URA | `ura` | `encode_glonass_ura()` | (stub) | ❌ MISSING | Not implemented in SSRZ |
| 1068 | HR Clock | `decode_ssr6(sys=SYS_GLO)` | PRN, hrclk | `hrclk` | `encode_glonass_hr_clock()` | (stub) | ❌ MISSING | Not implemented in SSRZ |

### Galileo Messages (MT1240-1245)

| MT | Type | RTKLIB Decoder | Parameters Extracted | ssr_t Fields | SSRZ Encoder | Encoded Parameters | Match | Notes |
|---|---|---|---|---|---|---|---|---|
| 1240 | Orbit | `decode_ssr1(sys=SYS_GAL)` | PRN (6-bit), IODE (10-bit, not 8), ΔX/Y/Z, dΔX/Y/Z, IODCRC (24-bit) | `deph[3]`, `ddeph[3]`, `iode`, `iodcrc` | `encode_galileo_orbit()` | PRN, IODE (8-bit), ΔX, zeros | ❌ MISMATCH | IODE width mismatch (10 vs 8 bits); SSRZ missing velocity; no IODCRC |
| 1241 | Clock | `decode_ssr2(sys=SYS_GAL)` | PRN, dC0 (22-bit), dC1 (21-bit), dC2 (27-bit) | `dclk[3]` | `encode_galileo_clock()` | PRN, dC0 (22-bit), dC1 (21-bit) | ⚠️ PARTIAL | SSRZ missing dC2; slight scaling differences |
| 1242 | Code Bias | `decode_ssr3(sys=SYS_GAL)` | PRN, per-signal code biases (14-bit) | `cbias[MAXCODE]` | `encode_galileo_code_bias()` | PRN, cbias (11-bit stub) | ⚠️ PARTIAL | Bit width mismatch (14 vs 11); limited implementation |
| 1243 | Orbit+Clock | `decode_ssr4(sys=SYS_GAL)` | PRN, IODE, orbit (3D), clock (3-component) | All orbit/clock | `encode_galileo_obt_clk()` | PRN, IODE, ΔX, dC0 | ❌ MISMATCH | IODE width, missing velocity and dC1/dC2 |
| 1244 | URA | `decode_ssr5(sys=SYS_GAL)` | PRN, URA | `ura` | `encode_galileo_ura()` | PRN, ura | ✓ MATCH | Consistent |
| 1245 | HR Clock | `decode_ssr6(sys=SYS_GAL)` | PRN, hrclk (22-bit) | `hrclk` | (stub) | Not implemented | ❌ MISSING | |

### BeiDou Messages (MT1258-1263)

| MT | Type | RTKLIB Decoder | Parameters Extracted | ssr_t Fields | SSRZ Encoder | Encoded Parameters | Match | Notes |
|---|---|---|---|---|---|---|---|---|
| 1258 | Orbit | `decode_ssr1(sys=SYS_CMP)` | PRN (6-bit+offset), IODE (10-bit), IODCRC (24-bit), ΔX/Y/Z, dΔX/Y/Z | `deph[3]`, `ddeph[3]`, `iodcrc` | `encode_bds_orbit()` | PRN, IODE (8-bit), ΔX | ❌ MISMATCH | IODE width (10 vs 8); SSRZ missing velocity and IODCRC |
| 1259 | Clock | `decode_ssr2(sys=SYS_CMP)` | PRN, dC0, dC1, dC2 | `dclk[3]` | `encode_bds_clock()` | PRN, dC0, dC1=0, dC2=0 | ⚠️ PARTIAL | Missing clock drift and acceleration |
| 1260 | Code Bias | `decode_ssr3(sys=SYS_CMP)` | PRN, signal modes, code biases | `cbias[MAXCODE]` | `encode_bds_code_bias()` | PRN, cbias (11-bit) | ⚠️ PARTIAL | Bit width mismatch (14 vs 11) |
| 1261 | Orbit+Clock | `decode_ssr4(sys=SYS_CMP)` | PRN, IODE, IODCRC, orbit, clock | All orbit/clock/IODCRC | `encode_bds_obt_clk()` | PRN, IODE, ΔX, dC0 | ❌ MISMATCH | IODE width; missing velocity; no IODCRC |
| 1262 | URA | `decode_ssr5(sys=SYS_CMP)` | PRN, URA | `ura` | `encode_bds_ura()` | PRN, ura | ✓ MATCH | Consistent |
| 1263 | HR Clock | `decode_ssr6(sys=SYS_CMP)` | PRN, hrclk | `hrclk` | `encode_bds_hr_clock()` | PRN, clk_hr (21-bit) | ⚠️ PARTIAL | Bit width differs (22 vs 21) |

### Phase Bias Messages

| MT | Type | RTKLIB Decoder | Parameters Extracted | ssr_t Fields | SSRZ Encoder | Encoded Parameters | Match | Notes |
|---|---|---|---|---|---|---|---|---|
| 2065 | GPS Phase Bias | `decode_ssr7(sys=SYS_GPS)` | PRN, yaw angle, yaw rate, per-signal phase bias (20-bit), integer-indicator, WL indicator, discontinuity counter, std-dev (17-bit RTCM only) | `pbias[MAXCODE]`, `stdpb[MAXCODE]`, `yaw_ang`, `yaw_rate` | `encode_gps_phase_bias()` | PRN, pbias (11-bit) | ❌ MISMATCH | SSRZ missing yaw, integer/WL indicators, std-dev; bit width 20→11 |
| 2066 | GLONASS Phase Bias | `decode_ssr7(sys=SYS_GLO)` | Same as GPS phase bias | `pbias[]`, `stdpb[]`, `yaw_ang`, `yaw_rate` | Not defined explicitly | (Similar stub) | ❌ MISSING | Not properly implemented |
| 2067 | Galileo Phase Bias | `decode_ssr7(sys=SYS_GAL)` | Same as GPS phase bias | Same | `encode_galileo_phase_bias()` | PRN, pbias (11-bit, stub) | ❌ MISMATCH | Similar issues; missing yaw and metadata |
| 2068 | BeiDou Phase Bias | `decode_ssr7(sys=SYS_CMP)` | Same | Same | `encode_bds_phase_bias()` | PRN, pbias (11-bit) | ❌ MISMATCH | Same pattern of missing fields |

### Atmospheric/Derived Messages

| MT | Type | RTKLIB Decoder | Parameters Extracted | ssr_t Fields | SSRZ Encoder | Encoded Parameters | Match | Notes |
|---|---|---|---|---|---|---|---|---|
| 1268 | Tropospheric (Multi-GNSS) | Not directly in `decode_ssr*()` chain; handled separately if at all | N/A (stub or not implemented) | N/A | `encode_gps_tropo()`, `encode_glonass_tropo()`, etc. | PRN, tropo value (16-bit, 0.004m scale) | ❌ MISSING | RTKLIB does not decode MT1268 in standard SSR chain; SSRZ has stubs |

---

## Part 2: Detailed Decoder Analysis

### Message Routing (rtcm3.c)

```c
// GPS (MT1057-1062)
case 1057: ret=decode_ssr1(rtcm,SYS_GPS,0); break;
case 1058: ret=decode_ssr2(rtcm,SYS_GPS,0); break;
case 1059: ret=decode_ssr3(rtcm,SYS_GPS,0); break;
case 1060: ret=decode_ssr4(rtcm,SYS_GPS,0); break;
case 1061: ret=decode_ssr5(rtcm,SYS_GPS,0); break;
case 1062: ret=decode_ssr6(rtcm,SYS_GPS,0); break;

// GLONASS (MT1063-1068)
case 1063: ret=decode_ssr1(rtcm,SYS_GLO,0); break;
case 1064: ret=decode_ssr2(rtcm,SYS_GLO,0); break;
// ... etc

// Galileo (MT1240-1245) marked as "draft"
case 1240: ret=decode_ssr1(rtcm,SYS_GAL,0); break; /* draft */
case 1241: ret=decode_ssr2(rtcm,SYS_GAL,0); break; /* draft */
// ... etc

// BeiDou (MT1258-1263) marked as "draft"
case 1258: ret=decode_ssr1(rtcm,SYS_CMP,0); break; /* draft */
case 1259: ret=decode_ssr2(rtcm,SYS_CMP,0); break; /* draft */
// ... etc
```

### Key Parameters by Decoder Function

#### `decode_ssr1()` - Orbit Corrections (Lines 1560-1615)
- **Header:** Epoch time, update interval, sync indicator, IOD SSR, provider ID, solution ID
- **Per-satellite:**
  - PRN (6 bits for GPS/GAL/CMP; 5 bits for GLO; 4 bits for QZS)
  - IODE (8-10 bits depending on constellation)
  - IODCRC (0 or 24 bits for CMP/SBS)
  - ΔX/ΔY/ΔZ: 22/20/20 bits → (1E-4, 4E-4, 4E-4) m scale
  - dΔX/dΔY/dΔZ: 21/19/19 bits → (1E-6, 4E-6, 4E-6) m/s scale
- **Storage:** `rtcm->ssr[sat-1].deph[3]`, `ddeph[3]`, `iode`, `iodcrc`, `refd`

#### `decode_ssr2()` - Clock Corrections (Lines 1616-1662)
- **Header:** Epoch time, update interval, sync, IOD SSR
- **Per-satellite:**
  - PRN (constellation-specific)
  - dC0 (clock bias): 22 bits → 1E-4 m scale
  - dC1 (clock drift): 21 bits → 1E-6 m/s scale
  - dC2 (clock acceleration): 27 bits → 2E-8 m/s² scale
- **Storage:** `rtcm->ssr[sat-1].dclk[3]` for {c0, c1, c2}

#### `decode_ssr3()` - Code Biases (Lines 1663-1719)
- **Header:** Epoch time, update interval, sync, IOD
- **Per-satellite:**
  - PRN
  - Number of biases (5 bits, typically 0-31)
  - Per-bias:
    - Signal mode (5 bits): Index into constellation-specific signal table
    - Code bias (14 bits) → 0.01 m scale
- **Storage:** `rtcm->ssr[sat-1].cbias[MAXCODE]` indexed by signal code

#### `decode_ssr4()` - Combined Orbit+Clock (Lines 1720-1780)
- Combines SSR1 and SSR2 data in one message
- Sends to same fields: `deph[]`, `ddeph[]`, `dclk[]`

#### `decode_ssr5()` - URA (Lines 1781-1822)
- **Per-satellite:**
  - PRN
  - URA (6 bits)
- **Storage:** `rtcm->ssr[sat-1].ura`

#### `decode_ssr6()` - High-Rate Clock (Lines 1823-1851)
- **Per-satellite:**
  - PRN
  - hrclk (22 bits) → 1E-4 m scale
- **Storage:** `rtcm->ssr[sat-1].hrclk`

#### `decode_ssr7()` - Phase Biases (Lines 1903-1968)
- **Header:** Epoch time, update interval, sync, IOD, dispersive bias indicator, MW consistency
- **Per-satellite:**
  - PRN
  - Yaw angle (9 bits) → divide by 256, multiply by 180
  - Yaw rate (8 bits signed) → divide by 8192, multiply by 180 (deg/s)
  - Number of biases (5 bits)
  - Per-bias:
    - Signal mode (5 bits)
    - Integer-indicator (1 bit)
    - WL integer-indicator (2 bits)
    - Discontinuity counter (4 bits)
    - Phase bias (20 bits signed) → 0.0001 m scale
    - Phase bias std-dev (17 bits RTCM only, IGS SSR has 0) → 0.0001 m scale
- **Storage:** `pbias[MAXCODE]`, `stdpb[MAXCODE]`, `yaw_ang`, `yaw_rate`

---

## Part 3: SSRZ Encoder Analysis

### Message Type Mapping in rtcm_encoder.py

```python
# GPS SSR (MT1057-1062)
MT_GPS_ORBIT = 1057           # decode_ssr1(SYS_GPS)
MT_GPS_CLOCK = 1058           # decode_ssr2(SYS_GPS)
MT_GPS_CODE_BIAS = 1059       # decode_ssr3(SYS_GPS)
MT_GPS_OBT_CLK = 1060         # decode_ssr4(SYS_GPS)
MT_GPS_URA = 1061             # decode_ssr5(SYS_GPS)
MT_GPS_HR_CLOCK = 1062        # decode_ssr6(SYS_GPS)

# GLONASS SSR (MT1063-1068)
MT_GLO_ORBIT = 1063
MT_GLO_CLOCK = 1064
MT_GLO_CODE_BIAS = 1065
MT_GLO_OBT_CLK = 1066
MT_GLO_URA = 1067
MT_GLO_HR_CLOCK = 1068

# Galileo SSR (MT1240-1245)
MT_GAL_ORBIT = 1240
MT_GAL_CLOCK = 1241
MT_GAL_CODE_BIAS = 1242
MT_GAL_OBT_CLK = 1243
MT_GAL_URA = 1244
MT_GAL_HR_CLOCK = 1245

# BeiDou SSR (MT1258-1263)
MT_BDS_ORBIT = 1258
MT_BDS_CLOCK = 1259
MT_BDS_CODE_BIAS = 1260
MT_BDS_OBT_CLK = 1261
MT_BDS_URA = 1262
MT_BDS_HR_CLOCK = 1263

# Phase Bias & Troposphere (non-standard, simplified encoding)
# MT11/12/14 for GPS/Galileo/BeiDou phase bias (custom, not RTCM standard)
# MT1268 for tropospheric corrections (draft)
```

### Encoder Implementation Summary

| Function | Message | Implemented | Parameters | Issues |
|---|---|---|---|---|
| `encode_gps_orbit()` | MT1057 | ✓ Partial | Epoch, update interval, PRN, IODE, ΔX (radial only, zeros for along/cross), zero velocity | Missing along-track, cross-track, and velocity components |
| `encode_gps_clock()` | MT1058 | ✓ Partial | Epoch, PRN, dC0, dC1 (from clk_hr field), dC2=0 | Missing dC2 encoding |
| `encode_gps_code_bias()` | MT1059 | ✗ Stub | Epoch, PRN, nbias=0 | Not functional |
| `encode_gps_obt_clk()` | MT1060 | ✓ Partial | Epoch, PRN, IODE, ΔX, zero velocity, dC0 | Missing velocity and dC1/dC2 |
| `encode_gps_ura()` | MT1061 | ✓ Full | Epoch, PRN, URA value | Complete |
| `encode_gps_hr_clock()` | MT1062 | ✓ Full | Epoch, PRN, hrclk (29-bit, differs from RTKLIB's 22-bit) | Bit width mismatch |
| `encode_glonass_orbit()` | MT1063 | ✓ Partial | Similar to GPS but 6-bit PRN, GLONASS-specific time | Missing velocity components |
| `encode_glonass_clock()` | MT1064 | ✓ Partial | Similar to GPS orbit issues | Missing dC1/dC2 |
| `encode_glonass_code_bias()` | MT1065 | ✗ Stub | Not implemented | |
| `encode_glonass_obt_clk()` | MT1066 | ✓ Partial | Combined but incomplete | Missing velocity, clock derivatives |
| `encode_glonass_ura()` | MT1067 | ✗ Stub | Not implemented | |
| `encode_glonass_hr_clock()` | MT1068 | ✗ Stub | Not implemented | |
| `encode_galileo_orbit()` | MT1240 | ✓ Partial | Epoch, PRN, IODE (8-bit, should be 10), ΔX, zeros | Missing velocity; IODE width mismatch |
| `encode_galileo_clock()` | MT1241 | ✓ Partial | Epoch, PRN, dC0, dC1 (scaling differs) | Missing dC2; scaling inconsistency |
| `encode_galileo_code_bias()` | MT1242 | ⚠ Partial | Epoch, PRN, cbias (11-bit vs RTKLIB's 14-bit) | Reduced precision; incomplete |
| `encode_galileo_obt_clk()` | MT1243 | ⚠ Partial | Similar to GPS obt_clk | IODE width; missing components |
| `encode_galileo_ura()` | MT1244 | ✓ Full | Epoch, PRN, URA | Complete |
| `encode_galileo_phase_bias()` | 2067/custom | ⚠ Stub | Epoch, PRN, pbias (11-bit only) | Missing yaw, integer indicators, std-dev |
| `encode_bds_*` | MT1258-1263 | ⚠ Partial | Similar pattern to Galileo | Multiple mismatches with RTKLIB |
| `encode_bds_phase_bias()` | custom | ⚠ Stub | Epoch, PRN, pbias (simplified) | Severely reduced functionality |
| `encode_gps_tropo()` | MT1268 | ⚠ Stub | Epoch, PRN, tropo value (16-bit) | Not in standard RTKLIB SSR chain |

---

## Summary of Discrepancies

### Critical Issues

1. **Orbit Component Encoding (MT1057, 1063, 1240, 1258)**
   - RTKLIB decodes: ΔX (radial), ΔY (along-track), ΔZ (cross-track)
   - SSRZ encodes: Only ΔX; ΔY and ΔZ hardcoded to zero
   - **Impact:** Loss of 66% of orbit correction information

2. **Clock Velocity Terms (MT1058, 1064, 1241, 1259)**
   - RTKLIB decodes: dC0, dC1 (drift), dC2 (acceleration)
   - SSRZ encodes: Only dC0; dC1/dC2 missing or hardcoded to zero
   - **Impact:** Loss of high-order clock models

3. **IODE Width Mismatch (Galileo/BeiDou)**
   - RTKLIB decodes: 10-bit IODE for GAL/CMP in MT1240/1258
   - SSRZ encodes: 8-bit IODE for all constellations
   - **Impact:** Reduced issue-of-data tracking capability

4. **Phase Bias Encoding (MT2065-2068)**
   - RTKLIB decodes: Phase bias (20-bit), std-dev (17-bit), yaw angle, yaw rate, integer/WL indicators, discontinuity counter
   - SSRZ encodes: Phase bias only (11-bit), all metadata missing
   - **Impact:** 90% loss of phase bias metadata; yaw angle not transmitted

5. **Code Bias Precision (MT1059, 1242, 1260)**
   - RTKLIB decodes: 14-bit code bias per signal
   - SSRZ encodes: Hardcoded to 0 or 11-bit reduced precision
   - **Impact:** Code bias corrections not transmitted; precision reduced where attempted

### Partial Mismatches

6. **High-Rate Clock Bit Width (MT1062)**
   - RTKLIB: 22 bits @ 1E-4 m scale → ±838 mm
   - SSRZ: 29 bits @ 0.0001 m scale → ±26.8 m
   - **Impact:** Different dynamic range; precision adequate but range mismatched

7. **Clock Bias Scaling (MT1241)**
   - RTKLIB: 22 bits @ 1E-4 m scale
   - SSRZ: 22 bits @ 0.0001 m scale (same but with different documentation)
   - **Impact:** Neutral; scaling is correct but documented inconsistently

8. **Missing Implementations**
   - SSRZ stubs (not functional): MT1059, 1065, 1067, 1068, MT1245, 1268
   - RTKLIB coverage: All standard SSR 1-7 fully decoded
   - **Impact:** Incomplete GNSS constellation support

### Metadata Loss

9. **Constellation-Specific Fields**
   - RTKLIB stores: `iodcrc` (24-bit for CMP/SBS), `refd` (reference datum)
   - SSRZ encodes: Neither field; missing reference datum indicator
   - **Impact:** Regional/global CRS ambiguity; BeiDou IOD tracking loss

10. **Update Interval and Provider ID**
    - RTKLIB decodes: Provider ID (16-bit), solution ID (4-bit), full UDI table
    - SSRZ encodes: Only basic update interval
    - **Impact:** Service provider information not transmitted

---

## Bit-Level Parameter Encoding Differences

### GPS Orbit Radial Component (MT1057)
```
RTKLIB decode_ssr1:
  ΔX: bits [0:22], scale 1E-4 m  → range ±838 mm, res ~0.1 mm

SSRZ encode_gps_orbit:
  ΔX: bits [0:22], scale 0.001 m → range ±838 mm, res ~1 μm
  
Discrepancy: Scale factor documented as 0.001 m vs 1E-4 m (10x difference)
```

### GPS Clock (MT1058)
```
RTKLIB decode_ssr2:
  dC0: bits [0:22], scale 1E-4 m    → ±838 mm
  dC1: bits [22:43], scale 1E-6 m/s → ±4.1 mm/s
  dC2: bits [43:70], scale 2E-8 m/s² → ±5.4 μm/s²

SSRZ encode_gps_clock:
  dC0: bits [0:22], scale 0.001 m   (scale mismatch: 1E-4 vs 0.001)
  dC1: bits [22:43], scale 0.00001 m/s (scale mismatch: 1E-6 vs 0.00001)
  dC2: ENCODED AS ZERO (not extracted from input)
```

### Galileo IODE (MT1240)
```
RTKLIB decode_ssr1 (SYS_GAL):
  IODE: bits [PRN_WIDTH:PRN_WIDTH+10] = 10 bits
  
SSRZ encode_galileo_orbit:
  IODE: bits [6:14] = 8 bits
  
Impact: Loss of 2 bits → 4x finer granularity not preserved
```

---

## Recommendations for Standardization

### Priority 1: Critical Fixes
1. **Implement full 3D orbit encoding** in SSRZ for all constellations
   - Extract ΔY, ΔZ from input data structures
   - Encode with correct bit widths per RTCM spec

2. **Complete clock model encoding** for all constellations
   - Encode dC0, dC1, dC2 with correct scaling
   - Match RTKLIB bit widths exactly

3. **Fix constellation-specific IODE widths**
   - Galileo: 10-bit IODE (not 8-bit)
   - BeiDou: 10-bit IODE + 24-bit IODCRC (not 8-bit)

### Priority 2: Feature Completeness
4. **Implement code bias encoding** (MT1059, 1065, 1242, 1260)
   - Support per-signal code bias encoding
   - Match RTKLIB precision (14-bit)

5. **Implement phase bias encoding** with full metadata
   - Encode yaw angle and yaw rate
   - Add integer-indicator, WL integer-indicator, discontinuity counter
   - Preserve phase bias std-dev for RTCM SSR (17-bit)

6. **Add missing constellation support**
   - Implement MT1067, 1068, 1245 (URA and HR Clock for GLO/GAL)
   - Complete BeiDou/QZSS encoders

### Priority 3: Metadata Standardization
7. **Preserve constellation-specific fields**
   - Store and transmit `iodcrc` for BeiDou/SBAS
   - Maintain `refd` (reference datum indicator)
   - Include provider ID and solution ID

8. **Standardize phase bias message types**
   - Currently using MT11/12/14 (non-standard)
   - Consider IGS SSR subtype protocol or define clear mapping

9. **Add MT1268 tropospheric support**
   - Currently stub implementation
   - Define proper encoding/decoding in RTKLIB context

---

## Validation Checklist

- [ ] RTKLIB decoder successfully decodes all 24 message types
- [ ] SSRZ encoder produces valid RTCM frames (CRC correct, bit layout valid)
- [ ] Round-trip test: Decode RTKLIB → Extract fields → Encode SSRZ → Decode SSRZ → Compare
- [ ] Bit-by-bit comparison for each field validates precision preservation
- [ ] Constellation-specific parameter widths verified against RTCM 10403.2 spec
- [ ] Phase bias metadata (yaw, integer flags) round-trips correctly
- [ ] High-rate clock message range/precision matches specification
- [ ] Code bias per-signal encoding fully functional
- [ ] IODE width consistency across all constellations

---

## References

- **RTKLIB Source:** [rtcm3.c](src/rtcm3.c) lines 1482-1968 (SSR decoders)
- **RTKLIB Header:** [rtklib.h](src/rtklib.h) lines 874-883 (`ssr_t` structure)
- **SSRZ Encoder:** [rtcm_encoder.py](src/rtcm_encoder.py) lines 1-1286
- **RTCM Standards:**
  - RTCM 10403.2: SSR message definitions (MT1057-1068)
  - RTCM 10403.3: Extended SSR for Galileo, QZSS, BeiDou
  - IGS SSR Format v1.00: Phase bias and atmospheric corrections

