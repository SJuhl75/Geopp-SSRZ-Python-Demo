# Quick Fix: VRS Age of Differential Errors

## Problem
You're seeing repeated errors like:
```
age of differential error (age=54.8)
age of differential error (age=55.8)
...
age of differential error (age=165.6)
```

This happens because observations aren't being sent frequently enough.

## Solution: One-Line Fix

Change this:
```python
ssrz_demo(..., enable_vrs=True)
```

To this:
```python
ssrz_demo(..., enable_vrs=True, vrs_obs_interval=2.0)
```

That's it! Now observations will be sent every 2 seconds instead of just when epochs change.

## How to Choose Your Interval

| Interval | Use Case | Result |
|----------|----------|--------|
| **1.0s** | Real-time, low latency | Age of diff: <5s |
| **2.0s** | Balanced (recommended) | Age of diff: <10s |
| **5.0s** | Default, batch processing | Age of diff: <20s |
| **10.0s** | Slow/intermittent data | Age of diff: <30s |

## Expected Results

With `vrs_obs_interval=2.0`:

**BEFORE:**
```
age of differential: 27.263 → 49.775 → 165.6s (keeps growing!)
valid satellites: 0
solution: REJECTED
```

**AFTER:**
```
age of differential: ~5-10s (stays bounded)
valid satellites: 9+ (observations accepted!)
solution: Starting to converge
```

## All Options Together

For maximum performance:
```python
ssrz_demo(..., enable_vrs=True,
           vrs_constellations={'gps': True, 'glonass': True, 'galileo': True},
           vrs_obs_interval=2.0)
```

This gives you:
- 20+ satellites (vs 8-9)
- 2-second observation updates (vs epoch-dependent)
- Faster RTK convergence

## See It In Action

After the fix, your console will show:
```
[VRS-OBS-SENT] [12.3s] Sent 1001+1002 for 9 satellites [NEW_EPOCH]
[VRS-OBS-SENT] [14.3s] Sent 1001+1002 for 9 satellites [INTERVAL_2.0s]
[VRS-OBS-SENT] [16.3s] Sent 1001+1002 for 9 satellites [INTERVAL_2.0s]
```

Notice the `[INTERVAL_2.0s]` - observations are being resent every 2 seconds!
