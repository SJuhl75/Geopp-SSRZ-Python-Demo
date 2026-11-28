# VRS Calculation Debugging Guide

## Overview

Two comprehensive debugging systems are now available to help you identify calculation errors in your VRS code:

1. **vrs_calculation_debugger.py** - Standalone detailed debugging
2. **vrs_debug_integration.py** - Drop-in integration into your observation synthesis

Both systems compare your VRS calculations against RTKLIB reference values with detailed step-by-step analysis.

---

## Quick Start

### Option 1: Standalone Debugging (Easiest for Testing)

```python
from vrs_calculation_debugger import VRSCalculationDebugger
import time

# Initialize
debugger = VRSCalculationDebugger(
    receiver_lat=49.0589,
    receiver_lon=8.7910,
    receiver_height=253.8
)

# Start
debugger.start()
time.sleep(2)  # Wait for RTKLIB data

# Debug one satellite
result = debugger.debug_satellite_calculation(
    'G01',
    vrs_az=130.5,    # Your VRS azimuth
    vrs_el=60.2,     # Your VRS elevation
    vrs_x=20.1,      # Your VRS X position (Mm)
    vrs_y=11.3,      # Your VRS Y position (Mm)
    vrs_z=13.3       # Your VRS Z position (Mm)
)

# Or debug entire constellation
vrs_observations = {
    'G01': {'az': 130.5, 'el': 60.2, 'x': 20.1, 'y': 11.3, 'z': 13.3},
    'G02': {'az': 136.5, 'el': 30.7, 'x': 20.4, 'y': 17.2, 'z': 2.9},
    'G03': {'az': 339.1, 'el': 80.6, 'x': 14.4, 'y': 2.3, 'z': 22.0},
}

debugger.debug_constellation(vrs_observations)
debugger.print_debug_summary()

# Cleanup
debugger.stop()
```

Output shows:
- Step-by-step calculations (ECEF, ENU transform, Az/El)
- Side-by-side comparison with RTKLIB reference
- Error magnitude and classification (GOOD/WARN/BAD)
- Root cause analysis and recommendations

### Option 2: Integration into VRS Code

Add to your `vrs_observations.py`:

```python
from vrs_debug_integration import VRSDebugIntegration

class VRSObservationSynthesizer:
    def __init__(self, ...):
        # ... existing code ...
        
        # Add this
        self.debug = VRSDebugIntegration(
            receiver_lat=self.receiver_lat,
            receiver_lon=self.receiver_lon,
            receiver_height=self.receiver_height,
            enable_logging=True
        )
        if self.debug.start():
            print("✓ VRS Debug integration enabled")
    
    def synthesize_observations(self, ...):
        # ... your existing code ...
        
        # After computing azimuth, elevation, and ECEF for each satellite:
        if self.debug:
            self.debug.check_satellite(
                sat_id='G01',
                vrs_az=your_az,       # Your computed azimuth
                vrs_el=your_el,       # Your computed elevation
                vrs_x=your_x,         # Your computed X
                vrs_y=your_y,         # Your computed Y
                vrs_z=your_z,         # Your computed Z
                verbose=True          # Show comparison
            )
    
    def cleanup(self):
        if self.debug:
            self.debug.print_summary_report()
            self.debug.stop()
        # ... rest of cleanup ...
```

---

## Output Format

### Single Satellite Debug Output

```
════════════════════════════════════════════════════════════════════════════════════════════════════
DEBUGGING SATELLITE G01
════════════════════════════════════════════════════════════════════════════════════════════════════

  RTKLIB ECEF: X=20.069Mm Y=11.315Mm Z=13.276Mm
  VRS ECEF:    X=20.100Mm Y=11.300Mm Z=13.200Mm
  Error:       dX=0.0km dY=-0.0km dZ=-0.1km

  RTKLIB ENU: E=1234.5m N=5678.9m U=12345.6m
  VRS ENU:    E=1240.2m N=5675.3m U=12340.1m
  ENU Error:  dE=5.7m dN=-3.6m dU=-5.5m

  RTKLIB Az/El: Az=133.0° El=58.1°
  VRS Az/El:    Az=132.5° El=58.5°
  Error:        dAz=-0.5° dEl=0.4° ✓GOOD

  Ephemeris:
    M(mean anom):  -2.850800 rad
    e(eccentric):  0.001468
    i0(inclination): 0.958475 rad
    omega0(RAAN):  -2.645410 rad
    omega(ArgPer): 0.022208 rad
    dt(clock):     0.000000 s

  ERROR ANALYSIS:
    → ECEF error 0.1km suggests:
      - Excellent match (within 100m)
    → Az/El error 0.64° suggests:
      ✓ EXCELLENT - Az/El match within 1°
```

