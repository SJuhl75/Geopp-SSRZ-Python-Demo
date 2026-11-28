# VRS Code Integration - Comprehensive Debugging System

## System Ready ✅

Your VRS code now has access to comprehensive debugging tools that compare calculations against RTKLIB reference values. This will help identify exactly where errors originate in your coordinate transformations and observation synthesis.

---

## What's Available

### 1. **vrs_calculation_debugger.py** (800 lines)
Detailed step-by-step debugger showing:
- ECEF position comparison
- Receiver coordinate transformation (ECEF → ENU)
- Azimuth/Elevation calculation
- Ephemeris parameter display
- Automatic error analysis and root cause suggestions

### 2. **vrs_debug_integration.py** (400 lines)
Drop-in integration module with:
- Simple API for checking individual satellites
- Automatic error tracking and statistics
- Comprehensive summary report generation
- Integrates seamlessly with existing code

### 3. **Port 2107 Real-time Stream**
RTKLIB satellite stream providing:
- [SAT-DATA] messages: Azimuth/Elevation every 1 second
- [RTKRCV-SAT-ECEF] messages: ECEF + ephemeris every 1 second
- Real GPS constellation data (10+ visible satellites)
- Complete ephemeris parameters (M, e, i0, omega0, omega)

---

## How to Integrate (3 Steps)

### Step 1: Start RTKLIB Stream
```bash
cd /home/stefan/DEV/RTKLIB/bin
./rtkrcv -s -sat 2107 -o ~/DEV/Geopp-SSRZ-Python-Demo/rtkrcv_local.conf &
```

Verify: `python3 -c "import socket; s=socket.socket(); s.connect(('127.0.0.1',2107)); print('✓ Connected')"`

### Step 2: Add Import to Your VRS Code

In `vrs_observations.py` (or wherever you compute observations):

```python
# At top of file
from vrs_debug_integration import VRSDebugIntegration

# In your VRSObservationSynthesizer.__init__():
self.debug = VRSDebugIntegration(
    receiver_lat=49.0589,      # Your receiver position
    receiver_lon=8.7910,
    receiver_height=253.8,
    enable_logging=True,
    logfile='/tmp/vrs_debug.log'
)
if self.debug.start():
    print("✓ VRS Debug integration started")
else:
    print("⚠ Warning: Could not start VRS debugging (RTKLIB not available)")
    self.debug = None
```

### Step 3: Call Debugger in Observation Synthesis

After computing azimuth, elevation, and ECEF for each satellite:

```python
# After computing your VRS values for satellite G01:
vrs_az = compute_azimuth(...)
vrs_el = compute_elevation(...)
vrs_x, vrs_y, vrs_z = get_ecef_position(...)

# Check against RTKLIB reference
if self.debug:
    self.debug.check_satellite(
        'G01',
        vrs_az=vrs_az,
        vrs_el=vrs_el,
        vrs_x=vrs_x / 1e6,        # Convert to Megameters if needed
        vrs_y=vrs_y / 1e6,
        vrs_z=vrs_z / 1e6,
        verbose=True              # Set False to reduce output
    )
```

### Step 4: Print Report at Shutdown

In your cleanup/shutdown code:

```python
def cleanup(self):
    # ... other cleanup ...
    
    if self.debug:
        print("\n✓ Generating VRS debug report...")
        self.debug.print_summary_report()
        self.debug.stop()
```

---

## Output Format Examples

### Single Satellite Check (verbose=True)

```
[G01] Calculation Check at 2026-02-03T23:18:05

  Az/El:
    RTKLIB: Az= 133.02°  El= 58.12°
    VRS:    Az= 132.76°  El= 58.45°
    Error:  dAz= -0.26°  dEl= +0.33° (mag=0.42°) ✓ GOOD

  ECEF:
    RTKLIB: X= 20.069Mm  Y= 11.315Mm  Z= 13.276Mm
    VRS:    X= 20.080Mm  Y= 11.308Mm  Z= 13.283Mm
    Error:  0.015km ✓ GOOD
```

### Summary Report (After Processing Constellation)

```
════════════════════════════════════════════════════════════════════════════════════════════════════
VRS DEBUG INTEGRATION - SUMMARY REPORT
════════════════════════════════════════════════════════════════════════════════════════════════════

Satellites Checked: 10
Unique satellites: 10

────────────────────────────────────────────────────────────────────────────────────────────────────
AZIMUTH/ELEVATION ERROR CLASSIFICATION
────────────────────────────────────────────────────────────────────────────────────────────────────

✓ GOOD (<1°):   9  (90.0%)
           Average error: 0.58°

⚠ WARN (1-5°):  1  (10.0%)
           Average error: 2.34°

✗ BAD (>5°):    0  ( 0.0%)

────────────────────────────────────────────────────────────────────────────────────────────────────
ECEF POSITION ERROR CLASSIFICATION
────────────────────────────────────────────────────────────────────────────────────────────────────

✓ GOOD (<10m):   9  (90.0%)
            Average error: 4.2m

✓ OK (<100m):    1  (10.0%)
            Average error: 52.1m

✗ BAD (>100m):   0  ( 0.0%)

────────────────────────────────────────────────────────────────────────────────────────────────────
RECOMMENDATIONS
────────────────────────────────────────────────────────────────────────────────────────────────────

✓ All Az/El calculations match RTKLIB within tolerance!
```

---

## Error Classification

### Azimuth/Elevation Errors

| Error Magnitude | Status | Meaning |
|-----------------|--------|---------|
| < 1° | ✓ GOOD | Perfect match - formulas are correct |
| 1-5° | ⚠ WARN | Minor errors - acceptable for most uses |
| > 5° | ✗ BAD | Formula error - requires investigation |

