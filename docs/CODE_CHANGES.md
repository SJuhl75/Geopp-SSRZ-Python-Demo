# Code Changes Summary

## File Modified: `ntrip_to_rinex_nav_advanced.py`

### Change 1: RTCMEphemerisStore Class - Add TARGET_PRNS Constant

**Location:** Around line 974 (class definition)

```python
class RTCMEphemerisStore:
    """Stores ephemeris data by satellite and constellation with IOD tracking."""
    
    # NEW: Target PRNs for collection (from user specification)
    TARGET_PRNS = {
        'G': [3, 4, 6, 7, 9, 11, 21, 26],        # GPS
        'R': [4, 5, 14, 15, 19, 21],             # GLONASS
        'E': [7, 8, 13, 26, 29, 33],             # Galileo
        'C': [24, 26, 27, 28, 33, 39, 41, 42, 43, 45]  # BeiDou
    }
```

### Change 2: RTCMEphemerisStore.__init__ - Add Tracking Variable

**Location:** Around line 983 in `__init__` method

```python
def __init__(self):
    self.data = defaultdict(dict)
    self.last_update = defaultdict(lambda: defaultdict(float))
    self.stats = defaultdict(int)
    self.iod_values = defaultdict(lambda: defaultdict(set))
    
    # NEW: Track which target PRNs have been collected
    self.collected_prns = defaultdict(set)  # {system: {sv_id1, sv_id2, ...}}
```

### Change 3: RTCMEphemerisStore.store() - Track Target Collection

**Location:** Around line 991 in `store()` method

```python
def store(self, system, sv_id, epoch_time, eph_data):
    """Store ephemeris for a satellite and track IOD values."""
    key = (system, sv_id)
    self.data[system][sv_id] = (epoch_time, eph_data)
    self.last_update[system][sv_id] = time.time()
    self.stats[system] += 1
    
    # NEW: Track if this is a target PRN
    if system in self.TARGET_PRNS and sv_id in self.TARGET_PRNS[system]:
        self.collected_prns[system].add(sv_id)
    
    # Existing IOD tracking...
    if 'IODE' in eph_data:
        iod_val = int(eph_data['IODE'])
        self.iod_values[system][sv_id].add(iod_val)
```

### Change 4: RTCMEphemerisStore - Add Three New Methods

**Location:** After `check_iod_diversity_complete()` method

```python
def get_target_completion_status(self):
    """
    Get completion status for target PRNs with visual progress bar.
    
    Returns dict with per-GNSS status showing which target PRNs have been collected.
    Format: {system: {'total': 8, 'collected': 5, 'prns': [3, 4, 6, ...]}}
    """
    status = {}
    for system in ['G', 'R', 'E', 'C']:
        if system in self.TARGET_PRNS:
            target_prns = self.TARGET_PRNS[system]
            collected = self.collected_prns.get(system, set())
            collected_list = sorted(list(collected))
            status[system] = {
                'total': len(target_prns),
                'collected': len(collected_list),
                'prns': collected_list,
                'remaining': sorted(list(set(target_prns) - collected))
            }
    return status

def format_target_progress_bar(self):
    """
    Format a progress bar showing target PRN collection status.
    
    Example output:
    [G 8/8 ✓✓✓✓✓✓✓✓] [R 6/6 ✓✓✓✓✓✓] [E 6/6 ✓✓✓✓✓✓] [C 10/10 ✓✓✓✓✓✓✓✓✓✓]
    """
    bars = []
    for system in ['G', 'R', 'E', 'C']:
        if system in self.TARGET_PRNS:
            target_count = len(self.TARGET_PRNS[system])
            collected_count = len(self.collected_prns.get(system, set()))
            # Use checkmark for complete, dash for incomplete
            check_bar = '✓' * collected_count + '-' * (target_count - collected_count)
            bars.append(f"[{system} {collected_count}/{target_count} {check_bar}]")
    return ' '.join(bars)

def is_all_targets_complete(self):
    """Check if all target PRNs have been collected."""
    for system in self.TARGET_PRNS:
        target_prns = set(self.TARGET_PRNS[system])
        collected = self.collected_prns.get(system, set())
        if collected != target_prns:
            return False
    return True
```

### Change 5: stream_ephemeris_to_rinex() - Display Target PRNs

**Location:** Around line 1155 in `stream_ephemeris_to_rinex()` function

