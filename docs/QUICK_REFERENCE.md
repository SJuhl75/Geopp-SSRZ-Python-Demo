# ZSS-EPH-DE Stream: Quick Reference Guide

## Message Types at a Glance

```
┌──────────────────────────────────────────────────────────────┐
│ POSITION CORRECTIONS                                         │
├──────────────────────────────────────────────────────────────┤
│ MT4074  Orbit & Clock    948/min    ✓ Primary correction    │
└──────────────────────────────────────────────────────────────┘

┌──────────────────────────────────────────────────────────────┐
│ MEASUREMENT CORRECTIONS                                      │
├──────────────────────────────────────────────────────────────┤
│ MT4076  Biases           96/min     ✓ Signal biases         │
└──────────────────────────────────────────────────────────────┘

┌──────────────────────────────────────────────────────────────┐
│ ATMOSPHERIC CORRECTIONS                                      │
├──────────────────────────────────────────────────────────────┤
│ MT4077  Troposphere      90/min     ✓ Single global value   │
│ MT4078  Grid Definition  16/min     ✓ Spatial grid layout   │
│ MT4080  Ionosphere Grid  38/min     ✓ Per-grid-point delays│
│ MT4081  Troposphere Grid 28/min     ✓ Per-grid-point delays│
└──────────────────────────────────────────────────────────────┘

┌──────────────────────────────────────────────────────────────┐
│ OBSERVATIONS (Not Ephemeris)                                 │
├──────────────────────────────────────────────────────────────┤
│ MT72-90 GPS MSM5/MSM7   2000/min    ✓ Raw measurements     │
└──────────────────────────────────────────────────────────────┘
```

## Message Type Parameters

### MT4074 - Orbit & Clock
- **Accuracy**: ±1-5 cm (orbit), ±1-5 cm (clock)
- **Update Rate**: 0.5-15 Hz
- **Coverage**: All satellites in constellation
- **Per-Satellite**: 8-15 fields per satellite

### MT4076 - Bias
- **Accuracy**: ±1-2 mm (code), ±1 mm (phase)
- **Update Rate**: 0.2-2 Hz
- **Coverage**: All signals in mask
- **Per-Signal**: Code bias, phase bias, rate

### MT4077 - Troposphere (Single)
- **Parameter**: Zenith Troposphere Delay (ZTD)
- **Range**: 1-3 meters
- **Accuracy**: ±1-3 cm
- **Update Rate**: 1-2 Hz
- **Coverage**: Single value for entire region

### MT4078 - Grid Definition
- **Size**: 5×5 to 10×10 grid points
- **Spacing**: 50-100 km
- **Coverage**: 300-1000 km × 300-1000 km
- **Update Rate**: 0.15 Hz (every 6-7 seconds)
- **Purpose**: Links MT4080 and MT4081 data

### MT4080 - Ionosphere Grid
- **Parameter**: Vertical delay at zenith
- **Range**: 0-600 mm
- **Accuracy**: ±1-3 cm
- **Update Rate**: 1-2 Hz
- **Data Points**: 25 (5×5) to 100 (10×10)
- **Interpolation**: Bilinear to user location

### MT4081 - Troposphere Grid
- **Parameters**: ZHD, ZWD, North Gradient, East Gradient
- **ZWD Range**: 0-500 mm (weather-dependent)
- **Accuracy**: ZWD ±1-2 cm, gradients ±1 mm
- **Update Rate**: 0.5-2 Hz
- **Data Points**: 25 (5×5) to 100 (10×10)
- **Weather Impact**: Rapid changes during rain/storms

## Ephemeris Completeness Checklist

✅ **Minimal (RINEX NAV only)**
- [ ] 5-10 seconds recording
- [ ] MT1019 (GPS broadcast) received
- [ ] 32 GPS satellites covered

✅ **Standard (SSR augmentation)**
- [ ] 15-20 seconds recording
- [ ] MT4074 (orbit/clock) received
- [ ] MT4076 (bias) received
- [ ] MT4077 (troposphere) received
- [ ] All satellites in MT4074 stream

✅ **Complete (Full augmentation)**
- [ ] 30-60 seconds recording
- [ ] All above, plus:
- [ ] MT4078 (grid) received
- [ ] MT4080 (ionosphere) received
- [ ] MT4081 (troposphere) received
- [ ] Multiple epochs per message type

## RTCM Standards References

| Message | RTCM Section | Topic |
|---------|-------------|-------|
| MT4074 | 10.3 | Orbit & Clock Corrections |
| MT4076 | 10.4 | Bias Corrections |
| MT4077 | 10.5 | Tropospheric Delay Corrections |
| MT4078 | 10.6 | Grid Point Mask |
| MT4080 | 10.7 | Ionospheric Delay Grid |
| MT4081 | 10.8 | Tropospheric Grid |

