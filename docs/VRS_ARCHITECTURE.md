# VRS Observation Synthesis Architecture
## Ephemeris, Corrections, and Satellite Coordinate Computation

---

## 1. System Overview

The Virtual Reference Station (VRS) system synthesizes RTCM observations from two independent NTRIP streams:

| Stream | Source | Purpose | Update Interval |
|--------|--------|---------|-----------------|
| **ZSS-EPH-DE** | GEPOS/SAPOS | Broadcast ephemerides (GPS, GLONASS, Galileo) | ~hourly |
| **ZSS-SSRZ-BRST-DE** | GEPOS/SAPOS | SSR orbit/clock corrections (State Space Representation) | ~5-10 seconds |

The system must:
1. **Cache ephemerides** from the ZSS-EPH-DE NTRIP stream
2. **Decode SSRZ corrections** from the ZSS-SSRZ-BRST-DE NTRIP stream
3. **Match corrections to ephemerides** by GPS time and satellite identity
4. **Compute satellite coordinates** at VRS position using corrected ephemerides
5. **Synthesize RTCM observations** (pseudorange, phase) for RTK processing

---

## 2. Sat2Orb Module Reference Architecture

### Figure: Sat2Orb Module Flowchart (Reference)

The flowchart from the GLAB documentation shows the reference satellite coordinate computation approach:

```
Pre-Process Output → Ephemerides file
   ↓
Read New Satellite
   ↓
Is end of file? → No → Is message of interest?
                        ↓
                        Emission time estimate:
                        L_emission = L_reception - Rho/c
                        ↓
                        Search valid ephemerides:
                        Latest Transmission Time where
                        time > Transmission Time
                        ↓
                        Compute Emission time in GPS time scale
                        Compute Satellite Clock Offset
                        T_emission = L_emission - dt_sat
                        ↓
                        Sat2Orb Core
                        ↓
                        Xsat, Ysat, Zsat (satellite position)
                        ↓
                        Earth's Rotation correction
                        ↓
                        Print Measurements:
                        Satellite Pos, Vel, Clock
```

### Key Components:

1. **Ephemerides Management**: Latest valid ephemerides matching transmission time
2. **Iterative Time Computation**: Emission time estimated, then refined based on sat-receiver distance
3. **Satellite Clock Correction**: Accounts for clock bias, drift, and relativistic effects
4. **Position Computation**: Uses Kepler orbital mechanics from broadcast ephemeris
5. **Earth Rotation Correction**: Accounts for Earth rotation during signal travel time
6. **Output**: Satellite coordinates and velocities at measurement reception time

---

## 3. Our VRS Architecture vs Sat2Orb

### 3.1 Similarities

| Aspect | Sat2Orb | Our VRS |
|--------|---------|---------|
| **Input Data** | Broadcast ephemerides + measurements | Broadcast ephemerides + SSR corrections |
| **Time System** | GPS time (receiver/satellite time) | GPS time (with leap second offset) |
| **Satellite Position** | Kepler orbit computation | Kepler orbit + SSR orbit correction |
| **Clock Model** | Polynomial correction | Kepler + SSR clock correction |
| **Earth Rotation** | Applied during position computation | Applied to orbit corrections |
| **Update Rate** | Per measurement | ~100ms (configurable) |

### 3.2 Differences

| Aspect | Sat2Orb | Our VRS |
|--------|---------|---------|
| **Correction Source** | None (broadcast only) | SSR state space representation |
| **Accuracy Class** | Broadcast (~2m orbit) | Corrections (cm-level orbit) |
| **Constellation Support** | All modern GNSS | GPS, GLONASS, Galileo |
| **Output Format** | Satellite coordinates/velocities | RTCM observations (pseudorange, phase) |
| **Client Architecture** | Direct calculation | NTRIP broadcast to RTK receivers |

### 3.3 Key Differences in Our Approach

**Our system adds an additional processing layer:**

```
Broadcast Ephemerides + SSR Orbit/Clock Corrections
              ↓
      Sat2Orb-like Computation (Kepler + Corrections)
              ↓
      Synthesized RTCM Observations (PR, Phase)
              ↓
      NTRIP Server → RTK Clients (RTKLIB, etc.)
```

While Sat2Orb outputs **satellite coordinates**, we output **user observations** (pseudorange and phase measurements as if a receiver was at the VRS position).

---

## 4. Ephemeris Cache Management

### 4.1 Data Flow: Ephemeris Ingestion

