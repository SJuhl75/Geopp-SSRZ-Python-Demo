# Geo++ SSR Message Types: Detailed Specifications

## Complete Message Type Reference with Standards

### Overview

The ZSS-EPH-DE stream delivers **high-precision augmentation** using State Space Representation (SSR) messages. Each message type serves a specific purpose in the correction model.

---

## Message Type Catalog

### MT4074 - Orbit & Clock Corrections (PRIMARY)
**Status in Stream**: ✅ PRESENT (316-950 frames/min)

**RTCM Standard Reference**:
- RTCM SC104 v3.3, Section 10.3
- Message Definition: "State Space Representation Orbit and Clock Corrections"
- URL: https://www.rtcm.org/rtcmssc

**Content Structure**:
```
Message Type: 4074 (12 bits)
SSR Epoch Time: 20 bits (seconds of minute)
Multiple Update Indicator: 1 bit
IODE (Issue of Data): 8 bits
SSR Provider ID: 16 bits (Geo++ = specific ID)
SSRZI (Convergence): 4 bits
Update Interval: 4 bits
GNSS Signal Mask: 32 bits (which signals included)
Number of Satellites: variable
Satellite-by-satellite data:
  - GNSS ID: 4 bits (1=GPS, 2=GLONASS, 3=Galileo, 4=BeiDou)
  - Satellite ID: 6-8 bits
  - IOD: 8-10 bits (Issue of Data)
  - Radial Correction (Δr): 22 bits (~cm resolution)
  - Along-Track Correction (Δa_t): 20 bits
  - Cross-Track Correction (Δa_c): 20 bits
  - Dot Radial (Δ_dot_r): 21 bits (rate)
  - Dot Along-Track (Δ_dot_a_t): 19 bits
  - Dot Cross-Track (Δ_dot_a_c): 19 bits
  - Clock Correction (Δt): 22 bits (~cm for range)
  - Clock Rate (Δ_dot_t): 21 bits
```

**Accuracy**: 
- Orbit: ±1-5 cm
- Clock: ±1-5 cm (equivalent range error)

**Update Rate**: 0.5-15 Hz (high-rate for dynamic corrections)

**Purpose**:
- Real-time orbit and clock refinements
- Extends accuracy of broadcast ephemeris
- Enables cm-level RTK positioning

**Relationship to Geo++ SSRZ**:
- Core message type of SSRZ format
- Provides satellite position/time corrections
- Used directly by SSRZ demonstrator

---

### MT4076 - Bias Corrections
**Status in Stream**: ✅ PRESENT (32-96 frames/min)

**RTCM Standard Reference**:
- RTCM SC104 v3.3, Section 10.4
- Message Definition: "State Space Representation Bias"
- URL: https://www.rtcm.org/rtcmssc

**Content Structure**:
```
Message Type: 4076 (12 bits)
SSR Epoch Time: 20 bits
IODE: 8 bits
Number of Biases: variable
Bias Data:
  - Signal ID: 4-5 bits (which signal/frequency)
  - Bias Type: 2 bits (code/phase/clock)
  - Bias Value: 15 bits (~mm resolution)
  - Bias Rate: 10 bits
```

**Accuracy**:
- Code bias: ±1-2 mm
- Phase bias: ±1 mm
- Fixed: Typically 30-50 cm discontinuities

**Update Rate**: 0.2-2 Hz (slower than orbit)

**Purpose**:
- Hardware delay corrections
- Receiver-satellite signal path biases
- Integer ambiguity fixing in RTK

**Applications**:
- RTK with narrow-lane ambiguities
- PPP with bias estimation
- Multi-receiver networks

---

### MT4077 - Atmospheric Correction (Zenith Troposphere)
**Status in Stream**: ✅ PRESENT (60 frames/min)

**RTCM Standard Reference**:
- RTCM SC104 v3.3, Section 10.5
- Message Definition: "State Space Representation Tropospheric Delay Correction"

**Content Structure**:
```
Message Type: 4077 (12 bits)
SSR Epoch Time: 20 bits
IODE: 8 bits
Zenith Troposphere Delay (ZTD): 20 bits (~mm resolution)
ZTD Rate: 12 bits
[Optional] North Gradient: 12 bits (±20 mm)
[Optional] East Gradient: 12 bits (±20 mm)
```

**Parameters Provided**:
- **Zenith Troposphere Delay**: 1-3 meters (mostly hydrostatic)
- **ZTD Rate**: Change rate (~0.1-1 mm/hour)
- **Spatial Gradients**: Optional north/east variations

**Accuracy**:
- ZTD: ±1-3 cm
- Gradients: ±5 mm

**Update Rate**: 1-2 Hz (relatively fast)

