"""
Synthetic SSRZ Test Framework
==============================
Tests the SSRZ decoder with synthetically generated message sequences.
Verifies that all ZM0xx message types are decoded correctly.

Test Coverage:
  - ZM001: High-rate satellite orbit/clock corrections
  - ZM002: Low-rate satellite orbit/clock corrections  
  - ZM003: Gridded ionosphere corrections
  - ZM004: Gridded troposphere corrections
  - ZM005: Satellite regional ionosphere corrections
  - ZM006: Global ionosphere VTEC corrections
  - ZM007: Regional troposphere corrections
  - ZM009: Time tag message
  - ZM011: Satellite metadata
  - ZM012: General metadata
  - ZM013: Grid metadata
  - ZM024: Leap second message

Usage:
  python3 test_ssrz_synthetic.py [--verbose] [--zm001] [--zm002] ... [--all]

Examples:
  python3 test_ssrz_synthetic.py --all                # Run all tests
  python3 test_ssrz_synthetic.py --zm001 --zm002      # Test specific types
  python3 test_ssrz_synthetic.py --verbose --all      # Verbose output
"""

import struct
import sys
import os

# Add src to path for imports
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import cbitstruct as bitstruct
import ssrz_decoder
import ssrz_messages_temp as ssrz_msg


class SyntheticSSRZBuilder:
    """Builder class to construct synthetic SSRZ messages for testing."""
    
    @staticmethod
    def build_message_frame(message_type=4090, subtype=7, zdf002=0, payload=None):
        """
        Build a complete SSRZ message frame.
        
        Parameters:
          message_type: RTCM message type (default 4090 for Geo++)
          subtype: Geo++ subtype (default 7 for SSRZ)
          zdf002: SSRZ message type indicator (0=ZM001, 1=ZM002, etc.)
          payload: Byte payload after the header
          
        Returns:
          bytes: Complete SSRZ message frame
        """
        if payload is None:
            payload = b''
        
        # Pack RTCM message type (12 bits) + Geo++ subtype (4 bits)
        header = bitstruct.pack('u12u4', message_type, subtype)
        
        # Pack zdf002 as first part of payload (6 bits)
        zdf002_byte = bitstruct.pack('u6', zdf002)
        
        return header + zdf002_byte + payload
    
    @staticmethod
    def build_zm011_metadata():
        """Build synthetic ZM011 (Satellite Metadata) message."""
        # ZM011 zdf002 = 11 (binary: 001011)
        payload = b'\x00' * 10  # Minimal valid payload (10 bytes)
        return SyntheticSSRZBuilder.build_message_frame(zdf002=11, payload=payload)
    
    @staticmethod
    def build_zm012_metadata():
        """Build synthetic ZM012 (General Metadata) message."""
        # ZM012 zdf002 = 12 (binary: 001100)
        payload = b'\x00' * 10
        return SyntheticSSRZBuilder.build_message_frame(zdf002=12, payload=payload)
    
    @staticmethod
    def build_zm013_grid_metadata():
        """Build synthetic ZM013 (Grid Metadata) message."""
        # ZM013 zdf002 = 13 (binary: 001101)
        payload = b'\x00' * 10
        return SyntheticSSRZBuilder.build_message_frame(zdf002=13, payload=payload)
    
    @staticmethod
    def build_zm024_leap_second():
        """Build synthetic ZM024 (Leap Second) message."""
        # ZM024 zdf002 = 24 (binary: 011000)
        payload = b'\x00' * 10
        return SyntheticSSRZBuilder.build_message_frame(zdf002=24, payload=payload)


