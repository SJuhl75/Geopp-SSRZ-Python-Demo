#!/usr/bin/env python3
"""
Test RTCM3 MT1019 decoding using RTKLIB-compatible bit extraction.

This script:
1. Captures RTCM3 frames from the ZSS-EPH-DE NTRIP stream
2. Decodes GPS MT1019 using bit positions that match RTKLIB's decode_type1019()
3. Compares with VRS's current decoding to identify differences

Usage:
  python3 test_rtcm3_rtklib_compat.py <frame_hex> [<frame_hex> ...]
  
IMPORTANT: frame_hex must be the ENTIRE RTCM3 frame from preamble (0xD3) through CRC!
Example:
  python3 test_rtcm3_rtklib_compat.py D3003D3FB056423F3C... D3003D3FB056407E...
"""

import struct
import sys
import math

# RTKLIB constants
P2_5  = 1.0/32.0
P2_19 = 1.0/(1<<19)
P2_29 = 1.0/(1<<29)
P2_31 = 1.0/(1<<31)
P2_33 = 1.0/(1<<33)
P2_43 = 1.0/(1<<43)
P2_55 = 1.0/(1<<55)
SC2RAD = math.pi/180.0 / 3600.0

def getbitu(buff, pos, len_):
    """Extract unsigned bits (RTKLIB style)"""
    mask = (1 << len_) - 1
    result = 0
    for i in range(len_):
        byte_idx = (pos + i) // 8
        bit_idx = 7 - ((pos + i) % 8)
        if byte_idx < len(buff):
            bit = (buff[byte_idx] >> bit_idx) & 1
            result = (result << 1) | bit
    return result

def getbits(buff, pos, len_):
    """Extract signed bits (RTKLIB style)"""
    result = getbitu(buff, pos, len_)
    if result & (1 << (len_ - 1)):
        result -= (1 << len_)
    return result

def decode_type1019_rtklib_style(rtcm_buff):
    """Decode GPS MT1019 ephemeris using RTKLIB's algorithm.
    
    CRITICAL: rtcm_buff must be the ENTIRE RTCM3 frame including:
    - 1 byte preamble (0xD3)
    - 2 bytes header (reserved 2b + length 14b = total 16 bits)
    - N bytes payload (INCLUDING 12-bit message type)
    - 3 bytes CRC
    
    Bit layout:
      0-7: Preamble (0xD3)
      8-23: Header (16 bits)
      24-35: Message Type (12 bits) - at start of payload section
      36+: Payload fields (sat_id, week, sva, etc.)
    
    RTKLIB starts reading at i=24+12=36, which points to the first field AFTER message type
    """
    
    i = 24 + 12  # Start position in bits (points to sat_id field)
    
    result = {}
    
    # Extract fields exactly as RTKLIB does
    # All bit positions are relative to start of ENTIRE frame (preamble at bit 0)
    result['prn']  = getbitu(rtcm_buff, i, 6);              i += 6
    result['week'] = getbitu(rtcm_buff, i, 10);             i += 10
    result['sva']  = getbitu(rtcm_buff, i, 4);              i += 4
    result['code'] = getbitu(rtcm_buff, i, 2);              i += 2
    result['idot'] = getbits(rtcm_buff, i, 14) * P2_43 * SC2RAD; i += 14
    result['iode'] = getbitu(rtcm_buff, i, 8);              i += 8
    result['toc']  = getbitu(rtcm_buff, i, 16) * 16.0;      i += 16
    result['f2']   = getbits(rtcm_buff, i, 8) * P2_55;       i += 8
    result['f1']   = getbits(rtcm_buff, i, 16) * P2_43;      i += 16
    result['f0']   = getbits(rtcm_buff, i, 22) * P2_31;      i += 22
    result['iodc'] = getbitu(rtcm_buff, i, 10);             i += 10
    result['crs']  = getbits(rtcm_buff, i, 16) * P2_5;      i += 16
    result['deln'] = getbits(rtcm_buff, i, 16) * P2_43 * SC2RAD; i += 16
    result['M0']   = getbits(rtcm_buff, i, 32) * P2_31 * SC2RAD; i += 32
    result['cuc']  = getbits(rtcm_buff, i, 16) * P2_29;     i += 16
    result['e']    = getbitu(rtcm_buff, i, 32) * P2_33;     i += 32
    result['cus']  = getbits(rtcm_buff, i, 16) * P2_29;     i += 16
    result['sqrtA']= getbitu(rtcm_buff, i, 32) * P2_19;     i += 32
    result['toes'] = getbitu(rtcm_buff, i, 16) * 16.0;      i += 16
    result['cic']  = getbits(rtcm_buff, i, 16) * P2_29;     i += 16
    result['OMG0'] = getbits(rtcm_buff, i, 32) * P2_31 * SC2RAD; i += 32
    result['cis']  = getbits(rtcm_buff, i, 16) * P2_29;     i += 16
    result['i0']   = getbits(rtcm_buff, i, 32) * P2_31 * SC2RAD; i += 32
    result['crc']  = getbits(rtcm_buff, i, 16) * P2_5;      i += 16
    result['omg']  = getbits(rtcm_buff, i, 32) * P2_31 * SC2RAD; i += 32
    result['OMGd'] = getbits(rtcm_buff, i, 24) * P2_43 * SC2RAD; i += 24
    result['tgd']  = getbits(rtcm_buff, i, 8) * P2_31;      i += 8
    result['svh']  = getbitu(rtcm_buff, i, 6);              i += 6
    result['flag'] = getbitu(rtcm_buff, i, 1);              i += 1
    result['fit']  = 6 if getbitu(rtcm_buff, i, 1) else 4;  i += 1
    
    return result

