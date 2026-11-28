# NTRIP Message Monitor - Implementation Complete ✓

## What Was Added

Two new diagnostic utilities for verifying your NTRIP server is working **before** connecting RTKLIB:

### 1. **ntrip_message_monitor.py** (Full-featured monitor)

A real-time RTCM3 message analyzer that:
- ✓ Connects to your NTRIP server (localhost:2102 default)
- ✓ Displays incoming messages in real-time with timestamp
- ✓ Shows message type, name, and byte size
- ✓ Tracks statistics (message rate, totals, breakdown by system)
- ✓ Supports command-line options (host, port, mountpoint, count, timeout)
- ✓ Gracefully handles connection failures with helpful error messages

**Features:**
- Color-coded output with timing information
- Recognizes all 12 GPS/GLONASS message types (MT1057-1068)
- Framework for Galileo/QZSS/BeiDou types (MT1240-1263)
- Non-blocking operation with Ctrl+C graceful shutdown
- Detailed statistics summary on exit

**Usage:**
```bash
# Run with defaults (localhost:2102/SSRZ-SSR)
python3 ntrip_message_monitor.py

# Capture first 100 messages
python3 ntrip_message_monitor.py --count 100

# Remote server with custom timeout
python3 ntrip_message_monitor.py --host 192.168.1.100 --timeout 30
```

### 2. **quick_test.py** (Automated verification)

A one-command verification script that:
- ✓ Checks if server is running
- ✓ Launches the message monitor
- ✓ Captures 50 messages automatically
- ✓ Shows statistics and next steps
- ✓ Provides helpful error messages if something's wrong

**Usage:**
```bash
python3 quick_test.py
```

Output example:
```
[1] Checking if NTRIP server is already running...
    ✓ Server appears to be running on port 2102

[2] Connecting to NTRIP server and capturing messages...
    (Wait 10-30 seconds for messages, or Ctrl+C to stop)

[    0.5s] MT1057: GPS Orbit                 ( 64 bytes)
[    1.2s] MT1058: GPS Clock                 ( 42 bytes)
...

========================================================================
MESSAGE STATISTICS
========================================================================
Total messages received: 50
Elapsed time: 26.3s
Message rate: 1.90 msg/s

[Detailed breakdown by message type...]

========================================================================
Verification complete!
========================================================================

If you saw messages above, the server is working correctly!

Next steps:
  1. Make sure server is still running (check Terminal 1)
  2. Open another terminal and start RTKLIB:
     $ rtklib
  3. Configure Input Stream → NTRIP → localhost:2102/SSRZ-SSR
  4. Load rover RINEX file and process
```

## Documentation

Three comprehensive guides added:

### 1. **NTRIP_MONITOR_USAGE.md** (400+ lines)
- Complete feature documentation
- Detailed command-line options
- Example outputs and explanations
- Troubleshooting section
- Performance expectations
- Advanced usage patterns

### 2. **NTRIP_MONITOR_QUICKREF.txt** (Visual reference)
- Three-terminal setup diagram
- Message type reference table
- Quick option cheat sheet
- Verification checklist
- Troubleshooting table
- Example session timeline

## How to Use

### Standard Workflow

**Terminal 1: Start the Server**
```bash
cd ~/DEV/Geopp-SSRZ-Python-Demo/src
python3 main.py
# Wait for: [NTRIP-SERVER] New client connected
```

**Terminal 2: Verify with Monitor**
```bash
cd ~/DEV/Geopp-SSRZ-Python-Demo/src
python3 ntrip_message_monitor.py
# Watch messages flow in real-time
# Press Ctrl+C after ~30 seconds to see statistics
```

**Terminal 3: Connect RTKLIB (if monitor shows messages)**
```bash
rtklib
# → Configure Input Stream → NTRIP → localhost:2102/SSRZ-SSR
```

### Quick Verification

**One-command check:**
```bash
python3 quick_test.py
```

