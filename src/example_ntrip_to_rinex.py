#!/usr/bin/env python3
"""
Quick-start example: Stream Geo++ SAPOS ephemeris and create RINEX file

This example demonstrates the simplest way to:
1. Connect to a public NTRIP ephemeris service (Geo++ SAPOS)
2. Stream real-time ephemeris data
3. Save it to a standard RINEX navigation file

No authentication required - freely available service!
"""

import sys
import os
import time
import argparse
from pathlib import Path


def run_example():
    """Run the example with default Geo++ SAPOS service."""
    
    print("""
    ╔═══════════════════════════════════════════════════════════════════╗
    ║  NTRIP Ephemeris to RINEX Navigation File Converter               ║
    ║  Example: Geo++ SAPOS Real-Time Ephemeris Service                 ║
    ╚═══════════════════════════════════════════════════════════════════╝
    """)
    
    print("ℹ  This example connects to Geo++ SAPOS NTRIP caster (free, no auth required)")
    print("ℹ  Service: caster.gepos.sapos.de:2101")
    print("ℹ  Mountpoint: ZSS-EPH-DE (Combined ephemeris from multiple systems)\n")
    
    # Check if the advanced script exists
    script_path = Path(__file__).parent / 'ntrip_to_rinex_nav_advanced.py'
    
    if not script_path.exists():
        print(f"❌ Error: {script_path} not found")
        print("   Make sure you're running from the src/ directory")
        return False
    
    # Check dependencies
    try:
        import crcmod
    except ImportError:
        print("⚠️  Missing dependency: crcmod")
        print("   Install with: pip install crcmod")
        return False
    
    # Prepare output directory
    output_dir = Path(__file__).parent.parent / 'test_data'
    output_dir.mkdir(parents=True, exist_ok=True)
    output_file = output_dir / 'fresh_ephemeris.rnx'
    
    print(f"📁 Output directory: {output_dir}")
    print(f"📄 Output file: {output_file}\n")
    
    # Build command
    cmd = [
        sys.executable, str(script_path),
        '--host', 'caster.gepos.sapos.de',
        '--port', '2101',
        '--mountpoint', 'ZSS-EPH-DE',
        '--duration', '300',  # 5 minutes
        '--output', str(output_file)
    ]
    
    print("▶️  Starting ephemeris stream (5 minute duration)...\n")
    print("   Press Ctrl+C to stop early\n")
    
    import subprocess
    try:
        result = subprocess.run(cmd, check=False)
        
        if result.returncode == 0:
            print(f"\n✅ Success!")
            print(f"📄 RINEX file created: {output_file}")
            
            # Show file info
            if output_file.exists():
                size_mb = output_file.stat().st_size / (1024 * 1024)
                print(f"📊 File size: {size_mb:.2f} MB")
                
                # Count records (roughly)
                with open(output_file, 'r') as f:
                    lines = f.readlines()
                    header_end = 0
                    for i, line in enumerate(lines):
                        if 'END OF HEADER' in line:
                            header_end = i
                            break
                    
                    data_lines = len(lines) - header_end - 1
                    # Rough estimate: ~8 lines per ephemeris record
                    approx_records = data_lines // 8
                    print(f"📊 Approximate records: {approx_records}")
            
            # Show next steps
            print("\n✨ Next steps:")
            print(f"   1. Use this file with SSRZ demo:")
            print(f"      python do_ssrz_demo.py --nav_file {output_file}")
            print(f"   2. View the file:")
            print(f"      head -50 {output_file}")
            print(f"   3. Convert to another format or analyze with:")
            print(f"      gpstools (https://github.com/jzserna/gpstools)")
            print(f"      teqc (https://www.unavco.org/software/data-processing/teqc/)")
            
            return True
        else:
            print(f"\n❌ Script failed with return code {result.returncode}")
            return False
            
    except KeyboardInterrupt:
        print("\n⏸  Interrupted by user")
        if output_file.exists():
            size_mb = output_file.stat().st_size / (1024 * 1024)
            print(f"📄 Partial file saved: {output_file} ({size_mb:.2f} MB)")
        return True
        
    except Exception as e:
        print(f"❌ Error: {e}")
        return False


def run_custom(host, port, mountpoint, duration, output):
    """Run with custom parameters."""
    
    script_path = Path(__file__).parent / 'ntrip_to_rinex_nav_advanced.py'
    
    if not script_path.exists():
        print(f"❌ Error: {script_path} not found")
        return False
    
    # Create output directory if needed
    output_path = Path(output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    
    print(f"Streaming from {host}:{port}/{mountpoint}")
    print(f"Duration: {duration} seconds" if duration else "Duration: continuous")
    print(f"Output: {output}\n")
    
    cmd = [
        sys.executable, str(script_path),
        '--host', host,
        '--port', str(port),
        '--mountpoint', mountpoint,
        '--output', output
    ]
    
    if duration:
        cmd.extend(['--duration', str(duration)])
    
    import subprocess
    try:
        subprocess.run(cmd, check=True)
        return True
    except subprocess.CalledProcessError:
        return False
    except KeyboardInterrupt:
        print("\nInterrupted")
        return True


def main():
    """Main entry point."""
    
    parser = argparse.ArgumentParser(
        description='Quick-start example for NTRIP to RINEX conversion',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Stream 5 minutes from Geo++ SAPOS (default)
  %(prog)s
  
  # Stream 1 hour from custom caster
  %(prog)s --host ntrip.bkg.bund.de --port 80 \\
           --mountpoint RTCM3EPH_U --duration 3600 \\
           --output bkg_eph.rnx
  
  # Stream continuously until Ctrl+C
  %(prog)s --duration 0
        """
    )
    
    parser.add_argument('--host', default='caster.gepos.sapos.de',
                       help='NTRIP caster hostname')
    parser.add_argument('--port', type=int, default=2101,
                       help='NTRIP caster port')
    parser.add_argument('--mountpoint', default='ZSS-EPH-DE',
                       help='NTRIP mountpoint')
    parser.add_argument('--duration', type=int, default=300,
                       help='Duration in seconds (0=continuous, default=300=5min)')
    parser.add_argument('--output', '-o', default=None,
                       help='Output RINEX file path')
    
    args = parser.parse_args()
    
    # Determine if using defaults or custom
    is_default = (
        args.host == 'caster.gepos.sapos.de' and
        args.port == 2101 and
        args.mountpoint == 'ZSS-EPH-DE' and
        args.duration == 300 and
        args.output is None
    )
    
    if is_default:
        success = run_example()
    else:
        if args.output is None:
            args.output = f"{args.mountpoint}.rnx"
        
        duration = None if args.duration == 0 else args.duration
        success = run_custom(args.host, args.port, args.mountpoint,
                            duration, args.output)
    
    sys.exit(0 if success else 1)


if __name__ == '__main__':
    main()
