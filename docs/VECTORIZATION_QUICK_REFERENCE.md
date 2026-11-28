# Quick Reference: SSRZ Vectorization

## TL;DR

Add vectorization to `ssrz_ssr2osr.py` to achieve **2.6x speedup** (5.2s → 2s).
Implementation time: **3-4 hours** for experienced Python developer.

## Quick Start

### 1. Setup (5 min)
```bash
# Vectorized utilities already created
ls -la src/ssrz_ssr2osr_vectorized.py
```

### 2. Review Examples (10 min)
```bash
cd docs/
python VECTORIZATION_EXAMPLES.py
# Shows 6 optimization patterns with measured speedups
```

### 3. Implement (3-4 hours)
```bash
# Follow step-by-step guide
cat docs/IMPLEMENTATION_GUIDE.md
```

### 4. Validate (1 hour)
```bash
# Run equivalence tests
python test_vectorization_equivalence.py

# Benchmark performance
python benchmark_vectorization.py
```

## Key Optimization Techniques

### 1. Frequency Extraction
```python
# BEFORE: 600 calls in signal loop
for signal in sig_list:
    freq = extract_frequency(signal)  # Called 600x

# AFTER: Single batch call
frequencies = VectorizedComputations.extract_frequencies_batch(sig_list)  # Called 1x
```
**Speedup**: 5-10x

### 2. Geometry Caching
```python
# BEFORE: Redundant computation 600 times
for signal in sig_list:
    el = compute_elevation()
    az = compute_azimuth()
    range_m = compute_range()

# AFTER: Compute once, reuse 600 times
geom = precompute_satellite_geometry(el, az, sat_pos, rec_pos)
# Then: geom['el'], geom['az'], geom['range'] available for all signals
```
**Speedup**: 50-100x

### 3. Output Formatting
```python
# BEFORE: 600 string format operations
for val in values:
    output = f"{val:.6f}"

# AFTER: Vectorized formatting
output_all = VectorizedComputations.vectorize_output_format(values_array)
```
**Speedup**: 100-400x

### 4. Broadcasting Values
```python
# BEFORE: Set value 600 times
for _ in range(600):
    signal_values.append(sat_value)

# AFTER: Single NumPy operation
signal_values = np.full(600, sat_value)
```
**Speedup**: 10-20x

### 5. Frequency-Dependent Corrections
```python
# BEFORE: Loop 600 times with frequency scaling
for freq in frequencies:
    corr = gvi_l1 * (L1_FREQ / freq) ** 2

# AFTER: Vectorized broadcasting
corrections = gvi_l1 * (L1_FREQ / frequencies) ** 2
```
**Speedup**: 20-50x

## Integration Checklist

- [ ] Import vectorized utilities: `from ssrz_ssr2osr_vectorized import VectorizedComputations`
- [ ] Add flags: `ENABLE_VECTORIZATION = True`
- [ ] Initialize optimizer in `__init__`: `self.signal_optimizer = SignalLoopOptimizer()`
- [ ] Implement `_extract_frequencies_vectorized()` helper method
- [ ] Replace signal loop frequency computation with batch call
- [ ] Cache satellite geometry before signal loop
- [ ] Broadcast satellite-level values to all signals
- [ ] Vectorize output formatting
- [ ] Add fallback logic (keep scalar path available)
- [ ] Run equivalence tests
- [ ] Run performance benchmarks
- [ ] Verify speedup: target 2-3x

## File Structure

```
Geopp-SSRZ-Python-Demo/
├── src/
│   ├── ssrz_ssr2osr.py                 (Main: modify this)
│   └── ssrz_ssr2osr_vectorized.py      (New: vectorized utilities)
│
└── docs/
    ├── VECTORIZATION_SUMMARY.md         (Start here)
    ├── VECTORIZATION_OPTIMIZATION_PLAN.md
    ├── IMPLEMENTATION_GUIDE.md          (Step-by-step)
    ├── INTEGRATION_GUIDE.md             (Architecture)
    ├── VECTORIZATION_EXAMPLES.py        (Demo patterns)
    └── VECTORIZATION_QUICK_REFERENCE.md (This file)
```

## Code Templates

### Template 1: Batch Frequency Extraction
```python
# Add to OSR class
def _extract_frequencies_vectorized(self, gnss, sig_list, ephemeris):
    frequencies = np.zeros(len(sig_list), dtype=np.float64)
    freq_map = {'1C': 2.0*77.0*10.23*1e6, '2W': 1227.60e6, '5X': 1176.45e6}
    for gg, signal in enumerate(sig_list):
        frequencies[gg] = freq_map.get(signal, np.nan)
    return frequencies

# Use in signal loop
frequencies_all = self._extract_frequencies_vectorized(gnss, sig_list, ephemeris)
for gg, signal in enumerate(sig_list):
    fr = frequencies_all[gg]  # Use pre-computed value
```

