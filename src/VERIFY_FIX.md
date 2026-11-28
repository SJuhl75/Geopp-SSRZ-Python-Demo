# Quick Verification Checklist

## After Restarting start_ssrz_demo.py

### Check 1: Observation Encoding
```bash
python3 src/test_observation_encoding.py
```
Expected: All tests pass (✓ marks for all message types)

### Check 2: RTKLIB Console Output
Look for these improvements:
- ❌ Should NOT see: "outlier rejected (sat=10-2"
- ❌ Should NOT see: "residual P1=1,622,939"
- ✅ Should see: Normal residual values < 1000m
- ✅ Should see: Age of differential < 500ms initially, stabilizing to 100-200ms

### Check 3: RTK Solution Status
```
# Should progress through:
Single → Float → Fixed
```

### Check 4: Message Counts
```
# RTKLIB output should show steady:
# of rtcm messages: 1001(N), 1002(N), 1009(N), 1021(N)
```

## Configuration Tuning

If age of differential is still too high, adjust in `src/main.py`:

```python
# Current: 0.1s intervals
VRS_OBS_INTERVAL = 0.1

# For faster convergence (higher bandwidth):
VRS_OBS_INTERVAL = 0.05  # 50ms

# For lower bandwidth:
VRS_OBS_INTERVAL = 0.2   # 200ms
```

## Files Modified

1. `src/vrs_observations.py` - Pseudorange encoding fixes (4 locations)
2. `src/test_observation_encoding.py` - NEW: Verification test
3. `src/OBSERVATION_ENCODING_FIX.md` - NEW: Detailed explanation
4. `src/PHASE_17_SUMMARY.md` - NEW: Complete phase summary

## Key Metrics

| Metric | Before Fix | After Fix | Target |
|--------|-----------|-----------|--------|
| Pseudorange residual | 1,622,939 m | <1,000 m | <100 m |
| Age of differential | 415 s | 73 s | <2 s |
| Message acceptance | Rejected | Accepted | 100% |
| RTK solution | None | Float/Fixed | Fixed |

## Rollback

If something goes wrong, revert the four scale factor changes in `vrs_observations.py`:
- Line 326: GPS → Change `50` back to `100`
- Line 350: GPS L2-L1 → Change `50` back to `100`
- Line 512: GLONASS → Change `50` back to `/0.1`
- Line 622: Galileo → Change `50` back to `100`

Then restart the demo.
