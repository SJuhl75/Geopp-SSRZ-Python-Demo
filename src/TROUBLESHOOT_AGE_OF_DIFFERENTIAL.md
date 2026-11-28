# Troubleshooting Age of Differential Issues

## Symptoms

```
age of differential error (age=30.4)
age of differential error (age=45.7)
no base station observation data for rtk
```

Age keeps growing instead of staying <200ms.

## Diagnosis Steps

### 1. Check if demo is running
```bash
ps aux | grep -E "main.py|start_ssrz_demo" | grep -v grep
```

**If nothing shows:**
- ❌ Demo is NOT running
- ✅ Start it: `python3 src/main.py`

### 2. Check observation sending frequency
Look for these patterns in SSRZ demo output:

**Expected (GOOD):**
```
[VRS-OBS-SENT] Re-sent MT1001 for X satellites (week=2000 epoch=86400.00s) [NEW_EPOCH]
[VRS-OBS-INTERVAL] Re-sent MT1001 (age=100ms) to keep data fresh
[VRS-KEEPALIVE] Re-sent cached observations (no SSRZ data, age=100ms)
```

**Not seeing any of these (BAD):**
- ❌ VRS is not enabled or observations aren't synthesizing
- ✅ Check: Is `enable_vrs=True` in main.py?
- ✅ Check: Is VRS server listening on port 2103?

### 3. Check RTKLIB is receiving observations

In RTKLIB console, run:
```
rtkrcv> status
# of rtcm messages base: 1001(N), 1002(N), 1005(1)
```

**Expected:**
- MT1001 count should be increasing (N should be > 0)
- MT1002 count should be increasing
- MT1005 count = 1 (reference station position sent once)

**If counts not increasing:**
- ❌ RTKLIB isn't receiving observations
- ✅ Check configuration: `input base ntripc ... 127.0.0.1:2103/VRS`
- ✅ Check if demo is actually sending: `netstat -tlnp | grep 2103`

### 4. Check observation interval setting

In `src/main.py`, line 484:
```python
VRS_OBS_INTERVAL = 0.1  # Should be 0.1 to 1.0 seconds
```

**If set too high (e.g., 5.0 seconds):**
- ❌ Age will grow quickly
- ✅ Change to: `VRS_OBS_INTERVAL = 0.1`

### 5. Check SSRZ input file

If using a recorded SSRZ file that ends:
```
[VRS-OBS] Synthesizing observations for new epoch
[VRS-OBS] Synthesizing observations for new epoch
[... silence ...]
```

**If synthesis stops:**
- ❌ SSRZ file ended, no new observations being synthesized
- ✅ This is normal - the **keep-alive** mechanism should take over
- ✅ Look for: `[VRS-KEEPALIVE]` messages continuing

**If NO keep-alive messages:**
- ❌ Keep-alive mechanism not working
- ✅ Check: Is buffer initialized? Has it ever received observations?
- ✅ Restart demo to reset buffer

## RTKLIB Configuration Check

### Reference Station Position

In `rtkrcv_vrs_test.conf`:
```properties
ant2-postype=1
ant2-pos1=4137615.549
ant2-pos2=640536.729
ant2-pos3=4795495.101
```

**If all zeros:**
- ❌ RTKLIB doesn't know where base station is
- ✅ Set to VRS position (49.0667°N, 8.8°E, 100m = ECEF above)

### Input Streams

```properties
inpstr1-type=tcpcli
inpstr1-format=ubx
inpstr1-path=192.168.178.48:5001

inpstr2-type=ntripcli
inpstr2-format=rtcm3
inpstr2-path=127.0.0.1:2103/VRS
```

**Check:**
- ✅ Rover (inpstr1): IP/port correct?
- ✅ Base/VRS (inpstr2): 127.0.0.1:2103 is correct for local VRS

### Age of Differential Threshold

In RTKLIB source code (not in config), typical thresholds:
- Standard: 30 seconds
- Kinematic mode: 60 seconds

If age exceeds threshold, solution becomes invalid.

## Quick Fix Checklist

- [ ] Demo is running: `python3 src/main.py`
- [ ] VRS enabled: `enable_vrs=True` in main.py
- [ ] Observation interval: `VRS_OBS_INTERVAL = 0.1` in main.py
- [ ] RTKLIB config points to: `127.0.0.1:2103/VRS`
- [ ] RTKLIB `status` shows increasing MT1001/1002 counts
- [ ] Age of differential < 200ms (not 30+)
- [ ] See `[VRS-OBS-SENT]` or `[VRS-KEEPALIVE]` messages

## Expected Progress

**First 10 seconds:**
```
[VRS-OBS-SENT] New epoch, sending MT1001
[VRS-OBS-INTERVAL] Re-sent MT1001 (age=100ms)
[VRS-OBS-INTERVAL] Re-sent MT1001 (age=100ms)
```

**After SSRZ ends:**
```
[VRS-KEEPALIVE] Re-sent cached observations (no SSRZ data, age=100ms)
[VRS-KEEPALIVE] Re-sent cached observations (no SSRZ data, age=100ms)
```

**RTKLIB status:**
```
age of differential (s): 0.1  ← Should stay low
# of satellites rover: 10
# of valid satellites: 4
solution status: -          ← Will change to float/fixed once observations arrive
```

## If Still Not Working

1. Check network connectivity: `ping 127.0.0.1`
2. Verify VRS server started: Look for `[VRS-SERVER]` messages at startup
3. Test NTRIP connection manually: `curl http://127.0.0.1:2103/VRS`
4. Enable verbose logging in demo for more diagnostics

---

**Key Insight**: The fix ensures observations keep flowing at **regular intervals** (every 100ms) even when SSRZ input stops. This prevents age from growing beyond RTKLIB's acceptance threshold.