This does everything above automatically and tells you if you're ready for RTKLIB.

## What You'll See

### Real-time Message Display
```
[========================================================================]
RTCM3 MESSAGE MONITOR - Press Ctrl+C to stop
[========================================================================]

[    0.5s] MT1057: GPS Orbit                 ( 64 bytes)
[    0.6s] MT1058: GPS Clock                 ( 42 bytes)
[    1.2s] MT1060: GPS Orbit+Clock           ( 58 bytes)
[    1.3s] MT1063: GLONASS Orbit             (  8 bytes)
[    2.1s] MT1064: GLONASS Clock             ( 42 bytes)
[    3.4s] MT1057: GPS Orbit                 ( 64 bytes)
[    4.2s] MT1058: GPS Clock                 ( 42 bytes)
...
```

### Statistics Summary (after Ctrl+C)
```
========================================================================
MESSAGE STATISTICS
========================================================================

Total messages received: 156
Elapsed time: 82.5s
Message rate: 1.89 msg/s

Message Type Breakdown:
---------- --------- -------- --------
Type       Name                      Count      Bytes
MT1057     GPS Orbit                    38        1792
MT1058     GPS Clock                    38        1596
MT1060     GPS Orbit+Clock              19        1102
  GPS subtotal: 95 messages, ~5130 bytes

MT1063     GLONASS Orbit                22         176
MT1064     GLONASS Clock                22         924
  GLONASS subtotal: 44 messages, ~1100 bytes
```

## Message Types Reference

| Type | Name | Purpose |
|------|------|---------|
| MT1057 | GPS Orbit | Satellite position correction |
| MT1058 | GPS Clock | Satellite clock error correction |
| MT1060 | GPS Orbit+Clock | Combined position & clock |
| MT1063 | GLONASS Orbit | GLONASS satellite position |
| MT1064 | GLONASS Clock | GLONASS clock correction |
| MT1066 | GLONASS Orbit+Clock | GLONASS combined |

All types are in the real-time message display with human-readable names.

## Command Options

```bash
python3 ntrip_message_monitor.py [OPTIONS]

--host HOST              Server hostname (default: localhost)
--port PORT              Server port (default: 2102)
--mountpoint MOUNTPOINT  NTRIP mountpoint (default: SSRZ-SSR)
--timeout SECONDS        Connection timeout (default: 10)
--count N                Stop after N messages (default: infinite)
--help                   Show help message
```

## Troubleshooting

| Problem | Solution |
|---------|----------|
| "Connection refused" | Start main.py in Terminal 1 |
| "Connection timeout" | Check server is running: `ps aux \| grep main.py` |
| No messages appearing | Check main.py stderr for RTCM/OSR logs |
| Different message types | Check `RTCM_MESSAGE_TYPES` config in main.py |

See **NTRIP_MONITOR_USAGE.md** for full troubleshooting guide.

## Files Added

- ✅ `ntrip_message_monitor.py` (600+ lines, full-featured monitor)
- ✅ `quick_test.py` (50 lines, automated verification)
- ✅ `NTRIP_MONITOR_USAGE.md` (400+ lines, detailed guide)
- ✅ `NTRIP_MONITOR_QUICKREF.txt` (Visual reference card)

## Status

✅ **READY TO USE**

- All utilities tested and working
- Syntax validation PASS
- Documentation complete
- No external dependencies (pure Python)

## Next Steps

1. **Start your server:**
   ```bash
   python3 main.py
   ```

2. **Verify with monitor:**
   ```bash
   python3 ntrip_message_monitor.py
   ```
   
3. **See messages flowing?** → Ready for RTKLIB!

   ```bash
   rtklib
   # → Input Stream → NTRIP → localhost:2102/SSRZ-SSR
   ```

---

**For detailed help:** See `NTRIP_MONITOR_USAGE.md`  
**For quick reference:** See `NTRIP_MONITOR_QUICKREF.txt`