**Troposphere Model Components**:
```
ZTD = ZHD + ZWD
  where:
  ZHD (Hydrostatic): ~2.3 m (varies with altitude)
  ZWD (Wet): 0-500 mm (weather-dependent)
```

**Purpose**:
- Replace Saastamoinnen/Hopfield models
- More accurate than NWM-based models
- Critical for mm-level positioning

**Applicability**:
- All satellites (single global delay value)
- Elevation angle dependent (higher at horizon)

---

### MT4078 - Grid Point Configuration
**Status in Stream**: ✅ PRESENT (6-32 frames/min)

**RTCM Standard Reference**:
- RTCM SC104 v3.3, Section 10.6
- Message Definition: "State Space Representation Grid Point Mask"

**Content Structure**:
```
Message Type: 4078 (12 bits)
SSR Epoch Time: 20 bits
IODE: 8 bits
Grid Number: 4 bits (1-15 grids possible)
Number of Grid Points: 7 bits (0-127)
For each grid point:
  - Latitude: 15 bits (~0.01° resolution)
  - Longitude: 16 bits (~0.01° resolution)
```

**Grid Characteristics**:
- **Typical Size**: 5×5 to 10×10 grid points
- **Coverage Area**: 300-1000 km × 300-1000 km
- **Spacing**: 50-100 km between points
- **Update Frequency**: Once per 5-30 seconds (metadata)

**Purpose**:
- Define spatial correction grid
- Link to MT4080 (ionosphere) and MT4081 (troposphere)
- Enable interpolation to any location

**Grid Index Mapping**:
```
Grid Points typically indexed:
  [0,0] [0,1] [0,2] ...
  [1,0] [1,1] [1,2] ...
  [2,0] [2,1] [2,2] ...
  ...

User interpolates between nearest 4 points (bilinear)
```

---

### MT4080 - Ionospheric Delay Grid
**Status in Stream**: ✅ PRESENT (30-45 frames/min)

**RTCM Standard Reference**:
- RTCM SC104 v3.3, Section 10.7
- Message Definition: "State Space Representation Ionospheric Grid Point Vertical Delay"

**Content Structure**:
```
Message Type: 4080 (12 bits)
SSR Epoch Time: 20 bits
IODE: 8 bits
Number of Grid Points: 7 bits
For each grid point (indexed by MT4078):
  - Vertical Ionospheric Delay: 14 bits (~1 mm resolution)
  - Vertical Delay Rate: 11 bits (mm/5-min)
```

**Ionosphere Delay Characteristics**:
- **Range**: 0-600 mm (varies by latitude, time of day)
- **Vertical Component**: At zenith angle
- **Slant Delay**: Must convert using elevation-dependent mapping function
- **Rate**: Slow drift, typically <1 mm/hour (faster during events)

**Accuracy**:
- Delay: ±1-3 cm (compared to broadcast models)
- Rate prediction: ±0.5 mm/hour

**Update Rate**: 1-2 Hz (per-grid-point)

**Coverage Pattern**:
```
The grid provides spatial ionosphere map:
  - 25 values (5×5 grid) per epoch
  - 1 Hz update → 25 delays/second
  - User interpolates to location using bilinear
```

**Quality Measure**:
- RTK convergence: 2-5 minutes vs 30+ minutes broadcast model
- Code accuracy improvement: ±5-10 cm → ±1-2 cm

---

### MT4081 - Tropospheric Correction Grid  
**Status in Stream**: ✅ PRESENT (22-33 frames/min)

**RTCM Standard Reference**:
- RTCM SC104 v3.3, Section 10.8
- Message Definition: "State Space Representation Tropospheric Grid Point Vertical Delay"

**Content Structure**:
```
Message Type: 4081 (12 bits)
SSR Epoch Time: 20 bits
IODE: 8 bits
Number of Grid Points: 7 bits
For each grid point (indexed by MT4078):
  - Hydrostatic Delay: 13 bits (~1 mm resolution)
  - Hydrostatic Rate: 11 bits
  - Wet Delay: 13 bits (~1 mm resolution)
  - Wet Rate: 11 bits
  - North Gradient: 9 bits (±20 mm)
  - East Gradient: 9 bits (±20 mm)
```

**Troposphere Components**:
```
ZTD = ZHD + ZWD

ZHD (Hydrostatic):
  - ~2.3 m (range: 2.0-2.5 m)
  - Varies with pressure
  - Slow change rate (<0.1 mm/hour)

ZWD (Wet):
  - 0-500 mm (varies with humidity)
  - Rapid changes (1-10 mm/hour possible)
  - Highly weather-dependent

Gradients:
  - North: ±20 mm typical
  - East: ±20 mm typical
  - Spatial variation in troposphere
```

