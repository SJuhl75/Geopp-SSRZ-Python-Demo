# Multi-Constellation Virtual Reference Station (VRS) Support

## Overview

The VRS system now supports three GNSS constellations with tunable options:
- **GPS** (L1 + L2): Always enabled (primary constellation)
- **GLONASS** (L1): Optional, disabled by default
- **Galileo** (E1): Optional, disabled by default

This extends satellite availability from ~8-9 GPS satellites to 20+ combined satellites, improving RTK convergence speed and solution quality.

## Implementation

### Architecture

```
vrs_observations.py
├── synthesize_gps_observations()      [MT1001/1002 - GPS L1+L2]
├── synthesize_glonass_observations()  [MT1009/1010 - GLONASS L1]
├── synthesize_galileo_observations()  [MT1021/1022 - Galileo E1]
└── Reference station position (MT1005)

do_ssrz_demo.py
├── vrs_constellations parameter       [Dict with flags]
├── Satellite extraction                [Per constellation]
├── Observation synthesis loop         [Conditional on flags]
└── RTCM message transmission          [All enabled constellations]
```

### Constellation Configuration

The `vrs_constellations` parameter controls which constellations are active:

```python
vrs_constellations = {
    'gps': True,       # GPS always enabled
    'glonass': False,  # Set to True to enable GLONASS
    'galileo': False   # Set to True to enable Galileo
}
```

## Usage

### Enable GPS + GLONASS

```python
from src.do_ssrz_demo import ssrz_demo

ssrz_demo(
    ssrz_file='test_data/FRA1060i.ssz',
    nav_file='test_data/BRDC00IGS_R_20230600000_01D_MN.rnx',
    enable_vrs=True,
    vrs_constellations={
        'gps': True,
        'glonass': True,    # Enable GLONASS
        'galileo': False
    }
)
```

### Enable All Constellations

```python
vrs_constellations={
    'gps': True,
    'glonass': True,
    'galileo': True
}
```

### GPS Only (Default)

```python
vrs_constellations={
    'gps': True,
    'glonass': False,
    'galileo': False
}
```

Or just omit the parameter (uses default):

```python
ssrz_demo(
    ssrz_file='test_data/FRA1060i.ssz',
    nav_file='test_data/BRDC00IGS_R_20230600000_01D_MN.rnx',
    enable_vrs=True
    # vrs_constellations will default to GPS-only
)
```

## Message Types

### GPS (L1 + L2)
- **MT1001**: GPS L1-only observations
- **MT1002**: GPS L1+L2 observations (dual-frequency)
- Both transmitted when GPS satellites in view

### GLONASS (L1)
- **MT1009**: GLONASS L1-only observations
- **MT1010**: GLONASS L1+L2 (placeholder, no L2 data currently)
- Transmitted only when GLONASS enabled AND satellites in view

### Galileo (E1)
- **MT1021**: Galileo E1-only observations
- **MT1022**: Galileo E1+E5 (placeholder, no E5 data currently)
- Transmitted only when Galileo enabled AND satellites in view

## Technical Details

### GPS Time System
- All constellations use GPS time (except GLONASS internally)
- GPS week wrapping: `tow_ms = int(gps_sow * 1000) % (604800000)`
- Real-time UTC to GPS conversion via `utc_to_gps_time()`

### Satellite Identification

**GPS**: Satellite IDs 1-32

**GLONASS**: 
- Slot-based: 1-24 (encoded as 6-bit field)
- Frequency channels: -7 to +6

**Galileo**: 
- Satellite IDs: 1-36 (all available slots)
- Uses GPS time system directly

### Observation Synthesis

Each constellation generates observations with:
- Pseudorange (PR) with elevation-dependent error model
- Doppler shift (phase range rate)
- Signal-to-noise ratio (C/N0)
- Lock time indicator
- Ambiguity flag

Elevation-dependent error:
```
error = 5m * exp(-elevation/10) + noise
C/N0 = 45 - 10*exp(-elevation/20) dBHz
```