```
ZSS-EPH-DE NTRIP Stream (RINEX 3.04 Nav File)
    ↓ (Downloaded/Streamed)
    ├─→ RINEX Parser (nav_rinex_reader.py)
    ├─→ Extract: GPS, GLONASS, Galileo ephemerides
    ├─→ Parse: Kepler orbital elements, clock polynomial, TGD
    ↓
Navigation Cache (NavCache class in main.py)
    ├─→ Organized by: {GNSS: {PRN: [eph_1, eph_2, ...]}}
    ├─→ Each entry: (GPS_week, GPS_SOW, orbital_params, clock_params)
    ↓
Available for: Sat2Orb computation when needed
```

### 4.2 Ephemeris Cache Structure

**In memory:**
```python
nav_cache = {
    'GPS': {
        'G01': [eph_epoch_1, eph_epoch_2, ...],
        'G02': [eph_epoch_1, eph_epoch_2, ...],
        ...
    },
    'GLONASS': {
        'R01': [eph_epoch_1, eph_epoch_2, ...],
        'R02': [eph_epoch_1, eph_epoch_2, ...],
        ...
    },
    'GALILEO': {
        'E01': [eph_epoch_1, eph_epoch_2, ...],
        ...
    }
}
```

**Key Properties:**
- **Broadcast Update**: Ephemerides typically updated every 4 hours (2-hour validity window)
- **Redundancy**: Multiple ephemeris epochs per satellite maintained (for interpolation safety)
- **Selection**: Latest ephemeris with TOE (Time of Ephemeris) ≤ current_time is selected
- **Lifespan**: Typically 4-6 hours validity

### 4.3 Handling Updated Ephemeris Data

**Scenario A: New ephemeris received from ZSS-EPH-DE stream**

```
1. Detect New Ephemeris (new TOE, same PRN)
   ├─→ Parse RINEX navigation message
   ├─→ Check: Is this newer than cached version?
   │   (Compare: Week, SOW, TOE)
   
2. Cache Update Decision
   ├─→ If (new_toe > cached_toe) OR (cache_empty):
   │   ├─→ Append to nav_cache['GPS|GLONASS|GALILEO'][PRN]
   │   ├─→ Maintain max 3-4 recent ephemerides per satellite
   │   └─→ Discard oldest entries beyond max
   └─→ Else: Skip (older ephemeris rejected)

3. Invalidation (Optional, not currently implemented)
   ├─→ Could invalidate predictions if new eph significantly differs
   └─→ Example: If orbit prediction error > 1m, trigger re-computation

4. Logging
   └─→ Log: "Updated GPS G05 ephemeris (TOE=2026-01-21 12:00:00)"
```

**Code Location:** [nav_rinex_reader.py](../src/nav_rinex_reader.py) - ephemeris parser

---

## 5. SSR Correction Data Processing

### 5.1 Data Flow: SSRZ Correction Ingestion

```
ZSS-SSRZ-BRST-DE NTRIP Stream (SSRZ binary frames)
    ↓ (Streamed at ~5-10 sec intervals)
    ├─→ SSRZ Frame Decoder (ssrz_decoder.py)
    ├─→ Extract Message Type (e.g., RT, GVI, SSI)
    ├─→ Decode Fields (ssrz_fields.py)
    ├─→ Build Blocks: Orbit, Clock, Bias, etc.
    ↓
SSR Correction Cache (observation cache in vrs_observations.py)
    ├─→ Organized by: {GPS_time: {satellite: {corrections}}}
    ├─→ Each entry: (dX, dY, dZ, dClk, dA, dB_TGD, signal_bias)
    ↓
Satellite Coordinate Computation (Kepler + SSR)
```

### 5.2 SSR Correction Structure

**From SSRZ decoding:**
```python
ssrz_corrections = {
    'GPS': {
        'G01': {
            'orbit': {'dX': 0.234, 'dY': -0.145, 'dZ': 0.089},  # meters
            'clock': 0.00234,  # seconds
            'bias': {...}
        },
        ...
    },
    'GLONASS': {...},
    'GALILEO': {...}
}
```

**Key Properties:**
- **Validity Period**: 5-60 seconds (declared in SSR message)
- **IOD (Issue of Data)**: Links correction to specific ephemeris
- **Update Rate**: 5-10 seconds (typical for real-time corrections)
- **Lifespan**: Usually ~30-60 seconds after issue time

### 5.3 Handling Updated Correction Data

**Scenario B: New orbit/clock correction received from ZSS-SSRZ-BRST-DE**

