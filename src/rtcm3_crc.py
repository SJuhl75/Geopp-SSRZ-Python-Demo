#!/usr/bin/env python3
"""
RTCM3 CRC-24 Validation Module

RTCM3 frames use a 24-bit CRC (Cyclic Redundancy Check) to detect data corruption.
The CRC polynomial is: x^24 + x^23 + x^18 + x^17 + x^14 + x^13 + x^11 + x^10 + x^7 + x^6 + x^5 + x^4 + x^3 + x + 1
Represented as: 0x864CFB

This module provides CRC validation for RTCM3 messages to detect corrupted ephemeris data.
"""

class RTCM3CRC:
    """RTCM3 CRC-24 validation"""
    
    # CRC-24 polynomial for RTCM3
    CRC24_POLY = 0x1864CFB
    
    @staticmethod
    def compute_crc24(data):
        """
        Compute RTCM3 CRC-24 for given byte data.
        
        Args:
            data: bytes object
            
        Returns:
            24-bit CRC value (0-16777215)
        """
        crc = 0
        for byte in data:
            crc ^= (byte << 16)
            for _ in range(8):
                crc <<= 1
                if crc & 0x1000000:
                    crc ^= RTCM3CRC.CRC24_POLY
            crc &= 0xFFFFFF  # Keep only 24 bits
        return crc
    
    @staticmethod
    def validate_frame(frame_data):
        """
        Validate RTCM3 frame CRC.
        
        RTCM3 frame structure:
        - Byte 0: Preamble (0xD3)
        - Bytes 1-2: Length (10 bits, 3 reserved bits)
        - Bytes 3 to (3+length-1): Payload
        - Bytes (3+length) to (3+length+2): CRC-24 (24 bits, 8 padding bits)
        
        Args:
            frame_data: Complete RTCM3 frame including CRC
            
        Returns:
            (is_valid, extracted_crc, computed_crc)
        """
        if len(frame_data) < 6:
            return False, None, None
        
        # Check preamble
        if frame_data[0] != 0xD3:
            return False, None, None
        
        # Extract length
        length_bits = ((frame_data[1] & 0x03) << 8) | frame_data[2]
        
        # Validate frame size
        frame_size = 3 + length_bits + 3  # header + payload + CRC
        if len(frame_data) < frame_size:
            return False, None, None
        
        # Extract CRC from last 3 bytes (padding + 24-bit CRC)
        crc_bytes = frame_data[3 + length_bits:3 + length_bits + 3]
        if len(crc_bytes) < 3:
            return False, None, None
        
        # CRC is 24 bits, transmitted in 3 bytes
        # First byte has 8 padding bits (should be 0), followed by 24 CRC bits
        extracted_crc = ((crc_bytes[0] & 0xFF) << 16) | (crc_bytes[1] << 8) | crc_bytes[2]
        extracted_crc &= 0xFFFFFF  # Keep only 24 bits
        
        # Compute CRC over frame data (all except the CRC bytes themselves)
        frame_without_crc = frame_data[:3 + length_bits]
        computed_crc = RTCM3CRC.compute_crc24(frame_without_crc)
        
        is_valid = (extracted_crc == computed_crc)
        
        return is_valid, extracted_crc, computed_crc


if __name__ == "__main__":
    # Test with a valid RTCM3 frame
    # This is a minimal test - real frames would be much longer
    print("RTCM3 CRC Validation Module")
    print("Test: CRC-24 computation")
    
    # Test data (simple 10-byte message)
    test_data = bytes([0xD3, 0x00, 0x0A, 0x10, 0x20, 0x30, 0x40, 0x50, 0x60, 0x70, 0x80, 0x00, 0x00, 0x00])
    # [0xD3] [0x00 0x0A] [payload...] [CRC-24]
    
    crc = RTCM3CRC.compute_crc24(test_data[:12])  # Exclude CRC bytes
    print(f"Test CRC: 0x{crc:06X}")
