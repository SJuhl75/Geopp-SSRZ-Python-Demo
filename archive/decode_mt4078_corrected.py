#!/usr/bin/env python3
"""
MT4078 Decoder - CORRECTED MESSAGE TYPE EXTRACTION

The key insight: Frame extraction uses indices [i+3] and [i+4] which are
the first two bytes AFTER the RTCM frame header (0xD3 + length bytes).
"""

# Real captured frame
frame_hex = "d3003d3fb81610433d0467b5000096ead4b004f3b72a5e8f6c82c4f58204b3e1611415a10dbde067b50027f5629311ffe1276e1bd218bcad653efdffaef50200cdc0a6"
frame_bytes = bytearray.fromhex(frame_hex)

print(f"MT4078 Frame Decoder (CORRECTED)")
print(f"{'='*70}\n")

# Find frame in buffer simulation
buffer = frame_bytes
i = 0

if buffer[i] == 0xD3:
    print(f"Frame found at offset {i}")
    
    # Extract length (RTCM format)
    msg_len = ((buffer[i+1] & 0x03) << 8) | buffer[i+2]
    total_len = 6 + msg_len
    
    print(f"  Sync byte: {buffer[i]:02x}")
    print(f"  Length bytes: {buffer[i+1]:02x} {buffer[i+2]:02x} → {msg_len} bytes payload")
    print(f"  Total frame: {total_len} bytes")
    print(f"  Actual length: {len(buffer)}")
    print()
    
    # Extract message type using the CORRECT formula from working diagnostic
    print(f"Message Type Extraction (using frame buffer indices [i+3] and [i+4]):")
    print(f"  buffer[{i}+3] = buffer[{i+3}] = {buffer[i+3]:02x} = {buffer[i+3]:08b}")
    print(f"  buffer[{i}+4] = buffer[{i+4}] = {buffer[i+4]:02x} = {buffer[i+4]:08b}")
    
    msg_word = ((buffer[i+3] & 0x3F) << 6) | ((buffer[i+4] >> 2) & 0x3F)
    msg_type = msg_word & 0xFFF
    
    print(f"  msg_word = ((0x{buffer[i+3]:02x} & 0x3F) << 6) | ((0x{buffer[i+4]:02x} >> 2) & 0x3F)")
    print(f"           = ((0x{buffer[i+3]&0x3F:02x}) << 6) | (0x{(buffer[i+4]>>2)&0x3F:02x})")
    print(f"           = {msg_word:012b}")
    print(f"  msg_type = {msg_word:012b} & 0xFFF = {msg_type}\n")
    
    if msg_type == 4078:
        print(f"✓ SUCCESS: MT4078 Grid Point Configuration!\n")
        
        # Now extract parameters from payload
        payload = frame_bytes[3:-3]  # Skip sync (3) and CRC (3)
        
        # Build binary string of payload
        binary = ''.join(f'{b:08b}' for b in payload)
        
        print(f"Parameter Decoding:")
        print(f"  Payload size: {len(payload)} bytes = {len(binary)} bits")
        print(f"  Payload hex (first 32 bytes): {payload[:32].hex()}\n")
        
        # Parse MT4078 structure (RTCM 3.3 Section 10.6)
        epoch = int(binary[12:32], 2)
        multi_upd = int(binary[32], 2)
        iode = int(binary[33:41], 2)
        
        # Signed fields
        delta_lat_bits = binary[41:56]
        delta_lat = int(delta_lat_bits, 2)
        if delta_lat >= (1 << 14):
            delta_lat -= (1 << 15)
        
        delta_lon_bits = binary[56:71]
        delta_lon = int(delta_lon_bits, 2)
        if delta_lon >= (1 << 14):
            delta_lon -= (1 << 15)
        
        lat_sp = int(binary[71:83], 2)
        lon_sp = int(binary[83:95], 2)
        num_pts = int(binary[95:107], 2)
        
        print(f"  IODE:                {iode}")
        print(f"  Epoch Time:          {epoch} seconds")
        print(f"  Multi-Update:        {multi_upd}")
        print(f"  Δ Latitude:          {delta_lat:+7d} raw → {delta_lat * 90.0/(1<<14):+.6f}°")
        print(f"  Δ Longitude:         {delta_lon:+7d} raw → {delta_lon * 360.0/(1<<15):+.6f}°")
        print(f"  Lat Spacing:         {lat_sp:4d} raw → {(lat_sp+1)*0.01:.5f}° ({(lat_sp+1)*0.01*111:.1f} km)")
        print(f"  Lon Spacing:         {lon_sp:4d} raw → {(lon_sp+1)*0.01:.5f}° ({(lon_sp+1)*0.01*80:.1f} km)")
        print(f"  Number of Points:    {num_pts}\n")
        
        # Grid point mask
        if num_pts <= 256:
            mask_bits = binary[107:107+num_pts]
            active = sum(1 for b in mask_bits if b == '1')
            print(f"  Grid Point Mask ({num_pts} bits):")
            # Show in groups of 32
            for j in range(0, len(mask_bits), 32):
                segment = mask_bits[j:j+32]
                print(f"    Bits {j:3d}-{j+len(segment)-1:3d}: {segment}")
            print(f"    Active: {active}/{num_pts}")
        else:
            print(f"  Grid has {num_pts} points (too many to display)")
        
        # Summary
        print(f"\n{'='*70}")
        print(f"Summary:")
        print(f"  Grid covers approximately:")
        grid_width = 4 * (lon_sp+1)*0.01 * 80  # Approximate
        grid_height = (num_pts//4) * (lat_sp+1)*0.01 * 111 if num_pts > 0 else 0
        print(f"    Width:  ~{grid_width:.0f} km")
        print(f"    Height: ~{grid_height:.0f} km")
        print(f"  Update rate: Expected 0.1-0.2 Hz (one every 5-10 seconds)")
        print(f"  Coordinate origin: ~{delta_lat * 90.0/(1<<14):+.2f}°, {delta_lon * 360.0/(1<<15):+.2f}°")
        
    else:
        print(f"⚠️  Message type came out as {msg_type}, not 4078")
        print(f"Possible issue with the extraction formula or frame data")
