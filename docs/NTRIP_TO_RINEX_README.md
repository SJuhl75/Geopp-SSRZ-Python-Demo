# NTRIP to RINEX Navigation File Converter

This directory contains two complementary Python scripts for streaming RTCM ephemeris data from an NTRIP caster and converting it to RINEX 3.x navigation file format.

## Scripts Overview

### 1. `ntrip_to_rinex_nav.py` (Basic Version)
A straightforward implementation that:
- Connects to an NTRIP caster using the `NTRIPClient` module
- Streams raw RTCM data
- Provides basic RINEX file writing functionality
- Suitable for understanding the basic workflow

### 2. `ntrip_to_rinex_nav_advanced.py` (Production Version)
A robust, production-ready implementation featuring:
- Proper RTCM frame extraction from byte stream
- CRC validation of RTCM messages
- Stateful ephemeris storage per satellite/system
- Multi-GNSS support (GPS, GLONASS, Galileo, BeiDou, QZSS, NavIC)
- Comprehensive error handling and statistics
- Graceful handling of network disconnections
- Full RINEX 3.x compliance

## Prerequisites

```bash
# Python 3.6+
pip install crcmod
```

The `crcmod` package is already imported in the advanced version for proper CRC-24Q validation.

## Usage

### Basic Example: Connect to Geo++ SAPOS Service

```bash
# Stream for 1 hour (3600 seconds)
python ntrip_to_rinex_nav_advanced.py \
    --host caster.gepos.sapos.de \
    --port 2101 \
    --mountpoint ZSS-EPH-DE \
    --duration 3600 \
    --output ephemeris.rnx
```

### Other NTRIP Casters

```bash
# BKG Ntrip Center (German surveying service)
python ntrip_to_rinex_nav_advanced.py \
    --host ntrip.bkg.bund.de \
    --port 80 \
    --mountpoint RTCM3EPH_U \
    --duration 3600 \
    --output bkg_ephemeris.rnx

# UNAVCO service (requires authentication)
python ntrip_to_rinex_nav_advanced.py \
    --host data-out.unavco.org \
    --port 80 \
    --mountpoint RTCM3EPH_NA \
    --username myuser \
    --password mypass \
    --duration 7200 \
    --output unavco_ephemeris.rnx
```

### Stream Continuously (Until Interrupted)

```bash
# Stream until Ctrl+C is pressed
python ntrip_to_rinex_nav_advanced.py \
    --host caster.gepos.sapos.de \
    --port 2101 \
    --mountpoint ZSS-EPH-DE \
    --output continuous_ephemeris.rnx
```

## Command-Line Options

| Option | Short | Type | Description | Default |
|--------|-------|------|-------------|---------|
| `--host` | | string | NTRIP caster hostname | `caster.gepos.sapos.de` |
| `--port` | | int | NTRIP caster port | `2101` |
| `--mountpoint` | | string | NTRIP mountpoint name | `ZSS-EPH-DE` |
| `--output` | `-o` | string | Output RINEX file path | `ephemeris.rnx` |
| `--duration` | `-d` | int | Stream duration in seconds | None (continuous) |
| `--username` | `-u` | string | NTRIP username (if required) | None |
| `--password` | `-p` | string | NTRIP password (if required) | None |

## Output Format

The script generates a standard RINEX 3.x navigation file with:
- Proper header with version, creation date, and metadata
- Ionospheric correction parameters
- Time system conversion parameters
- Leap second information
- Ephemeris records for all received satellites
- Multi-GNSS support (indicated by system prefix: G/R/E/C/J/I/S)

### RINEX File Structure

```
     3.04           N: GNSS NAV DATA    M: MIXED            RINEX VERSION / TYPE
ntrip2rinex         Geo++ SSRZ Demo     20250115 120000 GMT PGM / RUN BY / DATE
Real-time ephemeris stream from NTRIP                        COMMENT
GPSA   0.0000E+00  0.0000E+00  0.0000E+00  0.0000E+00       IONOSPHERIC CORR
...
                                                            END OF HEADER
G01 2025 01 15 12 00 00  2.7439781805E-04 -3.9790393203E-12 0.0000000000E+00
    9.5000000000E+01 -1.3031250000E+01  3.9808801054E-09  1.9438115458E+00
    ...
```

## Supported RTCM Message Types

The advanced version handles the following RTCM ephemeris messages:

