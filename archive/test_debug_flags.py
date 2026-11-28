#!/usr/bin/env python3
"""
Quick test to verify debug flags work
"""
import nav_rinex_reader
import do_ssrz_demo

print("Testing debug flags...")
print(f"nav_rinex_reader.DEBUG_EPHEMERIS_WARNINGS = {nav_rinex_reader.DEBUG_EPHEMERIS_WARNINGS}")
print(f"do_ssrz_demo.DEBUG_NTRIP = {do_ssrz_demo.DEBUG_NTRIP}")
print(f"do_ssrz_demo.DEBUG_EPHEMERIS = {do_ssrz_demo.DEBUG_EPHEMERIS}")
print("\nTo enable debug messages, set these to True at the top of their respective files:")
print("  - nav_rinex_reader.py:  DEBUG_EPHEMERIS_WARNINGS = True")
print("  - do_ssrz_demo.py:       DEBUG_NTRIP = True")
print("  - do_ssrz_demo.py:       DEBUG_EPHEMERIS = True")
