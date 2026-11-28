# Quick Start: Enhanced NTRIP to RINEX Script

## What's New

The `ntrip_to_rinex_nav_advanced.py` script now:

✓ **Targets 30 specific PRNs** across 4 GNSS constellations  
✓ **Displays real-time progress bar** showing collection status per constellation  
✓ **Auto-stops when targets collected** (or uses fallback criteria)  
✓ **Visual feedback** with checkmarks (✓) for collected and dashes (-) for pending

## Target Satellites

| Constellation | Count | Satellites |
|---|---|---|
| **GPS (G)** | 8 | G03, G04, G06, G07, G09, G11, G21, G26 |
| **GLONASS (R)** | 6 | R04, R05, R14, R15, R19, R21 |
| **Galileo (E)** | 6 | E07, E08, E13, E26, E29, E33 |
| **BeiDou (C)** | 10 | C24, C26, C27, C28, C33, C39, C41, C42, C43, C45 |

## Running the Script

```bash
cd /home/stefan/DEV/Geopp-SSRZ-Python-Demo/src

# Basic usage (default: Geo++ SAPOS service)
python ntrip_to_rinex_nav_advanced.py

# With custom output file
python ntrip_to_rinex_nav_advanced.py --output my_ephemeris.rnx

# With duration limit (stop after 5 minutes if targets not collected)
python ntrip_to_rinex_nav_advanced.py --duration 300

# With authentication (if required)
python ntrip_to_rinex_nav_advanced.py \
    --host example.com \
    --port 2101 \
    --mountpoint RTCM3 \
    --username myuser \
    --password mypass
```

## Monitoring Progress

### During Baseline Phase (0-10 seconds)
```
[MAIN] Baseline [████████░░░░░░░░░░░░░░░░░░░░] 5/10s [G 4/8 ✓✓✓✓----] [R 3/6 ✓✓✓---] ...
```

Shows:
- Elapsed time out of 10s baseline period
- Per-constellation progress: `[System Collected/Total ✓✓✓---]`
- Frame count

### After Baseline (10+ seconds)
```
[MAIN] [G 8/8 ✓✓✓✓✓✓✓✓] [R 6/6 ✓✓✓✓✓✓] [E 6/6 ✓✓✓✓✓✓] [C 10/10 ✓✓✓✓✓✓✓✓✓✓] Frames: 1234
```

Shows:
- Full per-constellation status
- Frame extraction count

### Completion Message
```
[MAIN] ✓ All target PRNs collected: [G 8/8 ✓✓✓✓✓✓✓✓] [R 6/6 ✓✓✓✓✓✓] [E 6/6 ✓✓✓✓✓✓] [C 10/10 ✓✓✓✓✓✓✓✓✓✓]
```

## Completion Criteria (in order)

1. **All target PRNs collected** ← Primary goal
   - Script stops immediately when all 30 satellites have ephemeris data

2. **Multi-system IOD diversity** ← Fallback
   - 2+ systems with 2+ different IODs each, OR
   - 5+ IODs on any single satellite

3. **Maximum duration** ← Hard limit
   - If specified via `--duration` parameter

## Understanding the Progress Bar

### Symbol Meanings
- **✓** = Target PRN successfully collected
- **-** = Target PRN not yet collected
- **Numbers** = Count of collected/total per constellation
- **Frames: XXXX** = Total RTCM frames extracted

### Example Interpretation
```
[G 6/8 ✓✓✓✓✓✓--] = GPS: 6 out of 8 targets collected (G03, G04, G06, G07, G09, G11 found)
[R 4/6 ✓✓✓✓--]   = GLONASS: 4 out of 6 collected
[E 5/6 ✓✓✓✓-]    = Galileo: 5 out of 6 collected (1 satellite still pending)
[C 9/10 ✓✓✓✓✓✓✓✓✓-] = BeiDou: 9 out of 10 collected (1 satellite still pending)
```

## Script Initialization Output

When started, you'll see:
```
[MAIN] NTRIP to RINEX Navigation Converter
[MAIN] Host: caster.gepos.sapos.de:2101
[MAIN] Mountpoint: ZSS-EPH-DE
[MAIN] Output: ephemeris.rnx

[MAIN] Target PRNs to collect:
[MAIN]   G: G03, G04, G06, G07, G09, G11, G21, G26
[MAIN]   R: R04, R05, R14, R15, R19, R21
[MAIN]   E: E07, E08, E13, E26, E29, E33
[MAIN]   C: C24, C26, C27, C28, C33, C39, C41, C42, C43, C45

[MAIN] Connected and streaming...

[MAIN] Collection criteria:
[MAIN]   - All target PRNs collected, OR
[MAIN]   - Multi-system IOD diversity (2+ systems with 2+ IODs each), OR
[MAIN]   - Deep temporal history (5+ IODs on any satellite)
```

## Tips & Troubleshooting

### Slow Collection?
- Ensure the NTRIP caster is streaming ephemeris data
- Check network connectivity
- Try increasing `--duration` if some satellites are rare

### Want Specific PRNs?
- To modify target PRNs, edit the `TARGET_PRNS` constant in the `RTCMEphemerisStore` class
- Located around line 974 in `ntrip_to_rinex_nav_advanced.py`

### Output File Verification
After script completes:
```bash
# Check RINEX file was created
ls -lh ephemeris.rnx

# View header
head -60 ephemeris.rnx

# Count ephemeris records
grep -E '^\s[0-9]' ephemeris.rnx | wc -l
```

## Implementation Files Modified

- **`ntrip_to_rinex_nav_advanced.py`**
  - Enhanced `RTCMEphemerisStore` class with target PRN tracking
  - Added progress bar display methods
  - Integrated target-based completion criteria
  - Updated streaming loop with real-time progress display

- **Documentation**
  - Created `NTRIP_ENHANCEMENTS.md` - detailed technical overview
  - Created this guide - quick start reference

## Technical Details

For implementation details, see: [NTRIP_ENHANCEMENTS.md](NTRIP_ENHANCEMENTS.md)

Key additions:
- `TARGET_PRNS` class constant (lines ~974)
- `collected_prns` instance variable (line ~985)
- `format_target_progress_bar()` method (lines ~1013-1021)
- `is_all_targets_complete()` method (lines ~1023-1030)
- Progress display logic in streaming loop (lines ~1190-1240)
