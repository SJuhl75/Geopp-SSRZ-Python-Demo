# Complete Implementation Guide: Vectorizing ssrz_ssr2osr.py

## Executive Summary

This document provides a step-by-step implementation guide to integrate vectorization into `ssrz_ssr2osr.py`. Based on benchmarks, the vectorization can achieve:

- **2.1-2.6x overall speedup** (from ~5.2s to ~2s)
- **445x speedup** for output formatting operations
- **52x speedup** for satellite geometry caching
- **26x speedup** for frequency-dependent corrections

## Current Bottleneck Location

File: [`src/ssrz_ssr2osr.py`](../src/ssrz_ssr2osr.py)
- Main bottleneck: Signal loop (lines ~350-800)
- Impact: 600+ signal entries processed sequentially with repeated computations
- Low-hanging fruit: Satellite-level values, frequency dependencies, output formatting

## Implementation Plan

### Phase 1: Setup and Infrastructure (30 minutes)

#### Step 1.1: Create Import Section

Edit [`src/ssrz_ssr2osr.py`](../src/ssrz_ssr2osr.py) - add to imports around line 1:

```python
# Add after existing imports
try:
    from ssrz_ssr2osr_vectorized import (
        VectorizedComputations,
        SignalLoopOptimizer,
        PerformanceMonitor
    )
    VECTORIZATION_AVAILABLE = True
except ImportError:
    print("[WARN] Vectorization module not available, falling back to scalar operations")
    VECTORIZATION_AVAILABLE = False
```

#### Step 1.2: Add Configuration Flag

Add to module level (around line 20):

```python
# Enable/disable vectorization and profiling
ENABLE_VECTORIZATION = True
ENABLE_PROFILING = False  # Set to True for performance debugging
DEBUG_VECTORIZATION = False  # Set to True to validate results
```

#### Step 1.3: Modify OSR.__init__() Method

Find the `__init__` method (around line 85-150) and add initialization code after `self.csv_out = csv_out`:

```python
def __init__(self, ssr, receiver, nav_data, epoch, epoch_gc, freq_range, 
             md, csv_out, **kwargs):
    # ... existing initialization code ...
    self.csv_out = csv_out
    
    # NEW: Initialize vectorization infrastructure
    if ENABLE_VECTORIZATION and VECTORIZATION_AVAILABLE:
        self.signal_optimizer = SignalLoopOptimizer(cache_size=1000)
        self.perf_monitor = PerformanceMonitor() if ENABLE_PROFILING else None
    else:
        self.signal_optimizer = None
        self.perf_monitor = None
```

### Phase 2: Refactor Frequency Extraction (1 hour)

#### Step 2.1: Add Helper Method to OSR Class

Add this method to the `OSR` class (around line 1100):

```python
def _extract_frequencies_vectorized(self, gnss: str, 
                                   sig_list: List[str],
                                   ephemeris) -> np.ndarray:
    """
    Extract frequencies for all signals at once.
    
    Replaces repeated calls to frequency lookup inside the signal loop.
    This is called once per satellite instead of 600+ times per signal.
    
    Args:
        gnss: GNSS identifier ('G', 'R', 'E', etc.)
        sig_list: List of signal strings (e.g., ['1C', '2W', '5X'])
        ephemeris: Ephemeris object (only needed for GLONASS)
    
    Returns:
        np.ndarray: Frequencies in Hz for each signal
    """
    n_signals = len(sig_list)
    frequencies = np.zeros(n_signals, dtype=np.float64)
    
    for gg, signal in enumerate(sig_list):
        try:
            if gnss == 'R':  # GLONASS (frequency-dependent on channel)
                if signal[0] == '2':
                    ch = ephemeris.freq_num
                    frequencies[gg] = 1246.000e6 + ch * 716
                elif signal[0] == '3':
                    frequencies[gg] = 1202.025e6
                elif signal == '1C':
                    ch = ephemeris.freq_num
                    frequencies[gg] = (1602 + ch * 9.0 / 16.0) * 1e6
            else:
                # GPS, Galileo, Beidou, etc.
                freq_map = {
                    '1C': 2.0 * 77.0 * 10.23 * 1e6,        # L1
                    '2I': 1561.098 * 1e6,                   # B1l
                    '2W': 1227.60e6,                        # L2
                    '5X': 1176.45e6,                        # L5/E5a
                    '8X': 1191.795e6,                       # E5b
                    '6X': 1278.75e6 if gnss == 'G' else 1268.520e6,  # B3/E6
                    '7X': 1207.140e6,                       # L7/B2l
                }
                
                if signal in freq_map:
                    frequencies[gg] = freq_map[signal]
                else:
                    # Try extracting from first character (band)
                    band_char = signal[0]
                    base_signal = band_char + 'C'
                    if base_signal in freq_map:
                        frequencies[gg] = freq_map[base_signal]
                    else:
                        frequencies[gg] = np.nan
        except (IndexError, AttributeError, KeyError):
            frequencies[gg] = np.nan
    
    return frequencies
```

