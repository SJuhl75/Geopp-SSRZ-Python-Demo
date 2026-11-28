# NTRIP Message Monitor - Usage Guide

## Overview

The **NTRIP Message Monitor** (`ntrip_message_monitor.py`) is a real-time diagnostic tool that:
- Connects to your local NTRIP server
- Displays incoming RTCM3 messages in real-time
- Shows message type, size, and frequency
- Provides statistics and summaries
- Helps verify the server is working before using RTKLIB

## Quick Start

### 1. Start the SSRZ Demo with NTRIP Server

**Terminal 1:**
```bash
cd ~/DEV/Geopp-SSRZ-Python-Demo/src
python3 main.py
```

Wait for output like:
```
[NTRIP-SERVER] Starting NTRIP server on localhost:2102
[SSRZ-DEMO] Processing SSRZ corrections...
[NTRIP-SERVER] New client connected: 127.0.0.1:54321
```

### 2. Run the Message Monitor

**Terminal 2:**
```bash
cd ~/DEV/Geopp-SSRZ-Python-Demo/src
python3 ntrip_message_monitor.py
```

You should see messages appearing in real-time:
```
[========================================================================]
RTCM3 MESSAGE MONITOR - Press Ctrl+C to stop
[========================================================================]

[    0.5s] MT1057: GPS Orbit                 ( 64 bytes)
[    0.6s] MT1058: GPS Clock                 ( 42 bytes)
[    1.2s] MT1060: GPS Orbit+Clock           ( 58 bytes)
[    1.3s] MT1063: GLONASS Orbit             (  8 bytes)
[    2.5s] MT1057: GPS Orbit                 ( 64 bytes)
...
```

Press **Ctrl+C** to stop and see the statistics summary.

## Command-Line Options

```bash
python3 ntrip_message_monitor.py [OPTIONS]

Options:
  --host HOST              NTRIP server hostname (default: localhost)
  --port PORT              NTRIP server port (default: 2102)
  --mountpoint MOUNTPOINT  NTRIP mountpoint (default: SSRZ-SSR)
  --timeout SECONDS        Connection timeout (default: 10s)
  --count N                Stop after N messages (default: run until Ctrl+C)
  --help                   Show this help message
```

## Examples

### Monitor for 100 messages
```bash
python3 ntrip_message_monitor.py --count 100
```

Output:
```
[    0.5s] MT1057: GPS Orbit                 ( 64 bytes)
[    0.6s] MT1058: GPS Clock                 ( 42 bytes)
...
[   50.2s] MT1063: GLONASS Clock             ( 42 bytes)

========================================================================
MESSAGE STATISTICS
========================================================================

Total messages received: 100
Elapsed time: 50.2s
Message rate: 1.99 msg/s

Message Type Breakdown:
---------- --------- -------- --------
Type       Name                      Count      Bytes
---------- --------- -------- --------
MT1057     GPS Orbit                    28        1792
MT1058     GPS Clock                    28        1176
MT1060     GPS Orbit+Clock              14         812
MT1063     GLONASS Orbit                15         120
MT1064     GLONASS Clock                15         630
  GPS subtotal: 70 messages, ~3780 bytes
  GLONASS subtotal: 30 messages, ~750 bytes
---------- --------- -------- --------
Total estimated bytes: 4530
```

### Connect to remote server
```bash
python3 ntrip_message_monitor.py --host 192.168.1.100 --port 2102
```

### Increase connection timeout
```bash
python3 ntrip_message_monitor.py --timeout 30
```

## Interpreting the Output

### Real-time Message Stream

Each line shows:
- **[TIME]** - Elapsed seconds since connection
- **MT####** - Message type number (RTCM3 standard)
- **Type Name** - Human-readable message type
- **(XXX bytes)** - Message size in bytes

### Message Types Explained

**GPS (MT1057-1062):**
- **1057** - Orbit corrections (position in space)
- **1058** - Clock corrections (satellite clock error)
- **1059** - Code bias corrections
- **1060** - Combined orbit+clock
- **1061** - User range accuracy (uncertainty)
- **1062** - High-rate clock corrections

**GLONASS (MT1063-1068):**
- Same as GPS but for GLONASS satellites
- Types **1063-1068**

**Galileo (MT1240-1245):**
- Same message structure for Galileo satellites

**QZSS (MT1246-1251)** and **BeiDou (MT1258-1263):**
- Similar for regional systems

### Statistics Summary

Shows per message type:
- **Count** - How many of this type received
- **Bytes** - Total data transmitted
- **Subtotals** - Grouped by GNSS system

Example:
```
MT1057: GPS Orbit                    28        1792
MT1058: GPS Clock                    28        1176
  GPS subtotal: 56 messages, ~2968 bytes

MT1063: GLONASS Orbit                15         120
MT1064: GLONASS Clock                15         630
  GLONASS subtotal: 30 messages, ~750 bytes
```