### Summary Report

```
════════════════════════════════════════════════════════════════════════════════════════════════════
VRS DEBUG INTEGRATION - SUMMARY REPORT
════════════════════════════════════════════════════════════════════════════════════════════════════

Satellites Checked: 10
Unique satellites: 10

────────────────────────────────────────────────────────────────────────────────────────────────────
AZIMUTH/ELEVATION ERROR CLASSIFICATION
────────────────────────────────────────────────────────────────────────────────────────────────────

✓ GOOD (<1°):   8  (80.0%)
           Average error: 0.65°

⚠ WARN (1-5°):  2  (20.0%)
           Average error: 2.34°

✗ BAD (>5°):    0  ( 0.0%)

────────────────────────────────────────────────────────────────────────────────────────────────────
ECEF POSITION ERROR CLASSIFICATION
────────────────────────────────────────────────────────────────────────────────────────────────────

✓ GOOD (<10m):   8  (80.0%)
            Average error: 5.3m

✓ OK (<100m):    2  (20.0%)
            Average error: 45.2m

✗ BAD (>100m):   0  ( 0.0%)

────────────────────────────────────────────────────────────────────────────────────────────────────
RECOMMENDATIONS
────────────────────────────────────────────────────────────────────────────────────────────────────

✓ All Az/El calculations match RTKLIB within tolerance!
```

---

## What Each Step Checks

### 1. ECEF Position
- Compares satellite ECEF coordinates (X, Y, Z)
- Calculates distance error in kilometers
- **Errors indicate:** Wrong ephemeris, clock correction issues, or time sync problems

### 2. Receiver Transform
- Converts ECEF offset to ENU (East-North-Up) frame
- Compares receiver to satellite vector transformation
- **Errors indicate:** Coordinate transformation formula bugs or receiver position wrong

### 3. Azimuth/Elevation
- Compares computed azimuth and elevation angles
- Normalizes azimuth wrapping at 0°/360°
- **Errors indicate:** Formula bugs in Az/El computation, or geometry calculation errors

### 4. Ephemeris Parameters
- Displays raw ephemeris parameters (M, e, i0, omega0, omega)
- Reference for verifying ephemeris source correctness
- **Errors indicate:** Wrong ephemeris data or format parsing issues

### 5. Error Analysis
- Automatically identifies likely root causes
- Suggests which files/functions to check
- Provides classification thresholds:
  - **GOOD:** <1° (Az/El), <10m (ECEF)
  - **WARN:** <5° (Az/El), <100m (ECEF)
  - **BAD:** ≥5° (Az/El), ≥100m (ECEF)

---

## Interpreting Results

### ✓ GOOD Result
All calculations match RTKLIB reference within tight tolerance.
- **Action:** Continue testing with more satellites/positions
- **Next:** Verify with real user corrections

### ⚠ WARN Result
Calculations differ from RTKLIB by small amount (1-5°, 10-100m).
- **Action:** Identify if systematic (all satellites same error) or random
- **Next:** Check if error is within acceptable tolerance for your application

### ✗ BAD Result
Large differences from RTKLIB (>5°, >100m).
- **Action:** Review error analysis messages
- **Next:** Check the suggested files/functions for bugs

---

## Common Issues and Solutions

### Large Az/El Error (>5°)
**Likely causes:**
1. **Receiver position wrong** → Check LAT/LON/HEIGHT in main.py
2. **Coordinate formula bug** → Review coordinate_utils.py
3. **ENU transformation issue** → Check ecef_offset_to_enu() function

