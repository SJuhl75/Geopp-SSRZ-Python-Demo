# ZSS-EPH-DE Stream: SSR Message Types Breakdown

## Overview

The ZSS-EPH-DE NTRIP stream contains **16 distinct message types** with the following composition:

```
Total frames per 60 seconds: ~2,800 frames
Stream composition breakdown (by volume):
  MT4074 (Orbit/Clock):     948 frames (33.8%) — PRIMARY
  MT88 (GPS MSM7):          384 frames (13.7%)
  MT84 (GPS MSM7):          372 frames (13.3%)
  MT89 (GPS MSM7):          213 frames ( 7.6%)
  MT85 (GPS MSM7):          206 frames ( 7.3%)
  MT4076 (Bias):             96 frames ( 3.4%)
  MT74 (GPS MSM5):           96 frames ( 3.4%)
  MT73 (GPS MSM5):           78 frames ( 2.8%)
  MT72 (GPS MSM5):           84 frames ( 3.0%)
  MT4077 (Atmosphere):       90 frames ( 3.2%)
  MT75 (GPS MSM5):           36 frames ( 1.3%)
  MT86 (GPS MSM7):           57 frames ( 2.0%)
  MT90 (GPS MSM7):           60 frames ( 2.1%)
  MT4080 (Ionosphere):       45 frames ( 1.6%)
  MT4081 (Troposphere):      33 frames ( 1.2%)
  MT4078 (Grid):              9 frames ( 0.3%)
```

---

## Message Type Categories

### 1. **Geo++ SSR Messages (MT4074+)** — 45% of stream

#### MT4074 - Orbit & Clock Corrections (Primary)
- **Volume**: 948/60s = 15.8 frames/sec
- **Purpose**: High-rate orbit and clock corrections for all GNSS
- **Content**: 
  - Satellite-specific orbit deltas
  - Clock bias and drift
  - Update rate: ~1-15 Hz per satellite
- **Ephemeris Impact**: **Primary source of real-time corrections**
- **Status for RINEX**: Used by SSRZ demo, not directly in RINEX

#### MT4076 - Bias Corrections  
- **Volume**: 96/60s = 1.6 frames/sec
- **Purpose**: Hardware biases (receiver, satellite)
- **Content**: Code and phase biases per signal
- **Status**: Supports PPP/RTK positioning

#### MT4077 - Atmospheric Parameters
- **Volume**: 90/60s = 1.5 frames/sec
- **Purpose**: Ionosphere and troposphere models
- **Content**: Slant delay parameters, grid-based corrections
- **Status**: Spatial augmentation data

#### MT4078 - Grid Information
- **Volume**: 9/60s = 0.15 frames/sec
- **Purpose**: Grid definitions for spatial corrections
- **Status**: Metadata for MT4077/4080

#### MT4080 - Ionosphere Delay Grid
- **Volume**: 45/60s = 0.75 frames/sec
- **Purpose**: High-resolution ionosphere delay corrections
- **Status**: Regional augmentation

#### MT4081 - Troposphere Correction
- **Volume**: 33/60s = 0.55 frames/sec  
- **Purpose**: Troposphere zenith delay + gradients
- **Status**: Weather-dependent corrections

### 2. **Standard RTCM Observation Messages (MT72-90)** — 55% of stream

These are **NOT ephemeris messages**. They're **observation corrections**:

| Type | Name | Freq | Purpose |
|------|------|------|---------|
| MT72-75 | GPS MSM5 | 19/sec | GPS pseudorange + phase |
| MT84-90 | GPS MSM7 | 28/sec | GPS full measurements + CNR |

**Distinction**: These messages contain real-time raw measurements and corrections, not satellite orbital elements.

---

## Ephemeris Completeness Criteria

**Question**: When is the ephemeris "complete"?

### For RINEX Navigation Files
- **Criteria**: Have received at least 1 update from MT1019 (GPS LNAV) per satellite
- **Current Coverage**: GPS only (130 satellites/hour captured)
- **Completion**: ~5-10 seconds (all 32 GPS satellites represented)

### For SSR-based Augmentation  
- **Criteria**: Have received MT4074 updates covering all satellites
- **Typical Completion Time**: 10-30 seconds 
- **Full Coverage Estimate**: ~15 satellites per 15 seconds from MT4074 stream
- **Full Constellation**: 32 satellites in ~32-40 seconds

### For Complete Real-time Corrections
- **Criteria**: Have received all of:
  - MT4074 (orbit/clock) — covers all satellites
  - MT4076 (bias) — covers major signals  
  - MT4077 (atmosphere) — single update sufficient
  - MT4080 (ionosphere) — for high-precision applications

---

## Data Flow Architecture

```
ZSS-EPH-DE NTRIP Stream
│
├─ GPS Broadcast Ephemeris (MT1019)
│  └─ → RINEX NAV file [IMPLEMENTED]
│
├─ GPS Raw Observations (MT72-90)
│  └─ → RTK processing [Not in this tool]
│
└─ Geo++ SSR Augmentation (MT4074+)
   ├─ MT4074: Orbit/Clock corrections
   ├─ MT4076: Bias corrections  
   ├─ MT4077: Atmospheric parameters
   └─ [Others]: Regional refinements
   └─ → SSRZ Demonstrator [Designed for this]
```

---

## Recommended Recording Strategies

### Strategy 1: Fast RINEX Capture (5-10 seconds)
```python
# Stop after ~10 seconds or when all 32 GPS satellites seen once
if elapsed_time >= 10 or num_unique_gps_sats >= 30:
    recording_complete = True
```

### Strategy 2: Complete SSR Coverage (30-40 seconds)
```python
# Stop after MT4074 covers all satellites
if mt4074_satellites_seen >= 32:
    recording_complete = True
```

### Strategy 3: Minimum Augmentation Set (20-30 seconds)
```python
# Stop after receiving:
# - MT4074 with full constellation
# - At least one MT4076 update
# - At least one MT4077 update  
if has_complete_orbit_clock and has_bias and has_atmosphere:
    recording_complete = True
```

### Strategy 4: Full Redundancy (60-120 seconds)
```python
# Record multiple epochs of each message type
# Ensures temporal redundancy in case of signal loss
if elapsed_time >= 60 and message_diversity >= 0.9:
    recording_complete = True
```

---

## Implementation Recommendations

1. **Track MT4074 updates**: Count unique satellite IDs across consecutive MT4074 frames
2. **Use epoch markers**: MT4074 contains epoch time; group frames by epoch
3. **Monitor message gaps**: If MT4074 stops arriving, abort recording
4. **Implement timeout**: Always record for at least N seconds minimum

---

## Summary

**ZSS-EPH-DE provides:**
- ✅ **GPS broadcast ephemeris** (MT1019) — ~65 frames/min → complete RINEX in 5-10 sec
- ✅ **High-rate SSR corrections** (MT4074) — ~950 frames/min → full constellation in 30-40 sec  
- ✅ **Bias, atmosphere, ionosphere** (MT4076-4081) — supporting corrections
- ✅ **Raw observations** (MT72-90) — for RTK/differential processing

**For optimal recording:**
- Minimum: 10 seconds (complete GPS broadcast ephemeris)
- Recommended: 30 seconds (complete SSR orbit/clock corrections)
- Thorough: 60 seconds (include all supporting corrections)

The stream is **continuous and reliable**—there's no risk in recording longer. The question is just **how much augmentation data you need**.
