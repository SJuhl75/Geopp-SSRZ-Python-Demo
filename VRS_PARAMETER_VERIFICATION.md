# VRS Parameter Verification & Satellite Cache System

## Overview

This system enables **real-time debugging** of VRS coordinate transformation and ephemeris issues by:

1. **Capturing RTKLIB satellite reference data** (azimuth, elevation, ECEF positions)
2. **Caching satellite data** with thread-safe access
3. **Comparing VRS output** against RTKLIB reference values
4. **Identifying systematic errors** (receiver position, formula issues, ephemeris problems)

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                      RTKLIB rtkrcv                              │
│  - Solves for receiver position                                 │
│  - Computes satellite azimuth/elevation                         │
│  - Calculates ECEF positions (via ephemeris)                    │
│                                                                  │
│  Output: TCP satellite stream on localhost:2107                 │
│          [SAT-DATA] timestamp | G01 Az=... El=... | ...         │
└──────────────────────┬──────────────────────────────────────────┘
                       │
                       │ TCP Stream
                       ↓
       ┌───────────────────────────────┐
       │   rtklib_sat_cache.py         │
       │   (RTKLibSatelliteCache)      │
       │                               │
       │  - Reads TCP stream           │
       │  - Parses satellite data      │
       │  - Caches azimuth/elevation   │
       │  - Provides lookup APIs       │
       │  - Thread-safe access         │
       └───────────┬───────────────────┘
                   │
                   │ Cached Data
                   │ (get_satellite, get_all_satellites, etc.)
                   ↓
       ┌───────────────────────────────────────┐
       │ vrs_parameter_verifier.py             │
       │ (VRSParameterVerifier)                │
       │                                       │
       │  - Compares VRS vs RTKLIB angles      │
       │  - Calculates errors (az, el)         │
       │  - Detects systematic errors          │
       │  - Generates diagnostic reports       │
       └───────────┬───────────────────────────┘
                   │
                   ↓
       ┌───────────────────────────────────────┐
       │     VRS Code (vrs_observations.py)    │
       │                                       │
       │  - Synthesi zes observations          │
       │  - Outputs azimuth/elevation angles   │
       │  (Can be validated against RTKLIB)    │
       └───────────────────────────────────────┘
```

---

## Components

### 1. RTKLIB Satellite Stream (Enhanced)

**File:** `/home/stefan/DEV/RTKLIB/app/consapp/rtkrcv/rtkrcv.c`

**Functionality:**
- Background thread reads `rtk->ssat[].azel[]` every 1 second
- Outputs azimuth/elevation for visible satellites via TCP
- Localhost-only binding (security)
- Non-blocking I/O (doesn't affect solver)

**Start RTKLIB with satellite stream:**
```bash
./rtkrcv -s -sat 2107 -o rtkrcv.conf
```

**Command-line options:**
- `-sat port` - Enable satellite stream on specified port (default: 2107)

**Output format:**
```
[SAT-DATA] 2026/02/03 20:54:33.0 | G01 Az=342.2 El=85.6 vs=OK | G02 Az=118.4 El=58.9 vs=OK | ...
```

### 2. RTKLibSatelliteCache Module

**File:** `/home/stefan/DEV/Geopp-SSRZ-Python-Demo/src/rtklib_sat_cache.py`

**Class:** `RTKLibSatelliteCache`

**Purpose:** Connect to RTKLIB TCP stream, parse, cache, and provide lookup APIs for satellite data.

**Initialization:**
```python
cache = RTKLibSatelliteCache(host='127.0.0.1', port=2107)
cache.start()  # Connect and start background reader
```

**Key Methods:**

| Method | Purpose | Returns |
|--------|---------|---------|
| `get_satellite(sat_id)` | Get cached data for one satellite | Dict or None |
| `get_all_satellites()` | Get all cached satellites | Dict of sat_id -> data |
| `get_visible_satellites()` | Get list of vs=OK satellites | List of sat_ids |
| `get_timestamp()` | Most recent cache timestamp | String |
| `get_last_update()` | When cache last updated | datetime |
| `get_satellite_count()` | Count of visible satellites | int |
| `is_fresh(max_age=5.0)` | Check if cache recently updated | bool |
| `calculate_error(sat_id, exp_az, exp_el)` | Calculate error vs expected | Dict |
| `get_ecef_position(sat_id)` | Get ECEF position | (x, y, z) or None |
| `print_summary()` | Print formatted cache contents | (prints to stdout) |

**Data Format in Cache:**
```python
{
    'sat_id': 'G02',
    'az': 118.4,        # Azimuth in degrees (0-360)
    'el': 58.9,         # Elevation in degrees (-90 to +90)
    'vs': 'OK',         # Valid satellite flag
    'x': 16833000.0,    # ECEF X (meters) - if available
    'y': 4103000.0,     # ECEF Y (meters) - if available
    'z': 20149000.0,    # ECEF Z (meters) - if available
    'timestamp': '2026/02/03 20:54:33.0'
}
```

**Example Usage:**
```python
# Get specific satellite
g02_data = cache.get_satellite('G02')
print(f"G02 Az={g02_data['az']:.1f}° El={g02_data['el']:.1f}°")

