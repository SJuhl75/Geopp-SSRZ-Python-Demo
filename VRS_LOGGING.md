# VRS Logging Configuration

## Overview
All extensive VRS debug output (from MT1002, MT1010, ephemeris, observations, etc.) is now automatically redirected to `/tmp/VRS.log`.

## How It Works

1. **File: `vrs_stderr_redirect.py`** - Implements a "tee" that writes to both stderr and log file
   - All print statements with `file=sys.stderr` are captured
   - Output appears on terminal **AND** in `/tmp/VRS.log` simultaneously

2. **File: `do_ssrz_demo.py`** - Initializes logging at startup
   - Calls `configure_vrs_stderr("/tmp/VRS.log")` to redirect stderr
   - Happens before VRS server startup

3. **Result** - All VRS messages are logged:
   - `[VRS-INIT]` - Initialization messages
   - `[VRS-SYNTH]` - Observation synthesis
   - `[VRS-ENHANCE-CALL]` - Ephemeris enhancement
   - `[MT1002-ENC]` - GPS observation encoding
   - `[MT1010-ENCODED]` - GLONASS observation encoding
   - `[VRS-SERVER-SEND]` - Message transmission
   - And all other `[VRS-*]` debug tags

## Usage

When running the demo:
```bash
python3 src/main.py [args...]
```

All VRS output is captured in `/tmp/VRS.log` while also appearing on the terminal.

## Log File Location
- **Primary log**: `/tmp/VRS.log`
- **Size**: Growing with VRS activity (can be large in long runs)
- **Format**: Plain text, one message per line
- **Rotation**: File is overwritten each time the demo starts

## Viewing Logs in Real-Time
```bash
# Monitor log file as it grows
tail -f /tmp/VRS.log

# Search for specific message types
grep "\[MT1002-ENC\]" /tmp/VRS.log
grep "\[VRS-SERVER-SEND\]" /tmp/VRS.log

# Count message types
grep -c "\[VRS-" /tmp/VRS.log
```

## Example Log Output
```
[VRS-LOG-INIT] VRS logging configured: all output redirected to /tmp/VRS.log
[VRS-INIT] GPS observation format: MT1002 (L1-only)
[VRS-SYNTH] synthesize_gps_observations called with 4 satellites
[MT1002-ENC] G01: in_pr=21681342.6m, amb=72, pr_bits=4814282, DECODED=21681342.6m
[VRS-MT1002-SUMMARY] 52 bytes, 4 sats, tow=604728000ms, first_sat:
[VRS-SERVER-SEND] GPS: 4 sats, cached_sow=604728.0s, sending_sow=604728.0s
```

## Configuration

To change the log file location, edit `do_ssrz_demo.py`:
```python
configure_vrs_stderr("/path/to/custom.log")
```

## Notes

- ✅ Logging is **line-buffered** for fast flush to disk
- ✅ All terminal output still appears on console
- ✅ No performance impact - minimal overhead
- ✅ Safe for long-running sessions
- ✅ Compatible with all existing VRS code (no changes needed)
