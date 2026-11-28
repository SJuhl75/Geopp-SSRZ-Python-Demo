# Debug Information Guide

## New Debugging Features Added

The code now includes comprehensive debugging to track down performance issues and hangs. Here's what's being monitored:

### 1. **NTRIP Reader Thread Diagnostics** (`[NTRIP-RD]` prefix)

- **Chunk tracking**: Every 10 chunks reports total data received and chunk count
- **Elapsed time**: All messages include elapsed time since reader thread started
- **Connection events**: Reports connection errors, reconnection attempts, and stream end
- **Output**: Goes to stderr with flush to ensure immediate display

Example:
```
[NTRIP-RD] [12.5s] Chunk #10: 512 bytes (1.23 MB total)
[NTRIP-RD] [45.3s] Stream ended: normal closure
```

### 2. **Main Processing Loop Diagnostics** (`[MAIN]` prefix)

- **Queue fetching**: Reports chunks fetched and buffer size
- **Empty queue detection**: Tracks how many times queue is empty (every 20 attempts)
- **Waiting for data**: When buffer is exhausted, reports frame number and time since last frame
- **Stream completion**: Reports when processing is complete

Example:
```
[MAIN] [23.5s] Fetched 3 chunks: 2048 bytes (102400 bytes total)
[MAIN] [67.2s] Queue empty (attempt #20), buffer size: 50000 bytes
[MAIN] [89.1s] Waiting for data at frame #782, last frame 2.35s ago
```

### 3. **Frame Processing Timing** (`[PERF]` prefix)

- **Decode time**: Time spent in SSRZDecoder instantiation
- **Write time**: Time to print message to file (includes __str__() overhead)
- **Frame time**: Total time to process one frame
- **Thresholds**: 
  - Write time > 100ms triggers alert
  - Frame time > 500ms triggers alert

Example:
```
[PERF] [156.3s] SLOW WRITE at frame #782: 245.3ms
[PERF] [156.3s] SLOW FRAME #782: 512.5ms
```

## How to Use This Information

### If stream hangs while waiting for data:

1. Check `[NTRIP-RD]` messages to see if reader thread is still receiving data
2. Look for `Queue empty` messages in `[MAIN]` to see how long it's been waiting
3. Compare `[MAIN]` "Waiting for data" messages with reader thread timestamps
4. If reader thread seems stuck, there's a connection issue (timeout, network problem)

### If stream processes slow:

1. Look for `[PERF]` messages with slow writes or frames
2. Check which message type is slow (ZM001-ZM013)
3. Frame timing breakdown:
   - decode_time: SSRZDecoder creation + metadata/correction updates
   - write_time: __str__() conversion and file I/O
   - frame_elapsed: total including data extraction, type detection, etc.

### If stream hangs during processing:

1. Look for last frame processed in the output
2. Compare time since last `[MAIN]` message with `[NTRIP-RD]` messages
3. If reader thread is active but main loop stuck:
   - Frame processing might be hung in one of the slow sections
   - Check stderr for `[PERF]` slow frame/write messages
   - Likely cause: __str__() method on a complex message (ZM004, ZM013)

## Running with Debug Output

Run normally, and all debug info will appear on stderr:

```bash
python src/main.py -H <host> -C <channel> -B B3 2>&1 | tee debug.log
```

This captures both stdout (normal output) and stderr (debug info) to a file.

## Key Metrics to Watch

| Metric | Normal | Concerning | Critical |
|--------|--------|------------|----------|
| Decode time | <50ms | >100ms | >500ms |
| Write time | <10ms | >100ms | >500ms |
| Frame time | <100ms | >500ms | >1000ms |
| Queue empty count | 0-5 | 10-50 | 100+ |
| Last frame age | <1s | 5-10s | >30s |

