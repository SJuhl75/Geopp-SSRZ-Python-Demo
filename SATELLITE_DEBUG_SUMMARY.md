# Satellite Comparison Debugging Toolkit - Summary

## What Was Created

A comprehensive debugging system to diagnose elevation/azimuth discrepancies between VRS observation generator and RTKLIB receiver.

## Files Created/Modified

### Core Debugging Modules (NEW)

1. **`src/satellite_comparison_debug.py`** (260 lines)
   - `VRSSatelliteDebugger` class - logs VRS-calculated satellite geometry to CSV
   - `RTKLIBSatelliteDebugger` class - logs RTKLIB observations to CSV
   - `SatelliteComparison` class - compares data and generates reports
   - Exports satellite data with timestamps, GPS time, PRN, el/az/cnr

2. **`src/rtklib_extractor.py`** (320 lines)
   - Connects to rtkrcv status socket (localhost:2000)
   - Extracts satellite observations in real-time
   - Writes to CSV for comparison
   - Standalone command-line tool with automatic connection retry

3. **`src/analyze_satellite_comparison.py`** (370 lines)
   - Loads both VRS and RTKLIB CSV files
   - Compares satellite data epoch-by-epoch
   - Computes statistics (mean, median, stdev, max el/az differences)
   - Identifies satellites with large discrepancies
   - Generates JSON report + console summary

4. **`SATELLITE_DEBUG_GUIDE.md`** (comprehensive guide)
   - Detailed setup instructions
   - Problem interpretation guidance
   - Troubleshooting section
   - Advanced debugging techniques
   - Data flow diagram

### Modified Files

1. **`src/vrs_observation_generator.py`**
   - Added import for `satellite_comparison_debug` module
   - Added automatic logging of satellite geometry each epoch
   - Logs GPS, GLONASS, Galileo, BeiDou satellites to CSV
   - No performance impact (logging is non-blocking)

### Scripts

1. **`start_satellite_debug.sh`** (executable)
   - One-command launch of entire debugging session
   - Collects data for configurable duration (default 60s)
   - Automatically runs analysis
   - Provides summary of results

## Quick Start

### Minimal Setup (60 seconds)

```bash
# Terminal 1: Start VRS + RTKLIB + Analysis
cd /home/stefan/DEV/Geopp-SSRZ-Python-Demo
./start_satellite_debug.sh 60

# Terminal 2: Ensure RTKLIB is running
cd /home/stefan/DEV/RTKLIB/bin
./rtkrcv -c /path/to/rtkrcv_vrs_test.conf
```

### Manual Setup (more control)

```bash
# Terminal 1: Start VRS system
cd /home/stefan/DEV/Geopp-SSRZ-Python-Demo
python src/main.py

# Terminal 2: Start RTKLIB
cd /home/stefan/DEV/RTKLIB/bin
./rtkrcv -c /path/to/rtkrcv_vrs_test.conf

# Terminal 3: Start data extractor
cd /home/stefan/DEV/Geopp-SSRZ-Python-Demo/src
python rtklib_extractor.py --host 127.0.0.1 --port 2000 --output-dir .

# Wait 30-60 seconds, then in Terminal 4:
cd /home/stefan/DEV/Geopp-SSRZ-Python-Demo/src
python analyze_satellite_comparison.py \
  --vrs vrs_satellites_debug.csv \
  --rtklib rtklib_satellites_debug.csv \
  --output satellite_comparison_analysis.json
```

## Output Files

### CSV Files (Real-time Data Logs)

**`vrs_satellites_debug.csv`** - VRS-calculated satellites
```
timestamp,gps_week,gps_sow,constellation,prn,elevation_deg,azimuth_deg,cnr_dbhz,description
2026-01-28T22:15:30.123456,2328,86130.12,GPS,1,45.23,120.45,42.5,VRS-computed
2026-01-28T22:15:30.123456,2328,86130.12,GPS,2,32.10,205.30,41.2,VRS-computed
...
```

**`rtklib_satellites_debug.csv`** - RTKLIB observations
```
timestamp,gps_week,gps_sow,constellation,prn,elevation_deg,azimuth_deg,cnr_dbhz,solution_status,description
2026-01-28T22:15:30.234567,2328,86130.12,GPS,1,45.71,122.20,42.3,single,RTKLIB-received
2026-01-28T22:15:30.234567,2328,86130.12,GPS,2,31.85,203.80,41.0,single,RTKLIB-received
...
```

### JSON Report

**`satellite_comparison_analysis.json`** - Statistical analysis
```json
{
  "timestamp": "2026-01-28T22:20:45.123456",
  "summary": {
    "total_epochs": 45,
    "total_comparisons": 318,
    "elevation": {
      "mean_diff_deg": "-0.512",
      "median_diff_deg": "-0.450",
      "stdev_deg": "1.234",
      "max_abs_diff_deg": "4.56",
      "min_abs_diff_deg": "0.01"
    },
    "azimuth": {
      "mean_diff_deg": "+2.145",
      "median_diff_deg": "+1.980",
      "stdev_deg": "3.456",
      "max_abs_diff_deg": "8.90",
      "min_abs_diff_deg": "0.02"
    }
  },
  "epochs": [...],
  "satellites": {...}
}
```

## Interpreting Results

