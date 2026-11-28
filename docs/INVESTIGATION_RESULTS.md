# Multi-GNSS RTCM3 SSR Stream Investigation

**Date**: January 17, 2026  
**System**: SSRZ Python Demonstrator + NTRIP Server  
**Current Stream**: `ntrip://ZSS-SSRZ-BRST-DE@caster.gepos.sapos.de:2101`

---

## A) REMOTE NTRIP STREAM DATA AVAILABILITY

### Data Available in Test Files

Based on local test data analysis (`test_data/SSRZ_demo/`):

#### ✅ **Available - Confirmed Present**
- **STEC (Slant Total Electron Content)**: 
  - Columns in `FRA1060i_ssi.csv`: "STEC total(m)", "STEC total(TECU)"
  - Per-satellite ionospheric delay data
  - Could encode as MT1264-1267 (ionospheric grid corrections)

- **Tropospheric Delays**:
  - Column: "tropo(m)" - Per-satellite slant tropospheric delay
  - Column: "GT(m)" - Zenith Global (model) tropospheric delay  
  - Column: "RT(m)" - Zenith Regional tropospheric delay
  - Could encode as MT1268-1269 (tropospheric slant range)

#### ⚠️ **Partially Available**
- **Grid Ionospheric Data (GVI)**: 
  - Files exist: `FRA1060i_gvi.txt`, `HYPOS_SSRZ_nord260525-18-19_gvi.txt`
  - **Status**: Currently EMPTY (no grid point data)
  - Would be needed for proper MT1264-1267 implementation

---

## B) RECEIVER COORDINATES

### Configuration in main.py