**Debug steps:**
```python
# Test coordinate_utils functions directly
from coordinate_utils import llh_to_ecef, ecef_offset_to_enu

# Get receiver ECEF
rx, ry, rz = llh_to_ecef(49.0589, 8.7910, 253.8)
print(f"Receiver: {rx}, {ry}, {rz}")

# Get satellite ECEF from cache
sat = cache.get_satellite('G01')
sx, sy, sz = sat['x']*1e6, sat['y']*1e6, sat['z']*1e6

# Test transformation
e, n, u = ecef_offset_to_enu(sx-rx, sy-ry, sz-rz, 49.0589, 8.7910)
print(f"ENU: E={e}, N={n}, U={u}")
```

### Large ECEF Error (>100m)
**Likely causes:**
1. **Wrong ephemeris** → Check ephemeris source and stream
2. **Clock correction not applied** → Review observation synthesis
3. **Time misalignment** → Check synchronization with RTKLIB

**Debug steps:**
```python
# Verify ephemeris is current
sat = cache.get_satellite('G01')
print(f"Ephemeris parameters: {sat['M']}, {sat['e']}, {sat['i0']}")

# Compare with RTKLIB logs
# tail -20 /tmp/rtkrcv.log | grep -i "eph"
```

### Systematic Offset in All Satellites
**Likely causes:**
1. **Receiver position offset** → All satellites shifted by same amount
   - Solution: Check LAT/LON/HEIGHT are correct
2. **Azimuth reference error** → All Az offset by same amount
   - Solution: Check magnetic declination handling

---

## Files Created

| File | Purpose | Size |
|------|---------|------|
| vrs_calculation_debugger.py | Standalone debugger with detailed step-by-step analysis | 800 lines |
| vrs_debug_integration.py | Drop-in integration into VRS code | 400 lines |
| QUICK_START.md | This file - usage guide | - |

---

## Running Tests

### Test 1: Standalone Debug
```bash
cd ~/DEV/Geopp-SSRZ-Python-Demo/src
python3 -c "
from vrs_calculation_debugger import VRSCalculationDebugger
import time

debugger = VRSCalculationDebugger(49.0589, 8.7910, 253.8)
debugger.start()
time.sleep(2)
debugger.debug_satellite_calculation('G01', vrs_az=130.5, vrs_el=60.2)
debugger.print_debug_summary()
debugger.stop()
"
```

### Test 2: Check Your Observations
```bash
python3 << 'EOF'
from vrs_debug_integration import VRSDebugIntegration

debug = VRSDebugIntegration(49.0589, 8.7910, 253.8)
debug.start()

# Your observations
debug.check_satellite('G01', vrs_az=130.5, vrs_el=60.2, vrs_x=20.1, vrs_y=11.3, vrs_z=13.3)
debug.check_satellite('G02', vrs_az=136.5, vrs_el=30.7, vrs_x=20.4, vrs_y=17.2, vrs_z=2.9)

debug.print_summary_report()
debug.stop()
EOF
```

---

## Next Steps

1. **Integration:** Add VRSDebugIntegration to your vrs_observations.py
2. **Synthesis:** Run your observation synthesis with debugging enabled
3. **Analysis:** Check output for GOOD/WARN/BAD classifications
4. **Fix:** Address any issues identified in error analysis
5. **Verify:** Re-run until all satellites are GOOD

---

## Support

For issues:
1. Check the error analysis output - it suggests specific files to review
2. Review coordinate_utils.py for transformation formula bugs
3. Verify RTKLIB stream is running: `python3 -c "import socket; s=socket.socket(); s.connect(('127.0.0.1',2107)); print('✓ Connected')"`
4. Check logfile: `tail -50 /tmp/vrs_observations_debug.log`

**Status:** ✅ Ready to integrate  
**Files:** 1200+ lines of comprehensive debugging code  
**Coverage:** ECEF → ENU → Az/El transformations with step-by-step analysis
