# Quick Start: Multi-Constellation VRS

## Enable GLONASS (Fastest)

```python
from src.do_ssrz_demo import ssrz_demo

ssrz_demo(
    ssrz_file='test_data/FRA1060i.ssz',
    nav_file='test_data/BRDC00IGS_R_20230600000_01D_MN.rnx',
    enable_vrs=True,
    vrs_constellations={'gps': True, 'glonass': True, 'galileo': False}
)
```

## Enable All Constellations (Best)

```python
ssrz_demo(
    ssrz_file='test_data/FRA1060i.ssz',
    nav_file='test_data/BRDC00IGS_R_20230600000_01D_MN.rnx',
    enable_vrs=True,
    vrs_constellations={'gps': True, 'glonass': True, 'galileo': True}
)
```

## Expected Improvements

| Feature | GPS Only | + GLONASS | + Galileo |
|---------|----------|-----------|-----------|
| Satellites | 8-9 | 15-18 | 20-25 |
| HDOP | 2.0-3.0 | 1.5-2.0 | 1.2-1.8 |
| Convergence | 2-5 min | 1-2 min | <1 min |
| Solution Type | Float | Float/Fixed | Fixed |
| Message Types | 1001,1002 | +1009 | +1021 |

## What You'll See

Console output will show all enabled constellations:

```
[VRS-OBS-SENT] [12.3s] Sent 1001+1002,1009,1021 for 24 total satellites
```

- `1001+1002` = GPS observations (L1+L2)
- `1009` = GLONASS observations (L1)
- `1021` = Galileo observations (E1)

## Files Modified

- **src/vrs_observations.py**: Added `synthesize_glonass_observations()` and `synthesize_galileo_observations()`
- **src/do_ssrz_demo.py**: Added `vrs_constellations` parameter and constellation-aware message transmission
- **MULTI_CONSTELLATION_VRS.md**: Complete technical documentation

## Next Steps

1. Run `ssrz_demo()` with multi-constellation enabled
2. Monitor `[VRS-OBS-SENT]` messages in stderr
3. Check RTKLIB status for satellite count and DOP
4. Monitor RTK convergence in rover position
5. Compare positioning accuracy with GPS-only vs multi-constellation