| Message Type | System | Description |
|--------------|--------|-------------|
| 1019 | GPS | GPS ephemeris |
| 1020 | GLONASS | GLONASS ephemeris |
| 1021 | Helmert | Helmert transformation (not processed) |
| 1022 | Helmert | Helmert transformation extended (not processed) |
| 1023 | SBAS | SBAS ephemeris |
| 1024 | System | Transmit time (not processed) |
| 1044 | QZSS | QZSS ephemeris |
| 1045 | Galileo | Galileo I/NAV ephemeris |
| 1046 | Galileo | Galileo F/NAV ephemeris |
| 1047 | BeiDou | BeiDou ephemeris |
| 1048 | NavIC | NavIC ephemeris |

## Real-Time Processing Features

### Frame Extraction
- Automatic RTCM frame detection using preamble matching (0xD3)
- Proper handling of frame boundaries
- CRC-24Q validation for data integrity

### Error Handling
- Automatic retry on CRC errors
- Graceful handling of network timeouts
- Buffering and partial frame reconstruction
- Clear error messages with context

### Statistics & Monitoring
Every 30 seconds, the script reports:
- Total RTCM frames extracted
- CRC error rate
- Data buffer size
- Message type distribution
- Processing statistics

Example output:
```
[MAIN] [   60.2s] Frames:    342, CRC errors:    0, Buffer:   8512 bytes
[MAIN]     Message types: MT1045:124, MT1047:98, MT1019:76, MT1020:44
```

## Integration with SSRZ Demonstrator

These scripts can be used to generate ephemeris files for use with the main SSRZ demo:

```python
# In do_ssrz_demo.py or your own script
import subprocess
import time

# Generate fresh ephemeris data
print("Generating ephemeris data from NTRIP...")
proc = subprocess.Popen([
    'python', 'ntrip_to_rinex_nav_advanced.py',
    '--host', 'caster.gepos.sapos.de',
    '--port', '2101',
    '--mountpoint', 'ZSS-EPH-DE',
    '--duration', '300',  # 5 minutes
    '--output', '../test_data/fresh_ephemeris.rnx'
])
proc.wait()

# Use the generated file
nav_file = '../test_data/fresh_ephemeris.rnx'
print(f"Using ephemeris file: {nav_file}")

# Run SSRZ demo
from ssrz_demo import ssrz_demo
ssrz_demo(
    ssrz_file='ntrip://ZSS-EPH-DE@caster.gepos.sapos.de:2101',
    user_llh=[52.52, 13.40, 35.0],
    nav_file=nav_file,
    ...
)
```

## Performance Considerations

- **Buffer Management**: The RTCMFrameExtractor maintains a small buffer (grows as frames are received)
- **Throughput**: Typical NTRIP ephemeris streams deliver 0.5-5 KB/s
- **CPU Usage**: Minimal (mostly I/O bound)
- **Disk I/O**: RINEX records are written immediately as received

## Troubleshooting

### Connection Failed
```
[NTRIP] Connecting to caster.gepos.sapos.de:2101...
[ERROR] Failed to connect to NTRIP caster: [Errno 111] Connection refused
```
- Check hostname and port
- Verify internet connectivity
- Confirm NTRIP caster is accessible from your network

### No Data Received
```
[MAIN] [   60.0s] Frames:      0, CRC errors:    0, Buffer:      0 bytes
```
- Verify mountpoint name is correct
- Check if mountpoint requires authentication
- Confirm NTRIP caster supports that mountpoint

### CRC Errors
```
[MAIN]     CRC errors:   50
```
- Usually indicates network transmission errors (recovered automatically)
- Minor CRC errors are normal on unstable connections
- High error rates indicate poor network quality

### RINEX File Not Created
```
Permission denied: ephemeris.rnx
```
- Check directory write permissions
- Use absolute path for output file
- Ensure disk space is available

## Data Quality

The generated RINEX file contains:
- **Source**: Real-time RTCM streams from NTRIP casters
- **Accuracy**: Varies by caster (typically sub-meter level)
- **Update Rate**: Depends on mountpoint (usually 1-30 second updates)
- **Latency**: Real-time with 1-5 second delay typical

## License

These scripts are part of the Geo++ SSRZ Python Demonstrator and follow the same AGPL 3.0 license as the main project.

## References

- [RTCM Standard 10403](https://www.rtcm.org/) - Radio Technical Commission for Maritime Services
- [RINEX 3.04 Specification](https://www.igs.org/formats-and-standards)
- [IGS Real-Time Pilot Project](https://igs.org/real-time-pilot/)
- [BKG NTRIP Caster](https://igs.bkg.bund.de/ntrip/)
- [UNAVCO NTRIP Service](https://data-out.unavco.org/)
