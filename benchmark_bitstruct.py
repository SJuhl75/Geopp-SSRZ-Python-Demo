#!/usr/bin/env python3
"""
Benchmark: bitstruct.unpack vs inline byte operations for RTCM3 frame header parsing

Tests the performance difference between:
  1. Using bitstruct.unpack('u8u6u10', frame_header)
  2. Using inline bit operations

RTCM3 Header format:
  - Byte 0: Preamble (8 bits) = 0xD3
  - Byte 1: Reserved (2 bits) | Length high (6 bits)
  - Byte 2: Length low (8 bits)
  
Total: 10-bit message length (max 1024 bytes)
"""

import cbitstruct as bitstruct
import time
import sys

# Test data: Valid RTCM3 frame headers
test_headers = [
    b'\xd3\x00\x10',  # Length = 16
    b'\xd3\x01\x00',  # Length = 256
    b'\xd3\x03\xff',  # Length = 1023
    b'\xd3\x02\x80',  # Length = 640
]

# Number of iterations
ITERATIONS = 1_000_000

print("=" * 80)
print("BITSTRUCT UNPACKING BENCHMARK")
print("=" * 80)
print(f"\nTesting {ITERATIONS:,} frame header parsings")
print(f"Test headers: {len(test_headers)} different RTCM3 frame headers\n")

# ============================================================================
# Method 1: bitstruct.unpack (current approach)
# ============================================================================
print("-" * 80)
print("METHOD 1: bitstruct.unpack('u8u6u10', frame_header)")
print("-" * 80)

start_time = time.perf_counter()
for i in range(ITERATIONS):
    frame_header = test_headers[i % len(test_headers)]
    preamble, reserved, msg_len = bitstruct.unpack('u8u6u10', frame_header)

bitstruct_time = time.perf_counter() - start_time
print(f"Time: {bitstruct_time*1000:.2f} ms")
print(f"Per-operation: {(bitstruct_time/ITERATIONS)*1e6:.3f} µs")
print(f"At 100 Hz (100 frames/sec): {(bitstruct_time/ITERATIONS)*100*1000:.3f} ms overhead")
print(f"At 1000 Hz (1000 frames/sec): {(bitstruct_time/ITERATIONS)*1000*1000:.3f} ms overhead")

# ============================================================================
# Method 2: Inline byte operations
# ============================================================================
print("\n" + "-" * 80)
print("METHOD 2: Inline byte operations")
print("-" * 80)

start_time = time.perf_counter()
for i in range(ITERATIONS):
    frame_header = test_headers[i % len(test_headers)]
    # Extract fields directly from bytes
    preamble = frame_header[0]
    reserved = (frame_header[1] >> 2) & 0x3F  # Top 6 bits of byte 1
    msg_len = ((frame_header[1] & 0x03) << 8) | frame_header[2]  # Lower 2 bits of byte 1 + all of byte 2

inline_time = time.perf_counter() - start_time
print(f"Time: {inline_time*1000:.2f} ms")
print(f"Per-operation: {(inline_time/ITERATIONS)*1e6:.3f} µs")
print(f"At 100 Hz (100 frames/sec): {(inline_time/ITERATIONS)*100*1000:.3f} ms overhead")
print(f"At 1000 Hz (1000 frames/sec): {(inline_time/ITERATIONS)*1000*1000:.3f} ms overhead")

# ============================================================================
# Comparison
# ============================================================================
print("\n" + "=" * 80)
print("SAVINGS ANALYSIS")
print("=" * 80)

speedup_factor = bitstruct_time / inline_time
time_saved_per_op = (bitstruct_time - inline_time) / ITERATIONS

print(f"\nSpeedup factor: {speedup_factor:.2f}x faster with inline")
print(f"Time saved per operation: {time_saved_per_op*1e6:.3f} µs")

print("\n" + "-" * 80)
print("STREAMING SCENARIO - ZSS-SSRZ-BRST-DE stream (~2.6 msg/sec)")
print("-" * 80)

# Calculate savings for actual streaming rate
stream_rate = 2.6  # msg/sec
time_saved_per_second = time_saved_per_op * stream_rate * 1000
print(f"Time saved per second: {time_saved_per_second:.3f} ms")
print(f"Over 60 seconds: {time_saved_per_second * 60:.1f} ms")
print(f"Over 1 hour: {time_saved_per_second * 3600:.1f} ms ({time_saved_per_second * 3600 / 1000:.2f} seconds)")

print("\n" + "-" * 80)
print("HIGH-RATE SCENARIO - 100 frames/second")
print("-" * 80)

time_saved_per_second = time_saved_per_op * 100 * 1000
print(f"Time saved per second: {time_saved_per_second:.1f} ms")
print(f"Over 60 seconds: {time_saved_per_second * 60:.0f} ms ({time_saved_per_second * 60 / 1000:.1f}s)")

print("\n" + "-" * 80)
print("HIGH-RATE SCENARIO - 1000 frames/second (max potential)")
print("-" * 80)

time_saved_per_second = time_saved_per_op * 1000 * 1000
print(f"Time saved per second: {time_saved_per_second:.1f} ms")
print(f"Over 60 seconds: {time_saved_per_second * 60:.0f} ms ({time_saved_per_second * 60 / 1000:.1f}s)")

print("\n" + "=" * 80)
print("RECOMMENDATION")
print("=" * 80)

if speedup_factor > 1.5:
    print(f"✓ OPTIMIZE: {speedup_factor:.1f}x speedup is significant for tight loops")
    print(f"  Processing {ITERATIONS:,} frames saves {(bitstruct_time - inline_time)*1000:.0f} ms")
elif speedup_factor > 1.2:
    print(f"✓ OPTIMIZE: {speedup_factor:.1f}x speedup may be worth it in hot paths")
else:
    print(f"✗ SKIP: {speedup_factor:.1f}x speedup is marginal (< 20%)")

print()