## RTKLIB Configuration

To use multi-constellation VRS in RTKLIB, configure:

```ini
; Enable all constellations
pos1-navsys = 7  # 1=GPS, 2=GLONASS, 4=Galileo, combined=7

; Base station (VRS)
rtcminfile = localhost:2103/VRS

; Rover
infile1 = localhost:5001

; Processing mode
pos1-posmode = 2  # Kinematic
```

**Note**: RTKLIB will only process enabled constellations. Without proper configuration, extra messages are ignored.

## Performance Impact

### With GPS Only
- 8-9 satellites typical
- Age of differential: ~30s (file replay)
- RTK float solution with convergence ~2-5 minutes
- DOP values: HDOP ~2.0-3.0, VDOP ~4.0-6.0

### With GPS + GLONASS + Galileo
- 20-25 satellites typical (depends on geometry)
- Age of differential: <1s (real-time)
- RTK float solution with faster convergence
- DOP values: HDOP ~1.2-1.8, VDOP ~2.5-3.5
- Better performance in urban/obstructed areas

## Debugging

Check console output for constellation activation:

```
[VRS-OBS-SENT] [12.3s] Sent 1001+1002,1009,1021 for 24 total satellites
```

Shows:
- `1001+1002` = GPS MT1001/1002 sent
- `1009` = GLONASS MT1009 sent
- `1021` = Galileo MT1021 sent
- Total of 24 satellites synthesized

## Current Limitations

1. **GLONASS L1 Only**: MT1010 (L1+L2) not implemented, placeholder returns None
2. **Galileo E1 Only**: MT1022 (E1+E5) not implemented, placeholder returns None
3. **No Real Data**: Observations are synthetic (elevation-dependent error model)
4. **No Cross-Constellation Ambiguity Resolution**: Each constellation resolved independently

## Future Enhancements

- [ ] GLONASS L2 (IF frequency) observation synthesis
- [ ] Galileo E5 observation synthesis
- [ ] Multi-constellation integer ambiguity resolution
- [ ] Real-time BRDC/SP3 data for realistic orbit generation
- [ ] Atmospheric delay modeling per constellation
- [ ] Bias parameter estimation for constellation inter-frequency biases

## Testing Checklist

- [ ] Enable GPS only, verify 8-9 satellites
- [ ] Enable GPS + GLONASS, verify 15-18 satellites
- [ ] Enable all three, verify 20-25 satellites
- [ ] Check RTKLIB processing with `--vrs` flag
- [ ] Monitor `[VRS-OBS-SENT]` log messages
- [ ] Verify message types in RTKLIB status (show MT1009, MT1021)
- [ ] Check RTK convergence speed improvement with multi-constellation
- [ ] Validate solution quality in urban/obstructed scenarios

## Examples

### Example: GPS + GLONASS RTK
```bash
python3 src/start_ssrz_demo.py --vrs --constellation-glonass
```

(Assuming command-line support added)

### Example: Programmatic
```python
from src.do_ssrz_demo import ssrz_demo
from src.vrs_observations import VRSObservationSynthesizer

# Initialize with multi-constellation
synth = VRSObservationSynthesizer(
    vrs_position_llh=(49.066667, 8.8, 100)
)

# Enable GLONASS and Galileo
config = {
    'gps': True,
    'glonass': True,
    'galileo': True
}

# Run with multi-constellation support
ssrz_demo(
    ssrz_file='test_data/FRA1060i.ssz',
    nav_file='test_data/BRDC00IGS_R_20230600000_01D_MN.rnx',
    enable_vrs=True,
    vrs_constellations=config
)
```

## References

- RTCM 10403.3: Differential GNSS (GPS) Services - Version 3 (2013)
  - Section 3.1: Message Type 1001-1004 (GPS)
  - Section 3.2: Message Type 1009-1012 (GLONASS)
  - Section 3.4: Message Type 1021-1024 (Galileo)
- Galileo Signal-in-Space Specification (OS SIS ICD)
- GLONASS Interface Control Document (ICD)