```
1. Detect New Correction Epoch
   ├─→ Parse SSRZ message (type: RT for Real-Time)
   ├─→ Check: Is this newer than cached version?
   │   (Compare: GPS_time, IOD, SSRZ epoch counter)
   
2. Validation Check
   ├─→ Match IOD with cached ephemeris
   │   └─→ If no match: Log warning, use available ephemeris
   ├─→ Check time tag (should be close to current time)
   │   └─→ If age > 5 minutes: Mark stale, consider skip
   └─→ Validate orbit/clock correction magnitude
       └─→ If |dX| > 10m: Flag anomaly, log warning

3. Cache Update Decision
   ├─→ Create new epoch entry: {GPS_time: {corrections}}
   ├─→ Maintain rolling window: Keep last 3-5 epochs
   └─→ Discard entries older than 120 seconds

4. Interpolation/Prediction (for times between corrections)
   ├─→ Use latest correction if within validity period
   ├─→ Linear interpolation if two corrections available
   └─→ Mark as "stale" if outside validity period

5. Logging
   └─→ Log: "Updated GPS G05 orbit (dX=0.234m, dY=-0.145m, dZ=0.089m)"
       └─→ Also: Validity period, IOD, SSRZ epoch
```

**Code Location:** [do_ssrz_demo.py](../src/do_ssrz_demo.py) - main decoding loop

---

## 6. Ephemeris-Correction Matching

### 6.1 Temporal Matching

**Challenge:** Ephemerides come hourly, corrections every 5-10 seconds. How do we match them?

```
Time Axis:
    0h        1h              2h
    |---------|---------|---------|
    EPH_A     EPH_B     EPH_C
            COR_1 COR_2 COR_3 COR_4 COR_5 ...
    
For any measurement at time T:
    ├─→ Find latest EPH where TOE ≤ T
    ├─→ Find latest COR where issue_time ≤ T < issue_time + validity_period
    └─→ Use: Kepler(EPH) + Correction(COR)
```

### 6.2 IOD (Issue of Data) Matching

**Process:**

```
SSR Message Header:
    IOD (Issue of Data) = reference to specific ephemeris

Matching Logic:
    1. Extract IOD from SSR correction message
    2. Find cached ephemeris with matching IOD
    3. If exact match → use directly
    4. If no match → find latest ephemeris, use with warning
       └─→ Reason: Receiver might not have all ephemerides yet
```

**Note:** We currently do NOT validate IOD matching - it's on the TODO list for robustness.

### 6.3 Satellite Identity Matching

**Format Conversion:**

| SSRZ | RINEX | Internal |
|------|-------|----------|
| `G1` | `G01` | `'GPS'`, PRN=1 |
| `R5` | `R05` | `'GLONASS'`, PRN=5 |
| `E11` | `E11` | `'GALILEO'`, PRN=11 |

**Code:** [ssrz_decoder.py](../src/ssrz_decoder.py) - satellite ID parsing

---

## 7. Satellite Coordinate Computation

### 7.1 Process Flow

```
For each satellite at time T:

    1. Locate Ephemeris
       ├─→ Find PRN-specific ephemeris
       ├─→ Check: TOE ≤ T ≤ TOE + 14400 (4 hours)
       └─→ If valid → proceed; else → skip satellite
    
    2. Locate Correction
       ├─→ Find latest correction for same PRN
       ├─→ Check: issue_time ≤ T ≤ issue_time + validity
       └─→ If valid → use correction; else → use broadcast only
    
    3. Compute Broadcast Position
       ├─→ Input: Kepler elements from ephemeris
       ├─→ Compute: Time since epoch (tk = T - TOE)
       ├─→ Solve: Kepler equation (iterative)
       ├─→ Compute: Position in orbital frame (X, Y, Z)_orb
       ├─→ Apply: Relativistic clock correction
       ├─→ Apply: Rotation matrices (ECEF transformation)
       └─→ Output: (X, Y, Z)_broadcast, clock_bias
    
    4. Apply SSR Corrections (if available)
       ├─→ RadialAlongCrossTrack (RACtrack) correction format:
       │   ├─→ dR (radial)
       │   ├─→ dA (along-track)
       │   └─→ dC (cross-track)
       ├─→ Transform to ECEF: ΔX, ΔY, ΔZ
       ├─→ Apply: (X, Y, Z)_corrected = (X, Y, Z)_broadcast + (ΔX, ΔY, ΔZ)
       └─→ Apply: clock_bias += dClk (from SSR clock correction)
    
    5. Earth Rotation Correction
       ├─→ Compute: Signal travel time = ρ/c (iterative)
       ├─→ Account: Earth rotation during signal transit
       ├─→ Apply: Rotation matrix R_z(ω_e * travel_time)
       └─→ Output: (X, Y, Z)_final in ECEF at reception time
    
    6. Synthesize Observations
       ├─→ Compute geometric distance to VRS position
       │   └─→ ρ = sqrt((X_sat - X_vrs)² + (Y_sat - Y_vrs)² + (Z_sat - Z_vrs)²)
       ├─→ Pseudorange: PR = ρ + clock_bias*c + delays
       ├─→ Carrier phase: CP = ρ/λ (wavelength depends on signal)
       └─→ Output: RTCM observation (PR, CP, CN0)
```

