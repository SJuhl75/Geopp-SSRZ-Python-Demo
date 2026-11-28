#!/usr/bin/env python3
"""
Benchmark: Vectorized Grid Interpolation vs Python Loops

Simulates the SSR2OSR grid correction computation using:
1. Current approach: Nested Python loops
2. Optimized approach: NumPy vectorization

Tests with realistic SSRZ data:
- Multiple satellites (4-32)
- Multiple grid points (100-1000)
- Multiple correction types (ionosphere, troposphere)

This helps estimate the speedup potential from vectorizing ssr2osr.py
"""

import numpy as np
import time
from typing import List, Tuple

print("="*80)
print("VECTORIZATION BENCHMARK FOR SSRZ GRID CORRECTIONS")
print("="*80)

# ============================================================================
# SIMULATION PARAMETERS (Based on Real SSRZ Data)
# ============================================================================

class TestConfig:
    """Realistic SSRZ test scenarios"""
    
    SCENARIOS = {
        "minimal": {
            "name": "Minimal (1 constellation, few satellites)",
            "num_satellites": 4,
            "num_grid_points": 100,
            "num_iterations": 100,
        },
        "typical": {
            "name": "Typical (multiple constellations, many satellites)",
            "num_satellites": 16,
            "num_grid_points": 250,
            "num_iterations": 100,
        },
        "heavy": {
            "name": "Heavy (full constellation coverage)",
            "num_satellites": 32,
            "num_grid_points": 1000,
            "num_iterations": 50,
        },
        "realtime": {
            "name": "Real-time (single computation per frame)",
            "num_satellites": 8,
            "num_grid_points": 200,
            "num_iterations": 1000,  # To get meaningful timing
        },
    }

# ============================================================================
# IMPLEMENTATION 1: NESTED PYTHON LOOPS (Current Approach)
# ============================================================================

def compute_grid_corrections_loops(
    satellites: List[Tuple[float, float, float]],  # (lat, lon, height)
    grid_points: np.ndarray,  # Shape: (N, 3) with (lat, lon, value)
    correction_type: str = "ionosphere"
) -> List[float]:
    """
    Simulate grid correction computation using nested Python loops.
    
    For each satellite:
    - Find nearby grid points
    - Interpolate correction value based on distance
    - Apply weighting
    """
    corrections = []
    
    for sat_idx, (sat_lat, sat_lon, sat_height) in enumerate(satellites):
        total_correction = 0.0
        total_weight = 0.0
        
        # Loop over all grid points
        for grid_idx, grid_point in enumerate(grid_points):
            grid_lat = grid_point[0]
            grid_lon = grid_point[1]
            grid_value = grid_point[2]
            
            # Calculate distance using haversine-like metric
            dlat = (sat_lat - grid_lat) * 111.32  # km per degree
            dlon = (sat_lon - grid_lon) * 111.32 * np.cos(np.radians(sat_lat))
            distance = np.sqrt(dlat**2 + dlon**2)
            
            # Apply Gaussian weighting (common in interpolation)
            # Weight decreases with distance
            sigma = 50.0  # km
            weight = np.exp(-(distance**2) / (2 * sigma**2))
            
            # Only consider nearby points (> 0.1% contribution)
            if weight > 0.001:
                total_correction += weight * grid_value
                total_weight += weight
        
        # Normalize by total weight
        if total_weight > 0:
            corrections.append(total_correction / total_weight)
        else:
            corrections.append(0.0)
    
    return corrections

# ============================================================================
# IMPLEMENTATION 2: VECTORIZED NUMPY (Optimized Approach)
# ============================================================================