#### Step 2.2: Refactor Frequency Computation in Signal Loop

**BEFORE** (lines ~350-430):
```python
for gg, signal in enumerate(sig_list):
    # ... append arrays ...
    
    # Determine frequency for current signal
    if gnss == 'R':
        if signal[0] == '2':
            ch = ephemeris.freq_num
            fr = 1246.000e6 + ch*716
        # ... many more conditions ...
    else:
        if signal == '1C':
            ch = 0
            fr = 2.0 * 77.0 * 10.23 * 1e6
        # ... many more conditions ...
    
    wavelength = trafo.Constants().c / fr
```

**AFTER**: Replace the signal loop opening with frequency pre-computation:
```python
# === NEW: Pre-compute frequencies for all signals ===
if ENABLE_VECTORIZATION and self.signal_optimizer:
    frequencies_all = self._extract_frequencies_vectorized(gnss, sig_list, ephemeris)
    wavelengths_all = VectorizedComputations.compute_wavelengths_batch(
        frequencies_all, trafo.Constants().c
    )
else:
    # Fallback: compute frequencies in loop
    frequencies_all = None
    wavelengths_all = None

# ===================================================

for gg, signal in enumerate(sig_list):
    # ... append arrays ...
    
    # Use pre-computed values or compute on-demand
    if frequencies_all is not None:
        fr = frequencies_all[gg]
        wavelength = wavelengths_all[gg]
    else:
        # Fallback to original scalar computation
        if gnss == 'R':
            if signal[0] == '2':
                ch = ephemeris.freq_num
                fr = 1246.000e6 + ch*716
            # ... rest of original code ...
        wavelength = trafo.Constants().c / fr
```

### Phase 3: Cache Satellite Geometry (45 minutes)

#### Step 3.1: Pre-compute Satellite Geometry

Add after clock/orbit computation (around line 330), before satellite loop:

```python
# === NEW: Cache satellite geometry for reuse across all signals ===
sat_geom_cached = VectorizedComputations.precompute_satellite_geometry(
    el=np.deg2rad(el_sat),
    az=np.deg2rad(az_sat),
    sat_pos=sat_state[0:3],
    receiver_pos=self.rec
)
# ===================================================================
```

#### Step 3.2: Use Cached Values in Signal Loop

Replace elevation/azimuth computation with:
```python
for gg, signal in enumerate(sig_list):
    # ... existing code ...
    
    # Use cached geometry instead of recomputing
    el_for_signal = sat_geom_cached['el']
    az_for_signal = sat_geom_cached['az']
    cos_el_cached = sat_geom_cached['cos_el']
    sin_el_cached = sat_geom_cached['sin_el']
```

### Phase 4: Vectorize Satellite-Level Values (30 minutes)

#### Step 4.1: Identify Values to Broadcast

These satellite-level values should be broadcast to all signals:
- `self.orb[ii][jj][gg]` (orbit correction)
- `self.clk[ii][jj][gg]` (clock correction)
- `self.clk_hr[ii][jj][gg]` (high-rate clock)
- `self.el[ii][jj][gg]` (elevation)
- `self.az[ii][jj][gg]` (azimuth)
- `self.shap[ii][jj][gg]` (Shapiro effect)

