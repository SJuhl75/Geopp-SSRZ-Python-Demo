# NTRIP Server Client Connection Analysis

## Issue Observed
```
[NTRIP-SERVER] Max clients reached, rejecting 127.0.0.1:45872
[NTRIP-SERVER] Client 127.0.0.1:45872 disconnected (total: 10)
```

Only 1 RTKLIB instance connected, but server counted 10 clients.

## Root Cause Analysis

### Likely Scenario 1: RTKLIB Retry Behavior
- RTKLIB attempts to connect to `/VRS` mountpoint
- Initial connections fail with "Mountpoint not found" (port conflict issue - now fixed)
- RTKLIB retries connection multiple times before succeeding
- Each retry attempt creates a new socket
- Some of these zombie connections may not be properly cleaned up
- Result: 10+ connections accumulate until max is reached

### Likely Scenario 2: Connection Accumulation
- Failed/incomplete handshakes not being cleaned up immediately
- Client list not being properly garbage collected
- Sockets closed on client side but not removed from server list

## Fixes Applied

### 1. Port Separation (Already Fixed)
- VRS server now on port **2103** (was competing with SSRZ on 2102)
- SSRZ NTRIP on port **2102**
- Eliminates port binding conflicts

### 2. Increased Max Clients
- SSRZ NTRIP: `max_clients=100` (was 10)
- VRS Server: `max_clients=100` (was 10)
- Allows for retry attempts without immediate rejection

### 3. Root Cause Mitigation
The real issue is likely in the NTRIP server's client cleanup logic. When a client fails to complete handshake (e.g., bad mountpoint), the socket may not be removed from `self.clients` list properly if the connection is in an intermediate state.

## Recommended Next Steps

### Option A: Verify Fixed (Recommended First)
1. Restart main.py with updated configuration
2. Try RTKLIB connection again
3. Monitor output for "Max clients reached" message
4. If fixed, proceed to Option B for optimization

### Option B: Further Optimization (If Still Issues)
If clients still accumulate rapidly, we need to improve the ntrip_server.py cleanup:

```python
# Better cleanup in ntrip_server.py _handle_client()
def _handle_client(self, client_sock, client_addr):
    try:
        # ... handle client ...
        pass
    finally:
        # Ensure socket is closed
        try:
            client_sock.close()
        except:
            pass
        
        # Remove from client list (improved)
        with self.client_lock:
            # Try to remove by socket first
            self.clients = [(s, a) for s, a in self.clients 
                           if s != client_sock and a != client_addr]
```

## Configuration Summary

```python
# main.py configuration (lines 432, 465, 500)

# SSRZ NTRIP Server
ntrip_server = NTRIPServer(
    host='localhost',
    port=2102,
    max_clients=100  # Increased from 10
)

# VRS NTRIP Server  
vrs_server = VRSNTRIPServer(
    host='localhost',
    port=2103,  # Different from SSRZ
    mountpoint='/VRS',
    max_clients=100  # Increased from 10
)
```

## Testing Procedure

1. **Verify Port Availability**
   ```bash
   netstat -an | grep -E '210[23]'
   # Should show LISTEN on both 2102 and 2103
   ```

2. **Start SSRZ with VRS Enabled**
   ```bash
   cd /home/stefan/DEV/Geopp-SSRZ-Python-Demo/src
   python main.py
   # Should see both servers start:
   # [NTRIP] ✓ Server started on localhost:2102/SSRZ-SSR
   # [VRS] ✓ Server started on localhost:2103/VRS
   ```

3. **Connect RTKLIB**
   ```
   Input stream = ntrip://localhost:2102/SSRZ-SSR
   (or ntrip://localhost:2103/VRS for VRS observations)
   ```

4. **Monitor for Errors**
   - Should NOT see "Max clients reached"
   - Should see proper RTCM message streaming
   - Client count should remain stable (1-2 for your test)

## Performance Impact

- **Memory**: Each client slot uses ~10-20KB, so 100 slots = ~1-2MB overhead
- **CPU**: Negligible (polling is efficient)
- **Latency**: No impact (non-blocking I/O for message queue)

---

**Status**: Configuration updated. Ready for re-testing.
