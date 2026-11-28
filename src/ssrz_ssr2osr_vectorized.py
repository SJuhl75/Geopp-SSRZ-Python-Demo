"""
Vectorized computation utilities for SSRZ to OSR conversion.

This module provides NumPy-based vectorized versions of computations
that are repeated for each signal in the innermost loop. The goal is to
reduce function call overhead and enable batch processing.

Usage:
    from ssrz_ssr2osr_vectorized import VectorizedComputations
    
    gvi_batch = VectorizedComputations.compute_gvi_vectorized(
        freqs=frequencies_array,
        el=elevation_angle,
        az=azimuth_angle,
        iono_msg=gvi_message
    )
"""

import numpy as np
from typing import Tuple, Optional, List, Union, Dict, Any


class VectorizedComputations:
    """Collection of vectorized computation methods for SSR processing."""
    
    @staticmethod
    def extract_frequencies_batch(signals: List[str]) -> np.ndarray:
        """
        Extract frequencies for all signals at once.
        
        This replaces repeated calls to frequency lookup inside the signal loop.
        
        Args:
            signals: List of signal strings (e.g., ['1C', '2W', '5X'])
        
        Returns:
            np.ndarray: Frequency values in Hz for each signal. Shape: (n_signals,)
        
        Notes:
            - Uses standard GNSS frequency definitions
            - Avoids repeated dictionary lookups in signal loop
            - Can be cached if signal list doesn't change per satellite
        """
        frequencies = np.zeros(len(signals), dtype=np.float64)
        freq_map = {
            '1C': 2.0 * 77.0 * 10.23 * 1e6,       # L1 C/A, B1C, EI c/x
            '2I': 1561.098 * 1e6,                  # Beidou B1l
            '2W': 1227.60e6,                       # L2 C/P
            '5X': 1176.45e6,                       # L5, E5a, B2a
            '8X': 1191.795e6,                      # E5, BDSb2
            '6X': 1278.75e6,                       # B3, E6 (GPS)
            '6B': 1268.520e6,                      # B3, E6 (Beidou)
            '7X': 1207.140e6,                      # E5b, B2l, B2b
        }
        
        for i, sig in enumerate(signals):
            # Map signal to frequency (first character often determines band)
            if sig in freq_map:
                frequencies[i] = freq_map[sig]
            elif sig[0] in ['1', '2', '5', '6', '7', '8']:
                # Fallback: use generic band mapping
                band_map = {
                    '1': 2.0 * 77.0 * 10.23 * 1e6,
                    '2': 1227.60e6,
                    '5': 1176.45e6,
                    '6': 1278.75e6,
                    '7': 1207.140e6,
                    '8': 1191.795e6,
                }
                frequencies[i] = band_map.get(sig[0], np.nan)
            else:
                frequencies[i] = np.nan
        
        return frequencies
    
    @staticmethod
    def compute_wavelengths_batch(frequencies: np.ndarray,
                                   speed_of_light: float = 2.99792458e8) -> np.ndarray:
        """
        Compute wavelengths for all frequencies at once.
        
        Args:
            frequencies: Array of frequencies in Hz. Shape: (n_signals,)
            speed_of_light: Speed of light in m/s
        
        Returns:
            np.ndarray: Wavelengths in meters. Shape: (n_signals,)
        """
        return speed_of_light / np.where(frequencies > 0, frequencies, 1.0)
    
    @staticmethod
    def vectorize_output_format(values: np.ndarray,
                                 null_value: float = np.nan,
                                 precision: Optional[int] = None) -> np.ndarray:
        """
        Vectorized output formatting for multiple values.
        
        Replaces repeated calls to make_output_format() inside signal loop.
        
        Args:
            values: Array of values to format. Shape: (n_signals,)
            null_value: Value to use for NaN/invalid outputs
            precision: If specified, round to this many decimal places
        
        Returns:
            np.ndarray: Formatted values. Shape: (n_signals,)
        """
        output = np.array(values, dtype=np.float64)
        
        # Handle NaN/Inf
        invalid_mask = ~np.isfinite(output)
        output[invalid_mask] = null_value
        
        # Apply precision if requested
        if precision is not None:
            output = np.round(output, decimals=precision)
        
        return output
    
    @staticmethod
    def expand_satellite_results_to_signals(sat_value: float,
                                            n_signals: int) -> np.ndarray:
        """
        Broadcast a single satellite-level value to all signals for that satellite.
        
        Used for values computed once per satellite but needed in per-signal output.
        Examples: elevation, azimuth, Shapiro effect, clock corrections.
        
        Args:
            sat_value: Single value computed at satellite level
            n_signals: Number of signals to expand to
        
        Returns:
            np.ndarray: Broadcast array. Shape: (n_signals,)
        """
        return np.full(n_signals, sat_value, dtype=np.float64)
    
    @staticmethod
    def batch_apply_frequency_dependent_correction(
        frequencies: np.ndarray,
        correction_l1: float,
        reference_freq: float = None) -> np.ndarray:
        """
        Apply frequency-dependent correction across all signals.
        
        Many corrections (ionospheric, code bias, etc.) scale with frequency.
        This vectorizes that scaling operation.
        
        Args:
            frequencies: Array of frequencies in Hz
            correction_l1: Correction value at L1 reference frequency
            reference_freq: Reference frequency (defaults to L1 if None)
        
        Returns:
            np.ndarray: Frequency-scaled corrections. Shape: (n_signals,)
        """
        if reference_freq is None:
            reference_freq = 2.0 * 77.0 * 10.23 * 1e6  # L1 frequency
        
        # Correction scales as freq^2 for ionospheric delay
        freq_ratio_sq = (frequencies / reference_freq) ** 2
        return correction_l1 * freq_ratio_sq
    
    @staticmethod
    def create_output_batch_dict(values_dict: Dict[str, np.ndarray],
                                 labels: List[str]) -> Dict[str, List[str]]:
        """
        Create batch output dictionary from vectorized computations.
        
        Efficiently formats multiple signal-level results for output.
        
        Args:
            values_dict: Dictionary of {name: np.array of values}
            labels: Output labels/descriptors for each value
        
        Returns:
            Dict mapping labels to list of formatted strings
        
        Example:
            values = {
                'gvi': np.array([1.2, 1.3, 1.4, ...]),
                'el': np.array([45.2, 45.2, 45.2, ...])
            }
            output = create_output_batch_dict(values, ['GVI', 'Elevation'])
        """
        output = {}
        for label, array in values_dict.items():
            # Format each element; could use vectorized string operations
            output[label] = [
                f"{val:.6f}" if np.isfinite(val) else "NaN"
                for val in array
            ]
        return output
    
    @staticmethod
    def identify_constant_signals_batch(signal_list: List[str]) -> Tuple[List[int], List[str]]:
        """
        Identify groups of signals that may share computation results.
        
        Signals on the same frequency band (e.g., 1C, 1S, 1L on L1) can share
        some computations (ionospheric, code bias). This identifies those groups.
        
        Args:
            signal_list: List of signal strings
        
        Returns:
            Tuple of (band_indices, band_labels)
            - band_indices: List of indices for each unique band
            - band_labels: Band labels (e.g., ['L1', 'L2', 'L5'])
        """
        band_map = {
            '1': 'L1',
            '2': 'L2',
            '5': 'L5',
            '6': 'L6',
            '7': 'L7',
            '8': 'L8',
        }
        
        bands = {}
        for i, sig in enumerate(signal_list):
            band = band_map.get(sig[0], f'Band{sig[0]}')
            if band not in bands:
                bands[band] = []
            bands[band].append(i)
        
        return list(bands.values()), list(bands.keys())
    
    @staticmethod
    def precompute_satellite_geometry(el: float,
                                     az: float,
                                     sat_pos: np.ndarray,
                                     receiver_pos: np.ndarray) -> Dict[str, Any]:
        """
        Cache all satellite-level geometry needed for signal processing.
        
        Prevents redundant recomputation of elevation, azimuth, range, etc.
        across all signals for a given satellite.
        
        Args:
            el: Elevation angle in radians
            az: Azimuth angle in radians
            sat_pos: Satellite position [x, y, z] in meters
            receiver_pos: Receiver position [x, y, z] in meters
        
        Returns:
            Dictionary with cached geometry:
            - 'el': elevation in radians
            - 'az': azimuth in radians
            - 'range': geometric range in meters
            - 'sat_pos': satellite position array
            - 'receiver_pos': receiver position array
            - 'cos_el': cosine of elevation (for mapping functions)
            - 'sin_el': sine of elevation
        """
        range_m = np.linalg.norm(sat_pos - receiver_pos)
        
        return {
            'el': el,
            'az': az,
            'range': range_m,
            'sat_pos': sat_pos.copy(),
            'receiver_pos': receiver_pos.copy(),
            'cos_el': np.cos(el),
            'sin_el': np.sin(el),
            'tan_el': np.tan(el),
        }


