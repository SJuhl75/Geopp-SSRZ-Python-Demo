# VRS Observation Transmission Interval Tuning

## Problem Solved

**Age of Differential Errors** were occurring because observations weren't being transmitted frequently enough. With file-based SSRZ data, epochs batch together, causing long delays between observation sends.

**Example error from RTKLIB:**
```
15:37:23.00: age of differential error (age=54.8)
15:37:24.00: age of differential error (age=55.8)
...
```

## Solution: Tunable Observation Interval

Added `vrs_obs_interval` parameter to control how frequently VRS observations are sent to RTKLIB, independent of SSRZ epoch batching.

## Usage

### Default (5 second interval - recommended for file replay)
```python
ssrz_demo(..., enable_vrs=True)
# Observations sent every 5 seconds
```

### Real-Time (1 second interval - low latency)
```python
ssrz_demo(..., enable_vrs=True, vrs_obs_interval=1.0)
# Observations sent every 1 second
# Best for real-time NTRIP streams
```

### Batch Mode (10 second interval - conservative)
```python
ssrz_demo(..., enable_vrs=True, vrs_obs_interval=10.0)
# Observations sent every 10 seconds
# For slow or intermittent data sources
```

### Custom Interval
```python
ssrz_demo(..., enable_vrs=True, vrs_obs_interval=2.5)
# Observations sent every 2.5 seconds
```

## How It Works

The buffering system now sends observations based on **two triggers**:

1. **New Epoch Detected** - Observations sent immediately when a new GPS epoch is received (optimal)
2. **Interval Timeout** - Observations resent after N seconds have passed, even if no new epoch (prevents age-of-differential errors)

The reason for each send is logged:
```
[VRS-OBS-SENT] [295.1s] Sent 1001+1002 for 9 satellites [NEW_EPOCH]
[VRS-OBS-SENT] [300.2s] Sent 1001+1002 for 9 satellites [INTERVAL_5.0s]
[VRS-OBS-SENT] [305.3s] Sent 1001+1002 for 9 satellites [INTERVAL_5.0s]
```

## Recommended Settings

| Use Case | Interval | Notes |
|----------|----------|-------|
| Real-time NTRIP | 1.0s | Minimum latency, frequent updates |
| Mixed (file + live) | 2-3s | Balanced approach |
| File replay | 5.0s | Default, good for SSRZ batch processing |
| Slow data source | 10.0s | Conservative, low bandwidth |

## RTKLIB Threshold

RTKLIB's default "age of differential" threshold is ~60 seconds:
- **Below 60s** = Normal operation
- **60s+** = Age of differential error
- **>120s** = Solution rejected

With `vrs_obs_interval=5.0`, observations stay well below threshold.

## Technical Details

### Buffer Initialization
```python
ssrz_demo._vrs_obs_buffer = {
    ...
    'last_send_time': time.time(),      # When last observation was sent
    'obs_interval': vrs_obs_interval    # Interval in seconds
}
```

### Send Decision Logic
```python
elapsed_since_send = time.time() - vrs_buf['last_send_time']
should_send = (new_epoch_detected) OR (elapsed_since_send >= interval)
```

### After Sending
```python
vrs_buf['last_send_time'] = time.time()  # Reset timer
```

## Testing With Your Setup

To fix the age-of-differential errors you're seeing:

**Option 1: Use default (5s interval)**
```python
ssrz_demo(..., enable_vrs=True)
# Should keep age < 30s
```

**Option 2: More aggressive (2s interval)**
```python
ssrz_demo(..., enable_vrs=True, vrs_obs_interval=2.0)
# Should keep age < 10s (faster RTKLIB processing)
```

**Option 3: Ultra-conservative (1s interval)**
```python
ssrz_demo(..., enable_vrs=True, vrs_obs_interval=1.0)
# Real-time latency, always fresh observations
```

## Expected Improvements

**Before** (no interval):
```
age of differential: 27.263 → 49.775 → 165.6 seconds (grows until next epoch)
valid satellites: 0 (solution rejected due to stale observations)
```

**After** (with 5s interval):
```
age of differential: ~5-15 seconds (stays bounded)
valid satellites: 9-12 (solution forming)
DOP improvements: faster convergence
```

## Combining With Multi-Constellation

Use together for maximum improvement:

```python
ssrz_demo(..., enable_vrs=True,
           vrs_constellations={'gps': True, 'glonass': True, 'galileo': True},
           vrs_obs_interval=2.0)
# 20+ satellites + 2 second update rate = fast convergence
```

## Backward Compatibility

Existing code continues to work with default 5.0 second interval:
```python
ssrz_demo(...)  # vrs_obs_interval defaults to 5.0s
```