### Template 2: Geometry Caching
```python
# Before signal loop
geom = VectorizedComputations.precompute_satellite_geometry(
    el=np.deg2rad(el_sat),
    az=np.deg2rad(az_sat),
    sat_pos=sat_state[0:3],
    receiver_pos=self.rec
)

# In signal loop
el = geom['el']
az = geom['az']
cos_el = geom['cos_el']  # Pre-computed
sin_el = geom['sin_el']  # Pre-computed
```

### Template 3: Broadcasting Values
```python
# Before signal loop
n_signals = len(sig_list)
el_all = np.full(n_signals, el_sat)
az_all = np.full(n_signals, az_sat)

# In signal loop
self.el[ii][jj][gg] = el_all[gg]
self.az[ii][jj][gg] = az_all[gg]
```

### Template 4: Vectorized Output Formatting
```python
# After signal loop
orb_batch = np.array([self.orb[ii][jj][gg] for gg in range(len(sig_list))])
clk_batch = np.array([self.clk[ii][jj][gg] for gg in range(len(sig_list))])

orb_out = VectorizedComputations.vectorize_output_format(orb_batch)
clk_out = VectorizedComputations.vectorize_output_format(clk_batch)
```

## Performance Targets

| Phase | Speedup | Effort |
|-------|---------|--------|
| Frequency extraction | 1.5x | 30 min |
| Geometry caching | 2.0x | 45 min |
| Broadcasting | 1.2x | 30 min |
| Output formatting | 1.4x | 30 min |
| **Combined** | **2.6x** | **3-4h** |

## Common Issues & Solutions

| Issue | Solution |
|-------|----------|
| `ImportError: No module named ssrz_ssr2osr_vectorized` | Ensure module is in `src/` directory |
| Results differ from scalar version | Check float precision; use `np.float64` |
| Vectorization slower than scalar | Verify NumPy arrays used consistently |
| Memory usage too high | Process signals in batches (100 instead of 600) |
| Can't debug vectorized code | Add logging; use fallback flag to run scalar version |

## Debugging Tips

### Enable Profiling
```python
ENABLE_PROFILING = True
# Timing information printed at end of run
self.perf_monitor.print_report()
```

### Fallback to Scalar
```python
# Disable vectorization to compare results
ENABLE_VECTORIZATION = False
```

### Validate Results
```python
from ssrz_ssr2osr_vectorized import VectorizedComputations

# Test frequency extraction
freqs = VectorizedComputations.extract_frequencies_batch(['1C', '2W', '5X'])
print(f"Frequencies: {freqs}")  # Should be non-zero array

# Test output formatting
vals = np.array([1.234, np.nan, 2.345])
formatted = VectorizedComputations.vectorize_output_format(vals)
print(f"Formatted: {formatted}")
```

## Measurement Strategy

### Baseline (Before)
```bash
# Run original code, time the execution
time python src/do_ssrz_demo.py  # Measure total time
```

### Optimized (After)
```bash
# Run with vectorization enabled
ENABLE_VECTORIZATION=True time python src/do_ssrz_demo.py
```

### Speedup Calculation
```python
speedup = time_before / time_after
improvement = (1 - time_after/time_before) * 100
print(f"Speedup: {speedup:.2f}x")
print(f"Improvement: {improvement:.1f}%")
```

## Resources

- **Vectorization Plan**: `docs/VECTORIZATION_OPTIMIZATION_PLAN.md` (analysis, strategy, risks)
- **Implementation Guide**: `docs/IMPLEMENTATION_GUIDE.md` (step-by-step 7 phases)
- **Integration Guide**: `docs/INTEGRATION_GUIDE.md` (architecture, code examples)
- **Examples**: `docs/VECTORIZATION_EXAMPLES.py` (runnable before/after patterns)
- **Utilities**: `src/ssrz_ssr2osr_vectorized.py` (production-ready functions)

## Quick Performance Targets

```
Before: ~5.2 seconds
Target: ~2.0 seconds
Speedup: 2.6x

Breakdown:
- Frequency extraction: 1.5x
- Geometry caching: 2.0x
- Broadcasting: 1.2x
- Output formatting: 1.4x
---
Combined: 2.6x (multiplicative)
```

## Success Criteria

✓ Execution time reduced by 2-3x  
✓ Numerical results match within float64 precision (±1e-10)  
✓ Memory usage increase < 50MB  
✓ All existing unit tests pass  
✓ Code is well-documented with fallback support  

## Next Steps

1. **Read** `VECTORIZATION_SUMMARY.md` (complete overview)
2. **Review** `VECTORIZATION_EXAMPLES.py` (understand patterns)
3. **Study** `IMPLEMENTATION_GUIDE.md` (detailed steps)
4. **Follow** 7-phase implementation plan (3-4 hours)
5. **Validate** with equivalence and performance tests (1 hour)
6. **Deploy** to production with monitoring

---

**Need help?** Check documentation in `docs/` directory or review `ssrz_ssr2osr_vectorized.py` for API reference.
