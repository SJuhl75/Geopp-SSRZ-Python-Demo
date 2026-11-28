# Enhanced Frame Information Output

## Summary of Changes

The frame debug output now includes **Type information** to clarify what happened to each frame, answering your questions:
- ✓ What type of message was it?
- ✓ Was it an unknown frame?
- ✓ What message types can't we process?

## New Frame Output Format

```
[Frame] #{num} | Length: {bytes} bytes | CRC: {status} | Type: {frame_type}
```

## Frame Type Categories

### 1. ✓ Valid SSRZ Messages (Successfully Decoded)
```
[Frame] #17 | Length: 281 bytes | CRC: PASS | Type: ZM001
[Frame] #18 | Length: 265 bytes | CRC: PASS | Type: ZM002
```
- **Type**: Shows the SSRZ message code (ZM001, ZM002, etc.)
- **Status**: Message was successfully decoded and processed
- **Supported types**: ZM001, ZM002, ZM003, ZM004, ZM005, ZM006, ZM007, ZM008, ZM009, ZM011, ZM012, ZM013

### 2. ⚠ Decode Errors (CRC Pass but Can't Decode)
```
[Frame] #19 | Length: 250 bytes | CRC: PASS | Type: ZM005 (decode error)
```
- **Type**: Shows message type + "(decode error)"
- **Reason**: CRC is valid, but the message has incomplete metadata (missing required fields)
- **Example**: Message refers to a satellite or data block that hasn't been received yet
- **Note**: Error details are printed separately with exact missing attribute names

### 3. ❌ Non-SSRZ Messages (CRC Pass but Wrong Type)

#### Geo++ Non-SSRZ Messages
```
[Frame] #20 | Length: 200 bytes | CRC: PASS | Type: RTCM 4090.5 (non-SSRZ)
```
- **Cause**: RTCM message type 4090 but subtype ≠ 7
- **Meaning**: Geo++ proprietary format but not the SSRZ subtype we support
- **Action**: Frame is skipped (unknown format to us)

#### Standard RTCM Messages
```
[Frame] #21 | Length: 150 bytes | CRC: PASS | Type: RTCM 1002 (unsupported)
```
- **Cause**: Standard RTCM message (not Geo++ type 4090 at all)
- **Meaning**: Could be observations, ephemeris, etc., but we don't support standard RTCM
- **Action**: Frame is skipped (unsupported message type)

### 4. ⚠ Unparseable Frames
```
[Frame] #22 | Length: 180 bytes | CRC: PASS | Type: Unparseable
```
- **Cause**: CRC passed but frame structure couldn't be determined
- **Meaning**: Likely corrupted data or truncated message
- **Action**: Frame is skipped

### 5. ✗ CRC Failures
```
[Frame] #23 | Length: 220 bytes | CRC: FAIL | Type: Unknown
```
- **Type**: Shows "Unknown" (no parsing attempted)
- **Reason**: CRC validation failed, frame is corrupted
- **Action**: Frame is completely discarded, not counted in statistics

## Message Types We Cannot Currently Process

### 1. Standard RTCM Messages (Type codes 1-4095, excluding 4090.7)
- **RTCM 1001-1004**: GPS L1 code and phase observations
- **RTCM 1005-1009**: Station reference/antenna coordinates
- **RTCM 1010-1014**: Extended observations
- **RTCM 1019-1020**: GPS/GLONASS ephemeris
- **RTCM 2000+**: Other standard RTCM types
- **Status**: Would appear as `RTCM XXXX (unsupported)`

### 2. Geo++ Type 4090 Non-SSRZ Subtypes
- **Current**: Only subtype 7 (SSRZ) is supported
- **Potential**: Other subtypes (0-6, 8-15) might exist
- **Status**: Would appear as `RTCM 4090.X (non-SSRZ)` where X ≠ 7

### 3. Unknown SSRZ Message Types
- **Supported**: ZM001, ZM002, ZM003, ZM004, ZM005, ZM006, ZM007, ZM008, ZM009, ZM011, ZM012, ZM013
- **Missing**: ZM008 (reserved?), ZM010 (gap in sequence), ZM014+ (future types)
- **Status**: Would appear as `ZM010 (decode error)` if received

## Code Changes

**File**: `do_ssrz_demo.py`

**Key modifications**:
1. Added `frame_type` variable to track frame classification
2. For **valid SSRZ**: `frame_type = msg_type_code` (e.g., "ZM001")
3. For **decode errors**: `frame_type = f"{msg_type_code} (decode error)"`
4. For **non-SSRZ messages**: 
   - Geo++: `frame_type = f"RTCM 4090.{msg_subtype} (non-SSRZ)"`
   - Standard RTCM: `frame_type = f"RTCM {msg_type} (unsupported)"`
   - Unparseable: `frame_type = "Unparseable"`
5. Print frame info with Type field in debug mode for all paths

**Output locations**:
- Line ~499: For successful SSRZ decodes
- Line ~489: For frames with decode errors or wrong message type

## Testing

All syntax validated with `python -m py_compile do_ssrz_demo.py` ✓

When running with `-D` debug flag:
```bash
python src/do_ssrz_demo.py -F test_data/FRA1060i.ssz -D
```

You will now see enhanced frame information for every frame processed.
