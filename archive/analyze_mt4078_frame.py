#!/usr/bin/env python3
"""
MT4078 Manual Decoder - Decode the known frame hex we captured.

Known frame from test:
  Payload hex: 3fb81610433d0467b5000096ead4b004
  
This is the actual binary data we need to decode.
"""

# The frame we captured
frame_hex = "3fb81610433d0467b5000096ead4b004"
payload = bytes.fromhex(frame_hex)

print(f"MT4078 Frame Analysis")
print(f"{'='*70}\n")
print(f"Payload Hex:  {frame_hex}")
print(f"Payload Size: {len(payload)} bytes\n")

# Print binary representation
print("Binary representation (showing first 120 bits):\n")
binary_str = ''.join(f'{b:08b}' for b in payload)
for i in range(0, min(len(binary_str), 120), 8):
    print(f"Bits {i:3d}-{i+7:3d}: {binary_str[i:i+8]}")

print(f"\nBit parsing (RTCM 3.3 Section 10.6):\n")

# Create a bit reader class
class BitReader:
    def __init__(self, binary_str):
        self.binary = binary_str
        self.pos = 0
    
    def read(self, num_bits):
        if self.pos + num_bits > len(self.binary):
            raise ValueError(f"Not enough bits")
        value = int(self.binary[self.pos:self.pos+num_bits], 2)
        self.pos += num_bits
        return value, value
    
    def read_signed(self, num_bits):
        if self.pos + num_bits > len(self.binary):
            raise ValueError(f"Not enough bits")
        binary_value = self.binary[self.pos:self.pos+num_bits]
        value = int(binary_value, 2)
        # Sign extend
        if value >= (1 << (num_bits - 1)):
            value -= (1 << num_bits)
        self.pos += num_bits
        return binary_value, value

reader = BitReader(binary_str)

# Parse fields
msg_type, _ = reader.read(12)
print(f"Message Type (bits 0-11):           {binary_str[0:12]:12s} = {msg_type:4d} ✓ (should be 4078)")

epoch_time, _ = reader.read(20)
print(f"Epoch Time (bits 12-31):            {binary_str[12:32]:20s} = {epoch_time:6d}")

multi_update, _ = reader.read(1)
print(f"Multi-Update (bit 32):              {binary_str[32:33]:1s} = {multi_update}")

iode, _ = reader.read(8)
print(f"IODE (bits 33-40):                  {binary_str[33:41]:8s} = {iode:3d}")

delta_lat_bits, delta_lat = reader.read_signed(15)
print(f"Δ Latitude (bits 41-55, signed):    {delta_lat_bits:15s} = {delta_lat:+7d} → {delta_lat * 90.0/(1<<14):+.6f}°")

delta_lon_bits, delta_lon = reader.read_signed(15)
print(f"Δ Longitude (bits 56-70, signed):   {delta_lon_bits:15s} = {delta_lon:+7d} → {delta_lon * 360.0/(1<<15):+.6f}°")

lat_spacing, _ = reader.read(12)
lat_spacing_deg = (lat_spacing + 1) * 0.01
print(f"Lat Spacing (bits 71-82):           {binary_str[71:83]:12s} = {lat_spacing:4d} → {lat_spacing_deg:.5f}° ({lat_spacing_deg*111.0:.2f} km)")

lon_spacing, _ = reader.read(12)
lon_spacing_deg = (lon_spacing + 1) * 0.01
print(f"Lon Spacing (bits 83-94):           {binary_str[83:95]:12s} = {lon_spacing:4d} → {lon_spacing_deg:.5f}° ({lon_spacing_deg*80.0:.2f} km)")

num_points, _ = reader.read(12)
print(f"Number of Points (bits 95-106):     {binary_str[95:107]:12s} = {num_points:4d}")

print(f"\nGrid Point Mask (bits 107+):")
mask_bits = binary_str[107:107+num_points]
print(f"  {mask_bits}")

active = sum(1 for b in mask_bits if b == '1')
print(f"  Active points: {active} out of {num_points}\n")

# Summary
print(f"{'='*70}")
print(f"Summary of Parameters:\n")
print(f"Grid Origin:       Δ Lat = {delta_lat * 90.0/(1<<14):+.6f}°, Δ Lon = {delta_lon * 360.0/(1<<15):+.6f}°")
print(f"Grid Spacing:      Lat = {lat_spacing_deg:.5f}° ({lat_spacing_deg*111.0:.2f} km), Lon = {lon_spacing_deg:.5f}° ({lon_spacing_deg*80.0:.2f} km)")
print(f"Grid Size:         {num_points} total points ({active} active)")
print(f"IODE:              {iode}")
print(f"Epoch Time:        {epoch_time} seconds")

# Estimate coverage
coverage_height = (num_points // 4 if num_points > 0 else 1) * lat_spacing_deg * 111
coverage_width = 4 * lon_spacing_deg * 80
print(f"\nEstimated Coverage:")
print(f"  Area:    ~{coverage_width:.0f} × {coverage_height:.0f} km")
print(f"  Pattern: ~4 columns × ~{num_points//4} rows")
