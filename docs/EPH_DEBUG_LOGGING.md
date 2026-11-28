# Ephemeris Debug Output & JSON Logging

## Feature Overview

Track and display available satellites per constellation with visual indicators and optional JSON file logging.

## Usage

### Enable Console Debug Output

```python
ssrz_demo(..., enable_vrs=True, eph_debug=True)
```

**Console output:**
```
[EPH] G ✓✓✓✓✓✓✓✓       (G05 G16 G18 G23 G26 G27 G29 G31)
[EPH] R ✓✓✓✓✓✓         (R02 R09 R16 R18 R19 R20)
[EPH] E ✓✓✓✓✓✓         (E02 E10 E11 E12 E25 E33)
```

### Enable JSON File Logging

```python
ssrz_demo(..., enable_vrs=True, eph_debug=True, eph_json_file='ephemeris_status.json')
```

**JSON output** (`ephemeris_status.json`):
```json
{
  "timestamp": "2026-01-20T16:03:31.123456",
  "ephemeris": {
    "GPS": ["G05", "G16", "G18", "G23", "G26", "G27", "G29", "G31"],
    "GLONASS": ["R02", "R09", "R16", "R18", "R19", "R20"],
    "Galileo": ["E02", "E10", "E11", "E12", "E25", "E33"],
    "BeiDou": []
  }
}
```

### Disable Debug Output (Default)

```python
ssrz_demo(..., enable_vrs=True)
# eph_debug defaults to False, no output generated
```

## Parameters

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `eph_debug` | bool | False | Print ephemeris indicators to console |
| `eph_json_file` | str | None | Path to JSON file for ephemeris logging (or None for no file) |

## Output Format

### Console Format
```
[EPH] <GNSS> <Indicators> (<Satellite List>)

<GNSS>:     G (GPS), R (GLONASS), E (Galileo), C (BeiDou)
<Indicators>: One ✓ per satellite
<Satellite List>: Space-separated G01, G02, ... format
```

**Example:**
```
[EPH] G ✓✓✓✓✓✓✓✓       (G05 G16 G18 G23 G26 G27 G29 G31)
```
- 8 GPS satellites available (8 ✓ symbols)
- Satellites: G05, G16, G18, G23, G26, G27, G29, G31

### JSON Schema
```json
{
  "timestamp": "ISO 8601 UTC timestamp",
  "ephemeris": {
    "GPS": ["string array of G satellites"],
    "GLONASS": ["string array of R satellites"],
    "Galileo": ["string array of E satellites"],
    "BeiDou": ["string array of C satellites"]
  }
}
```

## Combined Usage Examples

### Example 1: Debug Console Only
```python
ssrz_demo(..., enable_vrs=True, 
           vrs_constellations={'gps':True, 'glonass':True, 'galileo':True},
           eph_debug=True)
```

Output to console every time observations are sent:
```
[VRS-OBS-SENT] [12.3s] Sent 1001+1002,1009,1021 for 24 satellites [INTERVAL_2.0s]
[EPH] G ✓✓✓✓✓✓✓✓       (G05 G16 G18 G23 G26 G27 G29 G31)
[EPH] R ✓✓✓✓✓✓         (R02 R09 R16 R18 R19 R20)
[EPH] E ✓✓✓✓✓✓         (E02 E10 E11 E12 E25 E33)
```

### Example 2: Debug + JSON Logging
```python
ssrz_demo(..., enable_vrs=True,
           vrs_obs_interval=2.0,
           eph_debug=True,
           eph_json_file='test_data/eph_status.json')
```

Writes to both console and JSON file.

### Example 3: JSON Logging Only (No Console)
```python
ssrz_demo(..., enable_vrs=True,
           eph_debug=False,
           eph_json_file='test_data/eph_status.json')
```

Writes to JSON file silently (no console output).

## Use Cases

### Monitoring Real-Time Constellation Health
```python
ssrz_demo(..., enable_vrs=True, eph_debug=True)
```
Shows which satellites are available per constellation in real-time.

### Post-Processing Analysis
```python
# Log ephemeris to JSON for analysis
ssrz_demo(..., enable_vrs=True, 
           eph_json_file='results/ephemeris.json')

# Later: read and analyze the JSON
import json
with open('results/ephemeris.json') as f:
    eph_data = json.load(f)
    print(f"GPS satellites: {len(eph_data['ephemeris']['GPS'])}")
```

### Multi-Test Campaign
```python
# Test configuration 1
ssrz_demo(..., enable_vrs=True,
           eph_json_file='results/test1_eph.json')

# Test configuration 2
ssrz_demo(..., enable_vrs=True,
           eph_json_file='results/test2_eph.json')

# Compare ephemeris availability across tests
import json
with open('results/test1_eph.json') as f1:
    test1 = json.load(f1)
with open('results/test2_eph.json') as f2:
    test2 = json.load(f2)

test1_gps = len(test1['ephemeris']['GPS'])
test2_gps = len(test2['ephemeris']['GPS'])
print(f"Test 1: {test1_gps} GPS, Test 2: {test2_gps} GPS")
```

## Notes

- Ephemeris tracking is **cumulative** per run - all satellites seen during execution are recorded
- Console output shows each time observations are sent
- JSON file is overwritten on each send (contains latest state)
- Satellites are sorted alphabetically/numerically in output
- BeiDou support included for future use (currently empty in VRS)

## JSON Compliance

The JSON output follows the JSON specification with:
- Standard timestamp format (ISO 8601 UTC)
- Proper array structure for satellite lists
- Valid string values
- Compact but readable format (with indentation)

## Troubleshooting

### JSON file not created?
- Check file path is writable
- Ensure `eph_debug=True` (JSON only writes when observations are sent)
- Check for `[EPH-JSON-ERROR]` messages in stderr

### No ephemeris output?
- Verify `eph_debug=True` is set
- Check that VRS is enabled (`enable_vrs=True`)
- Look for `[EPH]` lines in stderr output
- Ensure observations are actually being sent (`[VRS-OBS-SENT]`)

### JSON file shows empty arrays?
- This is normal if no satellites of that constellation are configured
- Example: GPS only shows empty GLONASS/Galileo arrays
- Use multi-constellation config to populate all constellations