### Good Results (geometry synchronized)
```
Elevation: mean_diff = ±0.3° to ±0.5° (< 1°)
Azimuth:   mean_diff = ±0.5° to ±2.0° (< 3°)
Flags:     No LARGE discrepancies
```
→ **Action**: VRS position is synchronized correctly

### Bad Results (geometry misaligned)
```
Elevation: mean_diff = +2.5° to +5.0° (> 2°)
Azimuth:   mean_diff = ±5.0° to ±10.0° (> 5°)
Flags:     Multiple satellites with LARGE discrepancies
```
→ **Action**: Check VRS position synchronization, height offset

## Debugging Workflow

```
1. Run satellite debug session (creates CSVs + JSON)
              ↓
2. Review satellite_comparison_analysis.json
              ↓
3. Identify pattern (e.g., all el too high, az systematically off)
              ↓
4. Hypothesis (e.g., VRS height 100m vs actual 233m)
              ↓
5. Fix code (e.g., vrs_height = HEIGHT)
              ↓
6. Re-run debug session
              ↓
7. Compare before/after JSON reports
              ↓
8. Verify RTKLIB positioning improves
```

## Common Patterns & Fixes

| Pattern | Diagnosis | Fix |
|---------|-----------|-----|
| Elevation: +3.0° | VRS height too low | Update `vrs_height = HEIGHT` |
| Elevation: -3.0° | VRS height too high | Check HEIGHT value in main.py |
| Azimuth: +5.0° | Coordinate frame issue | Verify WGS84 geodetic system |
| El: +/-2.0°, Az: +/-8.0° | VRS position different from rover | Sync `vrs_lat/lon/height` with `LAT/LON/HEIGHT` |
| Some sats missing | Horizon masking | Check `MINELEV` in rtkrcv_vrs_test.conf |

## Console Output Examples

### Successful Collection

```
[VRS-DEBUG] Opened CSV: ./vrs_satellites_debug.csv
[RTKLIB-EXTRACT] Connected to 127.0.0.1:2000
[RTKLIB-EXTRACT] Running continuously (press Ctrl+C to stop)...
[ANALYSIS] Loaded 45 epochs from VRS CSV
[ANALYSIS] Loaded 45 epochs from RTKLIB CSV
[ANALYSIS] Comparing 45 common epochs...
[ANALYSIS] Report written to satellite_comparison_analysis.json
```

### Connection Issues

```
[RTKLIB-EXTRACT] Failed to connect: Connection refused
[RTKLIB-EXTRACT] Reconnecting (1/5)...
```
→ Ensure RTKLIB is running on port 2000

### No Satellites Logged

```
[ANALYSIS] Loaded 0 epochs from VRS CSV
```
→ Check that OSR has satellites (look for `[VRS-OBS-GEN]` messages)

## Integration with Main System

The debugging system integrates seamlessly:

```
do_ssrz_demo.py (SSRZ decoder)
    ↓
OSR (satellite positions)
    ↓
vrs_observation_generator.py
    ├─→ [NEW] Logs to CSV
    ├─→ VRS NTRIP server (MT1002)
    └─→ [EXISTING] Real-time synthesis
```

No changes to SSRZ decoding or VRS synthesis logic—purely logging.

## Limitations & Notes

1. **GPS Time Requirement**: Systems must have synchronized clocks
2. **RTKLIB Socket Parsing**: Currently parses simplified format (may need tuning)
3. **One Epoch At A Time**: Debugger logs one epoch per synthesis iteration
4. **No Filtering**: All satellites logged (even below horizon)
5. **Manual Sync**: User must keep terminals running long enough to collect data

## Future Enhancements

- [ ] Real-time graphical comparison (matplotlib)
- [ ] Automated problem detection & suggestions
- [ ] Better RTKLIB socket parser (handle all rtkrcv formats)
- [ ] Integration with RTKLIB C API (for direct satellite extraction)
- [ ] Web dashboard for live monitoring
- [ ] Automatic PDF report generation

## Testing

Recommended test sequence:

1. **Positive Test**: Verify logging works with RTKLIB running
   ```bash
   ./start_satellite_debug.sh 30
   # Check that both CSVs have data
   wc -l vrs_satellites_debug.csv rtklib_satellites_debug.csv
   ```

2. **Comparison Test**: Analyze valid data
   ```bash
   python src/analyze_satellite_comparison.py \
     --vrs vrs_satellites_debug.csv \
     --rtklib rtklib_satellites_debug.csv
   # Should see Summary Statistics section
   ```

3. **Error Handling**: Test with RTKLIB offline
   ```bash
   # Kill RTKLIB, then run extractor
   python src/rtklib_extractor.py --host 127.0.0.1 --port 2000
   # Should show reconnection messages
   ```

## References

- **SATELLITE_DEBUG_GUIDE.md** - Comprehensive debugging guide
- **vrs_observation_generator.py** - Satellite logging integration point
- **rtklib_extractor.py** - RTKLIB data extraction
- **satellite_comparison_debug.py** - Core debugging classes

## Summary

This toolkit provides the necessary infrastructure to:
✅ Log VRS-calculated satellite geometry in real-time
✅ Extract RTKLIB observations from status socket
✅ Compare data epoch-by-epoch with statistical analysis
✅ Identify systematic el/az discrepancies
✅ Support hypothesis testing and validation

**Next step**: Run the first debugging session to identify the source of el/az discrepancies.
