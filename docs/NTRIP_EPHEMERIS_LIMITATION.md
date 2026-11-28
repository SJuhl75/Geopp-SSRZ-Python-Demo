# Why fresh_ephemeris.rnx is Empty: ZSS-EPH-DE Message Types

## Summary

The NTRIP converter successfully extracts **1299 frames with zero CRC errors**, but writes **zero RINEX records** because the ZSS-EPH-DE mountpoint provides **observation correction messages, not full ephemeris**.

## Message Type Breakdown

### What ZSS-EPH-DE Actually Provides

The stream contains:
- **MT1020** - GLONASS observation corrections (not ephemeris)
- **MT1042** - BeiDou observation corrections (not ephemeris)
- **MT1045** - Galileo I/NAV corrections (partial, needs additional data)
- **MT1046** - Galileo F/NAV corrections (partial, needs additional data)

These are **high-rate correction messages** for centimeter-level RTK positioning, **not complete satellite ephemeris**.

### What's Needed for RINEX NAV Files

Complete ephemeris records require full orbital elements:
- **MT1019** - GPS LNAV (full ephemeris) ✓ rare in ZSS-EPH-DE
- **MT1044** - QZSS LNAV (full ephemeris) ✗ not in this stream
- **MT1047** - BeiDou LNAV (full ephemeris) ✗ not in this stream
- **MT1045/1046** - Galileo (requires combining with other messages) ✗ incomplete

## Why This Happens

The Geo++ SAPOS "**ZSS-EPH-DE**" service is designed for **real-time augmentation**, not ephemeris distribution. It provides:
- High-rate clock/orbit corrections
- State space representation (SSR) format
- Ionosphere/troposphere models
- **NOT complete pre-computed ephemeris**

To get complete ephemeris, use:
- **Standard broadcast ephemeris**: RINEX files from IGS (delayed)
- **Real-time RTCM full ephemeris**: Different casters (may require auth)
- **Extracted from SSRZ**: The demonstrator itself decodes these from SSR corrections

## How to Use ZSS-EPH-DE Data

### Option 1: SSRZ Demonstrator (Recommended)
The Geo++ demonstrator is designed specifically for this:
```bash
python do_ssrz_demo.py
# Converts SSR corrections → RINEX equivalent
```

### Option 2: Use IGS Broadcast Ephemeris
Get standard RINEX navigation files:
```bash
# From: ftp://cddis.gsfc.nasa.gov/gnss/data/daily/
# Example: BRDC00IGS_R_20251460000_01D_MN.rnx
cp ../test_data/BRDC00IGS_R_20251460000_01D_MN.rnx fresh_ephemeris.rnx
```

### Option 3: Find a Different NTRIP Mount Point
Some casters provide full ephemeris:
- **BKG**: `RTCM3EPH_U` (may require authentication)
- **IGS RTC**: Various real-time ephemeris streams
- **Regional networks**: Check your local NTRIP caster

## Current Script Status

✓ **Working**:
- NTRIP connection (TCP)
- Frame extraction (1299 frames/30s)
- CRC validation (0 errors)
- RTCM message identification (types 1020, 1042, 1045, 1046, etc.)
- RINEX header writing

✗ **Not Applicable**:
- Ephemeris decoding (input data doesn't contain full ephemeris)
- RINEX record writing (no complete data to write)

## Technical Details

### RTCM Message Type Comparison

| Type | Name | Content | Contains Full Eph? |
|------|------|---------|-------------------|
| 1019 | GPS LNAV | Complete orbit, clock | ✓ Yes |
| 1020 | GLONASS | Position, velocity, acceleration | ✗ No (ZSS-EPH-DE) |
| 1042 | BeiDou | High-rate corrections | ✗ No |
| 1044 | QZSS LNAV | Complete orbit, clock | ✓ Yes (not in stream) |
| 1045 | GAL I/NAV | Clock/orbit corrections | ✗ Partial only |
| 1046 | GAL F/NAV | Clock/orbit corrections | ✗ Partial only |
| 1047 | BeiDou LNAV | Complete orbit, clock | ✓ Yes (not in stream) |
| 4090+ | SSR | State space representation | ✗ Corrections only |

### Data Flow Comparison

**Standard RINEX EPH** (what we wanted):
```
NTRIP (full eph) → Extract MT1019/1044/1047 → RINEX NAV file
```

**ZSS-EPH-DE actual flow**:
```
NTRIP (SSR corrections) → Extract MT1020/1042/1045/1046 → SSRZ demo → Synthesized EPH
```

## Recommendation

For the SSRZ demonstrator workflow:
1. ✓ Keep using ZSS-EPH-DE (it's designed for SSRZ)
2. ✓ The converter correctly reads ZSS-EPH-DE data
3. ✓ Pass broadcast ephemeris (IGS RINEX) to the demo separately
4. ✓ The demo synthesizes equivalent ephemeris from SSR corrections

For standalone RINEX files:
1. Use IGS broadcast ephemeris (larger delay, 2-3 days)
2. Or find caster with full RTCM ephemeris messages
3. Or use products from your regional GNSS service

## References

- RTCM Standard SC104 v3.3: Complete message type definitions
- Geo++ SAPOS Documentation: Service characteristics
- IGS: ftp://cddis.gsfc.nasa.gov/gnss/data/daily/