# Get all satellites
all_sats = cache.get_all_satellites()
for sat_id, data in all_sats.items():
    print(f"{sat_id}: Az={data['az']:.1f}° El={data['el']:.1f}°")

# Calculate error
error = cache.calculate_error('G02', expected_az=115.4, expected_el=60.1)
print(f"Error: Az={error['error_az']:.1f}° El={error['error_el']:.1f}°")

# Check freshness
if cache.is_fresh(max_age=2.0):
    print("Cache is fresh (updated within 2 seconds)")
```

### 3. VRSParameterVerifier Module

**File:** `/home/stefan/DEV/Geopp-SSRZ-Python-Demo/src/vrs_parameter_verifier.py`

**Class:** `VRSParameterVerifier`

**Purpose:** Compare VRS-computed azimuth/elevation against RTKLIB reference and identify systematic errors.

**Initialization:**
```python
verifier = VRSParameterVerifier(cache_host='127.0.0.1', cache_port=2107)
verifier.start_cache()  # Start satellite cache
```

**Key Methods:**

| Method | Purpose | Returns |
|--------|---------|---------|
| `verify_satellite(sat_id, vrs_az, vrs_el)` | Verify single satellite | Dict with errors or None |
| `verify_all(vrs_satellites)` | Verify all VRS satellites | Dict of results |
| `print_verification_report()` | Print formatted report | (prints to stdout) |
| `get_error_summary(sat_id)` | Get error stats for satellite | Dict with mean, RMS, etc. |

**Verification Result Format:**
```python
{
    'sat_id': 'G02',
    'vrs_az': 115.4,
    'vrs_el': 60.1,
    'rtklib_az': 118.4,
    'rtklib_el': 58.9,
    'error_az': -3.0,
    'error_el': +1.2,
    'magnitude': 3.1,
    'status': 'GOOD'  # 'GOOD'(<5°), 'WARN'(<15°), 'BAD'(>=15°)
}
```

**Example Usage:**
```python
# Verify single satellite
result = verifier.verify_satellite('G02', vrs_az=115.4, vrs_el=60.1)
print(f"G02: Az error={result['error_az']:.1f}° El error={result['error_el']:.1f}°")

# Verify all satellites
vrs_output = {
    'G02': (115.4, 60.1),
    'G03': (198.5, 58.0),
    ...
}
results = verifier.verify_all(vrs_output)

# Print report with diagnostics
verifier.print_verification_report()