def compute_grid_corrections_vectorized(
    satellites: np.ndarray,  # Shape: (M, 3) with (lat, lon, height)
    grid_points: np.ndarray,  # Shape: (N, 3) with (lat, lon, value)
    correction_type: str = "ionosphere"
) -> np.ndarray:
    """
    Compute grid corrections using NumPy vectorization.
    
    Vectorizes the grid computation to process all satellites at once.
    """
    M = satellites.shape[0]  # num satellites
    N = grid_points.shape[0]  # num grid points
    
    # Expand dimensions for broadcasting
    # satellites: (M, 1, 3) -> (M, 1, 2) for lat/lon
    # grid_points: (1, N, 3) -> (1, N, 2) for lat/lon
    sat_coords = satellites[:, np.newaxis, :2]  # (M, 1, 2)
    grid_coords = grid_points[np.newaxis, :, :2]  # (1, N, 2)
    
    # Calculate distances using vectorized operations
    # Convert lat/lon to km
    dlat = (sat_coords[:, :, 0] - grid_coords[:, :, 0]) * 111.32
    dlon = (sat_coords[:, :, 1] - grid_coords[:, :, 1]) * 111.32 * np.cos(np.radians(sat_coords[:, :, 0]))
    
    distances = np.sqrt(dlat**2 + dlon**2)  # (M, N)
    
    # Apply Gaussian weighting vectorized
    sigma = 50.0
    weights = np.exp(-(distances**2) / (2 * sigma**2))  # (M, N)
    
    # Apply threshold
    weights[weights < 0.001] = 0.0
    
    # Extract grid values and broadcast
    grid_values = grid_points[:, 2]  # (N,)
    
    # Compute weighted corrections
    weighted_corrections = weights * grid_values[np.newaxis, :]  # (M, N)
    total_corrections = np.sum(weighted_corrections, axis=1)  # (M,)
    total_weights = np.sum(weights, axis=1)  # (M,)
    
    # Normalize
    corrections = np.zeros(M)
    mask = total_weights > 0
    corrections[mask] = total_corrections[mask] / total_weights[mask]
    
    return corrections

# ============================================================================
# BENCHMARK HARNESS
# ============================================================================

def run_benchmark(scenario_name: str):
    """Run benchmark for a specific scenario"""
    config = TestConfig.SCENARIOS[scenario_name]
    
    print(f"\n{'-'*80}")
    print(f"Scenario: {config['name']}")
    print(f"{'-'*80}")
    print(f"Satellites: {config['num_satellites']}")
    print(f"Grid points: {config['num_grid_points']}")
    print(f"Iterations: {config['num_iterations']}")
    
    # Generate test data
    np.random.seed(42)  # For reproducibility
    
    # Random satellite positions (realistic range: +/- 45° latitude, +/- 180° longitude)
    satellites = np.random.uniform(-45, 45, (config['num_satellites'], 3))
    satellites[:, 2] = np.random.uniform(20000, 30000, config['num_satellites'])  # Height in km
    
    # Random grid points with correction values
    grid_points = np.random.uniform(-45, 45, (config['num_grid_points'], 3))
    grid_points[:, 2] = np.random.uniform(-0.5, 0.5, config['num_grid_points'])  # Correction values
    
    # ========================================================================
    # TEST 1: Python Loops
    # ========================================================================
    print("\nMethod 1: Python Loops (Current Approach)")
    
    start_time = time.perf_counter()
    for iteration in range(config['num_iterations']):
        corrections_loops = compute_grid_corrections_loops(
            satellites.tolist(),  # Convert to list for loop version
            grid_points,
        )
    loop_time = time.perf_counter() - start_time
    
    print(f"  Time: {loop_time*1000:.2f} ms")
    print(f"  Per-iteration: {(loop_time/config['num_iterations'])*1000:.3f} ms")
    
    # ========================================================================
    # TEST 2: Vectorized NumPy
    # ========================================================================
    print("\nMethod 2: Vectorized NumPy (Optimized Approach)")
    
    start_time = time.perf_counter()
    for iteration in range(config['num_iterations']):
        corrections_vec = compute_grid_corrections_vectorized(
            satellites,
            grid_points,
        )
    vec_time = time.perf_counter() - start_time
    
    print(f"  Time: {vec_time*1000:.2f} ms")
    print(f"  Per-iteration: {(vec_time/config['num_iterations'])*1000:.3f} ms")
    
    # ========================================================================
    # COMPARISON
    # ========================================================================
    speedup = loop_time / vec_time
    
    print(f"\n{'-'*40}")
    print(f"Speedup: {speedup:.2f}x faster with vectorization")
    print(f"Savings per iteration: {((loop_time - vec_time)/config['num_iterations'])*1e6:.1f} µs")
    
    # Estimate streaming impact
    stream_rate = 2.6  # SSRZ messages per second
    time_saved_per_sec = ((loop_time - vec_time) / config['num_iterations']) * stream_rate * 1000
    
    print(f"\nFor SSRZ streaming ({stream_rate} msg/sec):")
    print(f"  Time saved per second: {time_saved_per_sec:.3f} ms")
    print(f"  Over 60 seconds: {time_saved_per_sec * 60:.1f} ms")
    print(f"  Over 1 hour: {time_saved_per_sec * 3600 / 1000:.2f} seconds")
    
    return {
        'scenario': scenario_name,
        'loop_time': loop_time,
        'vec_time': vec_time,
        'speedup': speedup,
        'iterations': config['num_iterations'],
        'satellites': config['num_satellites'],
        'grid_points': config['num_grid_points'],
    }

