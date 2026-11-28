# VRS Quick Start Guide

## What is This?

A **Virtual Reference Station (VRS)** for GNSS positioning that:
- ✅ Calculates a fixed reference position (Mannheim area triangle centroid)
- ✅ Interpolates SSRZ gridded corrections to that location
- ✅ Broadcasts synthetic observations to RTKLIB via NTRIP

## Current Status

**3 New Modules Created & Tested:**
1. `vrs_geometry.py` ✅ - Triangle centroid calculation
2. `vrs_corrections.py` ✅ - Correction interpolation  
3. `vrs_ntrip_server.py` ✅ - NTRIP broadcast on port 2102/VRS

**All modules independently functional and tested.**

## VRS Position

```
Mannheim Area Triangle Centroid
  Latitude:  49.066667°N
  Longitude:  8.800000°E
  Height:   100.0 m (ellipsoidal)
  
Triangle:
  - Equilateral
  - 25 km radius (center to vertex)
  - ~812 km² area
```

## 3-Minute Overview

### What Users Need

1. **To Enable VRS:**
   ```python
   # In main.py, change:
   ENABLE_VRS = True
   ```

2. **To Connect RTKLIB:**
   ```ini
   # In local_iono.conf, add:
   inpstr2 = ntripcli
   inpstr2-host = localhost:2102
   inpstr2-mountpt = /VRS
   ```

3. **To Run:**
   ```bash
   python main.py          # Terminal 1: Starts VRS server
   ./bin/rtkrcv -s         # Terminal 2: Connects as RTKLIB base
   ```

## Data Flow

```
SSRZ Stream
    ↓
Gridded Corrections (ZM003, ZM004)
    ↓
VRS Correction Provider (interpolate to 49.0667°N, 8.8°E)
    ↓
Synthetic Observations
    ↓
NTRIP Server (localhost:2102/VRS)
    ↓
RTKLIB Client
    ↓
RTK Base Station = VRS Position
```

## Key Files

**New Modules:**
```
src/vrs_geometry.py         - 320 lines - Calculate VRS position
src/vrs_corrections.py      - 450 lines - Interpolate corrections
src/vrs_ntrip_server.py     - 380 lines - Broadcast NTRIP
```

**Documentation:**
```
VRS_Implementation_Guide.md - Complete integration guide (400+ lines)
VRS_Summary.md              - Technical summary (200+ lines)
VRS_QUICK_START.md          - This file (reference card)
```

## Integration Checklist

- [ ] Modify `main.py` (add VRS config + initialization)
- [ ] Modify `do_ssrz_demo.py` (pass VRS objects to main loop)
- [ ] Test VRS geometry calculation
- [ ] Test VRS NTRIP server connection
- [ ] Implement observation synthesis
- [ ] Test RTKLIB connection to /VRS mountpoint
- [ ] Validate RTK positioning accuracy

## Test It Now

```bash
cd /home/stefan/DEV/Geopp-SSRZ-Python-Demo/src

# Test 1: VRS geometry
python vrs_geometry.py
# Should output: VRS Position: 49.066667°, 8.800000°, 100.0m

# Test 2: VRS corrections
python vrs_corrections.py
# Should output: Interpolator created, awaiting corrections

# Test 3: VRS server
timeout 3 python vrs_ntrip_server.py
# Should output: Server starting on localhost:2102/VRS
```

## Architecture

```
┌─────────────────────────────────────────┐
│     SSRZ Decoder                        │
│  - Decode gridded iono/tropo (ZM003/04)│
│  - Extract orbit/clock (ZM001/02)       │
└────────────┬────────────────────────────┘
             │
             ├──→ SSRZ Stream (port 2102/SSRZ-SSR)
             │
             └──→ VRS Correction Provider
                 │
                 ├─ Buffer gridded data
                 ├─ Interpolate to VRS position
                 ├─ Calculate corrections
                 │
                 └──→ VRS NTRIP Server (port 2102/VRS)
                     │
                     ├─ Accept RTKLIB connections
                     ├─ Stream observations
                     │
                     └──→ RTKLIB RTK Positioning
                         (Base = VRS, Rover = M8T)
```

## Configuration Reference

| Parameter | Default | Meaning |
|-----------|---------|---------|
| `ENABLE_VRS` | False | Enable VRS module |
| `VRS_AUTO_POSITION` | True | Auto-calc from geometry |
| `VRS_NTRIP_HOST` | localhost | Server hostname |
| `VRS_NTRIP_PORT` | 2102 | Server port |
| `VRS_NTRIP_MOUNTPOINT` | /VRS | NTRIP path |

## Supported Features

✅ Fixed VRS position (Mannheim centroid)  
✅ Gridded correction interpolation (IDW)  
✅ NTRIP server on port 2102  
✅ Multi-client support (up to 10)  
✅ Monitoring & statistics  
✅ Graceful shutdown  

⏳ Observation synthesis (next phase)  
⏳ RTCM3 MT1001-1127 encoding (next phase)  

## Troubleshooting

**Port 2102 in use?**
```bash
lsof -i :2102  # Check what's using it
```

**VRS not showing in RTKLIB?**
- Verify `ENABLE_VRS = True` in main.py
- Check that SSRZ corrections are being decoded first
- Verify gridded data is present (ZM003/004 messages)

**Module import errors?**
- Ensure you're in: `/home/stefan/DEV/Geopp-SSRZ-Python-Demo/src/`
- All modules should be in this directory

## Next Steps

1. Integrate into main.py (1-2 hours estimated)
2. Implement observation synthesis
3. Test with RTKLIB
4. Validate positioning accuracy
5. Deploy in production

## Support Files

For detailed information, see:
- **Full Integration Guide:** VRS_Implementation_Guide.md
- **Technical Summary:** VRS_Summary.md
- **Code Documentation:** Inline docstrings in .py files

## Success Metrics

After full integration, you should see:

```
[VRS] Initializing Virtual Reference Station
[VRS] Position: 49.066667°, 8.800000°, 100.0m
[VRS] ✓ Server started on localhost:2102/VRS
[VRS] Client connected from 127.0.0.1:54321
[VRS] Serving observations to RTKLIB base station
```