def test_frame(frame_hex):
    """Test decoding a single RTCM3 frame"""
    try:
        frame = bytes.fromhex(frame_hex)
        
        # Verify it's a valid RTCM3 frame
        if len(frame) < 6:
            print(f"[RTKLIB-DECODE-ERROR] Frame too short ({len(frame)} bytes)", file=sys.stderr)
            return None
        
        if frame[0] != 0xD3:
            print(f"[RTKLIB-DECODE-ERROR] Invalid preamble: 0x{frame[0]:02X} (expected 0xD3)", file=sys.stderr)
            return None
        
        # Extract message type from frame (bits 24-35 of full frame)
        msg_type_bits = ((frame[3] & 0xFF) << 4) | ((frame[4] >> 4) & 0x0F)
        
        result = decode_type1019_rtklib_style(frame)
        
        print(f"[RTKLIB-DECODE] Sat{result['prn']:2d}: i0={result['i0']:.10f} rad ({result['i0']*180/math.pi:.2f}°) sqrtA={result['sqrtA']:.4f} e={result['e']:.10f}")
        print(f"                 iode={result['iode']:3d} week={result['week']:4d} toc={result['toc']:8.0f}s toes={result['toes']:8.0f}s", file=sys.stderr)
        return result
    except Exception as e:
        print(f"[RTKLIB-DECODE-ERROR] {e}", file=sys.stderr)
        import traceback
        traceback.print_exc(file=sys.stderr)
        return None

def main():
    print("RTCM3 MT1019 Decoding Test (RTKLIB-compatible)")
    print("=" * 70)
    print()
    print("This decoder uses RTKLIB's bit extraction logic (getbitu/getbits)")
    print("with ENTIRE RTCM3 frames (preamble through CRC) to verify correct decoding.")
    print()
    
    if len(sys.argv) > 1:
        print(f"[INFO] Testing {len(sys.argv)-1} frame(s)...")
        print()
        for frame_hex in sys.argv[1:]:
            test_frame(frame_hex)
        print()
        print("[INFO] RTKLIB decoding complete. Compare with VRS output to identify differences.")
    else:
        print("[INFO] Ready to decode RTCM3 frames.")
        print("[INFO] Pass frame hex strings as arguments:")
        print("       python3 test_rtcm3_rtklib_compat.py D3003D3FB056423F... [D3003D3FB056407E... ...]")
        print()
        print("[IMPORTANT] Frame hex strings must include ENTIRE RTCM3 frame:")
        print("   - 1 byte preamble (0xD3)")
        print("   - 2 bytes header (length + reserved)")
        print("   - N bytes payload (with message type)")
        print("   - 3 bytes CRC")

if __name__ == '__main__':
    main()


