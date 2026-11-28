# Variable Name Collision Fix

## Problem

The variable `eph_status` was being used for **two different purposes** in `do_ssrz_demo.py`:

1. **Line 453**: Dictionary for tracking ephemeris satellites per constellation (VRS feature)
2. **Lines 716-742**: String for building status message output (existing logging feature)

This caused a `TypeError: string indices must be integers` when trying to access `eph_status['G']` because the dictionary was being overwritten as a string.

## Solution

Renamed the VRS ephemeris tracking variable from `eph_status` to `vrs_eph_sats` to avoid collision.

## Changes

**File**: [src/do_ssrz_demo.py](src/do_ssrz_demo.py)

### 1. Initialization (Line 453)
```python
# Before:
eph_status = {'G': set(), 'R': set(), 'E': set(), 'C': set()}

# After:
vrs_eph_sats = {'G': set(), 'R': set(), 'E': set(), 'C': set()}
```

### 2. All References Updated
- GPS tracking: `eph_status['G']` → `vrs_eph_sats['G']` (Line 1301)
- GLONASS tracking: `eph_status['R']` → `vrs_eph_sats['R']` (Line 1318)
- Galileo tracking: `eph_status['E']` → `vrs_eph_sats['E']` (Line 1335)
- All debug output references (Lines 1431-1453)
- All JSON logging references (Lines 1445-1453)

## Verification

✅ Syntax check: PASS
✅ Variable name collision: RESOLVED
✅ All references updated: 14 occurrences

## Expected Behavior Now

With this fix:
- Ephemeris tracking will work without `TypeError`
- Console output will show: `[EPH] G ✓✓✓... (G05 G16 ...)`
- JSON logging will work if enabled
- Status messages will continue to work (they use their own `eph_status` variable)

No more conflicts between VRS ephemeris tracking and status message building!
