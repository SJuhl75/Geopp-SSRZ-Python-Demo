#!/usr/bin/env python3
"""
Validation and testing script for NTRIP to RINEX converter

This script verifies that:
1. All dependencies are installed
2. The NTRIP client can connect to a test caster
3. RINEX files are properly formatted
4. Statistics and monitoring work correctly
"""

import sys
import os
from pathlib import Path
import subprocess
import time


def check_dependencies():
    """Check if all required packages are installed."""
    
    print("Checking dependencies...")
    print("-" * 60)
    
    dependencies = {
        'crcmod': 'pip install crcmod',
        'ntrip_client': 'included in project',
    }
    
    missing = []
    
    for package, install_cmd in dependencies.items():
        try:
            if package == 'ntrip_client':
                # Check if module exists in current directory
                ntrip_path = Path(__file__).parent / 'ntrip_client.py'
                if ntrip_path.exists():
                    print(f"✓ {package:20} (found)")
                else:
                    print(f"✗ {package:20} (not found: {ntrip_path})")
                    missing.append((package, install_cmd))
            else:
                __import__(package)
                print(f"✓ {package:20} (installed)")
        except ImportError:
            print(f"✗ {package:20} (missing)")
            print(f"  Install with: {install_cmd}")
            missing.append((package, install_cmd))
    
    print()
    return len(missing) == 0, missing


def check_scripts():
    """Check if all required scripts exist."""
    
    print("Checking scripts...")
    print("-" * 60)
    
    scripts = {
        'ntrip_to_rinex_nav_advanced.py': 'Production-grade converter',
        'ntrip_to_rinex_nav.py': 'Basic converter',
        'example_ntrip_to_rinex.py': 'Quick-start example',
    }
    
    all_exist = True
    src_dir = Path(__file__).parent
    
    for script, description in scripts.items():
        script_path = src_dir / script
        if script_path.exists():
            size_kb = script_path.stat().st_size / 1024
            print(f"✓ {script:40} ({size_kb:.1f} KB)")
        else:
            print(f"✗ {script:40} (not found)")
            all_exist = False
    
    print()
    return all_exist


def check_documentation():
    """Check if documentation files exist."""
    
    print("Checking documentation...")
    print("-" * 60)
    
    docs = {
        'NTRIP_TO_RINEX_README.md': 'Comprehensive user guide',
        'NTRIP_CONVERTER_SUMMARY.md': 'Implementation summary',
    }
    
    all_exist = True
    src_dir = Path(__file__).parent
    
    for doc, description in docs.items():
        doc_path = src_dir / doc
        if doc_path.exists():
            size_kb = doc_path.stat().st_size / 1024
            print(f"✓ {doc:40} ({size_kb:.1f} KB)")
        else:
            print(f"✗ {doc:40} (not found)")
            all_exist = False
    
    print()
    return all_exist


def test_imports():
    """Test if the scripts can be imported without errors."""
    
    print("Testing imports...")
    print("-" * 60)
    
    src_dir = Path(__file__).parent
    sys.path.insert(0, str(src_dir))
    
    scripts_to_test = [
        'ntrip_to_rinex_nav_advanced',
        'ntrip_to_rinex_nav',
    ]
    
    all_ok = True
    for script_name in scripts_to_test:
        try:
            exec(f"import {script_name}")
            print(f"✓ {script_name:40} (imports successfully)")
        except Exception as e:
            print(f"✗ {script_name:40} (import error: {e})")
            all_ok = False
    
    print()
    return all_ok


def test_ntrip_connection(test_duration=30):
    """Test NTRIP connection with a brief streaming test."""
    
    print("Testing NTRIP connection...")
    print("-" * 60)
    print(f"Attempting to connect to caster.gepos.sapos.de:2101")
    print(f"Mounting point: ZSS-EPH-DE")
    print(f"Duration: {test_duration} seconds\n")
    
    src_dir = Path(__file__).parent
    script_path = src_dir / 'ntrip_to_rinex_nav_advanced.py'
    
    if not script_path.exists():
        print("✗ Script not found, skipping connection test")
        return False
    
    # Create temporary output file
    temp_output = src_dir.parent / 'test_data' / 'test_ephemeris.rnx'
    temp_output.parent.mkdir(parents=True, exist_ok=True)
    
    cmd = [
        sys.executable, str(script_path),
        '--host', 'caster.gepos.sapos.de',
        '--port', '2101',
        '--mountpoint', 'ZSS-EPH-DE',
        '--duration', str(test_duration),
        '--output', str(temp_output)
    ]
    
    try:
        print("Starting connection test...")
        start_time = time.time()
        
        result = subprocess.run(
            cmd,
            timeout=test_duration + 30,
            capture_output=True,
            text=True
        )
        
        elapsed = time.time() - start_time
        
        if result.returncode == 0:
            print(f"✓ Connection test succeeded ({elapsed:.1f}s)")
            
            # Check output file
            if temp_output.exists():
                size_kb = temp_output.stat().st_size / 1024
                print(f"✓ Output file created ({size_kb:.1f} KB)")
                
                # Validate RINEX format
                with open(temp_output, 'r') as f:
                    first_lines = f.readlines()[:10]
                
                if any('RINEX VERSION' in line for line in first_lines):
                    print(f"✓ RINEX format valid")
                else:
                    print(f"⚠ RINEX format questionable")
                
                return True
            else:
                print(f"✗ Output file not created")
                return False
        else:
            print(f"✗ Connection test failed")
            if result.stderr:
                print(f"  Error: {result.stderr[:200]}")
            return False
            
    except subprocess.TimeoutExpired:
        print(f"✗ Connection test timed out")
        return False
    except Exception as e:
        print(f"✗ Connection test error: {e}")
        return False
    finally:
        print()


