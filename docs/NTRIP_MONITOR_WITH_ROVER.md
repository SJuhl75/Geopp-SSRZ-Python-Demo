# NTRIP Monitor with Rover Position Transmission

## Overview

The ntrip_message_monitor has been enhanced to send rover position data back to the NTRIP server as NMEA sentences. This enables bidirectional communication for testing and development scenarios.

## Features

✓ **Rover Position as NMEA**
- Generate GPRMC (Recommended Minimum Navigation) sentences
- Generate GPGGA (Global Positioning System Fix Data) sentences  
- Proper NMEA checksum calculation (XOR)

✓ **Configurable Rover Location**
- Custom latitude/longitude via command-line arguments
- Default: Hannover, Germany (52.3756°N, 9.7320°E)
- Supports any WGS84 position

✓ **Periodic Transmission**
- Send position at configurable intervals (default: 10 seconds)
- Non-blocking operation during message reception
- Automatic throttling to prevent spam

## Usage

### Monitor Without Rover Position (Default)
```bash
python3 src/ntrip_message_monitor.py
```
Receives corrections only, no rover data sent.

### Monitor With Rover Position Transmission

**Option 1: Use Default Location (Hannover)**
```bash
python3 src/ntrip_message_monitor.py --send-nmea
```

**Option 2: Custom Location (Berlin Example)**
```bash
python3 src/ntrip_message_monitor.py --send-nmea --lat 52.5200 --lon 13.4050 --alt 75.0
```

**Option 3: Custom Update Interval**
```bash
python3 src/ntrip_message_monitor.py --send-nmea --nmea-interval 5
```
Sends position every 5 seconds (more frequent)

**Option 4: Full Configuration**
```bash
python3 src/ntrip_message_monitor.py \
  --host localhost \
  --port 2102 \
  --mountpoint SSRZ-SSR \
  --send-nmea \
  --lat 52.5200 \
  --lon 13.4050 \
  --alt 75.0 \
  --nmea-interval 10
```

## Arguments

| Argument | Type | Default | Description |
|----------|------|---------|-------------|
| `--host` | str | localhost | NTRIP server host |
| `--port` | int | 2102 | NTRIP server port |
| `--mountpoint` | str | SSRZ-SSR | NTRIP mountpoint |
| `--timeout` | int | 10 | Connection timeout (seconds) |
| `--count` | int | None | Stop after N messages |
| `--send-nmea` | flag | - | Enable rover position transmission |
| `--lat` | float | 52.3756 | Rover latitude (WGS84) |
| `--lon` | float | 9.7320 | Rover longitude (WGS84) |
| `--alt` | float | 100.0 | Rover altitude (meters) |
| `--nmea-interval` | int | 10 | Position send interval (seconds) |

## NMEA Sentences Generated

### GPRMC (Recommended Minimum Navigation Information)
```
$GPRMC,hhmmss.ss,A,ddmm.mmmm,N/S,dddmm.mmmm,E/W,speed,course,ddmmyy,magvar,E/W*checksum
```
Example:
```
$GPRMC,101043.00,A,5231.2000,N,01324.3000,E,0.0,0.0,170126,,*37
```

### GPGGA (Global Positioning System Fix Data)
```
$GPGGA,hhmmss.ss,ddmm.mmmm,N/S,dddmm.mmmm,E/W,fixqual,numsats,hdop,alt,M,geoidheight,M*checksum
```
Example:
```
$GPGGA,101043.00,5231.2000,N,01324.3000,E,1,08,0.9,75.0,M,47.0,M*5B
```

## Server Side

The NTRIP server automatically logs incoming rover position data with the `[CLIENT]` prefix:

```
[CLIENT] Received from 127.0.0.1:54321: $GPRMC,101043.00,A,5231.2000,N,01324.3000,E,0.0,0.0,170126,,*37
[CLIENT] Received from 127.0.0.1:54321: $GPGGA,101043.00,5231.2000,N,01324.3000,E,1,08,0.9,75.0,M,47.0,M*5B
```

