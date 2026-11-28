# Satellite Comparison Debugging Guide

## Overview

This debugging toolkit helps diagnose elevation/azimuth discrepancies between:
1. **VRS Observation Generator** - Calculates satellite geometry at VRS position (49.059°N, 8.791°E, 233m)
2. **RTKLIB Receiver** - Receives and processes observations at same position

## Problem Statement

Currently observing large el/az differences (3-4x factor) between VRS-calculated geometry and RTKLIB observations. This can cause:
- Positioning errors (wrong altitude, lat/lon)
- Satellite rejection due to geometry mismatch
- Solution convergence failures

## Components

### 1. VRS Satellite Debugger (`satellite_comparison_debug.py`)
- **Class**: `VRSSatelliteDebugger`
- **Output**: `vrs_satellites_debug.csv`
- **Captures**: Satellite data AFTER VRS calculation but BEFORE RTKLIB receives it
- **Fields**: timestamp, gps_week, gps_sow, constellation, prn, elevation_deg, azimuth_deg, cnr_dbhz

### 2. RTKLIB Satellite Extractor (`rtklib_extractor.py`)
- **Connects to**: rtkrcv status socket (default: 127.0.0.1:2000)
- **Output**: `rtklib_satellites_debug.csv`
- **Captures**: Satellite observations AS RECEIVED by RTKLIB
- **Fields**: Same as VRS but includes solution_status

### 3. Satellite Comparison Analyzer (`analyze_satellite_comparison.py`)
- **Compares**: VRS vs RTKLIB data
- **Output**: `satellite_comparison_analysis.json` + console summary
- **Metrics**: Mean/median/max elevation and azimuth discrepancies

## Setup & Usage

### Step 1: Start VRS System with Debugging

The VRS system automatically logs to CSV when `satellite_comparison_debug` module is available:

```bash
cd /home/stefan/DEV/Geopp-SSRZ-Python-Demo
python src/main.py &
```

This will create `vrs_satellites_debug.csv` in the current directory.

### Step 2: Start RTKLIB Receiver

```bash
cd /home/stefan/DEV/RTKLIB/bin
./rtkrcv -c /path/to/rtkrcv_vrs_test.conf
```

Configure `rtkrcv_vrs_test.conf` to:
- Connect to VRS NTRIP server: `ntrip://127.0.0.1:2103/VRS`
- Enable status socket on port 2000 (default)
- Run in real-time mode

### Step 3: Start RTKLIB Data Extraction

In a new terminal:

```bash
cd /home/stefan/DEV/Geopp-SSRZ-Python-Demo/src
python rtklib_extractor.py --host 127.0.0.1 --port 2000 --output-dir .
```

This will create `rtklib_satellites_debug.csv` in the current directory.

### Step 4: Analyze Results

Wait 30-60 seconds for data collection, then:

```bash
cd /home/stefan/DEV/Geopp-SSRZ-Python-Demo/src
python analyze_satellite_comparison.py \
  --vrs vrs_satellites_debug.csv \
  --rtklib rtklib_satellites_debug.csv \
  --output satellite_comparison_analysis.json
```

This generates:
- **Console output**: Summary statistics and sample epoch comparison
- **JSON report**: Detailed analysis with all discrepancies

## Expected Output Example

```
================================================================================
SATELLITE COMPARISON ANALYSIS
================================================================================

Summary Statistics:
  Total Epochs: 25
  Total Comparisons: 127

Elevation Discrepancy:
  mean_diff_deg: -0.523
  median_diff_deg: -0.450
  stdev_deg: 1.234
  max_abs_diff_deg: 4.56
  min_abs_diff_deg: 0.01

Azimuth Discrepancy:
  mean_diff_deg: +2.145
  median_diff_deg: +1.980
  stdev_deg: 3.456
  max_abs_diff_deg: 8.90
  min_abs_diff_deg: 0.02

================================================================================
SATELLITES WITH LARGE DISCREPANCIES:
================================================================================

PRN01: 3 occurrences
  El range: -2.50° to +1.20°
  Az range: +5.40° to +8.90°

PRN12: 2 occurrences
  El range: -3.80° to -1.20°
  Az range: +6.70° to +7.20°

================================================================================
SAMPLE EPOCH COMPARISON (Last Epoch):
================================================================================

Epoch 2300_45123.0:
  Common satellites: 8
  VRS only: 0
  RTKLIB only: 0

PRN Const  VRS El  RTK El    ΔEl VRS Az  RTK Az    ΔAz     Flag
------------------------------------------------------------------------
  1 GPS    45.23   45.71  -0.48   120.5   122.2   +1.70        
  2 GPS    32.10   31.85  +0.25   205.3   203.8   +1.50        
  3 GPS    18.50   18.45  +0.05    45.2    47.8   +2.60        
  5 GPS    55.80   60.50  -4.70   340.1   335.2   +4.90    LARGE
  7 GPS    28.30   25.10  +3.20    95.5   100.2   +4.70    LARGE
 ...
```