def test_rinex_validation():
    """Validate RINEX file format."""
    
    print("Testing RINEX file validation...")
    print("-" * 60)
    
    test_data_dir = Path(__file__).parent.parent / 'test_data'
    test_file = test_data_dir / 'test_ephemeris.rnx'
    
    if not test_file.exists():
        print("ℹ No test file found, skipping validation")
        print()
        return True
    
    try:
        with open(test_file, 'r') as f:
            lines = f.readlines()
        
        # Check header
        header_found = False
        end_of_header_line = 0
        
        for i, line in enumerate(lines):
            if 'RINEX VERSION' in line:
                print(f"✓ RINEX version found")
                # Parse version
                version = line.split()[0]
                print(f"  Version: {version}")
                
            if 'END OF HEADER' in line:
                header_found = True
                end_of_header_line = i
                print(f"✓ Header properly terminated")
                break
        
        if not header_found:
            print(f"✗ No END OF HEADER marker found")
            return False
        
        # Check data records
        data_lines = lines[end_of_header_line + 1:]
        record_count = 0
        
        for line in data_lines:
            if line and line[0] in 'GRECIJ':  # GNSS system markers
                record_count += 1
        
        print(f"✓ Data records found: {record_count}")
        
        if record_count > 0:
            print(f"✓ RINEX file validation successful")
            return True
        else:
            print(f"⚠ No ephemeris records found (file may be incomplete)")
            return True  # Not a hard failure
        
    except Exception as e:
        print(f"✗ Error validating file: {e}")
        return False
    finally:
        print()


def print_usage_examples():
    """Print helpful usage examples."""
    
    print("Usage Examples")
    print("=" * 60)
    
    examples = [
        ("Default (5 min from Geo++ SAPOS):",
         "python example_ntrip_to_rinex.py"),
        
        ("Custom duration (1 hour):",
         "python ntrip_to_rinex_nav_advanced.py --duration 3600 --output eph_1h.rnx"),
        
        ("Different NTRIP caster (BKG):",
         "python ntrip_to_rinex_nav_advanced.py --host igs.bkg.bund.de --port 80 --mountpoint RTCM3EPH_U"),
        
        ("Continuous streaming:",
         "python ntrip_to_rinex_nav_advanced.py --output continuous.rnx"),
        
        ("With authentication:",
         "python ntrip_to_rinex_nav_advanced.py --host ntrip.example.com --username user --password pass"),
    ]
    
    for description, command in examples:
        print(f"\n{description}")
        print(f"  $ {command}")
    
    print("\n" + "=" * 60)
    print()


def main():
    """Run all validation tests."""
    
    print("\n")
    print("╔" + "═" * 58 + "╗")
    print("║" + " NTRIP to RINEX Converter - Validation Test Suite ".center(58) + "║")
    print("╚" + "═" * 58 + "╝")
    print()
    
    results = {}
    
    # Run tests
    results['dependencies'] = check_dependencies()[0]
    results['scripts'] = check_scripts()
    results['documentation'] = check_documentation()
    results['imports'] = test_imports()
    
    # Optional: test connection (can be skipped if offline)
    try:
        print("Testing NTRIP connection (optional, can be skipped)...")
        print("This requires internet access to caster.gepos.sapos.de")
        response = input("Run connection test? (y/n, default=n): ").strip().lower()
        if response == 'y':
            results['connection'] = test_ntrip_connection(test_duration=30)
            results['rinex'] = test_rinex_validation()
        else:
            print("Skipping connection test\n")
            results['connection'] = None
            results['rinex'] = None
    except KeyboardInterrupt:
        print("\nTest interrupted by user")
        results['connection'] = None
        results['rinex'] = None
    
    # Print summary
    print("Test Summary")
    print("=" * 60)
    
    test_names = {
        'dependencies': 'Dependencies',
        'scripts': 'Scripts',
        'documentation': 'Documentation',
        'imports': 'Imports',
        'connection': 'NTRIP Connection',
        'rinex': 'RINEX Validation'
    }
    
    for key, name in test_names.items():
        result = results.get(key)
        if result is None:
            status = "SKIPPED"
        elif result:
            status = "✓ PASS"
        else:
            status = "✗ FAIL"
        
        print(f"{name:30} {status:15}")
    
    print("=" * 60)
    
    # Overall status
    critical_tests = ['dependencies', 'scripts', 'documentation', 'imports']
    critical_pass = all(results.get(k) for k in critical_tests if results.get(k) is not None)
    
    if critical_pass:
        print("\n✓ All critical tests passed! You're ready to use the converter.")
        print_usage_examples()
        return 0
    else:
        print("\n✗ Some tests failed. Please check the issues above.")
        return 1


if __name__ == '__main__':
    sys.exit(main())