**Official Source**: https://www.rtcm.org/rtcmssc

## Recording Commands

### Quick RINEX (5-10 seconds)
```bash
python ntrip_to_rinex_nav_advanced.py \
  --duration 10 \
  --output nav_quick.rnx
```

### Standard SSR (15-20 seconds)  
```bash
python ntrip_to_rinex_nav_advanced.py \
  --output nav_standard.rnx
# Auto-stops when complete
```

### Production (60 seconds + margin)
```bash
python ntrip_to_rinex_nav_advanced.py \
  --duration 120 \
  --output nav_production.rnx
```

## Analysis Commands

### See atmospheric messages
```bash
python analyze_atmospheric_messages.py
# Shows: MT4077, 4078, 4080, 4081 details
```

### Monitor completion
```bash
python detect_ephemeris_completion.py
# Shows: All 16 message types and rates
```

## Data Flow for Different Applications

### RTK Positioning
```
MT4074 (Orbit/Clock) ──┐
MT4076 (Bias)         ├──→ RTK Engine ──→ cm-level position
MT4078/4080/4081  ────┘
(Atmospheric)
```

### PPP (Precise Point Positioning)
```
MT4074 (Orbit/Clock) ──┐
MT4077 (Troposphere) ──┤
MT4080 (Ionosphere) ───┼──→ PPP Engine ──→ mm-level position
MT4076 (Bias)         │    (slower convergence)
```

### SSRZ Demonstrator
```
MT4074, 4076, 4077 ────┐
MT4078, 4080, 4081 ────┼──→ SSRZ Demo ──→ Synthesized ephemeris
MT1019 (GPS EPH)   ────┘    + Full corrections
```

## RTK Convergence Comparison

```
Without SSR:           With SSR:
┌─────────────────┐   ┌─────────────────┐
│ 0-30s: Float    │   │ 0-5s: Float     │
│ 30-300s: Conv.  │   │ 5-15s: Conv.    │
│ 300+s: Fixed    │   │ 15-30s: Fixed   │
└─────────────────┘   └─────────────────┘
   ~300 seconds         ~20 seconds
        10x faster! ✓
```

## Quality Indicators

```
✅ Good Performance:
   - MT4074 rate: > 10 Hz
   - MT4076 present: Yes
   - MT4077 every 1-2 sec: Yes
   - No message gaps > 5 sec: True

⚠️ Warnings:
   - MT4074 drops to < 1 Hz: Connection issue?
   - MT4078 missing > 30 sec: Grid may be stale
   - MT4080/4081 gaps > 10 sec: Spatial data incomplete

❌ Failure:
   - No MT4074 for > 5 sec: Stream has stalled
   - CRC errors rising: Signal quality issue
   - Frame loss pattern: Network congestion
```

## Typical Session

```
Time    Event
────────────────────────────────────────────
0.0s    Connect to caster.gepos.sapos.de:2101/ZSS-EPH-DE
0.5s    ✓ Connected, receiving data
1-2s    MT4074, MT4076, MT4077 appearing
3-5s    MT4078 (grid) received
6-8s    MT4080 (ionosphere) arriving regularly
8-10s   MT4081 (troposphere) arriving regularly
15.0s   ✓ All SSR types present
15.5s   ✅ EPHEMERIS COMPLETE - Auto-stop triggered
────────────────────────────────────────────
Result: 15.5 seconds, 1299 frames, 0 CRC errors
```

## Files in Solution

```
Documentation:
  ✓ SSR_MESSAGE_DETAILED_SPECIFICATIONS.md  (comprehensive reference)
  ✓ NTRIP_MESSAGE_TYPES_OVERVIEW.md         (high-level overview)
  ✓ SSR_MESSAGE_TYPES_DETAIL.md             (stream composition)
  ✓ EPHEMERIS_COMPLETION_DETECTION.md       (implementation guide)
  ✓ IMPLEMENTATION_SUMMARY.md               (this solution)
  
Scripts:
  ✓ ntrip_to_rinex_nav_advanced.py          (converter + auto-stop)
  ✓ analyze_atmospheric_messages.py         (MT4077/4078/4080/4081)
  ✓ detect_ephemeris_completion.py          (monitoring)
  
Test Data:
  ✓ test_mt1019_fixed.rnx                   (1051 lines, 130 records)
  ✓ test_auto_completion.rnx                (generated on demand)
```

---

**Need more info?** See the comprehensive references in:
- `SSR_MESSAGE_DETAILED_SPECIFICATIONS.md` (bit-level structures)
- `IMPLEMENTATION_SUMMARY.md` (technical details)
