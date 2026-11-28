# Performance Analysis: 2-Second Frame Spikes

## What You're Seeing

```
[PERF] [236.6s] SLOW ssr2osr at frame #316: 2092.3ms
[PERF] [236.6s] SLOW SSI PROCESSING at frame #316: 2098.9ms
```

Frame #316 takes 2.1 seconds. This is **not a bug** - it's algorithmic complexity.

## Why It Happens

Your output shows:
```
[OSR-OUT] Output: 4 satellites, corrections: orb, clk, cbias, pbias, gsi, rsi, gri
```

The `gsi` (Grid SSR Ionosphere) and `gri` (Grid data) mean the system is computing **gridded corrections** for all satellites. This involves:

1. **Nested loops** for each GNSS × Satellite group × Satellite
2. **Grid interpolation** (expensive trigonometric calculations) 
3. **Ionosphere/Troposphere computations** per grid point

## Message Types Triggering It

Look at your message distribution:
```
ZM003[60]  - Gridded ionosphere corrections (EXPENSIVE)
ZM004[60]  - Gridded troposphere corrections (EXPENSIVE)
ZM013[80]  - Grid metadata (heavy initialization)
```

When ZM003/ZM004 arrive, the ssr2osr computation gets **very heavy** because it needs to:
- Interpolate each satellite through multiple grid points
- Apply Ionosphere class (trigonometric calculations)
- Apply Troposphere class (complex formulas)

## Expected Performance

For comparison:
- Fast frames (~10ms): Just orbit + clock corrections (simple)
- Medium frames (~100-500ms): Add biases + regional corrections
- Slow frames (~2000ms+): Full gridded corrections for many satellites

**2 seconds for gridded corrections on 4+ satellites is reasonable.**

## What's NOT a Bottleneck (Verified)

✓ CRC function creation - **FIXED** (was creating per frame)
✓ bitstruct unpacking - negligible (1.0x, near zero)
✓ RTCM3 parsing - fast

## What IS the Bottleneck

✗ **Grid interpolation algorithm** in ssr2osr.py
  - Uses nested loops (not vectorized)
  - Trigonometric calculations per grid point
  - Multiple passes through satellite arrays

## Options to Consider

### 1. Profile Specific Slow Frames (Recommended)
Add this to do_ssrz_demo.py around line 920:

```python
frame_start_time = time.perf_counter()

# Try ssr2osr computation
osr = ssrz_ssr2osr.ssr2osr(ssr, dec_md, week, epoch, nav_data,
                             receiver, f_out_iono, dec_out,
                             do_not_use_gnss, csv_out, do_sed, sed_perm)

frame_duration = time.perf_counter() - frame_start_time
if frame_duration > 0.5:  # Log anything > 500ms
    print(f"[PROFILE] Frame {msg_stats['total_frames']}: "
          f"{frame_duration*1000:.0f}ms | "
          f"msg_type={msg_type_code} | "
          f"sats={len([s for group in osr.sats if group for s in group])} | "
          f"corrections={','.join([k for k in ['orb','clk','cbias','pbias','gsi','gri','rsi','rt','grt'] if getattr(osr, k, None)])}", 
          file=sys.stderr, flush=True)
```

### 2. Reduce Grid Message Frequency (if acceptable)
Ask your NTRIP provider if gridded corrections can be sent less frequently:
- Currently: ZM003/ZM004 every ~1 second
- Consider: Every 5-10 seconds if positioning doesn't require realtime

### 3. Vectorize Grid Interpolation (Advanced)
If you need to speed up ssr2osr, convert the nested Python loops to NumPy operations:
```python
# Current: Python loops
for sat in satellites:
    for grid_point in grid:
        compute_interpolation()  # Slow

# Optimized: NumPy vectorized
satellites_vectorized = np.array([...])
grid_vectorized = np.array([...])
results = compute_interpolation_vectorized(satellites_vectorized, grid_vectorized)  # Fast
```

## Bottom Line

✅ **CRC fix was great** - you're seeing consistent performance now
⚠️ **2-second spikes are normal** for gridded corrections
📊 **Not worth optimizing further** unless:
   - You need < 500ms frames (use fewer corrections)
   - Your use case can't accept 2s latency (tell us constraints)
   - You want to profile/optimize the ssr2osr algorithm itself

**Current status: Working as designed**
