# Quick Start: VRS Monitor

## One-Liner to Start Monitoring

```bash
python3 src/monitor_vrs_server.py
```

## While SSRZ Demo is Running

In a separate terminal:
```bash
# Terminal 1 - Start demo
python3 src/main.py

# Terminal 2 - Monitor VRS server
python3 src/monitor_vrs_server.py --duration 60 --interval 5
```

## What to Expect

### When Demo is Sending Observations
```
Packet Frequency:      10.20 msg/sec (51 in last 5s)
Observation Age:       98.3ms
Data Rate:             6144.0 bits/sec
```

### When Demo Stops (SSRZ file ends)
Keep-alive activates - should still see:
```
Packet Frequency:      10.00 msg/sec (50 in last 5s)
Observation Age:       100.2ms
```
Age stays low because observations are being re-sent.

## Diagnosis Examples

### Problem: Age Growing (50s, 60s, 70s...)
```bash
# Monitor VRS server
python3 src/monitor_vrs_server.py

# Should show:
# Frequency: 0.1 msg/sec  ← Very low!
# Age: 50000ms (stale)

# Likely cause: Demo not sending observations
# Solution: Check [VRS-OBS] messages in demo output
```

### Problem: No Data at All
```bash
# Monitor shows nothing

# Likely cause: 
# - Demo not running
# - VRS server not enabled
# - Port 2103 blocked

# Solution: Start demo with VRS enabled
python3 src/main.py
```

### Success: Good Frequency & Age
```bash
# Monitor shows:
Packet Frequency:      10.00 msg/sec
Observation Age:       100ms
Message Types: 1001, 1002, 1009, 1021

# ✅ Everything working!
# RTKLIB should accept observations
```

## Typical Message Distribution

For multi-constellation VRS:
- **~33% MT1001/1002**: GPS observations
- **~33% MT1009/1010**: GLONASS observations  
- **~33% MT1021/1022**: Galileo observations
- **< 1% MT1005**: Reference station position (sent once)

If seeing mostly MT1005 or nothing else - observations aren't being synthesized.

## Save Data for Analysis

```bash
python3 src/monitor_vrs_server.py \
  --duration 120 \
  --interval 2 \
  --output vrs_monitor_120s.log
```

Then analyze:
```bash
tail -100 vrs_monitor_120s.log  # See last 100 lines
grep "Frequency" vrs_monitor_120s.log  # Extract frequency data
grep "Age" vrs_monitor_120s.log  # Extract age data
```

## Integration with RTKLIB Comparison

Run all three:

```bash
# Terminal 1: Demo
python3 src/main.py

# Terminal 2: Monitor
python3 src/monitor_vrs_server.py --interval 2

# Terminal 3: RTKLIB
./RTKLIB/bin/rtkrcv -o rtkrcv_vrs_test.conf

# Then in RTKLIB:
rtkrcv> status
# Compare:
# Monitor: Observation Age = 98ms
# RTKLIB:  age of differential = 0.1s
# Should match!
```

## Troubleshooting Flow

1. **Start monitor**
   ```bash
   python3 src/monitor_vrs_server.py
   ```

2. **No output?**
   - Demo not running: `python3 src/main.py`
   - Port wrong: Check `--port 2103`
   - VRS disabled: Enable in main.py

3. **Frequency 0 msg/sec?**
   - Observations not being synthesized
   - Check demo output for `[VRS-OBS-SENT]`

4. **Age growing?**
   - Observations too old
   - Check if demo is sending `[VRS-KEEPALIVE]`

5. **Frequency OK but RTKLIB still errors?**
   - Run monitor to see actual age
   - Compare with RTKLIB's reported age
   - Should be within 100-200ms

## Pro Tips

- **Save baseline**: `python3 src/monitor_vrs_server.py --duration 60 --output baseline.log`
- **Continuous monitor**: Remove `--duration` to run indefinitely
- **Faster updates**: `--interval 1` for 1-second reports
- **Quiet mode**: Redirect stderr to /dev/null: `2>/dev/null`
- **Compare servers**: Run monitors on different ports to compare performance

---

**Key Metric**: Age should stay < 200ms for RTKLIB to converge. If growing, something is broken in the VRS data chain.