**File**: [main.py](src/main.py#L313-L315)

```python
LAT    =  52.5    # degrees (ellipsoidal latitude)
LON    =   9.5    # degrees (ellipsoidal longitude)  
HEIGHT = 100.0    # meters (ellipsoidal height)
```

**Location**: Strasbourg, France region  
**Status**: ✅ Fixed coordinates available for all calculations

---

## C) RTKLIB SSR/ATMOSPHERIC MESSAGE SUPPORT

### Analysis of RTKLIB Codebase

**File**: [dab-cmdline/example-sj-1/support/RTKLIB/src/rtcm3.c](dab-cmdline/example-sj-1/support/RTKLIB/src/rtcm3.c)

### ✅ FULLY SUPPORTED MESSAGE TYPES

#### **GPS SSR (MT1057-1062)** - decode_ssr1 to decode_ssr6
```c
/* decode SSR 1: orbit corrections */
/* decode SSR 2: clock corrections */
/* decode SSR 3: satellite code biases */
/* decode SSR 4: combined orbit and clock corrections */
/* decode SSR 5: URA */
/* decode SSR 6: high rate clock correction */
```

#### **GLONASS SSR (MT1063-1068)** - Same structure as GPS

#### **Galileo SSR (MT1240-1245)** - Same structure as GPS

#### **BeiDou SSR (MT1258-1263)** - Same structure as GPS

#### **Phase Bias (MT11, MT12, MT14)** - decode_ssr7
```c
/* decode SSR 7: phase bias */
```

### ❌ NOT SUPPORTED MESSAGE TYPES

#### **Ionospheric Corrections (MT1264-1267)**
- No `decode_ssr_iono()` or similar function found
- Not mentioned anywhere in RTKLIB codebase

#### **Tropospheric Corrections (MT1268-1269)**  
- No `decode_ssr_tropo()` or similar function found
- Not mentioned anywhere in RTKLIB codebase

#### **Note on Future Support**
- [postpos.c line 32](dab-cmdline/example-sj-1/support/RTKLIB/src/postpos.c#L32): 
  - Comment: *"add function to read stec and troposphere file"*
  - Suggests these were considered but never implemented

---

## D) CURRENT SYSTEM STATUS

### What's Already Working ✅

Running [ntrip_message_monitor.py](src/ntrip_message_monitor.py):

```
Total messages received: 974
Elapsed time: 84.2s
Message rate: 11.57 msg/s

RX DATA AVAILABILITY:
RX: ORBIT✓ CLOCK✓ CB✓ URA✓ HRCLOCK✓ PBIAS✓ STEC✗ TROPO✗
```

**Currently streaming to RTKLIB clients**:
- ✅ GPS SSR (MT1057-1062): Orbit, Clock, Code Bias, Combined, URA, HR-Clock
- ✅ GLONASS SSR (MT1063-1068): Same 6 types
- ✅ Galileo SSR (MT1240-1245): Same 6 types
- ✅ BeiDou SSR (MT1258-1263): Same 6 types
- ✅ Phase Bias (MT11, MT12, MT14): All 3 types

**Not streaming (RTKLIB can't use)**:
- ❌ STEC/Ionospheric (MT1264-1267): Not decodable by RTKLIB
- ❌ Tropospheric (MT1268-1269): Not decodable by RTKLIB

---

## RECOMMENDATIONS

### Option A: Do NOT Implement (Recommended) ✅
**Rationale**: 
- RTKLIB doesn't support MT1268/1269
- No benefit to encoding messages that won't be decoded
- Current implementation is optimal for RTKLIB compatibility
- 27 message types (SSR + Phase Bias) already provide excellent accuracy

**Action**: Keep current system as-is. All supported corrections are streaming.

---

### Option B: Implement Anyway (Future-Proofing)
**Rationale**: 
- Prepare for future RTKLIB versions that might add support
- Comprehensive coverage of available data
- Will require ~500 lines of encoder code per message type

**Cost**: ~30-40 minutes of development for MT1268/1269 encoders

---

### Option C: Hybrid (Document & Prepare)
**Rationale**: 
- Document that STEC/Tropo data exists in decoder
- Keep encoder architecture ready for future expansion
- Add TODO comments for when RTKLIB adds support

**Action**: No immediate changes, but note in code comments.

---

## DATA FLOW SUMMARY

```
SSRZ Stream (Geo++ SSRZ Format)
    ↓
SSRZ Decoder (do_ssrz_demo.py)
    ├─→ OSR Object with:
    │   ├─ SSR Corrections (orbit, clock, code bias)
    │   ├─ Phase Bias Corrections  
    │   ├─ STEC Data (per-satellite)
    │   └─ Tropospheric Data (per-satellite)
    │
    └─→ RTCM Encoder (rtcm_encoder.py)
        ├─→ MT1057-1062 (GPS SSR) → ✅ RTKLIB
        ├─→ MT1063-1068 (GLONASS SSR) → ✅ RTKLIB
        ├─→ MT1240-1245 (Galileo SSR) → ✅ RTKLIB
        ├─→ MT1258-1263 (BeiDou SSR) → ✅ RTKLIB
        ├─→ MT11/12/14 (Phase Bias) → ✅ RTKLIB
        ├─→ MT1264-1267 (Ionospheric) → ❌ RTKLIB [NOT IMPL]
        └─→ MT1268-1269 (Tropospheric) → ❌ RTKLIB [NOT IMPL]
            ↓
        NTRIP Server on localhost:2102
            ↓
        RTKLIB Clients (RTKBase, etc)
        - Processes all MT1057-1062, MT1063-1068, MT1240-1245, MT1258-1263
        - Processes MT11, MT12, MT14
        - Ignores MT1264-1267, MT1268-1269 (unknown to decoder)
```

---

## ENHANCEMENT: Monitor with RX Flags

Modified [ntrip_message_monitor.py](src/ntrip_message_monitor.py) to display data availability:

```
RX DATA AVAILABILITY
----------------------------------------------------------------------
RX: ORBIT✓ CLOCK✓ CB✓ URA✓ HRCLOCK✓ PBIAS✓ STEC✗ TROPO✗

Legend:
  ORBIT = Orbit corrections present
  CLOCK = Clock corrections present
  CB = Code Bias corrections present
  URA = User Range Accuracy indicators present
  HRCLOCK = High-Rate Clock corrections present
  PBIAS = Phase Bias corrections present
  STEC = Slant TEC (ionospheric) available [NOT used by RTKLIB]
  TROPO = Tropospheric slant range available [NOT used by RTKLIB]
```

This makes it immediately clear what data is being streamed and what RTKLIB will actually use.

---

## CONCLUSION

**Current Status**: ✅ **OPTIMAL**

The system is streaming the **maximum set of corrections that RTKLIB can process**:
- Multi-constellation SSR corrections (GPS, GLONASS, Galileo, BeiDou)
- Phase bias corrections
- All quality indicators (URA, HR-clock)

Further development on MT1268/1269 would be **premature optimization** without RTKLIB decoder support.

**Recommendation**: Continue with current multi-GNSS system. Monitor shows what's available. Document findings for future reference when RTKLIB adds atmospheric decoder support.