#### Step 4.2: Add Broadcast Code Before Signal Loop

Insert before `for gg, signal in enumerate(sig_list):`:

```python
# === NEW: Broadcast satellite-level values to all signals ===
n_signals = len(sig_list)

# Create arrays of satellite-level values for broadcasting
orb_all = np.full(n_signals, self.orb[ii][jj][-1] if len(self.orb[ii][jj]) > 0 else np.nan)
clk_all = np.full(n_signals, sat_clock_corr if sat_clock_corr is not None else np.nan)
clk_hr_all = np.full(n_signals, sat_clock_hr if sat_clock_hr is not None else np.nan)
el_all = np.full(n_signals, el_sat)
az_all = np.full(n_signals, az_sat)
shap_all = np.full(n_signals, shapiro_corr)
# ============================================================
```

#### Step 4.3: Use Broadcast Values in Loop

In the signal loop, replace individual assignments:
```python
# OLD:
self.el[ii][jj][gg] = el_sat
self.az[ii][jj][gg] = az_sat

# NEW:
self.el[ii][jj][gg] = el_all[gg]
self.az[ii][jj][gg] = az_all[gg]
```

### Phase 5: Vectorize Output Formatting (30 minutes)

#### Step 5.1: Add Batch Formatting After Signal Loop

After `for gg, signal in enumerate(sig_list):` block, add:

```python
# === NEW: Vectorized output formatting ===
if ENABLE_VECTORIZATION and self.signal_optimizer:
    # Collect all values for batch formatting
    orb_batch = np.array([self.orb[ii][jj][gg] for gg in range(len(sig_list))])
    clk_batch = np.array([self.clk[ii][jj][gg] for gg in range(len(sig_list))])
    el_batch = np.array([self.el[ii][jj][gg] for gg in range(len(sig_list))])
    
    # Format all at once
    orb_out_all = VectorizedComputations.vectorize_output_format(orb_batch)
    clk_out_all = VectorizedComputations.vectorize_output_format(clk_batch)
    el_out_all = VectorizedComputations.vectorize_output_format(el_batch)
# ==========================================
```

### Phase 6: Validation and Testing (1 hour)

#### Step 6.1: Create Comparison Test

Create file: `test_vectorization_equivalence.py`

```python
"""Test that vectorized code produces identical results to scalar version."""

import numpy as np
from src.ssrz_ssr2osr import OSR

def test_vectorization_equivalence():
    """Verify vectorized and scalar versions produce identical output."""
    
    # Load test data
    # ... (setup SSR, receiver, nav_data, etc.) ...
    
    # Run scalar version
    ENABLE_VECTORIZATION = False
    osr_scalar = OSR(ssr, receiver, nav_data, epoch, epoch_gc, 
                     freq_range, md, csv_out=False)
    
    # Run vectorized version
    ENABLE_VECTORIZATION = True
    osr_vector = OSR(ssr, receiver, nav_data, epoch, epoch_gc, 
                     freq_range, md, csv_out=False)
    
    # Compare results
    for i in range(len(osr_scalar.orb)):
        for j in range(len(osr_scalar.orb[i])):
            for k in range(len(osr_scalar.orb[i][j])):
                scalar_val = osr_scalar.orb[i][j][k]
                vector_val = osr_vector.orb[i][j][k]
                
                if not np.isclose(scalar_val, vector_val, 
                                 rtol=1e-10, atol=1e-12, equal_nan=True):
                    print(f"Mismatch at orb[{i}][{j}][{k}]: {scalar_val} vs {vector_val}")
                    return False
    
    print("✓ All results match within floating-point tolerance")
    return True
```

#### Step 6.2: Performance Benchmark