This tells you:
- You're receiving corrections for GPS and GLONASS
- GPS messages are more frequent (56 vs 30)
- Total bandwidth ~3.7 KB for 100 messages

## Troubleshooting

### "Connection refused" 

The NTRIP server isn't running.

**Solution:**
```bash
# Terminal 1
cd ~/DEV/Geopp-SSRZ-Python-Demo/src
python3 main.py

# Wait for it to start, then in Terminal 2:
python3 ntrip_message_monitor.py
```

### "Connection timeout"

The server isn't responding or is busy.

**Solution:**
```bash
# Increase timeout
python3 ntrip_message_monitor.py --timeout 30

# Or check if server is actually running
ps aux | grep "python3 main.py"
```

### No messages appearing

The server started but no messages are being streamed.

**Possible causes:**
1. SSRZ stream not connected (check main.py stderr output)
2. OSR computation taking too long
3. Message queue not being populated

**Check server logs:**
```bash
# Look at main.py terminal output for [RTCM] or [OSR] messages
# Should see periodic updates like:
# [RTCM] Streaming MT1057...
# [OSR-OUT] Output: 28 satellites
```

### Wrong message types

You see different message types than expected.

**Check configuration in main.py:**
```python
RTCM_MESSAGE_TYPES = [1057, 1058, 1060, 1063, 1064, 1066]
```

Change the list to the types you want to stream.

## Performance Expectations

| Metric | Expected Value |
|--------|-----------------|
| **Message Rate** | 1-2 msg/s (depends on source) |
| **Message Size** | 10-100 bytes per message |
| **Bandwidth** | ~50-200 KB/s |
| **Latency** | <100 ms (localhost) |
| **Message Types** | 2-6 types active simultaneously |

## Integration with RTKLIB

### Workflow

```
Terminal 1:        Terminal 2:           Terminal 3:
python3 main.py   ntrip_message_monitor  rtklib
[Server]          [Monitor]              [Client]
      ↓─────────────────────────────────→
   Messages flowing? Yes → Continue to RTKLIB
      
      If no messages:
      - Check server logs
      - Verify SSRZ connection
      - Check network settings
```

### Verification Checklist

Before connecting RTKLIB, verify with the monitor:

- [ ] Server is running (`main.py` started)
- [ ] Monitor can connect (`Connection successful`)
- [ ] Messages are flowing (see message lines)
- [ ] At least 2 message types appear (GPS + GLONASS)
- [ ] Message rate is >0.5 msg/s
- [ ] No "disconnected" messages

If all checks pass → **Ready for RTKLIB!**

## Advanced Usage

### Capture to file for analysis

```bash
# Capture first 500 messages to file
python3 ntrip_message_monitor.py --count 500 > rtcm_messages.txt 2>&1

# Then analyze
grep "MT" rtcm_messages.txt | head -20
grep "MESSAGE STATISTICS" -A 50 rtcm_messages.txt
```

### Monitor multiple servers

```bash
# In separate terminals, monitor different ports/mountpoints
python3 ntrip_message_monitor.py --port 2102 --mountpoint SSRZ-SSR
python3 ntrip_message_monitor.py --port 2103 --mountpoint GPS-ONLY
```

### Automated verification script

```bash
# Run quick_test.py for an automated check
python3 quick_test.py
```

This script:
1. Checks if server is running
2. Connects monitor for 50 messages
3. Shows statistics
4. Provides next steps for RTKLIB

## Message Format Details

### RTCM3 Binary Structure

Each RTCM3 message has:
```
Preamble (1 byte):  0xD3
Reserved (1 bit):   0
Length (10 bits):   Message length
Message Type:       12 bits (e.g., 1057)
Message Data:       Variable
CRC-24:             3 bytes (error checking)
```

The monitor extracts the **Message Type** and **total message length** for display.

### Byte Counts

- **MT1057/1060 (GPS Orbit+Clock):** ~58-64 bytes
- **MT1058 (GPS Clock):** ~42 bytes
- **MT1063/1066 (GLONASS Orbit+Clock):** ~50-58 bytes
- **MT1064 (GLONASS Clock):** ~42 bytes

Actual sizes vary based on number of satellites and precision.

## References

- **RTCM3 Specification:** [RTCM SC104 v3.3](https://www.rtcm.org/)
- **Message Type Details:** [IGS RTCM SSR Format](https://www.igs.org/)
- **RTKLIB:** [GitHub Repository](https://github.com/tomojitakasu/rtklib)

---

**Quick Start Summary:**

```bash
# Terminal 1: Start server
cd ~/DEV/Geopp-SSRZ-Python-Demo/src
python3 main.py

# Terminal 2: Monitor messages
cd ~/DEV/Geopp-SSRZ-Python-Demo/src
python3 ntrip_message_monitor.py

# Expect: Messages flowing in real-time
# If OK: Proceed to RTKLIB in Terminal 3
# If not: Check server logs in Terminal 1
```
