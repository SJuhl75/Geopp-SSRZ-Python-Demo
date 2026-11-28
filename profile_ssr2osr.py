#!/usr/bin/env python3
"""
Profile SSR2OSR to identify which operations are slow

This helps identify whether it's:
1. Grid interpolation (expensive math)
2. Matrix operations
3. Ephemeris lookups
4. All satellites processing
5. File I/O
"""

import sys
import cProfile
import pstats
import io
from contextlib import redirect_stdout

# Check if ssrz_ssr2osr is available
try:
    import ssrz_ssr2osr as osr_module
    print("✓ ssrz_ssr2osr module found")
    print(f"  Location: {osr_module.__file__}")
    
    # List main functions
    functions = [name for name in dir(osr_module) if not name.startswith('_')]
    print(f"  Exported functions/classes: {', '.join(functions[:5])}...")
    
    # Check what's in the file
    import inspect
    print("\n" + "="*80)
    print("SOURCE CODE ANALYSIS")
    print("="*80)
    
    # Find the main compute function
    for name in dir(osr_module):
        obj = getattr(osr_module, name)
        if inspect.isclass(obj) or inspect.isfunction(obj):
            if 'osr' in name.lower() or 'compute' in name.lower() or 'ssi' in name.lower():
                print(f"\nFound: {name}")
                if hasattr(obj, '__doc__') and obj.__doc__:
                    print(f"  Doc: {obj.__doc__[:100]}...")
    
except ImportError as e:
    print(f"✗ Cannot import ssrz_ssr2osr: {e}")
    sys.exit(1)

print("\n" + "="*80)
print("NEXT STEPS TO PROFILE SSR2OSR")
print("="*80)
print("""
To identify the bottleneck in SSR2OSR:

1. ADD TIMING MARKERS in do_ssrz_demo.py around the ssr2osr call:
   
   Before line 914 (ssr2osr call):
   ```python
   timing_start = time.perf_counter()
   timing_marks = {}
   ```
   
   Inside try block:
   ```python
   timing_marks['ssr2osr_start'] = time.perf_counter()
   osr = ssrz_ssr2osr.compute(...)
   timing_marks['ssr2osr_end'] = time.perf_counter()
   
   if (timing_marks['ssr2osr_end'] - timing_marks['ssr2osr_start']) > 0.5:
       print(f"[PROFILE] ssr2osr took {(timing_marks['ssr2osr_end'] - timing_marks['ssr2osr_start'])*1000:.1f}ms", file=sys.stderr)
   ```

2. CHECK WHAT MESSAGES TRIGGER SLOW FRAMES:
   
   Add before ssr2osr call:
   ```python
   print(f"[DEBUG] Frame #{msg_stats['total_frames']}: dec_msg type = {type(dec_msg).__name__}, msg_type = {msg_type_code}", file=sys.stderr, flush=True)
   ```

3. CORRELATE SLOW FRAMES WITH MESSAGE TYPES:
   
   When you see a 2-second frame, cross-reference:
   - Which message type triggered it?
   - How many satellites involved?
   - What corrections were applied?

4. OPTIONAL: RUN cProfile ON SSR2OSR
   
   If you want to drill down further, add at frame start:
   ```python
   profiler = cProfile.Profile()
   profiler.enable()
   
   osr = ssrz_ssr2osr.compute(...)
   
   profiler.disable()
   stats = pstats.Stats(profiler, stream=sys.stderr)
   stats.sort_stats('cumulative')
   stats.print_stats(10)  # Top 10 functions
   ```
""")
