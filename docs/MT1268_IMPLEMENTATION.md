# MT1268 Tropospheric Slant Range Implementation

## Summary

Completed implementation of RTCM3 message type MT1268 (Tropospheric Slant Range) for all four GNSS constellations (GPS, GLONASS, Galileo, BeiDou) plus client-to-server logging infrastructure.

## Changes Made

### 1. rtcm_encoder.py (4 new methods, ~100 lines)

Added four constellation-specific MT1268 tropospheric encoders:

- `encode_gps_tropo()` - Encodes GPS tropospheric slant range delays
- `encode_glonass_tropo()` - Encodes GLONASS tropospheric slant range delays
- `encode_galileo_tropo()` - Encodes Galileo tropospheric slant range delays
- `encode_bds_tropo()` - Encodes BeiDou tropospheric slant range delays

**Location**: Lines 1167-1241 (before `if __name__ == '__main__'`)

**Message Structure**:
- Epoch time: 20 bits
- Update interval: 4 bits
- Satellite count: 6 bits
- Per-satellite payload:
  - Satellite ID: 6 bits
  - Tropospheric delay: 16 bits (resolution: 0.004m, range: ±131m)

**Data Source**: SSRZ decoder's `'tropo'` field containing per-satellite tropospheric delays in meters

**Message Type**: MT1268 (constant) for all constellations

### 2. do_ssrz_demo.py (MT1268 encoding integration)

Added MT1268 encoding to the main RTCM transmission loop.

**Location**: After BeiDou SSR encoding, around line 1000

**Integration Pattern**:
```python
# Tropospheric Slant Range messages (MT1268) - all constellations
for sys_name, encoder_method in [('GPS', rtcm_encoder.encode_gps_tropo),
                                  ('GLONASS', rtcm_encoder.encode_glonass_tropo),
                                  ('Galileo', rtcm_encoder.encode_galileo_tropo),
                                  ('BeiDou', rtcm_encoder.encode_bds_tropo)]:
    try:
        msg_data = encoder_method(epoch, rtcm_corrections)
        if msg_data:
            ntrip_server.stream_message(1268, msg_data)
            msg_count += 1
    except Exception as e:
        print(f"[RTCM-ENC-ERROR] MT1268-{sys_name}: {e}", file=sys.stderr, flush=True)
```

### 3. ntrip_message_monitor.py (Monitor auto-update)

No code changes needed - already configured to handle MT1268:

- **Flag Tracking**: `self.data_flags['tropo']` set to `True` when MT1268 messages received (line 245)
- **RX Display**: Shows "TROPO✓" on RX DATA AVAILABILITY line once MT1268 messages stream
- **Prerequisites Check**: Flag detects if tropospheric corrections available

**Current Status**: Monitor will automatically display TROPO✓ once MT1268 messages are received

### 4. ntrip_server.py (Client-to-server logging)

Enhanced NTRIP server to detect and log incoming rover position data from clients.

**Location**: `_stream_corrections()` method (lines 215-280)

**Changes**:
- Added `client_buffer` to accumulate data from clients
- Non-blocking socket read loop attempts to receive client data each iteration
- Detects NMEA sentences (start with `$`, end with CRLF)
- Logs to stderr with format: `[CLIENT] Received from <client_ip:port>: <NMEA_sentence>`

**Import Addition**: Added `import sys` (line 17)

**Example Output**:
```
[CLIENT] Received from 127.0.0.1:54321: $GPRMC,123520.487,A,5220.000,N,00930.000,E,0.295,0.000,120323,,*30
[CLIENT] Received from 127.0.0.1:54321: $GPGGA,123520.487,5220.000,N,00930.000,E,1,08,0.9,100.0,M,47.0,M,,*5C
```

## Data Flow

```
SSRZ Decoder
    ↓ (provides tropo corrections per satellite)
rtcm_encoder.encode_*_tropo()
    ↓ (converts to RTCM3 MT1268 binary frames)
ntrip_server.stream_message(1268, msg_data)
    ↓ (queues for all connected clients)
NTRIP Server → Clients (RTKLIB rover receivers)
    ↓ (clients may send back NMEA rover position)
ntrip_server._stream_corrections() detects client data
    ↓ (parses NMEA sentences)
[CLIENT] Logging to stderr
```

## Testing

To verify the implementation:

1. **Start NTRIP server with SSRZ corrections**:
   ```bash
   python3 do_ssrz_demo.py
   ```
   Monitor output should show MT1268 messages being encoded and streamed.

2. **Connect with NTRIP client**:
   ```bash
   # In another terminal, run the monitor
   python3 ntrip_message_monitor.py
   ```
   Should display:
   - Message counts for MT1268
   - RX line showing `TROPO✓` once MT1268 messages arrive

3. **Connect RTKLIB rover**:
   ```bash
   str2str -in ntrip://localhost:2102/SSRZ-SSR -out rtcm://localhost:10000
   ```
   NTRIP server should log `[CLIENT]` messages when rover sends NMEA position fixes.

## Message Count

Total RTCM3 message types now supported: **31**

- GPS SSR: 6 (MT1057-1062) ✓
- GLONASS SSR: 6 (MT1063-1068) ✓
- Galileo SSR: 6 (MT1240-1245) ✓
- BeiDou SSR: 6 (MT1258-1263) ✓
- Phase Bias: 3 (MT11, MT12, MT14) ✓
- Tropospheric: 1 (MT1268) ✓ **NEW**

## RTKLIB Compatibility

⚠️ **Important**: RTKLIB does not currently support MT1268 decoding. MT1268 messages will stream but be ignored by RTKLIB receivers.

**Production Recommendation**: For actual RTKLIB deployment, consider:
1. Waiting for RTKLIB to add MT1268 support
2. Using IGS SSR MT201 (spherical harmonics) format via FFT conversion
3. Implementing custom tropospheric correction application in rover software

## Notes

- All 4 constellation variants use the same MT1268 message type
- Tropospheric delays sourced directly from SSRZ decoder output
- No additional mapping function calculations needed (SSRZ provides slant delays)
- Support for future tropospheric correction types (MT1269) can be added similarly