**Accuracy**:
- ZHD: ±1 mm (well-modeled)
- ZWD: ±1-2 cm (weather uncertainty)
- Gradients: ±1-2 mm

**Update Rate**: 0.5-2 Hz

**Physical Basis**:
- From ground-based radiosonde or NWM
- Refined by residuals from GPS/Galileo observations
- Covers 300-1000 km area

**Weather Variability**:
```
Dry Day:   ZWD ±20 mm change
Rainy Day: ZWD ±100+ mm change
Storm:     Can exceed model bounds
```

---

## Data Flow Architecture

```
ZSS-EPH-DE Stream (NTRIP)
    │
    ├─→ MT4074 (Orbit/Clock)        ✅ 316-950/min
    │      └─→ Position corrections
    │
    ├─→ MT4076 (Bias)                ✅ 32-96/min
    │      └─→ Signal biases
    │
    └─→ MT4077 (Trop Global)          ✅ 60/min
    │
    ├─→ MT4078 (Grid Def)             ✅ 6-32/min
    │      └─→ Links to:
    │
    ├─→ MT4080 (Iono Grid)            ✅ 30-45/min
    │      └─→ Spatial ionosphere
    │
    └─→ MT4081 (Trop Grid)            ✅ 22-33/min
           └─→ Spatial troposphere

All messages fed to SSRZ Demonstrator
    ↓
Synthesized Ephemeris Corrections
    ↓
RTK/PPP Position
```

---

## Standards Documents

### Primary References

1. **RTCM SC104 v3.3** (Official)
   - Complete RTCM Standard
   - Sections 10.3-10.8 cover SSR messages
   - Available from: https://www.rtcm.org/rtcmssc
   - Cost: €500+ (proprietary standard)

2. **Geo++ SAPOS Service**
   - Service Documentation: https://www.sapos.de/
   - Proprietary SSR format
   - Free public service (limited accuracy)
   - Supports MT4074, 4076, 4077, 4078, 4080, 4081

3. **SSRZ Specification** (Proprietary Geo++)
   - Geo++ compression format for SSR
   - Optimized bandwidth representation
   - Implemented in SSRZ Demonstrator
   - Not publicly specified

### Related Standards

4. **GNSS Applications**
   - IGS Real-Time Service (RTS): RT-GLONASS, RT-GPS, RT-GAL
   - NTRIP Protocol: RFC 3253 (internet streaming)
   - RINEX 3.04: Navigation file format

5. **Troposphere/Ionosphere Models**
   - Hopfield Model (older)
   - Saastamoinnen Model (common)
   - Vienna Mapping Function (VMF)
   - Global Pressure and Temperature (GPT)

---

## Implementation Notes

### Message Reception Pattern
```
Time    Message Type    Frequency    Content
────────────────────────────────────────────────
0.00s   MT4078         once         Grid definition
0.10s   MT4080         every 2-3s   Iono delays
0.15s   MT4081         every 3-5s   Trop delays  
0.20s   MT4077         every 1-2s   Global trop
Continuous:
1.00s   MT4074         1-15 Hz      Orbit/clock
0.50s   MT4076         0.5-2 Hz     Biases
```

### Convergence Timeline (RTK)
```
With broadcast ephemeris only:
  0-30 sec: Float solution
  30-300 sec: Convergence in progress
  300+ sec: Fixed solution

With SSR corrections:
  0-5 sec: Float solution
  5-15 sec: Convergence in progress
  15-30 sec: Fixed solution
  
Improvement factor: 10-20x faster
```

### Quality Indicators
```
Solution Quality Indicators:
  PDOP < 4:        Good geometry
  Fix Rate > 99%:  Excellent corrections
  Convergence < 20s: Full correction effectiveness
  Ambiguity RMS < 0.3 cycles: Strong biases
```

---

## Summary Table

| Type | Name | Freq | Purpose | Grid-Based |
|------|------|------|---------|------------|
| **4074** | Orbit/Clock | 0.5-15 Hz | Position | ✗ Per-satellite |
| **4076** | Bias | 0.2-2 Hz | Biases | ✗ Per-signal |
| **4077** | Trop Global | 1-2 Hz | Atmosphere | ✗ Single value |
| **4078** | Grid Def | 0.15 Hz | Metadata | — (defines grid) |
| **4080** | Iono Grid | 1-2 Hz | Ionosphere | ✓ 25-100 points |
| **4081** | Trop Grid | 0.5-2 Hz | Troposphere | ✓ 25-100 points |

---

## Next Steps

1. **Use in SSRZ Demonstrator**: All messages required for full convergence
2. **Analyze Improvements**: Compare RTK convergence with/without each type
3. **Grid Interpolation**: Implement user-location interpolation from grids
4. **Quality Monitoring**: Track IODE, update rates, completeness
