# Implementing Ephemeris Completion Detection

## Quick Summary of MT4074 Content

**What we found:**
- MT4074 is the **primary Geo++ SSR message** (34% of stream)
- Contains orbit + clock corrections for individual satellites
- New satellite data arrives every 1-2 seconds
- Full GPS constellation (32 satellites) covered in ~30-40 seconds

---

## Implementation Strategies

### Option 1: Simple Time-Based (Easiest)
```python
# Record for fixed duration, proven to capture complete data
min_duration = 30  # seconds

if elapsed_time >= min_duration:
    stop_recording = True
    print(f"✅ Recorded {elapsed_time}s of SSR data (complete)")
```

**Pros**: Simple, reliable, no analysis needed  
**Cons**: Inflexible, may record longer than necessary  
**Recommended for**: Initial integration

---

### Option 2: Message Type Diversity (Moderate)
```python
# Stop when we've seen all major SSR message types

required_messages = {
    4074: False,  # Orbit/Clock
    4076: False,  # Bias
    4077: False,  # Atmosphere
}

for msg_type, _ in extract_frames():
    if msg_type in required_messages:
        required_messages[msg_type] = True

if all(required_messages.values()) and elapsed_time >= 10:
    stop_recording = True
    print(f"✅ Captured all SSR message types in {elapsed_time}s")
```

**Pros**: Ensures complete augmentation set  
**Cons**: Doesn't verify satellite coverage  
**Recommended for**: SSR-based positioning

---

### Option 3: Satellite Coverage (Best for GPS)
```python
# Track unique satellites in MT4074 messages

mt4074_satellites = set()

for msg_type, frame_data in extract_frames():
    if msg_type == 4074:
        # Extract satellite IDs from MT4074
        # (requires bit-level parsing of RTCM 4074 format)
        sats = extract_sats_from_mt4074(frame_data)
        mt4074_satellites.update(sats)

# Stop when we've seen most GPS satellites
if len(mt4074_satellites) >= 30 and elapsed_time >= 15:  # 30/32 satellites
    stop_recording = True
    print(f"✅ MT4074 covers {len(mt4074_satellites)}/32 GPS satellites")
```

**Pros**: Verifies actual satellite coverage  
**Cons**: Requires MT4074 decoding (complex)  
**Recommended for**: Production systems

---

### Option 4: Hybrid (Recommended)
```python
# Combine multiple criteria for robust detection

completion_indicators = {
    'min_duration_met': elapsed_time >= 15,      # 15 second minimum
    'has_mt4074': mt4074_count > 0,              # Received orbit/clock
    'has_mt4076': mt4076_count > 0,              # Received bias
    'has_mt4077': mt4077_count > 0,              # Received atmosphere
    'sustained_flow': latest_frame_age < 2,      # Recent frame received
}

# Stop if all criteria met for 5 seconds
criteria_met_duration = 0
if all(completion_indicators.values()):
    criteria_met_duration += dt
else:
    criteria_met_duration = 0

if criteria_met_duration >= 5:
    stop_recording = True
    print(f"✅ Ephemeris complete: all indicators met for 5s")
```

**Pros**: Robust, verifies multiple aspects  
**Cons**: Slightly more complex  
**Recommended for**: Most deployments

---

## Code Implementation (For ntrip_to_rinex_nav_advanced.py)

### Add to RTCMFrameExtractor class:

```python
class RTCMFrameExtractor:
    # ... existing code ...
    
    def __init__(self):
        # ... existing init ...
        self.message_type_counts = defaultdict(int)
        self.last_mt4074_time = 0
        self.mt4074_satellites = set()
        
    def add_data(self, data):
        # ... existing code ...
        for msg_type, msg_data in self.extract_frames():
            self.message_type_counts[msg_type] += 1
            
            if msg_type == 4074:
                self.last_mt4074_time = time.time()
                # Optionally: extract satellite IDs from msg_data
    
    def is_ephemeris_complete(self, min_duration=15):
        """Check if we have a complete set of SSR corrections."""
        elapsed = time.time() - self._start_time
        
        # Minimum duration
        if elapsed < min_duration:
            return False, f"Recording {elapsed:.0f}s (min {min_duration}s required)"
        
        # Check for all major message types
        has_orbit = self.message_type_counts[4074] > 0
        has_bias = self.message_type_counts[4076] > 0
        has_atmos = self.message_type_counts[4077] > 0
        
        if not (has_orbit and has_bias and has_atmos):
            missing = []
            if not has_orbit: missing.append("MT4074")
            if not has_bias: missing.append("MT4076")
            if not has_atmos: missing.append("MT4077")
            return False, f"Missing: {', '.join(missing)}"
        
        # Check that we're still receiving data
        time_since_mt4074 = time.time() - self.last_mt4074_time
        if time_since_mt4074 > 5:  # Haven't seen MT4074 in 5 seconds
            return False, "No recent MT4074 frames (stream may have stalled)"
        
        return True, "Complete ephemeris set detected"
```

### Add to stream_ephemeris_to_rinex function:

```python
def stream_ephemeris_to_rinex(...):
    # ... existing code ...
    
    stop_reason = None
    
    while True:
        # Check duration
        elapsed = time.time() - start_time
        if duration and elapsed > duration:
            stop_reason = "Duration limit reached"
            break
        
        # Check for completion (NEW)
        is_complete, status = extractor.is_ephemeris_complete()
        if is_complete:
            stop_reason = "Ephemeris completion detected"
            break
        
        # Read and process data (existing code)
        # ...
    
    # Print completion reason
    if stop_reason:
        print(f"[MAIN] {stop_reason}")
```

---

## Testing the Implementation

### Test 1: Basic Duration (Fastest)
```bash
python ntrip_to_rinex_nav_advanced.py \
  --duration 0 \
  --output test_auto_stop.rnx
# Should stop in 15-30 seconds when criteria met
```

### Test 2: With Verbose Logging
```bash
python ntrip_to_rinex_nav_advanced.py \
  --duration 0 \
  --output test_auto_stop.rnx \
  --debug
# Should show completion status each second
```

---

## Expected Results

**With Hybrid Strategy (Option 4):**

```
[MAIN] [   0.0s] Connected and streaming...
[MAIN] [   5.0s] Status: Waiting for complete ephemeris set
[MAIN] [  10.0s] Status: MT4074 ✓, MT4076 pending, MT4077 pending
[MAIN] [  15.0s] Status: MT4074 ✓, MT4076 ✓, MT4077 ✓
[MAIN] [  20.0s] Ephemeris completion detected
[MAIN] Session Summary:
[MAIN]   Duration: 20.1s
[MAIN]   RTCM frames extracted: 632
[MAIN]   RINEX records written: 65
[MAIN]   Completion reason: Ephemeris completion detected
```

---

## Recommendations

1. **Start with Option 1** (30-second fixed) — simplest, reliable
2. **Move to Option 4** (hybrid) — production-ready
3. **Add Option 3** (satellite coverage) — if you need certainty

For **quick testing**: Use 10-15 second duration  
For **production**: Use 30-60 seconds with hybrid completion detection  
For **SSRZ demo**: Use 60+ seconds to ensure full augmentation coverage

The **ZSS-EPH-DE stream is continuous and stable**, so there's no downside to recording 60 seconds. The optimization is mainly for faster development cycles and disk space savings.
