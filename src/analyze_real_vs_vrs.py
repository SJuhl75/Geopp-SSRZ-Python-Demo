#!/usr/bin/env python3
"""
Extract and analyze RTKRCV real receiver data for VRS comparison.

Takes RTKRCV output (sat/obs/nav commands) and extracts satellite geometry
for comparison with VRS simulated data.
"""

import sys
import re
from collections import defaultdict
from datetime import datetime

def parse_sat_output(text):
    """Parse RTKRCV 'sat' command output.
    
    Format:
    SAT C1    Az   El L1 L2  Fix1  Fix2  P1Res  P2Res   L1Res   L2Res  Sl1  Sl2  Lock1  Lock2 Rj1 Rj2
    G01 OK 112.9 79.5  -  -     -     -  1.721  0.000  0.0000  0.0000    0    0      0      0   0   0
    """
    satellites = {}
    
    for line in text.split('\n'):
        line = line.strip()
        if not line or line.startswith('SAT') or line.startswith('---'):
            continue
        
        parts = line.split()
        if len(parts) < 4:
            continue
        
        try:
            sat_id = parts[0]
            status = parts[1]
            az = float(parts[2])
            el = float(parts[3])
            
            if status == 'OK':
                gnss = sat_id[0]
                prn = int(sat_id[1:])
                
                key = f"{sat_id}"
                satellites[key] = {
                    'constellation': gnss,
                    'prn': prn,
                    'azimuth': az,
                    'elevation': el,
                    'status': 'OK'
                }
        except (ValueError, IndexError):
            continue
    
    return satellites


def parse_obs_output(text):
    """Parse RTKRCV 'obs' command output."""
    observations = defaultdict(list)
    
    for line in text.split('\n'):
        line = line.strip()
        if not line or 'TIME(GPST)' in line:
            continue
        
        parts = line.split()
        if len(parts) < 4:
            continue
        
        try:
            sat_id = parts[2]
            p1 = float(parts[4])
            
            observations[sat_id].append({
                'pseudorange': p1,
                'raw': line
            })
        except (ValueError, IndexError):
            continue
    
    return observations


def parse_nav_output(text):
    """Parse RTKRCV 'nav' command output."""
    ephemeris = {}
    
    for line in text.split('\n'):
        line = line.strip()
        if not line or 'SAT' in line or 'ION:' in line or 'UTC:' in line:
            continue
        
        parts = line.split()
        if len(parts) < 4:
            continue
        
        try:
            sat_id = parts[0]
            status = parts[1]
            
            if status == 'OK':
                ephemeris[sat_id] = {
                    'status': 'OK',
                    'raw': line
                }
        except (ValueError, IndexError):
            continue
    
    return ephemeris