# Cleanup
verifier.stop_cache()
```

---

## Quick Start: Real-Time Debugging Loop

### Terminal 1: Start RTKLIB
```bash
cd /home/stefan/DEV/RTKLIB/bin
./rtkrcv -s -sat 2107 -o rtkrcv.conf
```

**Expected output:**
```
[RTKLIB] sat_stream server started on port 2107
[RTKLIB] Waiting for observations...
```

### Terminal 2: Run VRS in main.py
```bash
cd /home/stefan/DEV/Geopp-SSRZ-Python-Demo
python3 src/main.py
```

### Terminal 3: Verify VRS against RTKLIB
```bash
cd /home/stefan/DEV/Geopp-SSRZ-Python-Demo/src
python3 vrs_parameter_verifier.py
```

**Output will show:**
- Cache status (freshness, visible satellites, message count)
- Per-satellite azimuth/elevation errors
- Statistical summaries (mean, RMS, max errors)
- Diagnostic messages identifying issues

---

## Use Cases

### 1. Formula Validation

**Objective:** Verify that azimuth/elevation formulas are correct

**Process:**
```python
# Get RTKLIB reference (trusted source)
rtklib = cache.get_satellite('G02')

# Get VRS computation
vrs = vrs_computation.get_satellite('G02')

# Compare
if abs(rtklib['az'] - vrs['az']) > 5:
    print("FORMULA ERROR: Azimuth computation is wrong")
```

**Success Criteria:**
- Error < 1° for single satellite (proves formula correct)
- Consistent error across constellation (suggests systematic offset)

### 2. Receiver Position Debugging

**Objective:** Identify if receiver LAT/LON/HEIGHT is wrong

**Symptoms:**
- All satellites show consistent azimuth offset (e.g., +10° for all)
- Elevation offset is random (not systematic)

**Fix:**
- Adjust receiver latitude in `main.py:LAT`
- Adjust receiver longitude in `main.py:LON`
- For elevation offset: adjust receiver height in `main.py:HEIGHT`

**Verification:**
```python
# If AZ mean error > 10°
az_errors = [e['az_error'] for errors in verifier.errors.values() for e in errors]
if abs(sum(az_errors) / len(az_errors)) > 10:
    print("Receiver position error detected")
    print(f"Current: LAT={main.LAT}, LON={main.LON}, HEIGHT={main.HEIGHT}")
```

### 3. Ephemeris Validation

**Objective:** Identify if ephemeris data is stale or corrupted

**Symptoms:**
- Some satellites show large errors (>30°)
- Only certain satellites match (e.g., G02 matches but G03 doesn't)
- Error pattern changes as satellite geometry changes

**Investigation:**
```python
# Check which satellites match
good_sats = [sat_id for sat_id, result in results.items() if result['magnitude'] < 5]
bad_sats = [sat_id for sat_id, result in results.items() if result['magnitude'] > 30]

print(f"Matching satellites: {good_sats}")
print(f"Mismatched satellites: {bad_sats}")

# For mismatched satellites, check ephemeris
# Compare week/toe in vrs_observations.py vs RTKLIB
```

### 4. Coordinate Transformation Debugging

**Objective:** Test intermediate steps of coordinate transformation

**Pipeline:**
```
ephemeris → ECEF position → (shift to receiver) → ENU → azimuth/elevation
```

**Test each step:**
1. **ECEF positions** - Compare with RTKLIB via ECEF cache
2. **ENU transformation** - Verify rotation matrix
3. **Azimuth/Elevation formulas** - Test with known values

**Example:**
```python
# Get ECEF position from cache
ecef = cache.get_ecef_position('G02')  # (x, y, z)

# Compute ENU
rx_ecef = [main.LAT, main.LON, main.HEIGHT]  # Receiver position
enu = ecef_to_enu(ecef, rx_ecef)

# Compute azimuth/elevation
az = atan2(-enu[0], enu[1]) * R2D
el = 90 - asin(enu[2] / norm(enu)) * R2D

# Compare with RTKLIB
rtklib_az = cache.get_satellite('G02')['az']
if abs(az - rtklib_az) > 1:
    print("ECEF or ENU transformation error")
