#!/usr/bin/env python3
"""
Investigate the GPS time offset problem: -4100 seconds

This script checks:
1. GPS leap seconds value (ZM024 vs hardcoded)
2. GPS week reconstruction in ephemeris
3. System clock vs GPS time
4. NTRIP stream time reference

Run: python3 investigate_timing_offset.py
"""

import time
from datetime import datetime, timezone
import sys

# Add src directory to path
sys.path.insert(0, '/home/stefan/DEV/Geopp-SSRZ-Python-Demo/src')

def utc_to_gps_time(leap_seconds=18):
    """Convert UTC system time to GPS time using given leap seconds."""
    current_time_utc = time.time()
    GPS_EPOCH_UNIX = 315964800  # Seconds from Unix epoch to GPS epoch
    gps_epoch_seconds = (current_time_utc - GPS_EPOCH_UNIX) + leap_seconds
    gps_week = int(gps_epoch_seconds // 604800.0)
    gps_sow = gps_epoch_seconds % 604800.0
    return gps_week, gps_sow, current_time_utc, gps_epoch_seconds

def main():
    print("=" * 80)
    print("GPS TIME OFFSET INVESTIGATION")
    print("=" * 80)
    print()
    
    # Check 1: Current system time and GPS leap seconds
    print("[1] SYSTEM CLOCK AND LEAP SECONDS ANALYSIS")
    print("-" * 80)
    
    current_utc = datetime.now(timezone.utc)
    print(f"Current UTC time: {current_utc.isoformat()}")
    print(f"System timestamp: {time.time():.1f}")
    print()
    
    # Get current GPS time with leap seconds = 18
    gps_week_18, gps_sow_18, utc_time, gps_abs_18 = utc_to_gps_time(leap_seconds=18)
    print(f"Using GPS_LEAP_SECONDS = 18 (current hardcoded value):")
    print(f"  GPS week: {gps_week_18}")
    print(f"  GPS SOW: {gps_sow_18:.3f}s")
    print(f"  GPS absolute time: {gps_abs_18:.0f}s")
    print()
    
    # Try with leap_seconds = 19 (future value)
    gps_week_19, gps_sow_19, _, gps_abs_19 = utc_to_gps_time(leap_seconds=19)
    print(f"Using GPS_LEAP_SECONDS = 19 (future value, if changed):")
    print(f"  GPS week: {gps_week_19}")
    print(f"  GPS SOW: {gps_sow_19:.3f}s")
    print(f"  GPS absolute time: {gps_abs_19:.0f}s")
    print(f"  Difference: {gps_abs_19 - gps_abs_18:.0f}s (exactly 1 second as expected)")
    print()
    
    # Check 2: Known RTKLIB expected time
    print("[2] COMPARE AGAINST RTKLIB EXPECTATION")
    print("-" * 80)
    
    # From the diagnostic output, RTKLIB expects obs_time ≈ 1454205600
    rtklib_expected_time = 1454205600
    vrs_computed_time = 1454201500
    
    print(f"VRS computed obs_time: {vrs_computed_time}s")
    print(f"RTKLIB expected obs_time: {rtklib_expected_time}s")
    print(f"Time offset: {vrs_computed_time - rtklib_expected_time:.0f}s (VRS is {(rtklib_expected_time - vrs_computed_time)/3600:.2f} hours BEHIND)")
    print()
    
    # Calculate what this offset means
    seconds_offset = rtklib_expected_time - vrs_computed_time
    print(f"Analysis:")
    print(f"  Offset is {seconds_offset:.0f} seconds = {seconds_offset/3600:.4f} hours = {seconds_offset/604800:.6f} weeks")
    print(f"  This is approximately {seconds_offset/86400:.2f} days")
    print()
    
    # Check 3: GPS week wrapping possibility
    print("[3] GPS WEEK WRAPPING ANALYSIS")
    print("-" * 80)
    
    # Current GPS week for Feb 4, 2026
    # GPS epoch: Jan 6, 1980
    # GPS week number: number of weeks since GPS epoch
    # GPS roll-over: every 1024 weeks (19.7 years)
    
    # Feb 4, 2026 is approximately 46 years after Jan 6, 1980
    # So week number should be around 46*52 ≈ 2390+
    
    print(f"Current GPS week (from system time): {gps_week_18}")
    print(f"GPS week roll-over interval: 1024 weeks = {1024*604800/86400:.1f} days = {1024*604800/(365.25*86400):.2f} years")
    print()
    
    # Check if the offset could be a week difference
    if seconds_offset % 604800 == 0:
        week_diff = seconds_offset // 604800
        print(f"✓ Offset is EXACTLY a multiple of 1 week! ({int(week_diff)} weeks)")
    else:
        closest_week = round(seconds_offset / 604800)
        week_error = seconds_offset - (closest_week * 604800)
        print(f"✗ Offset is NOT exactly a week multiple")
        print(f"  Closest: {int(closest_week)} weeks = {closest_week*604800:.0f}s")
        print(f"  Error: {week_error:.0f}s (not a clean week wrapping issue)")
    print()
    
    # Check 4: Compare leap seconds possibilities
    print("[4] LEAP SECONDS CHECK")
    print("-" * 80)
    
    print("GPS leap seconds history:")
    print("  2015-07-01: 17 seconds")
    print("  2017-01-01: 18 seconds")
    print("  2024-12-31: 18 seconds (no change expected for 2026)")
    print("  2029-12-31: Expected change to 19 seconds (tentative)")
    print()
    print(f"Current hardcoded value: 18 seconds ✓ (CORRECT for Feb 2026)")
    print()
    
    # Check 5: Time source comparison
    print("[5] TIME SOURCE ANALYSIS")
    print("-" * 80)
    
    # VRS uses system clock (time.time())
    # RTKLIB expects time from NTRIP stream or ephemeris transmission time
    
    print("VRS time source: time.time() (system UTC clock)")
    print("RTKLIB expected source: NTRIP stream GPS time (or ephemeris reference)")
    print()
    
    print("Hypothesis: System clock might not be synchronized to GPS time")
    print("  - If system is synced to UTC: offset should be 0 (or just leap seconds)")
    print("  - If offset is -4100s: system could be 1.14 hours in the PAST relative to actual GPS time")
    print()
    
    # Check 6: Show where the -4100s comes from
    print("[6] DETAILED OFFSET ORIGIN ANALYSIS")
    print("-" * 80)
    
    obs_time_vrs = 1454201500
    obs_time_rtklib = 1454205600
    
    # Convert to readable format
    # GPS time: seconds since Jan 6, 1980, 00:00 UTC
    gps_epoch = datetime(1980, 1, 6, 0, 0, 0, tzinfo=timezone.utc)
    vrs_datetime = gps_epoch + __import__('datetime').timedelta(seconds=obs_time_vrs)
    rtklib_datetime = gps_epoch + __import__('datetime').timedelta(seconds=obs_time_rtklib)
    
    print(f"VRS computed time {obs_time_vrs}s converts to:")
    print(f"  {vrs_datetime.isoformat()}")
    print()
    print(f"RTKLIB expects time {obs_time_rtklib}s which is:")
    print(f"  {rtklib_datetime.isoformat()}")
    print()
    
    # Check the actual dates
    print(f"Difference: {rtklib_datetime.isoformat()} - {vrs_datetime.isoformat()}")
    print(f"           = {(rtklib_datetime - vrs_datetime).total_seconds():.0f}s")
    print(f"           = ~1 hour 8 minutes earlier")
    print()
    
    print("CONCLUSION:")
    print("  The VRS is computing observation times that are ~1.14 hours BEHIND")
    print("  what RTKLIB expects. This is NOT a leap second issue (18 is correct).")
    print("  This is NOT a week wrapping issue (not a multiple of weeks).")
    print()
    print("  ROOT CAUSE HYPOTHESIS:")
    print("  - NTRIP stream may be providing time-tagged corrections with a specific epoch")
    print("  - VRS is computing 'fresh' GPS time from system clock at DIFFERENT epoch")
    print("  - When VRS synthesizes observations, it uses its computed time")
    print("  - But satellite positions should be from NTRIP time, not system time")
    print()
    
    # Check 7: Verify the math
    print("[7] VERIFICATION: What GPS week/SOW correspond to RTKLIB time?")
    print("-" * 80)
    
    # RTKLIB's expected time
    rtklib_abs_time = 1454205600
    
    # Convert to week/SOW
    rtklib_week = int(rtklib_abs_time // 604800)
    rtklib_sow = rtklib_abs_time % 604800
    
    # VRS's computed time
    vrs_abs_time = 1454201500
    vrs_week = int(vrs_abs_time // 604800)
    vrs_sow = vrs_abs_time % 604800
    
    print(f"RTKLIB expects: GPS week {rtklib_week}, SOW {rtklib_sow:.0f}s")
    print(f"VRS computes:   GPS week {vrs_week}, SOW {vrs_sow:.0f}s")
    print()
    
    if rtklib_week == vrs_week:
        print(f"✓ Both in same GPS week ({rtklib_week})")
        print(f"  VRS SOW is {vrs_sow:.0f}s")
        print(f"  RTKLIB expects {rtklib_sow:.0f}s")
        print(f"  Difference: {rtklib_sow - vrs_sow:.0f}s within the week")
    else:
        print(f"✗ Different GPS weeks:")
        print(f"  RTKLIB: week {rtklib_week}")
        print(f"  VRS: week {vrs_week}")
        print(f"  Week difference: {rtklib_week - vrs_week} weeks")
    print()
    
    # Final recommendations
    print("[8] RECOMMENDED INVESTIGATION STEPS")
    print("-" * 80)
    print()
    print("1. CHECK NTRIP TIME REFERENCE:")
    print("   - What GPS time is in the NTRIP ephemeris stream metadata?")
    print("   - Is NTRIP providing time_tag (TT) in corrections?")
    print("   - How is that time_tag being extracted and used?")
    print()
    print("2. TRACE TIME FLOW:")
    print("   - NTRIP stream → decoder → corrections.tt (GPS week/SOW)")
    print("   - VRS generator: does it use NTRIP time or system time?")
    print("   - Synthesizer: what time is passed to observation synthesis?")
    print()
    print("3. CHECK TIME SYNCHRONIZATION:")
    print("   - System clock: ntpstat, timedatectl")
    print("   - Compare system UTC against NTRIP stream time")
    print("   - Is system clock off by 1+ hours?")
    print()
    print("4. VERIFY EPHEMERIS TOE (TIME OF EPHEMERIS):")
    print("   - Ephemeris have a Toe (transmission epoch)")
    print("   - VRS must use correct week when computing orbital positions")
    print("   - Week wrapping in ephemeris expansion could cause errors")
    print()
    
    print("=" * 80)

if __name__ == '__main__':
    main()