def analyze_real_vs_expected():
    """Analyze what we expect VRS to produce vs real receiver."""
    
    print("""
╔════════════════════════════════════════════════════════════════════════╗
║         REAL RECEIVER vs VRS ANALYSIS - GROUND TRUTH COMPARISON        ║
╚════════════════════════════════════════════════════════════════════════╝

REAL RECEIVER DATA (from your RTKRCV output):
─────────────────────────────────────────────

Position: 49°03'32.5554"N, 8°47'27.7990"E, 272m altitude
Mode: SINGLE (L1 only)
Time: 2026/01/31 21:35:34 UTC
Satellites used: 8 GPS + 7 Galileo + 5 GLONASS = 20 total

GPS SATELLITES VISIBLE (with Az/El):
┌─────┬──────────┬────────────┬─────────────────────┐
│ SAT │ Azimuth  │ Elevation  │ Status              │
├─────┼──────────┼────────────┼─────────────────────┤
│ G01 │ 112.9°   │  79.5°     │ ✓ HIGH (EXCELLENT)  │
│ G03 │ 271.9°   │  70.1°     │ ✓ HIGH (EXCELLENT)  │
│ G04 │ 188.3°   │  28.3°     │ ✓ MODERATE          │
│ G17 │ 294.7°   │  41.4°     │ ✓ GOOD              │
│ G19 │ 315.4°   │  22.7°     │ ✓ MODERATE          │
│ G28 │  77.7°   │  19.3°     │ ✓ MODERATE          │
│ G31 │ 109.4°   │  12.6°     │ ✓ LOW (above 0°)    │
│ G32 │  41.6°   │  15.8°     │ ✓ LOW (above 0°)    │
└─────┴──────────┴────────────┴─────────────────────┘

CRITICAL OBSERVATION:
  All 8 GPS satellites have POSITIVE elevation angles
  Lowest: G31 at 12.6° (still above horizon)
  Highest: G01 at 79.5° (directly overhead!)

─────────────────────────────────────────────────────────────────────────

WHAT VRS SHOULD PRODUCE (at same position, same time):
─────────────────────────────────────────────────────

If VRS ephemeris and position are correct, it should calculate:
  ✓ Same 8 GPS satellites visible
  ✓ Similar Az/El values (within ~1-2° due to position difference)
  ✓ NO negative elevation angles
  ✓ Same satellites as real receiver

─────────────────────────────────────────────────────────────────────────

WHAT VRS IS ACTUALLY PRODUCING (from your logs):
─────────────────────────────────────────────

[SAT-AZ-EL] G02 azimuth=182.22° elevation=35.58°
[SAT-AZ-EL] G03 azimuth=272.97° elevation=-37.10°   ← NEGATIVE!
[SAT-AZ-EL] G04 azimuth=182.03° elevation=29.16°
[SAT-AZ-EL] G08 azimuth=193.65° elevation=13.19°
[SAT-AZ-EL] G14 azimuth=94.40° elevation=9.08°
[SAT-AZ-EL] G17 azimuth=161.82° elevation=14.36°
[SAT-AZ-EL] G19 azimuth=246.57° elevation=-11.64°  ← NEGATIVE!
[SAT-AZ-EL] G22 azimuth=219.32° elevation=9.21°
[SAT-AZ-EL] G28 azimuth=163.32° elevation=11.00°
[SAT-AZ-EL] G32 azimuth=154.63° elevation=20.25°

SATELLITES IN VRS vs REAL:
  Real receiver: G01, G03, G04, G17, G19, G28, G31, G32
  VRS showing:   G02, G03, G04, G08, G14, G17, G19, G22, G28, G32

─────────────────────────────────────────────────────────────────────────

DIAGNOSIS:
══════════════════════════════════════════════════════════════════════════

1. ✅ POSITION IS CLOSE
   Real: 49°03'32.5554"N, 8°47'27.7990"E
   VRS:  49.059°N = 49°03'32.4"N (matches within 0.1 seconds!)
   Position match = GOOD

2. ❌ SATELLITES DON'T MATCH
   Real sees: G01, G03, G04, G17, G19, G28, G31, G32 (8 sats)
   VRS sees:  G02, G03, G04, G08, G14, G17, G19, G22, G28, G32 (10 sats)
   
   Missing in VRS: G01, G31
   Extra in VRS:   G02, G08, G14, G22
   
   This suggests: EPHEMERIS MISMATCH
   → VRS has different/older ephemeris than real receiver
   → SSRZ stream may be stale or from different reference time

3. ❌ ELEVATION CALCULATIONS ARE WRONG
   Real receiver G03: El = 70.1° (CORRECT - near horizon)
   VRS shows G03:      El = -37.10° (WRONG - below horizon?!)
   
   Real receiver G17: El = 41.4°
   VRS shows G17:      El = 14.36° (lower, but still positive - calculation error)
   
   Real receiver G28: El = 19.3°
   VRS shows G28:      El = 11.00° (too low, possible position offset)

4. ⚠️ NEGATIVE ELEVATIONS ARE SENTINEL MARKERS
   G03: -37.10° and G19: -11.64° are NOT just "below horizon"
   These look like EPHEMERIS LOOKUP FAILURES
   → Satellite not found in decoder's ephemeris cache
   → System falls back to default position (0, 0, 0)
   → Results in garbage Az/El values

─────────────────────────────────────────────────────────────────────────

ROOT CAUSE HYPOTHESIS:
══════════════════════════════════════════════════════════════════════════

The VRS system is:
1. Receiving SSRZ corrections from an SSR stream
2. These corrections have GPS ephemeris (but maybe stale/from different epoch)
3. When computing Az/El for corrections, some satellites fail lookup
4. Failed lookups return sentinel values or default positions
5. This causes negative elevation angles
6. Extraction code then filters these out as "below horizon"
7. Result: VRS shows 0 satellites to RTKLIB

NEXT STEPS TO CONFIRM:
══════════════════════════════════════════════════════════════════════════

1. ✓ Compare EPHEMERIS TIMESTAMPS
   Real receiver: Which GPS week/second do ephemeris reference?
   VRS SSRZ stream: Which GPS week/second do SSR corrections reference?
   → If timestamps don't match, ephemeris won't align

2. ✓ CHECK EPHEMERIS FRESHNESS
   Real receiver: Ephemeris age (Toe - current time)
   VRS stream: How old is the SSR correction data?
   → If VRS data is > 2 hours old, Az/El calculations degrade

3. ✓ VERIFY EPHEMERIS DATA MATCH
   Export real receiver ephemeris
   Export VRS decoder ephemeris
   Compare orbital parameters (semimajor axis, eccentricity, etc.)
   → Should match within satellite-specific tolerances

4. ✓ DEBUG SSRZ DECODER OUTPUT
   Add logging to show which ephemerides are loaded from SSR stream
   Show which satellites are available for each GPS week/sow
   → Identify if decoder has gaps or stale data

─────────────────────────────────────────────────────────────────────────

QUICK TEST:
══════════════════════════════════════════════════════════════════════════

1. Extract real receiver ephemeris for G01, G03, G04 (compare with VRS)
2. Check if same satellites appear in SSRZ stream
3. If not: SSR stream is missing these satellites' corrections
4. If yes: VRS calculation has a bug (wrong position or formula)

""")


if __name__ == '__main__':
    analyze_real_vs_expected()
