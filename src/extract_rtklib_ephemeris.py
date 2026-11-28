#!/usr/bin/env python3
"""
Extract actual ephemeris data from RTKLIB cache for comparison.
"""

import sys
import os

sys.path.insert(0, '/home/stefan/DEV/Geopp-SSRZ-Python-Demo/src')

# Read the RTKLIB navigation file to see what ephemeris it's using
nav_file = '/home/stefan/DEV/Geopp-SSRZ-Python-Demo/src/rtkrcv.nav'

if not os.path.exists(nav_file):
    print(f"Nav file not found: {nav_file}")
    sys.exit(1)

print(f"Reading RTKLIB navigation file: {nav_file}\n")

with open(nav_file, 'r') as f:
    content = f.read()

# The .nav file is RINEX format
# GPS ephemeris format:
# Line 1: SV / Epoch / SV clock bias
# Line 2-7: Broadcast orbit data

lines = content.split('\n')

print("Navigation file contents (first 100 lines):")
for i, line in enumerate(lines[:100]):
    print(f"{i:3d}: {line}")

print(f"\n\nTotal lines: {len(lines)}")