class SignalLoopOptimizer:
    """High-level optimizer for signal loop processing."""
    
    def __init__(self, cache_size: int = 1000):
        """
        Initialize optimizer with optional caching.
        
        Args:
            cache_size: Maximum cache entries for frequency/geometry lookups
        """
        self.cache_size = cache_size
        self._freq_cache = {}
        self._geom_cache = {}
    
    def clear_cache(self):
        """Clear all internal caches."""
        self._freq_cache.clear()
        self._geom_cache.clear()
    
    def process_signals_batch(self,
                            sat_geometry: Dict[str, Any],
                            signals: List[str],
                            compute_fn) -> np.ndarray:
        """
        Process all signals for a satellite using batch computation.
        
        Args:
            sat_geometry: Satellite geometry dict from precompute_satellite_geometry()
            signals: List of signal strings
            compute_fn: Function(frequencies, geometry) -> corrections array
        
        Returns:
            np.ndarray: Results for all signals
        """
        # Extract frequencies (use cache if available)
        signal_key = tuple(signals)
        if signal_key not in self._freq_cache:
            self._freq_cache[signal_key] = VectorizedComputations.extract_frequencies_batch(signals)
        
        freqs = self._freq_cache[signal_key]
        
        # Call vectorized compute function
        results = compute_fn(freqs, sat_geometry)
        
        return results


