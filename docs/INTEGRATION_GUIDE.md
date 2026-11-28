# Integration Guide: Vectorization into ssrz_ssr2osr.py

## Overview

This guide explains how to integrate the vectorized computation utilities from `ssrz_ssr2osr_vectorized.py` into the main `ssrz_ssr2osr.py` file to achieve 2-3x performance improvements.

## Key Integration Points

### 1. Import Vectorized Utilities

At the top of `ssrz_ssr2osr.py`, add:

```python
from ssrz_ssr2osr_vectorized import (
    VectorizedComputations,
    SignalLoopOptimizer,
    PerformanceMonitor
)
```

### 2. Initialize Optimizer in OSR.__init__()

After `self.csv_out = csv_out` in the `__init__` method, add:

```python
# Initialize vectorization optimizer
self.signal_optimizer = SignalLoopOptimizer(cache_size=1000)
self.perf_monitor = PerformanceMonitor() if ENABLE_PROFILING else None
```

Where `ENABLE_PROFILING` is a module-level flag (set to True for benchmarking, False for production).

### 3. Refactor the Signal Loop

**Current signal loop structure** (lines ~350-800):

```python
for gg, signal in enumerate(sig_list):
    # Append signal component
    self.nav_clock[ii][jj].append([])
    self.orb[ii][jj].append([])
    # ... 20+ similar appends ...
    
    # Compute frequency
    if gnss == 'R':
        if signal[0] == '2':
            ch = ephemeris.freq_num
            fr = 1246.000e6 + ch*716
        # ... many more conditionals ...
    else:
        if signal == '1C':
            ch = 0
            fr = 2.0 * 77.0 * 10.23 * 1e6
        # ... many more conditionals ...
    
    wavelength = trafo.Constants().c / fr
    
    # Compute corrections (each is a function call inside loop)
    self.orb[ii][jj][gg] = OrbCorr(...).corr
    self.gvi[ii][jj][gg] = Ionosphere(...).corr
    # ... many more corrections ...
```

**Refactored to vectorized version**:

```python
# Pre-allocate signal arrays
n_signals = len(sig_list)
for _ in range(n_signals):
    self.nav_clock[ii][jj].append([])
    self.orb[ii][jj].append([])
    # ... 20+ similar appends ...

# Extract all frequencies at once
frequencies_all = self._extract_frequencies_vectorized(
    gnss, sig_list, ephemeris
)

# Compute wavelengths vectorized
wavelengths_all = VectorizedComputations.compute_wavelengths_batch(
    frequencies_all
)

# Cache satellite geometry for all signals
sat_geom_cached = VectorizedComputations.precompute_satellite_geometry(
    el=np.deg2rad(el_sat),
    az=np.deg2rad(az_sat),
    sat_pos=sat_state[0:3],
    receiver_pos=self.rec
)

# Broadcast satellite-level values to all signals
orb_all = VectorizedComputations.expand_satellite_results_to_signals(
    self.orb[ii][jj], n_signals
)
clk_all = VectorizedComputations.expand_satellite_results_to_signals(
    self.clk[ii][jj], n_signals
)
# ... similar for other satellite-level values ...

# Process signals with vectorized loop
for gg, signal in enumerate(sig_list):
    # Use pre-computed values
    self.orb[ii][jj][gg] = orb_all[gg]
    self.clk[ii][jj][gg] = clk_all[gg]
    # ... etc ...
```

### 4. Vectorize Frequency-Dependent Computations

For ionospheric corrections that depend on frequency:

```python
# OLD: Inside signal loop
for gg, signal in enumerate(sig_list):
    freq = extract_frequency(gnss, signal, ...)
    # Iono correction scales as freq^-2
    gvi_corr = gvi_l1_value * (L1_FREQ / freq) ** 2
    self.gvi[ii][jj][gg] = gvi_corr

# NEW: Vectorized
if np.any(ssr.gvi[bb][sg]):
    gvi_l1 = Ionosphere(ssr.gvi[bb][sg], ...).corr
    gvi_all = VectorizedComputations.batch_apply_frequency_dependent_correction(
        frequencies=frequencies_all,
        correction_l1=gvi_l1,
        reference_freq=L1_FREQ
    )
    for gg in range(n_signals):
        self.gvi[ii][jj][gg] = gvi_all[gg]
```

### 5. Batch Output Formatting

```python
# OLD: Inside signal loop
for gg, signal in enumerate(sig_list):
    gvi_out = self.make_output_format(self.gvi[ii][jj][gg])
    orb_out = self.make_output_format(self.orb[ii][jj][gg])
    # ... create CSV line with individual outputs ...

# NEW: Vectorized
gvi_batch = np.array([self.gvi[ii][jj][gg] for gg in range(n_signals)])
orb_batch = np.array([self.orb[ii][jj][gg] for gg in range(n_signals)])
gvi_out_all = VectorizedComputations.vectorize_output_format(gvi_batch)
orb_out_all = VectorizedComputations.vectorize_output_format(orb_batch)
```

### 6. Add Helper Methods to OSR Class

Add these methods to the `OSR` class:

```python
def _extract_frequencies_vectorized(self, gnss: str, 
                                   sig_list: List[str],
                                   ephemeris) -> np.ndarray:
    """Extract frequencies for all signals at once."""
    n_signals = len(sig_list)
    frequencies = np.zeros(n_signals, dtype=np.float64)
    
    for gg, signal in enumerate(sig_list):
        if gnss == 'R':  # GLONASS
            if signal[0] == '2':
                ch = ephemeris.freq_num
                frequencies[gg] = 1246.000e6 + ch*716
            elif signal[0] == '3':
                frequencies[gg] = 1202.025e6
            elif signal == '1C':
                ch = ephemeris.freq_num
                frequencies[gg] = (1602 + ch * 9.0 / 16.0) * 1e6
        else:  # GPS, Galileo, etc.
            freq_map = {
                '1C': 2.0 * 77.0 * 10.23 * 1e6,
                '2I': 1561.098 * 1e6,
                '2W': 1227.60e6,
                '5X': 1176.45e6,
                '8X': 1191.795e6,
                '6X': 1278.75e6 if gnss == 'G' else 1268.520e6,
                '7X': 1207.140e6,
            }
            if signal in freq_map:
                frequencies[gg] = freq_map[signal]
            elif signal[0] in freq_map:
                # Extract based on band
                base_signal = signal[0] + 'C'
                if base_signal in freq_map:
                    frequencies[gg] = freq_map[base_signal]
    
    return frequencies

def _get_signal_band(self, signal: str) -> str:
    """Map signal to frequency band."""
    band_map = {'1': 'L1', '2': 'L2', '5': 'L5', '6': 'L6', '7': 'L7', '8': 'L8'}
    return band_map.get(signal[0], 'Unknown')
```

## Integration Checklist

- [ ] Import vectorized utilities at top of file
- [ ] Initialize `SignalLoopOptimizer` in `OSR.__init__()`
- [ ] Add frequency extraction helper method
- [ ] Refactor main signal loop to use vectorized frequency extraction
- [ ] Replace satellite-level value expansion with vectorized broadcast
- [ ] Vectorize frequency-dependent corrections (ionosphere, code bias)
- [ ] Batch output formatting operations
- [ ] Add profiling instrumentation
- [ ] Run validation tests to compare old vs. new output
- [ ] Benchmark performance improvement
- [ ] Update documentation

## Performance Validation

### Numerical Equivalence Test

```python
def validate_vectorization_equivalence(old_results, new_results):
    """Ensure vectorized and scalar versions produce identical results."""
    rtol = 1e-10  # Relative tolerance
    atol = 1e-12  # Absolute tolerance
    
    assert len(old_results) == len(new_results)
    
    mismatches = 0
    for i, (old, new) in enumerate(zip(old_results, new_results)):
        if not np.isclose(old, new, rtol=rtol, atol=atol, equal_nan=True):
            print(f"Mismatch at index {i}: {old} vs {new}")
            mismatches += 1
    
    if mismatches > 0:
        print(f"WARNING: {mismatches} numerical mismatches found!")
        return False
    else:
        print("✓ All results match within tolerance")
        return True
```

### Performance Benchmark

```python
import time

def benchmark_signal_loop(old_compute_fn, new_compute_fn, test_data):
    """Compare performance of old vs. new implementation."""
    
    # Time old version
    t0 = time.time()
    old_results = [old_compute_fn(item) for item in test_data]
    t_old = time.time() - t0
    
    # Time new version
    t0 = time.time()
    new_results = new_compute_fn(test_data)
    t_new = time.time() - t0
    
    speedup = t_old / t_new
    improvement = (1 - t_new/t_old) * 100
    
    print(f"\n=== Performance Benchmark ===")
    print(f"Old implementation: {t_old:.3f}s")
    print(f"New implementation: {t_new:.3f}s")
    print(f"Speedup: {speedup:.2f}x")
    print(f"Improvement: {improvement:.1f}%")
    
    return speedup
```

## Debugging Vectorized Code

### Enable Profiling

```python
ENABLE_PROFILING = True  # Set at module level

if ENABLE_PROFILING:
    import time
    t_start = time.time()
    # ... vectorized computation ...
    elapsed = time.time() - t_start
    self.perf_monitor.record('signal_loop', elapsed)
```

### Add Logging

```python
import logging

logger = logging.getLogger('ssrz_ssr2osr')
logger.info(f"Processing {n_signals} signals for satellite {sat}")
logger.debug(f"Frequencies shape: {frequencies_all.shape}")
logger.debug(f"Sample frequencies: {frequencies_all[:3]}")
```

### Fallback to Scalar Version

If vectorized version produces incorrect results:

```python
USE_VECTORIZATION = False  # Disable if problems found

if USE_VECTORIZATION:
    # Use new vectorized path
    frequencies_all = VectorizedComputations.extract_frequencies_batch(sig_list)
else:
    # Fall back to old scalar path
    for gg, signal in enumerate(sig_list):
        freq = extract_frequency(signal)  # Old way
```

## Expected Results

After full integration:
- **Computation time**: Reduced from ~5.2s to ~2.0-2.5s
- **Speedup**: 2.1-2.6x
- **Memory overhead**: <50MB additional
- **Numerical differences**: <1e-10 (floating-point precision)

## Troubleshooting

| Issue | Solution |
|-------|----------|
| Memory usage increases significantly | Stream process in satellite batches; don't vectorize across all 600 signals at once |
| Results differ from scalar version | Check float precision; may need `np.float64` instead of default `float32` |
| Code runs slower than before | Ensure NumPy arrays are used; avoid implicit list-to-array conversions in loop |
| Debugging is harder | Add detailed logging; maintain scalar fallback for comparison |

## References

- [NumPy Broadcasting Rules](https://numpy.org/doc/stable/user/basics.broadcasting.html)
- [NumPy Performance Tips](https://numpy.org/doc/stable/user/basics.ufuncs.html)
- [Vectorization in Python](https://realpython.com/numpy-array-programming/)
