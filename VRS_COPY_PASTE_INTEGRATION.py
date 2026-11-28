#!/usr/bin/env python3
"""
COPY-PASTE INTEGRATION - Minimal changes to add VRS debugging

This file shows the EXACT changes needed to add comprehensive VRS debugging
to your observation synthesis code.

Just copy the sections marked "ADD THIS" into your vrs_observations.py
"""

# ============================================================================
# SECTION 1: ADD IMPORTS AT TOP OF vrs_observations.py
# ============================================================================

# ADD THIS to your imports section:
from vrs_debug_integration import VRSDebugIntegration


# ============================================================================
# SECTION 2: ADD INITIALIZATION IN __init__
# ============================================================================

# ADD THIS in VRSObservationSynthesizer.__init__():

class VRSObservationSynthesizer:
    def __init__(self, receiver_lat, receiver_lon, receiver_height, ...):
        # ... existing initialization code ...
        
        # ADD THIS ↓↓↓
        try:
            self.debug = VRSDebugIntegration(
                receiver_lat=receiver_lat,
                receiver_lon=receiver_lon,
                receiver_height=receiver_height,
                enable_logging=True,
                logfile='/tmp/vrs_observations_debug.log'
            )
            if self.debug.start():
                print("✓ VRS Calculation Debugging ENABLED")
                print("  Debug output: /tmp/vrs_observations_debug.log")
            else:
                print("⚠ Warning: RTKLIB not available - debugging disabled")
                self.debug = None
        except Exception as e:
            print(f"⚠ Could not initialize debugger: {e}")
            self.debug = None
        # ADD THIS ↑↑↑
        
        # ... rest of initialization ...


# ============================================================================
# SECTION 3: ADD DEBUG CHECK IN synthesize_observations()
# ============================================================================

# ADD THIS after computing azimuth, elevation, and ECEF for each satellite:

class VRSObservationSynthesizer:
    def synthesize_observations(self, ...):
        # ... existing observation synthesis code ...
        
        for sat_id in satellite_list:
            # ... compute your VRS values ...
            
            # Your computed values:
            vrs_azimuth = compute_azimuth(...)
            vrs_elevation = compute_elevation(...)
            vrs_x, vrs_y, vrs_z = compute_ecef(...)
            
            # ADD THIS ↓↓↓
            # Debug check (optional, only if you want per-satellite output)
            if self.debug:
                # Convert ECEF to Megameters if needed
                x_mm = vrs_x / 1e6 if vrs_x > 1000 else vrs_x
                y_mm = vrs_y / 1e6 if vrs_y > 1000 else vrs_y
                z_mm = vrs_z / 1e6 if vrs_z > 1000 else vrs_z
                
                self.debug.check_satellite(
                    sat_id,
                    vrs_az=vrs_azimuth,
                    vrs_el=vrs_elevation,
                    vrs_x=x_mm,
                    vrs_y=y_mm,
                    vrs_z=z_mm,
                    verbose=False  # Set to True for detailed per-satellite output
                )
            # ADD THIS ↑↑↑
            
            # ... rest of your observation synthesis ...


# ============================================================================
# SECTION 4: ADD REPORT AT SHUTDOWN
# ============================================================================

# ADD THIS in your cleanup/shutdown method:

class VRSObservationSynthesizer:
    def shutdown(self):
        # ... existing cleanup code ...
        
        # ADD THIS ↓↓↓
        if self.debug:
            print("\n" + "="*100)
            print("GENERATING VRS CALCULATION DEBUG REPORT")
            print("="*100)
            self.debug.print_summary_report()
            self.debug.stop()
        # ADD THIS ↑↑↑
        
        # ... rest of cleanup ...


# ============================================================================
# EXAMPLE: Minimal integration into main.py
# ============================================================================

"""
If you have a main() function that runs your VRS code:

def main():
    # ... setup code ...
    
    obs = VRSObservationSynthesizer(49.0589, 8.7910, 253.8)
    
    try:
        # Process observations
        for epoch in data_stream:
            obs.synthesize_observations(epoch)
    
    finally:
        obs.shutdown()  # This will print the debug report


if __name__ == '__main__':
    main()
"""


# ============================================================================
# EXAMPLE: Integration with NTRIP server loop
# ============================================================================

"""
If you're running a continuous VRS server:

def vrs_server_main():
    obs = VRSObservationSynthesizer(49.0589, 8.7910, 253.8)
    
    try:
        while True:
            # Get epoch data
            epoch_data = get_next_epoch()
            
            # Synthesize observations
            obs.synthesize_observations(epoch_data)
            
            # Send to clients
            send_rtcm_to_clients(obs.get_observations())
            
    except KeyboardInterrupt:
        print("\\nShutdown signal received...")
        obs.shutdown()  # Print debug report before exit


if __name__ == '__main__':
    import signal
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    vrs_server_main()
"""


