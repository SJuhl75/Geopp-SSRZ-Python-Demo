#!/usr/bin/env python3
"""
MT4078 Frame Hex Analysis - Compare the two known frames we captured.
"""

# Two frames we captured in test_mt4078_quick.py
frame1_hex = "3fb81610433d0467b5000096ead4b004"
frame2_hex = "3fb81610420a066978000096ead8d406"

print(f"MT4078 Captured Frame Analysis")
print(f"{'='*70}\n")

for frame_num, hex_str in enumerate([frame1_hex, frame2_hex], 1):
    payload = bytes.fromhex(hex_str)
    print(f"Frame {frame_num}:")
    print(f"  Hex: {hex_str}")
    print(f"  Size: {len(payload)} bytes\n")
    
    # Build binary string
    binary = ''.join(f'{b:08b}' for b in payload)
    
    # Extract message type (bits 0-11)
    msg_bits = binary[0:12]
    msg_type = int(msg_bits, 2)
    print(f"  Bits 0-11 (Msg Type): {msg_bits} = {msg_type}")
    
    if msg_type == 4078:
        # Parse MT4078 structure
        epoch_bits = binary[12:32]
        epoch = int(epoch_bits, 2)
        print(f"  Bits 12-31 (Epoch):   {epoch_bits} = {epoch}")
        
        multi_upd = int(binary[32])
        iode = int(binary[33:41], 2)
        
        # Signed fields
        delta_lat = int(binary[41:56], 2)
        if delta_lat >= (1 << 14):
            delta_lat -= (1 << 15)
        delta_lon = int(binary[56:71], 2)
        if delta_lon >= (1 << 14):
            delta_lon -= (1 << 15)
        
        lat_spacing = int(binary[71:83], 2)
        lon_spacing = int(binary[83:95], 2)
        num_points = int(binary[95:107], 2)
        
        print(f"  IODE:     {iode}")
        print(f"  Δ Lat:    {delta_lat:+7d} raw → {delta_lat * 90.0/(1<<14):+.6f}°")
        print(f"  Δ Lon:    {delta_lon:+7d} raw → {delta_lon * 360.0/(1<<15):+.6f}°")
        
        lat_sp_deg = (lat_spacing + 1) * 0.01
        lon_sp_deg = (lon_spacing + 1) * 0.01
        print(f"  Lat Spacing: {lat_spacing:4d} → {lat_sp_deg:.5f}° ({lat_sp_deg*111:.1f} km)")
        print(f"  Lon Spacing: {lon_spacing:4d} → {lon_sp_deg:.5f}° ({lon_sp_deg*80:.1f} km)")
        print(f"  Points:      {num_points}")
        
        # Grid mask
        mask_bits = binary[107:107+min(num_points, 32)]
        active = sum(1 for b in mask_bits if b == '1')
        print(f"  Mask (first 32): {mask_bits}, active={active}")
    else:
        print(f"  → Message type is {msg_type}, not 4078\n")
    
    print()

print(f"{'='*70}")
print("\nNote: If msg_type shows 1019, the frame extraction or hex data")
print("is different from what we captured in test_mt4078_quick.py.")
print("The quick test showed frame extraction and message type detection working.")