### 7.2 Code Structure

| Component | File | Function |
|-----------|------|----------|
| **Ephemeris Caching** | `nav_rinex_reader.py` | `RinexNavReader.parse_epoch()` |
| **SSRZ Decoding** | `ssrz_decoder.py` | `SSRZDecoder.decode()` |
| **Correction Caching** | `do_ssrz_demo.py` | Main loop: `cache.store_corrections()` |
| **Coordinate Computation** | `vrs_observations.py` | `synthesize_gps_observations()`, `synthesize_glonass_observations()` |
| **RTCM Encoding** | `vrs_observations.py` | `_encode_gps_l1l2_observations()` |
| **NTRIP Streaming** | `vrs_ntrip_server.py` | `NTRIPServerThread.run()` |

---

## 8. Process Flow Visualizations

See the following sections for detailed flowcharts:

1. **Ephemeris Data Ingestion Flow**
2. **SSR Correction Data Processing Flow**
3. **Ephemeris-Correction Matching and Satellite Computation**
4. **RTCM Message Generation and NTRIP Transmission**

---

## 9. Caching Strategy Comparison

### Current Implementation (Decoupled)

```
Ephemeris Cache:
    ├─→ Continuously updated from ZSS-EPH-DE stream
    ├─→ Rolling window: Last 3-4 ephemerides per satellite
    ├─→ Validity: 4+ hours per ephemeris
    └─→ Update frequency: Hourly

Correction Cache:
    ├─→ Continuously updated from ZSS-SSRZ-BRST-DE stream
    ├─→ Rolling window: Last 3-5 corrections per satellite
    ├─→ Validity: 5-60 seconds per correction
    └─→ Update frequency: 5-10 seconds

Matching:
    └─→ Temporal matching at observation synthesis time (100ms intervals)
        └─→ Find latest valid ephemeris and correction for each satellite
```

### Advantages

✓ **Decoupling**: Ephemeris and correction streams are independent (may have different delays/failures)  
✓ **Robustness**: Missing ephemeris doesn't block correction processing  
✓ **Scalability**: Can handle multiple GNSS constellations independently  
✓ **Flexibility**: Can switch correction sources without affecting ephemeris cache  

### Disadvantages

✗ **Temporal Coherence**: No guarantee that ephemeris and correction are from same solution  
✗ **Validation**: IOD matching not currently implemented  
✗ **Staleness Detection**: Old corrections may still be used if correction stream interrupts  

### Recommended Improvements

1. **Implement IOD validation** (MEDIUM priority)
2. **Stale detection**: Flag corrections older than 2 × typical update interval
3. **Anomaly detection**: Alert if orbit correction >5m or clock correction >1mm
4. **SSRZ epoch counter**: Track message sequence for gap detection

---

## 10. Time System Management

### GPS Time Conversion

All calculations use **GPS time scale**:

```
GPS Time = UTC timestamp - GPS_EPOCH + leap_seconds

Where:
    GPS_EPOCH = 315964800 seconds (1980-01-06 00:00:00 UTC)
    leap_seconds = 18 (as of 2026-01-21)

Example:
    Current UTC: 2026-01-21 10:30:00
    GPS timestamp: (unix_timestamp) - 315964800 + 18
    
    Then convert to: GPS week + GPS seconds of week
```

### Code Location

[do_ssrz_demo.py](../src/do_ssrz_demo.py), lines ~294:
```python
utc_now = datetime.now(timezone.utc)
gps_seconds_since_epoch = (utc_now.timestamp() - 315964800) + 18
gps_week = int(gps_seconds_since_epoch // 604800)
gps_sow = gps_seconds_since_epoch % 604800
```

---

## 11. Known Limitations

| Issue | Impact | Status |
|-------|--------|--------|
| **IOD Matching** | May use mismatched eph/correction | Not implemented |
| **Phase Coherence** | Large pseudorange/phase residuals (~23m) | In progress |
| **Galileo Support** | MT1021/1022 not supported by RTKLIB | Working around |
| **Stale Correction Detection** | May use old corrections if stream drops | Manual monitoring only |
| **Multipath Not Modeled** | RTCM observations lack error models | Synthetic data limitation |

---

## 12. References

- **Sat2Orb Module**: GLAB Software Suite documentation (see attached flowchart)
- **SSRZ Format**: [SSRZ_FIELDS.md](../src/ssrz_fields.py)
- **RTCM3 Standard**: RTCM SC104 Standard 10403.3
- **NTRIP**: RFC 3253 (Network Transport of RTCM via Internet Protocol)
- **GPS System**: ICD-GPS-200 (Interface Control Document)

---

**Document Version:** 1.0  
**Last Updated:** 2026-01-21  
**Maintainer:** VRS Development Team