# ============================================================================
# RUN ALL SCENARIOS
# ============================================================================

results = []
for scenario in TestConfig.SCENARIOS.keys():
    results.append(run_benchmark(scenario))

# ============================================================================
# SUMMARY TABLE
# ============================================================================

print("\n" + "="*80)
print("SUMMARY TABLE")
print("="*80)
print(f"{'Scenario':<20} {'Speedup':<12} {'Loop (ms)':<15} {'Vec (ms)':<15} {'Sats':<8} {'Grid':<8}")
print("-"*80)

for result in results:
    scenario = result['scenario']
    speedup = result['speedup']
    loop_ms = (result['loop_time'] / result['iterations']) * 1000
    vec_ms = (result['vec_time'] / result['iterations']) * 1000
    sats = result['satellites']
    grid = result['grid_points']
    
    print(f"{scenario:<20} {speedup:>6.2f}x{'':<5} {loop_ms:>7.3f} ms{'':<5} {vec_ms:>7.3f} ms{'':<5} {sats:>3}{'':<4} {grid:>4}")

# ============================================================================
# ANALYSIS AND RECOMMENDATIONS
# ============================================================================

print("\n" + "="*80)
print("ANALYSIS & RECOMMENDATIONS")
print("="*80)

avg_speedup = np.mean([r['speedup'] for r in results])
max_speedup = np.max([r['speedup'] for r in results])
min_speedup = np.min([r['speedup'] for r in results])

print(f"\nSpeedup Statistics:")
print(f"  Average: {avg_speedup:.2f}x")
print(f"  Max: {max_speedup:.2f}x")
print(f"  Min: {min_speedup:.2f}x")

print(f"\n" + "-"*80)

if avg_speedup > 2.0:
    print("✓ HIGHLY RECOMMENDED TO VECTORIZE")
    print(f"  {avg_speedup:.1f}x speedup is significant for grid corrections.")
    print(f"  Estimated savings: ~{((avg_speedup-1)/avg_speedup)*100:.0f}% of computation time")
elif avg_speedup > 1.5:
    print("✓ RECOMMENDED TO VECTORIZE")
    print(f"  {avg_speedup:.1f}x speedup will reduce 2-second spikes.")
    print(f"  Conversion effort: Moderate (adapt nested loops to NumPy broadcasting)")
elif avg_speedup > 1.2:
    print("⚠ CONSIDER VECTORIZING")
    print(f"  {avg_speedup:.1f}x speedup may not justify refactoring.")
    print(f"  Focus on other optimizations first.")
else:
    print("✗ NOT WORTH VECTORIZING")
    print(f"  {avg_speedup:.1f}x speedup is negligible.")

print(f"\n" + "-"*80)
print("IMPLEMENTATION Notes:")
print("""
1. Replace nested loops in ssr2osr.py with NumPy operations
2. Key changes:
   - Convert satellite/grid arrays to NumPy (already likely to be)
   - Use broadcasting to compute distances for all sat-grid pairs at once
   - Vectorize weighting calculation
   - Use NumPy sum/mean instead of Python loops
   
3. Potential issues:
   - Memory usage: (M satellites × N grid points) arrays
   - For typical case (32 sats × 1000 grids): 256KB per float array
   - Generally not a problem for modern systems
   
4. Expected impact on 2-second frames:
   - If {avg_speedup:.1f}x speedup, frames reduce to ~{2.0/avg_speedup:.1f} seconds
   - Still depends on number of satellites and grid complexity
""")

print("="*80 + "\n")
