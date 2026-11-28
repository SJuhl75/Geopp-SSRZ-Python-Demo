# VRS Port Configuration Fix

## Issue Found
RTKLIB was getting 404 when connecting to `/VRS` because both SSRZ NTRIP and VRS servers were trying to use the same port (2102).

## Solution Applied
Changed VRS_NTRIP_PORT from 2102 to **2103**

### Configuration Updated (main.py line 465)
```python
VRS_NTRIP_PORT = 2103  # Different from SSRZ NTRIP (2102)
```

## New Server Configuration

| Server | Host | Port | Mountpoint | Purpose |
|--------|------|------|-----------|---------|
| **SSRZ NTRIP** | localhost | **2102** | `/SSRZ-SSR` | SSR corrections (RTCM 1057-1068, etc.) |
| **VRS Server** | localhost | **2103** | `/VRS` | Synthetic VRS observations |

## Updated RTKLIB Connection Strings

### For SSRZ Corrections (existing):
```
ntrip://localhost:2102/SSRZ-SSR
```

### For VRS Observations (new):
```
ntrip://localhost:2103/VRS
```

## Testing

1. Start main.py with ENABLE_VRS=True
2. Wait for initialization messages
3. Connect RTKLIB to: `ntrip://localhost:2103/VRS`
4. Monitor for successful connection (no 404 errors)

## Expected Output

```
[NTRIP] ✓ Server started on localhost:2102/SSRZ-SSR
[VRS] ✓ Server started on localhost:2103/VRS
```

## Port Availability

To verify ports are free:
```bash
netstat -an | grep -E '210[23]'
# Should show: LISTEN on both 2102 and 2103
```

---

**Status**: Configuration fixed. Ready for re-testing.
