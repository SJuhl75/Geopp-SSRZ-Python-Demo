# NTRIP to RINEX Navigation Script Enhancements

## Overview
Enhanced `ntrip_to_rinex_nav_advanced.py` to target specific PRNs and display progress via a real-time progress bar showing ephemeris collection status for each GNSS constellation.

## Target PRNs Configuration

The script now tracks collection of specific satellites per constellation:

### GPS (G) - 8 satellites
- G03, G04, G06, G07, G09, G11, G21, G26

### GLONASS (R) - 6 satellites
- R04, R05, R14, R15, R19, R21

### Galileo (E) - 6 satellites
- E07, E08, E13, E26, E29, E33

### BeiDou (C) - 10 satellites
- C24, C26, C27, C28, C33, C39, C41, C42, C43, C45

**Total: 30 target satellites**

## Changes Made

### 1. RTCMEphemerisStore Class Enhancements

#### New Class Constant
```python
TARGET_PRNS = {
    'G': [3, 4, 6, 7, 9, 11, 21, 26],
    'R': [4, 5, 14, 15, 19, 21],
    'E': [7, 8, 13, 26, 29, 33],
    'C': [24, 26, 27, 28, 33, 39, 41, 42, 43, 45]
}
```

#### New Instance Variable
```python
self.collected_prns = defaultdict(set)  # {system: {sv_id1, sv_id2, ...}}
```

#### New Methods

**`get_target_completion_status()`**
- Returns dict with per-GNSS collection status
- Shows total target PRNs, collected count, and remaining PRNs
- Format: `{system: {'total': N, 'collected': M, 'prns': [...], 'remaining': [...]}}`

**`format_target_progress_bar()`**
- Formats visual progress bar showing collection status
- Uses ✓ for collected PRNs and - for remaining PRNs
- Example output: `[G 8/8 ✓✓✓✓✓✓✓✓] [R 6/6 ✓✓✓✓✓✓] [E 6/6 ✓✓✓✓✓✓] [C 10/10 ✓✓✓✓✓✓✓✓✓✓]`

**`is_all_targets_complete()`**
- Boolean check if all target PRNs have been collected
- Can be used as primary completion criterion

#### Enhanced `store()` Method
- Now tracks when a stored ephemeris belongs to target PRNs
- Automatically adds PRN to `collected_prns` when ephemeris for target satellite is received

### 2. Streaming Loop Improvements

#### Progress Display
- **During baseline phase (0-10 seconds):** Shows elapsed time with fill bar
  - Format: `[MAIN] Baseline [████████░░░░░░░░░░░░░░░░░░░░] 5/10s [G 4/8 ...] [R 3/6 ...] ...`

- **After baseline phase (10+ seconds):** Shows real-time target PRN collection status
  - Format: `[MAIN] [G 8/8 ✓✓✓✓✓✓✓✓] [R 6/6 ✓✓✓✓✓✓] [E 6/6 ✓✓✓✓✓✓] [C 10/10 ✓✓✓✓✓✓✓✓✓✓]`

#### Collection Criteria
The script now supports three completion criteria (in priority order):

1. **All target PRNs collected** (Primary)
   - Stops immediately when all 30 target satellites have been received

2. **Multi-system IOD diversity** (Secondary)
   - Requires 2+ GNSS systems with 2+ different IODs (Iodine values)
   - OR any single system with 5+ IODs on any satellite

3. **Maximum duration** (Fallback)
   - Stops after specified `--duration` seconds

### 3. User-Facing Enhancements

#### Initial Status Message
Script now displays target PRNs at startup:
```
[MAIN] Target PRNs to collect:
[MAIN]   G: G03, G04, G06, G07, G09, G11, G21, G26
[MAIN]   R: R04, R05, R14, R15, R19, R21
[MAIN]   E: E07, E08, E13, E26, E29, E33
[MAIN]   C: C24, C26, C27, C28, C33, C39, C41, C42, C43, C45
```

#### Real-Time Progress Bar
Updates every 1.5 seconds showing current collection status per constellation.

## Usage

No command-line changes required. Usage remains the same:

```bash
python ntrip_to_rinex_nav_advanced.py \
    --host caster.gepos.sapos.de \
    --port 2101 \
    --mountpoint ZSS-EPH-DE \
    --output ephemeris.rnx
```

The script will automatically:
1. Display target PRNs at startup
2. Show real-time progress bar tracking per-constellation collection
3. Stop when all targets are collected (or use fallback criteria)

## Expected Output Example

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
[MAIN] Minimum collection time: 10 seconds

[MAIN] Baseline [████████░░░░░░░░░░░░░░░░░░░░] 5/10s [G 4/8 ✓✓✓✓----] [R 3/6 ✓✓✓---] ...
[MAIN] [G 8/8 ✓✓✓✓✓✓✓✓] [R 6/6 ✓✓✓✓✓✓] [E 6/6 ✓✓✓✓✓✓] [C 10/10 ✓✓✓✓✓✓✓✓✓✓] Frames: 1234

[MAIN] ✓ All target PRNs collected: [G 8/8 ✓✓✓✓✓✓✓✓] [R 6/6 ✓✓✓✓✓✓] [E 6/6 ✓✓✓✓✓✓] [C 10/10 ✓✓✓✓✓✓✓✓✓✓]
```

## Technical Implementation Details

### Tracking Mechanism
- `collected_prns` dictionary stores which target PRNs have been received
- Updated in `store()` method when new ephemeris arrives
- Checked against `TARGET_PRNS` to identify target satellites

### Progress Bar Generation
- Uses Unicode characters for visual clarity:
  - ✓ (checkmark) = collected PRN
  - \- (dash) = pending PRN
- Compact format: `[System N/Total ✓✓✓---]`
- Up to 4 constellations shown simultaneously

### Update Frequency
- Progress bar updates every 1.5 seconds (prevents excessive output)
- Frequency chosen to balance responsiveness with log cleanliness
- Can be adjusted via `last_progress_update` logic if needed

## Future Enhancements

Possible improvements:
1. Make target PRNs configurable via command-line arguments
2. Add per-PRN individual tracking with timestamps
3. Export collection statistics to JSON file
4. Support multiple target sets (e.g., for different regions)
5. Integration with RINEX validation tools