# ============================================================================
# WHAT YOU GET
# ============================================================================

"""
With this minimal integration, you automatically get:

1. PER-SATELLITE DEBUG CHECKS:
   - Compares your Az/El against RTKLIB reference
   - Compares your ECEF against RTKLIB reference
   - Shows differences in real-time (if verbose=True)

2. DETAILED SUMMARY REPORT at shutdown:
   - How many satellites GOOD/WARN/BAD (Az/El)
   - How many satellites GOOD/OK/BAD (ECEF)
   - Average, min, max errors
   - Specific recommendations for fixes

3. COMPLETE DEBUG LOG:
   - Saved to /tmp/vrs_observations_debug.log
   - Step-by-step calculation traces
   - Error analysis and root cause suggestions

4. ZERO RUNTIME OVERHEAD:
   - If RTKLIB not available, debug = None
   - if self.debug checks skip all operations
   - No performance impact if disabled
"""


# ============================================================================
# EXAMPLE OUTPUT
# ============================================================================

"""
EXAMPLE: Running with debugging enabled

$ python3 main.py
✓ VRS Calculation Debugging ENABLED
  Debug output: /tmp/vrs_observations_debug.log

Processing 1000 observations...

[Press Ctrl-C to stop]

^C
Shutdown signal received...

════════════════════════════════════════════════════════════════════════════════════════════════════
GENERATING VRS CALCULATION DEBUG REPORT
════════════════════════════════════════════════════════════════════════════════════════════════════

════════════════════════════════════════════════════════════════════════════════════════════════════
VRS DEBUG INTEGRATION - SUMMARY REPORT
════════════════════════════════════════════════════════════════════════════════════════════════════

Satellites Checked: 1000
Unique satellites: 32

────────────────────────────────────────────────────────────────────────────────────────────────────
AZIMUTH/ELEVATION ERROR CLASSIFICATION
────────────────────────────────────────────────────────────────────────────────────────────────────

✓ GOOD (<1°):   900  (90.0%)
           Average error: 0.62°

⚠ WARN (1-5°):  100  (10.0%)
           Average error: 2.34°

✗ BAD (>5°):    0  ( 0.0%)

────────────────────────────────────────────────────────────────────────────────────────────────────
ECEF POSITION ERROR CLASSIFICATION
────────────────────────────────────────────────────────────────────────────────────────────────────

✓ GOOD (<10m):   900  (90.0%)
            Average error: 4.3m

✓ OK (<100m):    100  (10.0%)
            Average error: 48.2m

✗ BAD (>100m):   0  ( 0.0%)

════════════════════════════════════════════════════════════════════════════════════════════════════
"""


# ============================================================================
# TROUBLESHOOTING
# ============================================================================

"""
If you get "RTKLIB not available" warning:

1. Make sure RTKLIB is running:
   $ cd /home/stefan/DEV/RTKLIB/bin
   $ ./rtkrcv -s -sat 2107 -o ~/DEV/Geopp-SSRZ-Python-Demo/rtkrcv_local.conf &

2. Verify port 2107 is listening:
   $ python3 -c "import socket; s=socket.socket(); s.connect(('127.0.0.1',2107)); print('OK')"

3. Check RTKLIB has ephemeris data:
   $ tail -20 /tmp/rtkrcv.log | grep -i "eph"

4. Check your receiver coordinates are in the config:
   $ grep "pos" ~/DEV/Geopp-SSRZ-Python-Demo/rtkrcv_local.conf

If you still get errors, debugging will be skipped and your code continues normally.
"""


# ============================================================================
# COPY-PASTE SUMMARY
# ============================================================================

"""
STEP 1: Add import at top of file
    from vrs_debug_integration import VRSDebugIntegration

STEP 2: Initialize in __init__
    self.debug = VRSDebugIntegration(receiver_lat, receiver_lon, receiver_height)
    if self.debug.start():
        print("✓ Debugging enabled")
    else:
        self.debug = None

STEP 3: Check satellites in synthesize_observations()
    if self.debug:
        self.debug.check_satellite(sat_id, vrs_az=..., vrs_el=..., vrs_x=..., vrs_y=..., vrs_z=...)

STEP 4: Print report at shutdown
    if self.debug:
        self.debug.print_summary_report()
        self.debug.stop()

Total: 4 code changes
Time to integrate: <5 minutes
Debugging power: High (step-by-step analysis of every calculation)
"""