```python
print(f"[MAIN] NTRIP to RINEX Navigation Converter")
print(f"[MAIN] Host: {host}:{port}")
print(f"[MAIN] Mountpoint: {mountpoint}")
print(f"[MAIN] Output: {output_file}")
if duration:
    print(f"[MAIN] Duration: {duration} seconds")
print()

# NEW: Display target PRNs
print("[MAIN] Target PRNs to collect:")
target_prns_display = {
    'G': "G03, G04, G06, G07, G09, G11, G21, G26",
    'R': "R04, R05, R14, R15, R19, R21",
    'E': "E07, E08, E13, E26, E29, E33",
    'C': "C24, C26, C27, C28, C33, C39, C41, C42, C43, C45"
}
for system in ['G', 'R', 'E', 'C']:
    print(f"[MAIN]   {system}: {target_prns_display[system]}")
print()
```

### Change 6: Main Loop - Initialize Progress Tracking

**Location:** Around line 1205

```python
# Stream loop
last_stats = start_time
msg_type_counts = defaultdict(int)

# Show initial status
print("[MAIN] Waiting for ephemeris data...")
print("[MAIN] Collection criteria:")
print("[MAIN]   - All target PRNs collected, OR")
print("[MAIN]   - Multi-system IOD diversity (2+ systems with 2+ IODs each), OR")
print("[MAIN]   - Deep temporal history (5+ IODs on any satellite)")
print("[MAIN] Minimum collection time: 10 seconds")
if duration:
    print(f"[MAIN] Or maximum duration: {duration} seconds")
print()

completion_check_start = start_time + 10
# NEW: Track last progress update time
last_progress_update = start_time
```

### Change 7: Main Loop - Check Target Completion

**Location:** Around line 1225 (in the completion check section)

```python
# Check for ephemeris completion 
if elapsed >= 10:
    # NEW: Check if all targets collected (primary criterion)
    if store.is_all_targets_complete():
        target_bar = store.format_target_progress_bar()
        print(f"\n[MAIN] ✓ All target PRNs collected: {target_bar}")
        break
    
    # Check IOD diversity (secondary criterion)
    iod_complete, iod_status = store.check_iod_diversity_complete(min_elapsed=10)
    if iod_complete:
        target_bar = store.format_target_progress_bar()
        print(f"\n[MAIN] ✓ Ephemeris collection complete: {iod_status}")
        print(f"[MAIN]   Target PRNs: {target_bar}")
        break
```

### Change 8: Main Loop - Progress Display

**Location:** Around line 1240 (replacing the old progress bar logic)

```python
# NEW: Show progress bar with target PRN status (every 1.5s)
now = time.time()
if now - last_progress_update >= 1.5:
    last_progress_update = now
    stats = extractor.get_stats()
    target_bar = store.format_target_progress_bar()
    
    # Show progress based on elapsed time
    if elapsed < 10:
        bar_width = 30
        filled = int(bar_width * elapsed / 10)
        bar = "█" * filled + "░" * (bar_width - filled)
        print(f"\r[MAIN] Baseline [{bar}] {int(elapsed)}/10s  {target_bar}  Frames: {stats['frames_extracted']:5d}  ", end="", flush=True)
    else:
        # After 10s, show target status prominently
        print(f"\r[MAIN] {target_bar}  Frames: {stats['frames_extracted']:5d}  ", end="", flush=True)
```

## Summary of Changes

| Change | Type | Lines Affected | Purpose |
|--------|------|----------------|---------|
| 1 | Addition | ~974 | Define target PRNs as class constant |
| 2 | Addition | ~983 | Initialize collection tracking dictionary |
| 3 | Modification | ~991 | Track when target PRN is stored |
| 4 | Addition | ~1013-1030 | Add three new methods for progress display |
| 5 | Addition | ~1155-1170 | Display target PRNs at startup |
| 6 | Modification | ~1205-1215 | Initialize progress tracking variables |
| 7 | Modification | ~1225-1245 | Check target completion and display |
| 8 | Modification | ~1240-1260 | Update progress display logic |

## Backward Compatibility

- **Fully backward compatible**
- All new code is additional; no existing functionality removed
- All new methods are independent
- Progress bar is visual enhancement only
- Collection criteria expanded (new primary criterion) but doesn't break existing logic

## Testing Recommendations

```bash
# Test 1: Verify syntax
python3 -m py_compile ntrip_to_rinex_nav_advanced.py

# Test 2: Run with short duration to verify progress output
python ntrip_to_rinex_nav_advanced.py --duration 60

# Test 3: Verify output file is created
ls -l *.rnx

# Test 4: Check RINEX records
head -100 ephemeris.rnx
```
