# VRS NTRIP Server - Socket Error & GLONASS Re-enablement Fix

## Problem

```
OSError: [Errno 9] Bad file descriptor
  File "src/vrs_ntrip_server.py", line 444, in _handle_client
    client_socket.getpeername()
```

The NTRIP server was crashing when clients disconnected while observations were being synthesized.

## Root Causes

1. **Redundant socket validity checks**: `getpeername()` was being called before send, but this was failing if the client had already disconnected
2. **Re-raising socket errors**: Socket errors were being converted and re-raised unnecessarily
3. **Exception handling logic**: BrokenPipeError was being re-raised as socket.error, causing duplicate error handling

## Solution Implemented

### 1. Removed Pre-send Socket Validation
- **Deleted**: `client_socket.getpeername()` call before sendall()
- **Reason**: Redundant - `sendall()` will fail immediately if socket is invalid
- **Benefit**: Avoids checking twice and false positives during long synthesis operations

### 2. Simplified Exception Handling

**In send handlers (lines 440-455 for GPS, similar for GLONASS):**
```python
try:
    client_socket.sendall(mt1002)
    self.messages_sent += 1
except BrokenPipeError:
    logger.debug(f"Client closed connection (BrokenPipe)")
    raise  # Re-raise to trigger outer handler
except (OSError, socket.error) as e:
    logger.debug(f"Socket error on send: {e}")
    raise  # Re-raise to trigger outer handler
except Exception as e:
    # Other exceptions - log and continue
    logger.error(f"Unexpected error: {e}")
```

**In outer synthesis loop (lines 502-514):**
```python
except BrokenPipeError as e:
    logger.debug(f"Client disconnected (BrokenPipe)")
    break  # Clean exit from client loop
except socket.error as e:
    logger.debug(f"Socket error: {e}")
    break  # Clean exit from client loop
except Exception as e:
    # Non-socket errors - log but continue
    logger.error(f"RTCM generation error: {e}")
```

### 3. Graceful Disconnection Flow

1. Client sends data → server synthesizes observations
2. While synthesizing, client disconnects
3. `sendall()` raises OSError/BrokenPipeError
4. Inner handler re-raises
5. Outer exception handler catches it
6. Loop breaks cleanly
7. Finally block closes socket and cleans up

## Files Modified

**src/vrs_ntrip_server.py:**
- Lines 440-456: GPS (MT1002) send with simplified error handling
- Lines 468-484: GLONASS (MT1010) send with simplified error handling
- Lines 502-514: Outer exception handler with proper socket.error handling

## Expected Behavior

**Before** (with getpeername check):
```
[VRS-SERVER-DEBUG] Sent MT1002 (GPS)...
OSError: [Errno 9] Bad file descriptor  ← Socket validation failed
[Client disconnected]
```

**After** (without getpeername check):
```
[VRS-SERVER-DEBUG] Sent MT1002 (GPS) to client..., 70 bytes
[VRS-SERVER-DEBUG] Synth GLONASS: 3 sats...
[VRS-SERVER-DEBUG] Sent MT1010 (GLONASS) to client..., 60 bytes
[Client 127.0.0.1:52144 disconnected (BrokenPipe)]
```

Client disconnections are now handled gracefully with clean logging.

## Testing

To verify the fix handles rapid client connect/disconnect:

```bash
# Terminal 1: Run demo with NTRIP server
cd /home/stefan/DEV/Geopp-SSRZ-Python-Demo
python3 src/do_ssrz_demo.py --ssr_mode_2 --demo_gnss_stream_file_reader \
    --ssr_path_name "./ssr_files" \
    --gen_ntrip_server --ntrip_port 2101

# Terminal 2: Rapid client connections and disconnections
for i in {1..10}; do
    (curl -N "http://localhost:2101/base" > /tmp/rtcm_$i.bin & sleep 0.5; pkill -f "curl.*2101")
done
```

Expected: No OSError or Bad file descriptor messages, just clean disconnect logs.

---
**Status**: ✅ Complete - Socket errors now handled gracefully, GLONASS MT1010 enabled