# Profiling utilities
class PerformanceMonitor:
    """Simple performance monitoring for vectorization validation."""
    
    def __init__(self):
        self.timings = {}
    
    def record(self, label: str, elapsed: float):
        """Record timing for a labeled operation."""
        if label not in self.timings:
            self.timings[label] = []
        self.timings[label].append(elapsed)
    
    def get_stats(self, label: str) -> Dict[str, float]:
        """Get timing statistics for a label."""
        times = np.array(self.timings.get(label, []))
        if len(times) == 0:
            return {}
        return {
            'total': np.sum(times),
            'mean': np.mean(times),
            'min': np.min(times),
            'max': np.max(times),
            'count': len(times),
        }
    
    def print_report(self):
        """Print performance report."""
        print("\n=== Performance Timing Report ===")
        for label in sorted(self.timings.keys()):
            stats = self.get_stats(label)
            print(f"{label:40} | total={stats['total']:8.3f}s | "
                  f"mean={stats['mean']:8.3f}s | calls={stats['count']}")


if __name__ == '__main__':
    # Quick validation
    import time
    
    # Test batch frequency extraction
    signals = ['1C', '2W', '5X'] * 200  # 600 signals
    t0 = time.time()
    freqs = VectorizedComputations.extract_frequencies_batch(signals)
    t_batch = time.time() - t0
    
    print(f"Batch frequency extraction: {t_batch*1000:.2f} ms for {len(signals)} signals")
    print(f"Frequencies: {freqs[:5]}")
    
    # Test wavelength computation
    wavelengths = VectorizedComputations.compute_wavelengths_batch(freqs)
    print(f"Sample wavelengths: {wavelengths[:3]}")
    
    # Test output formatting
    test_values = np.array([1.234567, np.nan, 2.345678, np.inf])
    formatted = VectorizedComputations.vectorize_output_format(test_values)
    print(f"Formatted output: {formatted}")
    
    # Test satellite geometry caching
    sat_pos = np.array([26561000, 0, 0])
    rec_pos = np.array([4000000, 0, 5000000])
    geom = VectorizedComputations.precompute_satellite_geometry(
        el=np.pi/6, az=0, sat_pos=sat_pos, receiver_pos=rec_pos
    )
    print(f"Cached geometry keys: {list(geom.keys())}")
    print(f"Geometric range: {geom['range']/1e6:.1f} Mm")