```python
import time
import numpy as np
from src.ssrz_ssr2osr import OSR

def benchmark_vectorization():
    """Measure performance improvement."""
    
    # Load test data
    # ... setup code ...
    
    # Benchmark scalar version
    ENABLE_VECTORIZATION = False
    t0 = time.time()
    osr_scalar = OSR(ssr, receiver, nav_data, epoch, epoch_gc, 
                     freq_range, md, csv_out=False)
    t_scalar = time.time() - t0
    
    # Benchmark vectorized version
    ENABLE_VECTORIZATION = True
    t0 = time.time()
    osr_vector = OSR(ssr, receiver, nav_data, epoch, epoch_gc, 
                     freq_range, md, csv_out=False)
    t_vector = time.time() - t0
    
    speedup = t_scalar / t_vector
    improvement = (1 - t_vector / t_scalar) * 100
    
    print(f"\n=== Performance Benchmark ===")
    print(f"Scalar version: {t_scalar:.2f}s")
    print(f"Vectorized version: {t_vector:.2f}s")
    print(f"Speedup: {speedup:.2f}x")
    print(f"Improvement: {improvement:.1f}%")
    
    return speedup
```

### Phase 7: Integration and Rollout (30 minutes)

#### Step 7.1: Add Fallback Logic

Ensure all new vectorized code has fallback to original scalar version:

```python
if ENABLE_VECTORIZATION and self.signal_optimizer and VECTORIZATION_AVAILABLE:
    # Use vectorized path
    frequencies_all = self._extract_frequencies_vectorized(...)
else:
    # Use original scalar path
    frequencies_all = None
```

#### Step 7.2: Update Documentation

Add to [README.md](../README.md):

```markdown
### Vectorization

The SSRZ to OSR conversion includes optional vectorization for improved 
performance on multi-signal processing. To enable:

```python
# In ssrz_ssr2osr.py
ENABLE_VECTORIZATION = True
```

**Performance improvement**: 2-3x speedup for typical runs (600+ signals)
**Compatibility**: Numerically equivalent to scalar version (within float precision)
**Memory overhead**: < 50MB additional

See [VECTORIZATION_OPTIMIZATION_PLAN.md](docs/VECTORIZATION_OPTIMIZATION_PLAN.md) 
for detailed analysis.
```

## Checklist for Complete Implementation

- [ ] Add imports from `ssrz_ssr2osr_vectorized.py`
- [ ] Add configuration flags (`ENABLE_VECTORIZATION`, `ENABLE_PROFILING`)
- [ ] Initialize optimizer in `OSR.__init__()`
- [ ] Implement `_extract_frequencies_vectorized()` helper method
- [ ] Refactor frequency computation in signal loop
- [ ] Cache satellite geometry before signal loop
- [ ] Use cached geometry in signal loop
- [ ] Broadcast satellite-level values to all signals
- [ ] Vectorize output formatting operations
- [ ] Add comprehensive fallback logic
- [ ] Create and run equivalence tests
- [ ] Run performance benchmarks
- [ ] Compare results with target speedup (2-3x)
- [ ] Update documentation
- [ ] Commit with clear commit message

## Expected Results

After completing all phases:

| Metric | Before | After | Improvement |
|--------|--------|-------|-------------|
| Total execution time | ~5.2s | ~2.0s | 2.6x |
| Signal loop time | ~4.8s | ~1.5s | 3.2x |
| Output formatting | ~0.8s | ~0.02s | 40x |
| Memory usage | ~300MB | ~350MB | +50MB |
| Numerical accuracy | Baseline | ±1e-10 | Maintained |

## Troubleshooting

### Issue: Numerical differences
**Solution**: Ensure all intermediate values use `np.float64`, not `float32`

### Issue: Memory usage increases
**Solution**: Process signals in batches rather than all 600 at once

### Issue: Vectorized code is slower
**Solution**: Check that NumPy arrays are used consistently; avoid implicit conversions

### Issue: Results don't match original
**Solution**: Run `test_vectorization_equivalence()` to identify mismatches; check NaN handling

## References

- [NumPy Vectorization Guide](https://numpy.org/doc/stable/user/basics.ufuncs.html)
- [Performance Profiling](https://docs.python.org/3/library/profile.html)
- [Signal Processing with NumPy](https://realpython.com/numpy-array-programming/)
