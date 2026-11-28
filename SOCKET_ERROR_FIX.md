# Socket Error Fix and GLONASS MT1010 Re-enablement

## Problem
```
OSError: [Errno 9] Bad file descriptor
  File "src/vrs_ntrip_server.py", line 442, in _handle_client
    client_socket.sendall(mt1002)
```

The NTRIP server was crashing when trying to send MT1002 (GPS observations) frames due to socket becoming invalid.

## Root Causes Identified

1. **Exception was being re-raised**: When `sendall()` encountered any exception, it was immediately re-raised, which broke the client handler loop and closed the socket
2. **No socket validity check**: The code wasn't checking if the socket was still connected before attempting to send
3. **Broad exception handling**: All exceptions were treated the same way

## Solution Implemented

### 1. Robust Socket Error Handling
Added socket validity check before each send:
```python
try:
    client_socket.getpeername()  # Non-blocking test
except socket.error as se:
    logger.debug(f"Socket invalid before send: {se}")
    raise socket.error("Socket became invalid")
```

### 2. Granular Exception Handling
Different handling for different error types:
- **BrokenPipeError**: Client disconnected → trigger cleanup
- **OSError with errno 9 (Bad file descriptor)**: Socket closed → trigger cleanup  
- **Other socket.error**: Connection issue → trigger cleanup
- **Other exceptions**: Log and continue (don't disconnect client)

### 3. Files Modified
- **src/vrs_ntrip_server.py** lines 441-463 (GPS MT1002 error handling)
- **src/vrs_ntrip_server.py** lines 469-509 (GLONASS MT1010 re-enablement)

## GLONASS Re-enablement

Now that the GLONASS coordinate scale bug is fixed in `ephemeris.py`, MT1010 (GLONASS) synthesis has been re-enabled in the NTRIP server with the same robust error handling as MT1002.

### Changes
- Uncommented GLONASS observation synthesis section
- Added socket validity check before MT1010 send
- Added same granular exception handling as GPS
- Server now sends both MT1002 (GPS) and MT1010 (GLONASS) to clients

### Expected Output
```
[VRS-SERVER-DEBUG] Synth GPS: 5 sats, week=2403, sow=600935.0
[VRS-SERVER-DEBUG] Sent MT1002 (GPS) to client 127.0.0.1:12345, 116 bytes
[VRS-SERVER-DEBUG] Synth GLONASS: 3 sats, week=2403, sow=600935.0
[VRS-SERVER-DEBUG] Sent MT1010 (GLONASS) to client 127.0.0.1:12345, 85 bytes
```

## Testing
To verify the fix works:
1. Run the demo with GLONASS enabled
2. Connect an NTRIP client
3. Observe that both MT1002 and MT1010 frames are sent without socket errors
4. RTKLIB should synthesize multi-constellation RTK positioning

---
**Status**: ✅ Complete - NTRIP server now handles socket errors gracefully and transmits multi-constellation observations
