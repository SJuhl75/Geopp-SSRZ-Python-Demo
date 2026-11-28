#!/usr/bin/env python3
"""
Integration Test for Satellite Debugging System

Verifies that all satellite comparison debugging components are properly installed
and integrated with the VRS system.

Run this to validate setup before starting actual debugging sessions.
"""

import sys
import os
from pathlib import Path

def check_file_exists(filepath, description):
    """Check if a file exists and is readable."""
    if Path(filepath).exists():
        size = Path(filepath).stat().st_size
        print(f"✓ {description}: {filepath} ({size} bytes)")
        return True
    else:
        print(f"✗ {description}: {filepath} NOT FOUND")
        return False

def check_imports():
    """Test that core modules can be imported."""
    errors = []
    
    try:
        import csv
        print(f"✓ csv module available")
    except ImportError as e:
        errors.append(f"csv: {e}")
    
    try:
        import json
        print(f"✓ json module available")
    except ImportError as e:
        errors.append(f"json: {e}")
    
    try:
        import socket
        print(f"✓ socket module available")
    except ImportError as e:
        errors.append(f"socket: {e}")
    
    try:
        import threading
        print(f"✓ threading module available")
    except ImportError as e:
        errors.append(f"threading: {e}")
    
    return errors

def check_satellite_comparison_debug(src_dir):
    """Test satellite_comparison_debug module."""
    sys.path.insert(0, src_dir)
    
    try:
        from satellite_comparison_debug import (
            VRSSatelliteDebugger,
            RTKLIBSatelliteDebugger,
            SatelliteComparison
        )
        print(f"✓ satellite_comparison_debug module imports successfully")
        print(f"  - VRSSatelliteDebugger class available")
        print(f"  - RTKLIBSatelliteDebugger class available")
        print(f"  - SatelliteComparison class available")
        return True
    except Exception as e:
        print(f"✗ satellite_comparison_debug import failed: {e}")
        return False

def check_vrs_integration(src_dir):
    """Test VRS observation generator integration."""
    sys.path.insert(0, src_dir)
    
    try:
        # Just check if the import statement exists
        with open(os.path.join(src_dir, 'vrs_observation_generator.py'), 'r') as f:
            content = f.read()
        
        if 'satellite_comparison_debug' in content:
            print(f"✓ VRS observation generator has satellite debugging integration")
            if 'get_vrs_satellite_debugger' in content:
                print(f"  - Debugger instance retrieval found")
            if 'HAS_SAT_DEBUGGER' in content:
                print(f"  - Conditional import guard found")
            if 'log_satellite_geometry' in content:
                print(f"  - Satellite logging calls found")
            return True
        else:
            print(f"✗ VRS observation generator missing satellite debugging integration")
            return False
    except Exception as e:
        print(f"✗ Failed to check VRS integration: {e}")
        return False

def main():
    """Run integration tests."""
    print("\n" + "="*80)
    print("SATELLITE DEBUGGING SYSTEM - INTEGRATION TEST")
    print("="*80 + "\n")
    
    # Get paths
    script_dir = Path(__file__).parent
    src_dir = script_dir / 'src'
    
    all_passed = True
    
    # Check core files
    print("1. Core Files")
    print("-" * 80)
    all_passed &= check_file_exists(
        src_dir / 'satellite_comparison_debug.py',
        'Satellite comparison debugger'
    )
    all_passed &= check_file_exists(
        src_dir / 'rtklib_extractor.py',
        'RTKLIB data extractor'
    )
    all_passed &= check_file_exists(
        src_dir / 'analyze_satellite_comparison.py',
        'Satellite comparison analyzer'
    )
    print()
    
    # Check documentation
    print("2. Documentation Files")
    print("-" * 80)
    all_passed &= check_file_exists(
        script_dir / 'SATELLITE_DEBUG_GUIDE.md',
        'Comprehensive debugging guide'
    )
    all_passed &= check_file_exists(
        script_dir / 'SATELLITE_DEBUG_SUMMARY.md',
        'Quick start summary'
    )
    print()
    
    # Check startup script
    print("3. Startup Script")
    print("-" * 80)
    startup_script = script_dir / 'start_satellite_debug.sh'
    if startup_script.exists():
        stat = os.stat(startup_script)
        is_executable = bool(stat.st_mode & 0o111)
        if is_executable:
            print(f"✓ Startup script: {startup_script} (executable)")
        else:
            print(f"⚠ Startup script: {startup_script} (NOT executable - run 'chmod +x')")
    else:
        print(f"✗ Startup script: {startup_script} NOT FOUND")
        all_passed = False
    print()
    
    # Check Python modules
    print("4. Required Python Modules")
    print("-" * 80)
    import_errors = check_imports()
    if import_errors:
        all_passed = False
        for error in import_errors:
            print(f"✗ {error}")
    print()
    
    # Check satellite_comparison_debug import
    print("5. Satellite Debugging Module")
    print("-" * 80)
    all_passed &= check_satellite_comparison_debug(str(src_dir))
    print()
    
    # Check VRS integration
    print("6. VRS System Integration")
    print("-" * 80)
    all_passed &= check_vrs_integration(str(src_dir))
    print()
    
    # Summary
    print("="*80)
    if all_passed:
        print("✓ ALL CHECKS PASSED - System is ready for debugging!")
        print("\nNext steps:")
        print("  1. Start VRS system:        python src/main.py")
        print("  2. Start RTKLIB:            rtkrcv -c rtkrcv_vrs_test.conf")
        print("  3. Run debug session:       ./start_satellite_debug.sh 60")
        print("  4. Review results:          cat src/satellite_comparison_analysis.json")
        print("\nFor detailed guidance, see: SATELLITE_DEBUG_GUIDE.md")
    else:
        print("✗ SOME CHECKS FAILED - Please fix the issues above before debugging")
        sys.exit(1)
    print("="*80 + "\n")

if __name__ == '__main__':
    main()
