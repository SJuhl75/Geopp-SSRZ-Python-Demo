# Real vs. VRS Comparison Test

This compares ephemeris data from your real receiver with VRS simulated data to validate the VRS system.

## Quick Start

### Terminal 1: Start real receiver RTKRCV (listening on port 2001)

```bash
cd /home/stefan/DEV/RTKLIB
./bin/rtkrcv -c rtkrcv.conf -l rtkrcv_real.log
```

At the RTKRCV prompt, type:
```
set inpstr1-type tcpcli
set inpstr1-format ubx
set inpstr1-path <YOUR_RECEIVER_IP>:<YOUR_RECEIVER_PORT>
set outstr1-type tcpsvr
set outstr1-path :2001
start
```

### Terminal 2: Start VRS RTKRCV (listening on port 2002)

```bash
cd /home/stefan/DEV/Geopp-SSRZ-Python-Demo
# Create a VRS-specific config
cp rtkrcv_vrs_test.conf rtkrcv_vrs_only.conf
```

Edit `rtkrcv_vrs_only.conf`:
- Set `inpstr1-type=ntripcli`
- Set `inpstr1-format=rtcm3`
- Set `inpstr1-path=ntrip://localhost:2103/VRS`
- Set `outstr1-type=tcpsvr`
- Set `outstr1-path=:2002`

Then run:
```bash
./bin/rtkrcv -c rtkrcv_vrs_only.conf -l rtkrcv_vrs.log
```

At the RTKRCV prompt, type `start`

### Terminal 3: Start VRS demo (provides NTRIP stream)

```bash
cd /home/stefan/DEV/Geopp-SSRZ-Python-Demo
python3 src/main.py
```

Wait for `[VRS] ✓ Server started on localhost:2103/VRS`

### Terminal 4: Run comparison

```bash
cd /home/stefan/DEV/Geopp-SSRZ-Python-Demo

# Run for 60 seconds, polling every 5 seconds
python3 src/compare_real_vs_vrs.py \
    --real-rtkrcv-port 2001 \
    --vrs-rtkrcv-port 2002 \
    --position "49.059,8.791,233" \
    --duration 60 \
    --interval 5 \
    --output-csv comparison_results.csv
```

## Expected Output

```
[SETUP] Real receiver RTKRCV @ localhost:2001
[SETUP] VRS receiver RTKRCV @ localhost:2002
[SETUP] Position: 49.059°N, 8.791°E, 233m
[SETUP] Collection duration: 60s

[POLL-0] Collecting satellite data...
[RESULT-0] Real: 12 satellites | VRS: 8 satellites
  Real: GPS:7 | GLO:5
  VRS:  GPS:8
  Matches: 7 satellites
    G02: Real(Az=182°,El=36°) VRS(Az=183°,El=35°) ΔAz=1.2° ΔEl=0.8°
    G04: Real(Az=182°,El=29°) VRS(Az=181°,El=30°) ΔAz=0.9° ΔEl=1.1°
    ...
  Real only: ['R02', 'R03', 'R05']
  VRS only: []
```

## What This Tells Us

1. **Matches with small Az/El differences** (< 2°): ✅ VRS ephemeris is accurate
2. **Large differences** (> 5°): ❌ VRS has stale/wrong ephemeris
3. **Real only satellites**: These are satellites RTKLIB computed but VRS couldn't synthesize
4. **VRS only satellites**: VRS created observations for satellites not in real data
5. **Negative elevations in VRS**: Means some satellites are outside calculation bounds

## Troubleshooting

**Can't connect to RTKRCV on port 2001/2002:**
- Make sure RTKRCV actually has `set outstr1-type tcpsvr` configured
- Check firewall: `netstat -tuln | grep :200`
- Try `telnet localhost 2001` to verify port is open

**No satellite data returned:**
- RTKRCV needs to have a valid positioning solution first
- Check RTKRCV log: `tail -f rtkrcv_real.log`
- May need to wait 30-60 seconds for first fix

**VRS shows 0 satellites:**
- Check main.py output: `[VRS-GEN] Loop X | Satellites: GPS=0...`
- This indicates the negative elevation issue we're debugging
- Use this comparison to see if real receiver also has same issue

## Next Steps

1. If real receiver shows many satellites with positive elevation, but VRS shows 0
   → The problem is in VRS ephemeris calculation or position mismatch

2. If both show negative elevations for same satellites
   → The problem is in your receiver position or the test setup

3. If real receiver shows only below-horizon satellites
   → Your receiver position is wrong or you need to configure elevation mask

