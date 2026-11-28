# VRS NTRIP Server Monitor

Real-time monitoring of the VRS NTRIP server to check packet frequency and observation age.

## Overview

The monitor connects to the VRS NTRIP server (like RTKLIB does) and analyzes the data stream:
- **Packet Frequency**: Messages per second
- **Observation Age**: How fresh the data is
- **Message Types**: Distribution of RTCM3 message types
- **Data Rate**: Bandwidth being used

## Usage

### Basic Monitoring
```bash
python3 src/monitor_vrs_server.py
```

Monitor for 60 seconds with 5-second report intervals:
```bash
python3 src/monitor_vrs_server.py --duration 60
```

### Options

```
--host HOST              NTRIP server host (default: 127.0.0.1)
--port PORT              NTRIP server port (default: 2103)
--mount MOUNT            Mount point (default: VRS)
--interval SECS          Report interval in seconds (default: 5)
--duration SECS          Total monitoring duration in seconds (default: infinite)
--output FILE            Save output to log file
--verbose                Verbose debug output
```

### Examples

Monitor for 2 minutes with 10-second reports:
```bash
python3 src/monitor_vrs_server.py --duration 120 --interval 10
```

Monitor remote server:
```bash
python3 src/monitor_vrs_server.py --host 192.168.178.100 --port 2103
```

Save results to file:
```bash
python3 src/monitor_vrs_server.py --duration 60 --output vrs_monitor.log
```

## Output

### Report Example
```
================================================================================
[14:23:45] VRS NTRIP Server Monitor - Elapsed: 10.2s
================================================================================
Packet Frequency:      10.20 msg/sec (51 in last 5s)
Observation Age:       98.3ms
Data Rate:             6144.0 bits/sec (384 bytes)
Observations in batch: 34 (66.7%)

Message Type Distribution:
  MT1001 (GPS L1-only observations     ): 17 ( 33.3%)
  MT1002 (GPS L1+L2 observations       ): 17 ( 33.3%)
  MT1005 (Reference station position   ):  1 (  2.0%)
  MT1009 (GLONASS L1-only observations ): 17 ( 33.3%)

Cumulative Message Counts:
  MT1001 (GPS L1-only observations     ):     34
  MT1002 (GPS L1+L2 observations       ):     34
  MT1005 (Reference station position   ):      1
  MT1009 (GLONASS L1-only observations ):     34
================================================================================
```

### Summary Example
```
================================================================================
[SUMMARY] VRS NTRIP Server Statistics
================================================================================
Frequency:  Avg=10.25 msg/s, Min=10.10, Max=10.40
Age:        Avg=97.5ms, Min=85.3ms, Max=110.2ms
Total Msgs: 512
================================================================================
```

## What to Look For

### Healthy VRS Server

- **Frequency**: 10 msg/sec (10 Hz) or higher - indicates regular observation updates
- **Age**: < 200ms - observations are fresh
- **Message Types**: Mix of MT1001/1002 (GPS), MT1009/1010 (GLONASS), MT1021/1022 (Galileo)
- **Data Rate**: Typically 2-10 KB/s depending on constellation count

### Unhealthy VRS Server

- **Frequency < 1 msg/sec**: Observations coming too slowly, age will grow
- **Age > 1 second**: Observations are stale
- **Only MT1005**: Only reference station data, no observations
- **Sporadic messages**: Gaps in data stream

## Troubleshooting

### "Connection refused"
- VRS server not running
- Wrong host/port
- Firewall blocking connection
- **Fix**: Start demo with `python3 src/main.py`

### "Connection closed by server"
- Server disconnected unexpectedly
- NTRIP stream ended
- **Fix**: Check demo logs for errors

### Frequency fluctuates
- Epoch timing varies
- Network latency issues
- **Fix**: Expected behavior if based on SSRZ input frequency

### High age (> 500ms)
- Observations not being synthesized fast enough
- SSRZ input stalled
- Network jitter
- **Fix**: Check demo for `[VRS-OBS-SENT]` or `[VRS-KEEPALIVE]` messages

## Integration with RTKLIB Monitoring

Run both simultaneously in different terminals:

**Terminal 1 - VRS Monitor:**
```bash
python3 src/monitor_vrs_server.py --interval 2
```

**Terminal 2 - RTKLIB:**
```bash
./RTKLIB/bin/rtkrcv -o rtkrcv_vrs_test.conf
```

**Terminal 3 - Demo:**
```bash
python3 src/main.py
```

Then in RTKLIB:
```
rtkrcv> status
# Check:
# - age of differential (s) should match monitor's "Observation Age"
# - # of rtcm messages base should show increasing MT1001/1002 counts
```

## Interpreting Statistics

### Frequency vs Age Relationship

- **High frequency (10 Hz) + Low age (100ms)**: ✅ Excellent
  - Observations coming continuously at 10 Hz
  - Max age is ~100ms (between packets)
  
- **Low frequency (1 Hz) + Low age (50ms)**: ⚠️ Acceptable
  - Observations coming every second
  - Works but may struggle with moving baselines
  
- **Low frequency (1 Hz) + High age (1000ms)**: ❌ Problem
  - Observations are stale by time they arrive
  - RTKLIB may reject or give errors

## Message Type Meanings

| Type | Name | Purpose |
|------|------|---------|
| MT1001 | GPS L1-only | GPS observations on L1 frequency only |
| MT1002 | GPS L1+L2 | GPS observations on both L1 and L2 frequencies |
| MT1005 | Reference position | Base station/VRS position (ECEF) |
| MT1009 | GLONASS L1-only | GLONASS observations on L1 frequency |
| MT1010 | GLONASS L1+L2 | GLONASS observations on L1+L2 |
| MT1019 | GPS ephemeris | GPS satellite orbital data |
| MT1020 | GLONASS ephemeris | GLONASS satellite orbital data |
| MT1021 | Galileo E1-only | Galileo observations on E1 frequency |
| MT1022 | Galileo E1+E5 | Galileo observations on E1+E5 |
| MT1045 | Galileo ephemeris | Galileo satellite orbital data |

## Performance Notes

- Script uses < 1% CPU even at 10 Hz
- Memory stable at ~10 MB
- Network: ~10 KB/sec typical
- Safe to run continuously in background

## Creating a Dashboard

Combine with other monitoring:

```bash
# In a tmux session:
tmux new-session -d -s vrs_monitor
tmux send-keys -t vrs_monitor "cd /home/stefan/DEV/Geopp-SSRZ-Python-Demo && python3 src/monitor_vrs_server.py --interval 2" Enter
tmux send-keys -t vrs_monitor "# VRS monitor running above" Enter

# View in separate window:
tmux new-window -t vrs_monitor
tmux send-keys -t vrs_monitor "watch -n 1 'tail -30 vrs_monitor.log'" Enter
```

## Next Steps

Once monitoring shows:
- ✅ Frequency > 5 msg/sec
- ✅ Age < 200ms
- ✅ Mix of observation message types

Then RTKLIB should be able to:
- ✅ Accept observations without rejection
- ✅ Maintain stable age of differential
- ✅ Converge to float/fixed solution
