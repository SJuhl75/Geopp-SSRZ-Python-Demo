# NTRIP Support in SSRZ Python Demonstrator

## Overview
The SSRZ Python Demonstrator now supports streaming SSRZ data from NTRIP casters in addition to reading from local files.

## Usage

### File Input (Original)
```python
SSRZ_FILE = '../test_data/FRA1060i.ssz'
```

### NTRIP Stream Input (New)
```python
SSRZ_FILE = 'ntrip://mountpoint@caster_host:port'
```

## URL Format
The NTRIP URL format is:
```
ntrip://[mountpoint]@[host]:[port]
```

### Parameters:
- **mountpoint**: The NTRIP mountpoint name (e.g., `ZSS-SSRZ-BRST-DE`)
- **host**: NTRIP caster hostname or IP address (e.g., `caster.gepos.sapos.de`)
- **port**: NTRIP caster port number (e.g., `2101`)

## Examples

### Example 1: Geo++ SAPOS SSRZ Stream
```python
SSRZ_FILE = 'ntrip://ZSS-SSRZ-BRST-DE@caster.gepos.sapos.de:2101'
```

### Example 2: BKG NTRIP Caster
```python
SSRZ_FILE = 'ntrip://SSRZ@igs-ip.net:2101'
```

### Example 3: Local Test File
```python
SSRZ_FILE = '../test_data/FRA1060i.ssz'
```

## Behavior

### Connection
- The client automatically detects NTRIP URLs (starting with `ntrip://`)
- Connects to the specified NTRIP caster
- Requests the specified mountpoint
- Validates the HTTP response (expects 200 OK)

### Data Streaming
- Data is streamed continuously from the NTRIP caster
- Default maximum buffer: 10 MB (to prevent excessive memory usage)
- **To stop streaming**: Press `Ctrl+C` (KeyboardInterrupt)
- All received data is processed identically to file-based input

### Output
- All decoded messages are written to output files in the `SSRZ_demo` folder
- Output filename uses the mountpoint name (e.g., `ZSS-SSRZ-BRST-DE_ssr.txt`)
- Debug messages show connection progress and data reception

## Debug Output

When connecting to an NTRIP caster, you'll see messages like:
```
[NTRIP] Parsed URL - Mountpoint: ZSS-SSRZ-BRST-DE, Host: caster.gepos.sapos.de, Port: 2101
[NTRIP] Connecting to caster.gepos.sapos.de:2101...
[NTRIP] Sending request for mountpoint: ZSS-SSRZ-BRST-DE
[NTRIP] Connected successfully, receiving data stream...
[MAIN] Streaming NTRIP data (press Ctrl+C to stop)...
[MAIN] Received 512 bytes (total: 512 bytes)
...
```

## Error Handling

Common errors and their causes:

| Error | Cause | Solution |
|-------|-------|----------|
| `Timeout connecting to NTRIP caster` | Cannot reach the server | Check host, port, and network connectivity |
| `NTRIP server error: 401 Unauthorized` | Invalid mountpoint or authentication required | Verify mountpoint name and credentials |
| `NTRIP server error: 404 Not Found` | Mountpoint doesn't exist | Check the correct mountpoint name |
| `Connection refused` | Server not running or wrong port | Verify port number and server status |

## Implementation Details

### NTRIPClient Class
Located in `ntrip_client.py`, provides:
- `connect()`: Establish connection to NTRIP caster
- `read_data()`: Read data chunk from stream
- `disconnect()`: Close connection
- `stream_ntrip_data()`: Convenience function for streaming with callback

### Integration
- Automatic URL detection in `do_ssrz_demo()` function
- Seamless integration with existing SSRZ processing pipeline
- Data format remains unchanged (same RTCM frame format)

## Performance Considerations

- Network latency may affect message processing timing
- Consider NAV_FILE setting for accurate time-dependent processing
- Stream processing has a 10 MB default buffer limit
- Long-running streams should use navigation files with recent data