## Interpreting Results

### Good News (Small Discrepancies)
- **Mean elevation difference < 0.5°**: Geometry is well-aligned
- **Mean azimuth difference < 2°**: No systematic azimuth error
- **No LARGE flags**: No satellites with >5° el or >10° az difference

### Bad News (Large Discrepancies)
- **Mean elevation difference > 2°**: Indicates position mismatch
- **Specific satellites flagged LARGE**: Those satellites have geometry mismatch
- **Consistent sign (all positive or all negative)**: Systematic error (height offset?)

## Common Issues & Solutions

### Issue 1: "Large Elevation Discrepancies" (e.g., mean = +3.5°)

**Diagnosis**: VRS is computing lower elevations than RTKLIB observes

**Root Causes**:
1. **Height offset**: VRS position height ≠ actual rover height
   - Fix: Verify `HEIGHT=233.0` in main.py matches rover actual height
2. **VRS position not synchronized**: Using different positions for synthesis
   - Fix: Check that vrs_lat/vrs_lon/vrs_height match LAT/LON/HEIGHT

**Test**:
```bash
grep -n "VRS.*Position:" src/main.py
grep -n "Initialized for VRS position" src/vrs_observation_generator.py
```

Should show: `49.059000°, 8.791000°, 233.0m` in both

### Issue 2: "Large Azimuth Discrepancies" (e.g., mean = +8.0°)

**Diagnosis**: VRS computing azimuths systematically off from RTKLIB

**Root Causes**:
1. **Coordinate frame mismatch**: WGS84 vs local frame
   - Check: Both should use WGS84 geodetic coordinates
2. **Azimuth reference**: Grid north vs magnetic north
   - Fix: Ensure both use grid north (astro), not magnetic

**Test**:
```bash
grep -n "azimuth\|az_deg" src/vrs_observations.py | head -20
```

### Issue 3: "Horizon Masking Mismatch"

**Diagnosis**: Different satellites visible in VRS vs RTKLIB

**Root Causes**:
1. **Different horizon masks**: VRS using 0° vs RTKLIB using 5°
   - Fix: Verify `MINELEV` setting in rtkrcv_vrs_test.conf matches VRS

**Test**:
```bash
grep -n "MINELEV\|horizon\|elev" src/vrs_observations.py
```

## Advanced Debugging

### 1. Check VRS Position Synchronization

```python
# In src/main.py, around line 546:
print(f"[VRS-SYNC] LAT={LAT}, LON={LON}, HEIGHT={HEIGHT}")
print(f"[VRS-SYNC] VRS lat={vrs_lat}, vrs_lon={vrs_lon}, vrs_height={vrs_height}")
# These should be identical!
```

### 2. Check Elevation Calculation

Add debug output to `vrs_observations.py`:

```python
# In _el_az_from_positions():
el_vrs = np.degrees(np.arctan2(u, np.hypot(e, n)))
print(f"[EL-DEBUG] Satellite {sat_id}: e={e:.0f}m n={n:.0f}m u={u:.0f}m -> el={el_vrs:.2f}°")
```

### 3. Monitor CSV Size

```bash
# Check VRS CSV growth
watch -n 5 "wc -l vrs_satellites_debug.csv rtklib_satellites_debug.csv"

# Sample VRS data
head -20 vrs_satellites_debug.csv
head -20 rtklib_satellites_debug.csv
```

### 4. Real-Time Comparison

While systems are running:

```bash
# Terminal 1: Monitor VRS satellites
tail -f vrs_satellites_debug.csv | grep -v "^timestamp" | awk -F',' '{print $4":"$5, "el="$6, "az="$7}' | sort

# Terminal 2: Monitor RTKLIB satellites  
tail -f rtklib_satellites_debug.csv | grep -v "^timestamp" | awk -F',' '{print $4":"$5, "el="$6, "az="$7}' | sort

# Compare side-by-side
```

## Data Flow

```
┌──────────────┐
│  SSRZ Decoder│ (do_ssrz_demo.py)
│   OSR→CSI    │
└──────┬───────┘
       │
       ├──────────────────────────┐
       │                          │
       v                          v
┌──────────────────┐      ┌──────────────────────┐
│  VRS Correction  │      │ VRS Obs Generator    │
│  Provider        │      │ (vrs_observation_    │
│ (SSRZ→grid)      │      │  generator.py)       │
└────────┬─────────┘      └──────────┬───────────┘
         │                           │
         │                           v
         │                  ┌─────────────────┐
         │                  │ Satellite Debug │
         │                  │ CSV Export      │
         │                  │ (el,az,cnr)     │
         │                  └────────┬────────┘
         │                           │
         │                           v
         │                  ┌─────────────────────────┐
         │                  │ vrs_satellites_debug.csv│
         │                  └─────────────────────────┘
         │
         v
┌──────────────────┐
│ VRS NTRIP Server │
│ (MT1005,MT1002)  │
└────────┬─────────┘
         │
         v
    ┌─────────────────────┐
    │ Network (localhost) │
    └─────────┬───────────┘
              │
              v
    ┌──────────────────┐
    │  RTKLIB rtkrcv   │
    │  (receiver.py)   │
    └────────┬─────────┘
             │
             v
    ┌──────────────────────┐
    │ Status Socket (:2000)│
    └────────┬─────────────┘
             │
             v
    ┌──────────────────────┐
    │ RTKLIB Extractor     │
    │(rtklib_extractor.py) │
    └────────┬─────────────┘
             │
             v
    ┌──────────────────────┐
    │rtklib_satellites_    │
    │debug.csv             │
    └──────────────────────┘
```

## Files Reference

| File | Purpose | Creator |
|------|---------|---------|
| `satellite_comparison_debug.py` | Core debugging classes | Generated by tool |
| `vrs_observation_generator.py` | Modified to log satellites | Updated with logging calls |
| `rtklib_extractor.py` | Extract RTKLIB socket data | Generated by tool |
| `analyze_satellite_comparison.py` | Analysis & reporting | Generated by tool |
| `vrs_satellites_debug.csv` | VRS satellite log | Created at runtime |
| `rtklib_satellites_debug.csv` | RTKLIB satellite log | Created by extractor |
| `satellite_comparison_analysis.json` | Analysis report | Created by analyzer |

## Troubleshooting

### "No common epochs found"
- **Cause**: VRS and RTKLIB using different GPS weeks/times
- **Fix**: Ensure system time is synchronized (`ntpdate`, `timedatectl`)
- **Check**: `tail vrs_satellites_debug.csv | cut -d',' -f2,3`

### "No satellites in VRS CSV"
- **Cause**: VRS observation generator not getting satellite data
- **Fix**: Check that OSR (from SSRZ decoder) has satellites
- **Debug**: Look for `[VRS-OBS-GEN]` messages in main.py output

### "RTKLIB extractor timeout"
- **Cause**: rtkrcv not listening on port 2000
- **Fix**: Add `-e :2000` to rtkrcv command line
- **Check**: `netstat -tlnp | grep 2000`

### "Cannot import satellite_comparison_debug"
- **Cause**: File not in Python path
- **Fix**: Ensure you're in `/src` directory when running scripts
- **Check**: `ls satellite_comparison_debug.py` (should exist)

## Next Steps

After identifying the discrepancy source:

1. **Document findings** in comment
2. **Implement fix** (e.g., synchronize VRS position)
3. **Re-run analysis** to validate fix
4. **Compare before/after** JSON reports
5. **Verify RTKLIB positioning** improves with fix

## Contact & Issues

For issues with the debugging toolkit, check:
- `[VRS-DEBUG]` console messages
- `[RTKLIB-EXTRACT]` console messages  
- CSV file format and contents
- GPS time synchronization across systems