### ECEF Position Errors

| Error Distance | Status | Meaning |
|-----------------|--------|---------|
| < 10m | ✓ GOOD | Excellent accuracy |
| 10-100m | ✓ OK | Good accuracy |
| > 100m | ✗ BAD | Investigate ephemeris/formula |

---

## Debugging Workflow

### When You See ✗ BAD Errors

1. **Check error analysis output** - it suggests likely causes
2. **Review suggested files:**
   - ECEF error → Check ephemeris source, clock correction
   - Az/El error → Check coordinate_utils.py, receiver position
3. **Test with debugger:**
   ```python
   from vrs_calculation_debugger import VRSCalculationDebugger
   
   debugger = VRSCalculationDebugger(49.0589, 8.7910, 253.8)
   debugger.start()
   debugger.debug_satellite_calculation('G01', vrs_az=..., vrs_el=...)
   debugger.stop()
   ```
4. **Check logfile:** `tail -100 /tmp/vrs_debug.log`

### When You See ⚠ WARN Errors

1. **Analyze pattern** - systematic or random?
   - Systematic (all sats same error) → receiver position likely wrong
   - Random → ephemeris or formula issue
2. **Verify receiver position:**
   ```python
   from coordinate_utils import llh_to_ecef
   x, y, z = llh_to_ecef(49.0589, 8.7910, 253.8)
   print(f"Receiver: {x}, {y}, {z}")
   ```
3. **Check coordinate transformations:**
   ```python
   from coordinate_utils import ecef_offset_to_enu
   e, n, u = ecef_offset_to_enu(dx, dy, dz, lat, lon)
   ```

---

## Files Summary

| File | Lines | Purpose |
|------|-------|---------|
| vrs_calculation_debugger.py | 820 | Detailed step-by-step debugging |
| vrs_debug_integration.py | 400 | Drop-in integration module |
| VRS_DEBUG_GUIDE.md | 300 | Usage guide (this file) |
| Port 2107 Stream | Real-time | RTKLIB reference data |

**Total:** 1500+ lines of comprehensive debugging code

---

## Data Flow

```
RTKLIB (port 2107)
    ├─ [SAT-DATA] messages (Az/El, 1 Hz)
    ├─ [RTKRCV-SAT-ECEF] messages (ECEF + ephemeris, 1 Hz)
    │
    ↓
RTKLibSatelliteCacheV2
    ├─ Parses both message types
    ├─ Caches 10+ satellites
    ├─ Provides O(1) lookup
    │
    ↓
VRSCalculationDebugger / VRSDebugIntegration
    ├─ Gets reference from cache
    ├─ Compares with VRS calculations
    ├─ Analyzes errors step-by-step
    ├─ Generates reports
    │
    ↓
Your VRS Code
    ├─ Receives detailed comparison
    ├─ Identifies error sources
    ├─ Fixes formulas/parameters
```

---

## Quick Test

Without modifying your main code, test the system:

```bash
cd ~/DEV/Geopp-SSRZ-Python-Demo/src

# Test 1: Standalone debugger
python3 vrs_calculation_debugger.py

# Test 2: Integration module
python3 << 'EOF'
from vrs_debug_integration import VRSDebugIntegration
import time

debug = VRSDebugIntegration(49.0589, 8.7910, 253.8)
debug.start()
time.sleep(2)

# Get reference
cache = debug.debugger.cache
sat = cache.get_satellite('G01')

if sat:
    # Check with 0.5° error for demo
    debug.check_satellite('G01', 
        vrs_az=sat['az']+0.5, 
        vrs_el=sat['el']+0.3,
        vrs_x=sat['x'], 
        vrs_y=sat['y'], 
        vrs_z=sat['z']
    )
    debug.print_summary_report()

debug.stop()
EOF
```

---

## Next Steps

1. ✅ **Port 2107 running with real data** - verified with 10+ satellites
2. ✅ **Cache modules created** - parse [SAT-DATA] and [RTKRCV-SAT-ECEF]
3. ✅ **Debuggers ready** - detailed analysis and integration versions
4. 📋 **Integrate into your code** - add 3 imports and 2 method calls
5. 🔍 **Run observations with debugging** - see real-time comparison
6. 🐛 **Fix identified issues** - debug report shows exact problems
7. ✓ **Validate solution** - all satellites GOOD classification

---

## Support & Troubleshooting

### RTKLIB Not Listening on Port 2107

```bash
# Restart RTKLIB
cd /home/stefan/DEV/RTKLIB/bin
./rtkrcv -s -sat 2107 -o ~/DEV/Geopp-SSRZ-Python-Demo/rtkrcv_local.conf

# Verify it's listening
ps aux | grep "rtkrcv.*-sat"
```

### No Satellite Data

```bash
# Check RTKLIB logs
tail -20 /tmp/rtkrcv.log | grep -i "eph\|ntrip"

# Verify ephemeris stream is enabled in config
grep "inpstr2" ~/DEV/Geopp-SSRZ-Python-Demo/rtkrcv_local.conf
```

### Debug Logging Not Working

Check the logfile:
```bash
tail -50 /tmp/vrs_debug.log
```

---

## Status

✅ System fully operational  
✅ Real GNSS data flowing (10+ satellites)  
✅ All 10 satellite parameters cached  
✅ Ready for integration into VRS code  
✅ Comprehensive error analysis available  

---

**Integration Difficulty:** Low (3 simple steps)  
**Debugging Power:** High (step-by-step analysis)  
**Time to Value:** Minutes (immediate feedback on calculations)
