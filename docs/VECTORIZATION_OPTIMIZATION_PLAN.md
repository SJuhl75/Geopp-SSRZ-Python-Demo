# Vectorization Optimization Plan for ssrz_ssr2osr.py

## Current Performance Bottleneck

The `OSR::__init__` method processes SSR corrections through nested loops:
- **Loop structure**: GNSS groups → Satellites → Signals (innermost, tightest loop)
- **Benchmark**: ~5.2 seconds for ~55,000 signal entries (93 satellites × 600 signals)
- **Bottleneck**: Signal-level computations repeated for static receiver location

## Root Cause Analysis

The current implementation:
1. **Repeats receiver location computations**: For each signal, recomputes `pierce_point`, `ionosphere_gvi`, `ionosphere_gsi`, `ionosphere_rsi`, `solid_tides` - all dependent only on satellite elevation/azimuth and receiver location
2. **Inefficient loop patterns**: 
   - Repeated calls to small methods (e.g., `make_output_format`) inside innermost loop
   - Redundant satellite state vector copying
   - Atomic writes to nested lists instead of batch operations
3. **No parallelization**: Single-threaded execution of embarassingly parallel signal computations

## Optimization Strategy

### Phase 1: Vectorization via NumPy (Implementation Priority)
**Scope**: Signal loop vectorization for common receiver location  
**Estimated speedup**: 2-4x  
**Complexity**: Low-Medium

#### 1a. Pre-compute Satellite-Level Geometry
Cache derived quantities per satellite that feed signal computations:
```
- sat_geom = {
    'el': elevation angle,
    'az': azimuth,
    'sat_state': satellite position,
    'pierce_ppo': pierce point origin (cached once, used for all signals)
  }
```

#### 1b. Vectorize Pierce Point Computation
Original: Loop over 600 signals, calling `pierce_point()` each time
Vectorized approach:
- Compute pierce point once per satellite (elevation-dependent only)
- Broadcast to all signals for that satellite
- **Expected speedup**: 5-10x for pierce point alone (300+ redundant calls eliminated)

#### 1c. Batch Ionosphere/Troposphere Computation
Instead of:
```python
for gg, signal in enumerate(sig_list):
    freq = get_frequency(signal)  # Signal-dependent
    gvi = ionosphere_gvi(freq, elevation, ...)  # Elevation-independent core
```

Vectorize:
```python
# Extract frequencies once
freqs = np.array([get_frequency(sig) for sig in sig_list])
# Compute elevation-independent components (cached per satellite)
common_iono = compute_common_iono_factors(el, az, ...)
# Broadcast across all frequencies
gvi_all = compute_gvi_vectorized(freqs, common_iono)  # Shape: (n_signals,)
```

#### 1d. Batch Output Formatting
Original:
```python
for gg, signal in enumerate(sig_list):
    gvi_out = self.make_output_format(self.gvi[ii][jj][gg])
```

Vectorized:
```python
gvi_all = np.array([self.gvi[ii][jj][gg] for gg in range(n_signals)])
gvi_out_all = self.make_output_format(gvi_all)  # Batch operation
```

### Phase 2: Parallelization (Post-Vectorization)
**Scope**: Parallel signal processing via multiprocessing or threading  
**Estimated additional speedup**: 3-4x (4-core system)  
**Complexity**: Medium (requires thread-safe output collection)

### Phase 3: Algorithm Improvements (Future)
- Precompute iono grid interpolation tables (LUT) to avoid repeated grid lookups
- Cache ephemeris interpolation results
- Use scipy spatial indexing for grid cell lookup

## Implementation Roadmap

### Step 1: Create Vectorized Utility Functions
File: `ssrz_ssr2osr_vectorized.py` (new module)

```python
class VectorizedComputations:
    @staticmethod
    def vectorize_frequencies(signals):
        """Extract frequencies for all signals once."""
        
    @staticmethod
    def compute_gvi_vectorized(freqs, el, az, iono_msg):
        """Compute GVI for all frequencies at once."""
        
    @staticmethod
    def compute_gsi_vectorized(freqs, pierce_point, iono_msg):
        """Compute GSI for all frequencies at once."""
        
    @staticmethod
    def compute_pierce_points_batch(n_signals, el, az, height):
        """Compute pierce points for all signals."""
```

### Step 2: Refactor Signal Loop
Replace innermost signal loop with vectorized batch calls:
```python
# OLD: 600+ iterations
for gg, signal in enumerate(sig_list):
    freq = get_frequency(signal)
    self.gvi[ii][jj][gg] = ionosphere_gvi(...)

# NEW: Single vectorized call
gvi_batch = VectorizedComputations.compute_gvi_vectorized(
    freqs=extracted_freqs,
    el=el_sat,
    az=az_sat,
    iono_msg=gvi_msg
)
for gg in range(len(sig_list)):
    self.gvi[ii][jj][gg] = gvi_batch[gg]
```

### Step 3: Add Profiling Instrumentation
- Time individual satellite processing (target: <10ms per sat)
- Track cache hit rates for ephemeris/grid lookups
- Profile signal loop vs. satellite loop overhead

### Step 4: Measure and Document Results
- Benchmark full run before/after
- Create performance profile: execution time breakdown by component
- Document speedup factors for each optimization phase

## Expected Outcome

**Target**: Reduce total time from ~5.2s to <2s (2.6x speedup)
- Phase 1 (Vectorization): ~2.5s (2.1x)
- Phase 2 (Parallelization): ~1.3s-1.5s (2.6-4x total)

## Risks and Mitigations

| Risk | Mitigation |
|------|-----------|
| Numerical precision changes in vectorized code | Add numerical validation tests comparing scalar vs. vectorized outputs |
| Memory bloat from large arrays | Stream process satellites in chunks (e.g., 10 satellites at a time) |
| Debugging complexity | Add detailed logging to vectorized function calls; maintain scalar fallback |
| Device-dependent bugs | Test on ARM/x86 with different NumPy versions; use stable NumPy APIs only |

## Validation Checklist

- [ ] Vectorized functions produce identical results to scalar versions (within float precision)
- [ ] Signal loop completes in <2.5 seconds for full test dataset
- [ ] Memory usage remains <500MB for typical runs
- [ ] Output format/precision unchanged for CSV/ASCII output
- [ ] All existing unit tests pass

## Performance Profiling Commands

```bash
# Profile full execution
python -m cProfile -s cumtime src/ssrz_ssr2osr.py | head -50

# Profile with line-level details
kernprof -l -v src/ssrz_ssr2osr.py

# Memory profiling
python -m memory_profiler src/ssrz_ssr2osr.py
```

## References

- NumPy broadcasting: https://numpy.org/doc/stable/user/basics.broadcasting.html
- Vectorization best practices: https://numpy.org/doc/stable/user/basics.ufuncs.html
- Python parallelization: https://docs.python.org/3/library/multiprocessing.html
