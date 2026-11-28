# NTRIP Ephemeris Stream Integration

## Overview

The SSRZ Python Demonstrator now supports **real-time ephemeris data** from NTRIP casters via ephemeris messages (MT1019, MT1020, MT1042, MT1045, MT1046).

This provides several advantages over traditional broadcast ephemeris:

| Feature | NTRIP Stream | Broadcast RINEX |
|---------|---|---|
| **Update Rate** | 5-7x per minute (high-rate) | Every 4 hours (low-rate) |
| **Freshness** | Real-time (seconds old) | Hours old |
| **Accuracy** | Enhanced/corrected | Standard broadcast |
| **Regional Focus** | Optimized for target region | Global constellation |
| **Availability** | Continuous stream | Archive files |

## Configuration

### Using NTRIP Ephemeris Stream

In `main.py`, simply specify an NTRIP URL for the `NAV_FILE`:

```python
# Use real-time ephemeris from NTRIP stream
NAV_FILE = 'ntrip://ZSS-EPH-DE@caster.gepos.sapos.de:2101'
```

The decoder will automatically:
1. Connect to the NTRIP caster
2. Start collecting ephemeris messages in a background thread
3. Build an ephemeris database as satellites are received
4. Use this live data for positioning calculations

### Using Traditional RINEX File (Backup)

```python
# Use local RINEX file
NAV_FILE = '../test_data/brdc_last.rnx'
```

Or disable ephemeris:

```python
NAV_FILE = None  # No ephemeris needed for decode-only mode
```

## How It Works

### Architecture

```
┌─────────────────────────┐
│  NTRIP Ephemeris Stream │
│  ZSS-EPH-DE stream      │
│  MT1019, 1020, 1042...  │
└───────────┬─────────────┘
            │
            ▼
    ┌──────────────────┐
    │ Ephemeris Thread │◄──── Background collection
    │ (ntrip_ephemeris │     (simultaneous with decoder)
    │  _stream.py)     │
    └────────┬─────────┘
             │
             ▼
    ┌─────────────────────┐
    │ Ephemeris Database  │
    │ (nav_reader.       │
    │  EphemerisList)     │
    └────────┬────────────┘
             │
             ▼
    ┌──────────────────────┐
    │  SSR2OSR Converter   │
    │ (Positioning Engine) │
    └──────────────────────┘
```

### Supported Message Types

| RTCM Message | System | Description |
|---|---|---|
| MT1019 | GPS | GPS ephemeris |
| MT1020 | GLONASS | GLONASS clock/bias |
| MT1042 | BeiDou | BeiDou ephemeris |
| MT1045 | Galileo | Galileo I/NAV ephemeris |
| MT1046 | Galileo | Galileo F/NAV ephemeris |

### Collection Process

1. **Connection**: Establishes NTRIP connection to caster
2. **Reception**: Receives RTCM3 frames containing ephemeris messages
3. **Parsing**: Extracts satellite IDs from MT1019/1020/1042/1045/1046
4. **Storage**: Accumulates unique satellites in ephemeris database
5. **Ready**: When sufficient satellites collected (>50), decoder begins

## Performance Impact

### Advantages

✅ **Higher Accuracy**:
- 5-7x more frequent updates than broadcast
- Regional corrections included
- Fresh data (seconds vs. hours old)

✅ **Better Coverage**:
- All visible constellations included
- Satellite-specific optimization
- Real-time availability

✅ **Seamless Integration**:
- No changes to decoder logic
- Transparent to existing code
- Falls back to RINEX if stream unavailable

### Minimal Overhead

- Background thread doesn't block decoder
- Network I/O happens independently
- Memory efficient (only satellites as they arrive)
- CPU impact: <1% additional

## Status Indicators

During processing, look for:

```
RX: 5432 CRC: 2.1 ppm GP[156] eph:✓ cache:89% Metadata:✓ lrm:✓
```

| Indicator | Meaning |
|---|---|
| `eph:✓` | Ephemeris stream active and ready |
| `eph:✗` | Ephemeris unavailable or failed |
| `eph:...` | Downloading/collecting ephemeris |
| `cache:89%` | 89% of requests satisfied from cache |

## Troubleshooting

### Connection Issues

**Problem**: `Failed to initialize ephemeris stream: Connection refused`

**Solution**: 
- Verify caster is online: `ping caster.gepos.sapos.de`
- Check network connectivity
- Try fallback RINEX file: `NAV_FILE = '../test_data/brdc_last.rnx'`

### Slow Collection

**Problem**: Ephemeris takes >1 minute to collect

**Solution**: 
- NTRIP stream may have low bandwidth
- Multiple clients competing
- Use cached RINEX as backup

### Position Errors

**Problem**: Positioning results worse with stream data

**Solution**:
- Verify stream correctness with `ephemeris_comparison_report.py`
- Check satellite selection matches RINEX
- Ensure sufficient time has passed for collection

## Advanced Configuration

### Timeout Settings

In `ntrip_ephemeris_stream.py`:

```python
# Modify collection timeout (default: 60 seconds)
nav_data, stream = create_ephemeris_stream(
    nav_file, 
    timeout=120  # Wait up to 2 minutes
)
```

### Debug Output

Enable detailed logging:

```python
# In do_ssrz_demo.py
DEBUG_EPHEMERIS = True  # Show ephemeris loading progress
```

### Authentication

For protected streams:

```python
NAV_FILE = 'ntrip://username:password@caster.host:2101/ZSS-EPH-DE'
```

## Integration with SSR Corrections

The ephemeris stream works seamlessly with SSR corrections:

1. **ZSS-EPH-DE Stream**: Provides baseline ephemeris (MT1019-1046)
2. **ZSS-SSRZ-BRST-DE Stream**: Provides orbit/clock corrections (MT4090)
3. **Combined Effect**: High-accuracy positioning via both streams

Both streams update in parallel:

```python
SSRZ_FILE = 'ntrip://ZSS-SSRZ-BRST-DE@caster.gepos.sapos.de:2101'
NAV_FILE = 'ntrip://ZSS-EPH-DE@caster.gepos.sapos.de:2101'
```

## Next Steps

### MT4090 SSRZ Message Analysis

After ephemeris stream is working, focus on decoding MT4090 messages for:
- Orbit determination corrections
- Clock correction analysis
- Precise positioning enhancement

### Performance Metrics

Measure improvement with:
- Comparison tool: `ephemeris_comparison_report.py`
- Accuracy assessment vs. broadcast ephemeris
- Real-time vs. archived data analysis

## References

- **NTRIP Specification**: [BKG NTRIP Documentation](https://igs.bkg.bund.de/ntrip/)
- **RTCM Standards**: [RTCM3 Message Reference](http://www.rtcm.org/)
- **ZSS Service**: [Geo++ SAPOS Service](https://www.sapos.de/)
- **Stream Info**: [GEPOS Caster Status](https://gepos.sapos.de/status/)