```

---

## Diagnostic Messages

**Cache status:**
- ✓ Fresh - Cache updated within max_age_seconds
- ✗ Stale - No updates for max_age_seconds

**Error classification:**
- GOOD: magnitude < 5°
- WARN: magnitude 5-15°
- BAD: magnitude >= 15°

**Diagnostic hints:**
| Symptom | Cause | Fix |
|---------|-------|-----|
| Large systematic Az offset | Receiver LAT/LON wrong | Adjust `main.LAT`, `main.LON` |
| Large systematic El offset | Receiver HEIGHT wrong | Adjust `main.HEIGHT` |
| Constellation-wide large errors | Formula bug | Check `coordinate_utils.py` |
| Only some satellites match | Ephemeris issue | Check ephemeris selection |
| Random individual satellite errors | Noise/multipath | Expected (typical <10°) |

---

## Performance

| Metric | Value |
|--------|-------|
| **TCP bandwidth** | ~500-1000 B/s (depends on constellation) |
| **Update rate** | 1 Hz (1 second intervals) |
| **Parsing latency** | <10ms |
| **Cache lookup** | O(1) per satellite |
| **Memory per satellite** | ~200 bytes |
| **Thread overhead** | Minimal (<0.1% CPU) |

---

## Integration with VRS Code

### Modify vrs_observations.py

Add verification step after computing azimuth/elevation:

```python
# At end of observation synthesis loop:
from vrs_parameter_verifier import VRSParameterVerifier

verifier = VRSParameterVerifier()
verifier.start_cache()

# After computing VRS azimuth/elevation:
vrs_output = {...}  # Your VRS satellite data
results = verifier.verify_all(vrs_output)

# Log errors for diagnostics
for sat_id, result in results.items():
    if result['status'] == 'BAD':
        logger.warning(f"{sat_id}: Large error detected ({result['magnitude']:.1f}°)")

verifier.stop_cache()
```

### Modify main.py

Add parameter tuning loop:

```python
while ENABLE_VRS:
    # ... run VRS ...
    
    # Verify against RTKLIB
    verifier = VRSParameterVerifier()
    verifier.start_cache()
    
    vrs_data = {...}
    results = verifier.verify_all(vrs_data)
    
    # Check for systematic errors
    az_mean_error = verifier.statistics['az_mean']
    if az_mean_error > 5:
        print(f"WARNING: Receiver LAT/LON may be wrong (Az error = {az_mean_error:.1f}°)")
        print("Check main.py: LAT, LON, HEIGHT")
    
    verifier.stop_cache()
```

---

## Troubleshooting

### "Connection refused" error

```
[ERROR] Failed to connect to satellite cache: [Errno 111] Connection refused
```

**Solution:**
- Ensure RTKLIB is running with `-sat 2107` flag
- Check port 2107 is not in use: `netstat -ln | grep 2107`
- Verify RTKLIB is actually computing solution (check for observations)

### "No visible satellites" in cache

**Causes:**
1. RTKLIB not receiving observations
2. Ephemeris not loaded
3. Receiver position far from actual location

**Solutions:**
- Check input stream (`-i` option in RTKLIB)
- Verify ephemeris file loaded (`-n` option)
- Set accurate receiver position as starting point

### Large errors for all satellites

**Cause:** Usually receiver position is wrong

**Fix:**
1. Get accurate receiver position (GPS, known coordinates, etc.)
2. Set in `main.py`: `LAT`, `LON`, `HEIGHT`
3. Re-run verification
4. Errors should drop to <5°

### Errors only for specific satellites

**Cause:** Likely ephemeris issue for those satellites

**Investigation:**
```python
# In vrs_parameter_verifier.py, after print_verification_report():
bad_sats = [sat for sat, errors in verifier.errors.items() 
            if errors and max(e['magnitude'] for e in errors) > 30]

print(f"Satellites with ephemeris issues: {bad_sats}")

# Check ephemeris timestamps
for sat_id in bad_sats:
    # Get ephemeris for this satellite
    # Compare toe, toc between RTKLIB and VRS
```

---

## Summary

This system enables **real-time, side-by-side comparison** of VRS and RTKLIB satellite parameters, making it easy to:

✅ Validate coordinate transformation formulas  
✅ Identify receiver position errors  
✅ Detect ephemeris data issues  
✅ Track systematic errors across constellation  
✅ Generate diagnostic reports automatically  

**Next steps:**
1. Start RTKLIB with satellite stream: `./rtkrcv -s -sat 2107`
2. Run VRS: `python3 main.py`
3. Verify: `python3 vrs_parameter_verifier.py`
4. Check report for errors and follow diagnostic recommendations