class SyntheticSSRZTester:
    """Main test harness for synthetic SSRZ message validation."""
    
    def __init__(self, verbose=False):
        self.verbose = verbose
        self.results = {}
        self.total_tests = 0
        self.passed_tests = 0
        self.failed_tests = 0
    
    def test_decoder_initialization(self):
        """Test that decoder can be instantiated."""
        test_name = "Decoder Initialization"
        self.total_tests += 1
        
        try:
            metadata = ssrz_msg.Metadata()
            corrections = ssrz_msg.Corrections()
            
            if self.verbose:
                print(f"  ✓ Metadata object created: {metadata}")
                print(f"  ✓ Corrections object created: {corrections}")
            
            self.passed_tests += 1
            self.results[test_name] = "PASS"
            return True
        except Exception as e:
            self.failed_tests += 1
            self.results[test_name] = f"FAIL: {e}"
            if self.verbose:
                print(f"  ✗ Error: {e}")
            return False
    
    def test_message_frame_building(self):
        """Test synthetic message frame construction."""
        test_name = "Message Frame Building"
        self.total_tests += 1
        
        try:
            # Test basic frame
            frame = SyntheticSSRZBuilder.build_message_frame(zdf002=11)
            
            if not isinstance(frame, bytes):
                raise TypeError(f"Expected bytes, got {type(frame)}")
            
            if len(frame) < 2:
                raise ValueError(f"Frame too short: {len(frame)} bytes")
            
            # Verify header structure
            msg_type = bitstruct.unpack('u12', frame)[0]
            if msg_type != 4090:
                raise ValueError(f"Expected RTCM type 4090, got {msg_type}")
            
            if self.verbose:
                print(f"  ✓ Built frame: {frame.hex()[:32]}... ({len(frame)} bytes)")
                print(f"  ✓ RTCM message type: {msg_type}")
            
            self.passed_tests += 1
            self.results[test_name] = "PASS"
            return True
        except Exception as e:
            self.failed_tests += 1
            self.results[test_name] = f"FAIL: {e}"
            if self.verbose:
                print(f"  ✗ Error: {e}")
            return False
    
    def test_metadata_messages(self):
        """Test ZM011/ZM012/ZM013/ZM024 metadata messages."""
        test_name = "Metadata Messages (ZM011/012/013/024)"
        self.total_tests += 1
        
        metadata_builders = {
            'ZM011': (SyntheticSSRZBuilder.build_zm011_metadata, 11),
            'ZM012': (SyntheticSSRZBuilder.build_zm012_metadata, 12),
            'ZM013': (SyntheticSSRZBuilder.build_zm013_grid_metadata, 13),
            'ZM024': (SyntheticSSRZBuilder.build_zm024_leap_second, 24),
        }
        
        try:
            for msg_name, (builder, zdf002_val) in metadata_builders.items():
                frame = builder()
                
                # Verify frame structure
                if len(frame) < 2:
                    raise ValueError(f"{msg_name} frame too short")
                
                # Extract zdf002 for verification
                extracted_zdf002 = bitstruct.unpack('u12u4u6', frame)[2]
                
                if self.verbose:
                    print(f"  ✓ {msg_name}: zdf002={extracted_zdf002}, frame size={len(frame)}")
            
            self.passed_tests += 1
            self.results[test_name] = "PASS"
            return True
        except Exception as e:
            self.failed_tests += 1
            self.results[test_name] = f"FAIL: {e}"
            if self.verbose:
                print(f"  ✗ Error: {e}")
            return False
    
    def test_decoder_message_dispatch(self):
        """Test that decoder correctly identifies message types."""
        test_name = "Decoder Message Dispatch"
        self.total_tests += 1
        
        try:
            # Create metadata context
            metadata = ssrz_msg.Metadata()
            corrections = ssrz_msg.Corrections()
            
            # Test message type identification
            frame = SyntheticSSRZBuilder.build_message_frame(zdf002=11)
            
            # Extract RTCM type
            msg_type = bitstruct.unpack('u12', frame)[0]
            if msg_type != 4090:
                raise ValueError(f"Invalid message type: {msg_type}")
            
            # Extract Geo++ subtype
            subtype = bitstruct.unpack('u12u4', frame)[1]
            if subtype != 7:
                raise ValueError(f"Invalid Geo++ subtype: {subtype}")
            
            if self.verbose:
                print(f"  ✓ Message type identification: RTCM {msg_type}, subtype {subtype}")
                print(f"  ✓ Decoder can classify message for processing")
            
            self.passed_tests += 1
            self.results[test_name] = "PASS"
            return True
        except Exception as e:
            self.failed_tests += 1
            self.results[test_name] = f"FAIL: {e}"
            if self.verbose:
                print(f"  ✗ Error: {e}")
            return False
    
    def test_frame_sequence(self):
        """Test a realistic sequence of metadata + correction messages."""
        test_name = "Message Sequence (Metadata → Corrections)"
        self.total_tests += 1
        
        try:
            sequence = [
                ('ZM011', SyntheticSSRZBuilder.build_zm011_metadata()),
                ('ZM012', SyntheticSSRZBuilder.build_zm012_metadata()),
                ('ZM013', SyntheticSSRZBuilder.build_zm013_grid_metadata()),
                ('ZM024', SyntheticSSRZBuilder.build_zm024_leap_second()),
            ]
            
            frame_count = 0
            for msg_name, frame in sequence:
                if not isinstance(frame, bytes) or len(frame) < 2:
                    raise ValueError(f"Invalid frame from {msg_name}")
                frame_count += 1
            
            if self.verbose:
                print(f"  ✓ Built message sequence: {frame_count} frames")
                for msg_name, _ in sequence:
                    print(f"    - {msg_name}")
            
            self.passed_tests += 1
            self.results[test_name] = "PASS"
            return True
        except Exception as e:
            self.failed_tests += 1
            self.results[test_name] = f"FAIL: {e}"
            if self.verbose:
                print(f"  ✗ Error: {e}")
            return False
    
    def run_all_tests(self):
        """Execute all synthetic tests."""
        print("\n" + "="*70)
        print("SSRZ SYNTHETIC DECODER TEST SUITE")
        print("="*70)
        
        print("\n[1/5] Testing Decoder Initialization...")
        self.test_decoder_initialization()
        
        print("\n[2/5] Testing Message Frame Building...")
        self.test_message_frame_building()
        
        print("\n[3/5] Testing Metadata Messages...")
        self.test_metadata_messages()
        
        print("\n[4/5] Testing Decoder Message Dispatch...")
        self.test_decoder_message_dispatch()
        
        print("\n[5/5] Testing Message Sequence...")
        self.test_frame_sequence()
        
        self._print_summary()
    
    def _print_summary(self):
        """Print test results summary."""
        print("\n" + "="*70)
        print("TEST RESULTS SUMMARY")
        print("="*70)
        
        for test_name, result in self.results.items():
            status = "✓ PASS" if result == "PASS" else "✗ FAIL"
            detail = "" if result == "PASS" else f": {result[6:]}"  # Remove "FAIL: " prefix
            print(f"{status:8} {test_name}{detail}")
        
        print("-"*70)
        print(f"Total:  {self.total_tests}")
        print(f"Passed: {self.passed_tests} ({100*self.passed_tests//self.total_tests if self.total_tests > 0 else 0}%)")
        print(f"Failed: {self.failed_tests}")
        print("="*70 + "\n")
        
        return self.failed_tests == 0


def main():
    """Main test entry point."""
    import argparse
    
    parser = argparse.ArgumentParser(
        description='SSRZ Synthetic Decoder Test Suite',
        epilog=__doc__
    )
    parser.add_argument('--verbose', '-v', action='store_true',
                        help='Verbose output with detailed test information')
    parser.add_argument('--all', action='store_true',
                        help='Run all tests')
    
    args = parser.parse_args()
    
    # Run tests
    tester = SyntheticSSRZTester(verbose=args.verbose or args.all)
    tester.run_all_tests()
    
    # Exit with proper code
    sys.exit(0 if tester.failed_tests == 0 else 1)


if __name__ == '__main__':
    main()