This enables server-side debugging and monitoring of rover positions.

## Output Example

```
[✓] Connected! Receiving messages on /SSRZ-SSR

======================================================================
RTCM3 MESSAGE MONITOR - Press Ctrl+C to stop
======================================================================

[  0.1s] MT1057: GPS Orbit                 (191 bytes)
[  0.1s] MT1058: GPS Clock                 (117 bytes)
[  0.2s] [NMEA] Sent rover position: 52.5200, 13.4050, 75.0m
[  0.2s] MT1259: BeiDou Clock              (118 bytes)
[  0.2s] MT1060: GPS Orbit+Clock           (250 bytes)
[  0.3s] MT1268: Tropospheric Slant Range  ( 20 bytes)
[  0.3s] MT 11: GPS Phase Bias             ( 28 bytes)
```

## Use Cases

### 1. **Local Testing**
Test NTRIP server with a simulated rover position without hardware.

### 2. **Server Development**
Debug server-side rover position handling and logging.

### 3. **Integration Testing**
Verify bidirectional communication between monitor and server.

### 4. **Simulation**
Simulate rover movement at different positions on the same network.

### 5. **Education**
Demonstrate GNSS correction distribution workflow.

## Technical Details

### NMEA Checksum
All sentences include XOR checksum of characters between `$` and `*`:
```python
checksum = 0
for char in sentence:
    checksum ^= ord(char)
# Format as hex: checksum:02X
```

### Coordinate Conversion
Converts decimal degrees to DDMM.MMMM format required by NMEA:
```
Latitude: 52.5200°N → 5231.2000,N
Longitude: 13.4050°E → 01324.3000,E
```

### Throttling
Position is sent based on `nmea_interval`:
- Default: 10 seconds between sends
- Minimum configurable: 1 second
- Works during both active message reception and timeouts

## Limitations

- Fixed position (no movement simulation)
- UTC time from system clock (must be synchronized)
- Hardcoded fix quality (1 = GPS fix, 8 satellites, 0.9 HDOP)
- No DGPS/RTK status simulation (always reports GPS fix)

## Future Enhancements

Possible extensions:
- [ ] Read rover position from file
- [ ] Simulate rover movement along a trajectory
- [ ] Support different fix quality levels
- [ ] Include heading and speed simulation
- [ ] Add RTK status (float/fixed)
- [ ] Interactive position adjustment

## Troubleshooting

### NMEA not being sent
- Check `--send-nmea` flag is present
- Verify server is running and accepting connections
- Check server logs for `[CLIENT]` messages

### Wrong position displayed
- Verify `--lat` and `--lon` values (WGS84 decimal degrees)
- Check monitor output shows "[NMEA] Sent rover position"

### Server not logging client data
- Ensure ntrip_server.py has client logging enabled
- Check server stdout/stderr for `[CLIENT]` prefix messages
- Verify socket connection is open (not closed early)

## Example: Complete Bidirectional Test

**Terminal 1: Start NTRIP Server**
```bash
cd src
python3 do_ssrz_demo.py
```
Server starts and begins streaming corrections.

**Terminal 2: Start Monitor with Rover**
```bash
cd src
python3 ntrip_message_monitor.py --send-nmea --lat 52.5200 --lon 13.4050 --alt 75.0
```
Monitor receives corrections and sends back rover position every 10 seconds.

**Server Output (Terminal 1):**
```
[CLIENT] Received from 127.0.0.1:54321: $GPRMC,101043.00,A,5231.2000,N,01324.3000,E,0.0,0.0,170126,,*37
[CLIENT] Received from 127.0.0.1:54321: $GPGGA,101043.00,5231.2000,N,01324.3000,E,1,08,0.9,75.0,M,47.0,M*5B
```

**Monitor Output (Terminal 2):**
```
[  0.1s] MT1057: GPS Orbit                 (191 bytes)
[  1.3s] [NMEA] Sent rover position: 52.5200, 13.4050, 75.0m
```

Perfect bidirectional communication! ✓
