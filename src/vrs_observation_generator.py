"""
VRS Observation Generator - Time-Driven High-Rate Generator

Generates synthetic GNSS observations at a configurable rate (10 Hz default)
using reference satellite geometry and latest available orbit corrections.

This decouples observation generation from SSRZ message decoding frequency,
ensuring continuous fresh observations even when SSRZ updates arrive slowly.
"""

import time
import threading
import queue
from datetime import datetime
from typing import Dict, List, Optional, Tuple
import sys

# Import observation cache for decoupled architecture
from vrs_observation_cache import get_observation_cache

# Import satellite debugging utilities
try:
    from satellite_comparison_debug import get_vrs_satellite_debugger
    HAS_SAT_DEBUGGER = True
except ImportError:
    HAS_SAT_DEBUGGER = False


class VRSObservationGenerator:
    """
    Generates synthetic GNSS observations at fixed intervals.
    
    This runs in a background thread and generates observations at a fixed rate
    (e.g., 10 Hz) using cached satellite geometry. This ensures fresh observations
    are continuously available even when SSRZ updates arrive sporadically.
    """
    
    def __init__(self, 
                 vrs_lat: float, 
                 vrs_lon: float,
                 vrs_height: float,
                 generation_rate: float = 10.0,
                 vrs_server=None,
                 shared_cache=None,
                 ephemeris_decoder=None):
        """
        Initialize observation generator.
        
        Args:
            vrs_lat: VRS latitude [degrees]
            vrs_lon: VRS longitude [degrees]
            vrs_height: VRS altitude [meters]
            generation_rate: Observations per second (default 10 Hz)
            vrs_server: VRS NTRIP server to stream observations to
            shared_cache: Optional shared RTKLibSatelliteCacheV2 instance (for debugging only)
            ephemeris_decoder: RTCM3EphemerisParser instance for getting satellite ephemeris
        """
        self.vrs_lat = vrs_lat
        self.vrs_lon = vrs_lon
        self.vrs_height = vrs_height
        self.generation_rate = generation_rate
        self.interval = 1.0 / generation_rate
        self.vrs_server = vrs_server
        self.shared_cache = shared_cache  # For debugging/comparison only (NOT for getting satellites!)
        self.ephemeris_decoder = ephemeris_decoder  # CRITICAL: Source of truth for satellite ephemeris
        
        # Log VRS position for observation synthesis
        print(f"[VRS-OBS-GEN] Initialized for VRS position: {vrs_lat:.6f}°, {vrs_lon:.6f}°, {vrs_height:.2f}m", flush=True)
        
        # Satellite geometry cache (updated by external process)
        self.satellite_geometry = {
            'GPS': [],        # [(sat_id, elev, azim, cnr), ...]
            'GLONASS': [],
            'Galileo': [],
            'BeiDou': []
        }
        
        # Observation synthesizer
        self.synthesizer = None
        
        # SSR/OSR corrections for pseudorange extrapolation
        # These are set by update_ssr_corrections() from SSRZ ssr2osr processor
        self.osr = None  # OSR object containing orbit/clock corrections for all satellites
        self.osr_time_reference = None  # GPS time when these OSR corrections are valid
        self.osr_lock = threading.Lock()
        
        # GPS time synchronization from NTRIP stream (NOT system time!)
        # These are set by update_satellite_geometry() to match the NTRIP data
        self.gps_week = None  # GPS week number from NTRIP stream
        self.gps_sow = None   # GPS seconds of week from NTRIP stream
        self._last_gps_time_update = 0  # Timestamp of last GPS time update (for freshness check)
        self.gps_time_lock = threading.Lock()
        
        # AUTHORITATIVE TIME SOURCE: corrections.tt from SSRZ stream
        # ZM009 Time Tag message provides GPS time when corrections were issued
        # This is the proper time source, NOT the delayed NTRIP input time
        self.corrections_gps_week = None  # GPS week from corrections.tt
        self.corrections_gps_sow = None   # GPS seconds of week from corrections.tt
        self._last_corrections_time_update = 0  # Timestamp of last corrections time update
        self.corrections_time_lock = threading.Lock()
        
        # Threading
        self.running = False
        self.thread = None
        self.geometry_lock = threading.RLock()
        self.stop_event = threading.Event()
        
        # Statistics
        self.stats = {
            'generated': 0,
            'sent': 0,
            'last_generation_time': None,
            'generation_times': []  # For latency tracking
        }
    
    def update_satellite_geometry(self, constellation: str, satellites: List[Tuple], gps_week=None, gps_sow=None):
        """
        Update cached satellite geometry for a constellation.
        
        Args:
            constellation: 'GPS', 'GLONASS', 'Galileo', or 'BeiDou'
            satellites: List of (sat_id, elevation, azimuth, cnr) tuples
            gps_week: GPS week number from NTRIP stream (if available)
            gps_sow: GPS seconds of week from NTRIP stream (if available)
        """
        with self.geometry_lock:
            self.satellite_geometry[constellation] = satellites.copy() if satellites else []
        
        # Update GPS time reference from NTRIP stream (source of truth!)
        # This ensures we compute satellite positions at the correct epoch
        if gps_week is not None and gps_sow is not None:
            with self.gps_time_lock:
                self.gps_week = gps_week
                self.gps_sow = gps_sow
                self._last_gps_time_update = time.time()  # Record timestamp for freshness check
                if constellation == 'GPS':  # Only log on GPS updates to reduce spam
                    print(f"[VRS-GEN-TIME] GPS time synchronized from NTRIP: week={gps_week} sow={gps_sow:.3f}s (source: NTRIP decoder)", file=sys.stderr, flush=True)
    
    def update_corrections_time(self, corrections_tt):
        """
        Update GPS time from SSRZ corrections object (ZM009 Time Tag message).
        
        This is the AUTHORITATIVE time source! When available, use corrections.tt
        instead of NTRIP input time, as it represents the true time when corrections
        were issued by the SSRZ stream.
        
        Args:
            corrections_tt: TimeTag object from SSRZ decoder with gps_tow and gps_week 
                           (if time_tag_def == 5 or 6)
        """
        if corrections_tt is None:
            return
        
        try:
            # Extract GPS time from TimeTag object
            # TimeTag.time_tag_def determines which time attribute is populated
            gps_week = None
            gps_sow = None
            
            # Handle different time tag definitions
            if hasattr(corrections_tt, 'gps_week') and hasattr(corrections_tt, 'gps_tow') and corrections_tt.time_tag_def == 6:
                # ZM009 with time_tag_def=6: Full GPS week + time-of-week
                gps_week = corrections_tt.gps_week
                gps_sow = corrections_tt.gps_tow
            elif hasattr(corrections_tt, 'gps_tow') and corrections_tt.time_tag_def == 5:
                # ZM009 with time_tag_def=5: Time-of-week only (use current week)
                with self.gps_time_lock:
                    gps_week = self.gps_week  # Use current NTRIP week as fallback
                gps_sow = corrections_tt.gps_tow
            elif hasattr(corrections_tt, 'time_tag_15') and corrections_tt.time_tag_def == 2:
                # ZM009 with time_tag_def=2: 15-minute time tag (less precise)
                # Not directly usable - skip for now
                return
            else:
                # Unrecognized time tag format
                return
            
            # Validate extracted GPS time
            if gps_week is not None and gps_sow is not None:
                # DIAGNOSTIC: Log raw extracted values before range checking
                print(f"[ZM009-RAW-TIME] Extracted: gps_week={gps_week} (type={type(gps_week).__name__}) gps_tow={gps_sow} (type={type(gps_sow).__name__})", 
                      file=sys.stderr, flush=True)
                
                # Ensure gps_sow is within valid range
                # zdf052 returns 20-bit value [0-1048575] but should represent GPS seconds [0-604799]
                # Check if we need to convert from milliseconds or other unit
                if gps_sow > 604800:
                    print(f"[ZM009-TIME-WARNING] gps_tow={gps_sow} exceeds GPS week (604800s), likely in wrong units!", 
                          file=sys.stderr, flush=True)
                
                if 0 <= gps_sow < 604800:  # GPS week = 604800 seconds
                    with self.corrections_time_lock:
                        self.corrections_gps_week = gps_week
                        self.corrections_gps_sow = gps_sow
                        self._last_corrections_time_update = time.time()
                        
                        # Log that we got authoritative time from SSRZ
                        print(f"[VRS-CORRECTIONS-TIME] ✓ Received GPS time from corrections.tt (ZM009): week={gps_week} sow={gps_sow:.3f}s", 
                              file=sys.stderr, flush=True)
                else:
                    print(f"[VRS-CORRECTIONS-TIME-REJECT] gps_sow={gps_sow} outside valid range [0-604800), invalid GPS time", 
                          file=sys.stderr, flush=True)
        except Exception as e:
            print(f"[VRS-CORRECTIONS-TIME-ERROR] Failed to extract GPS time from corrections.tt: {e}", 
                  file=sys.stderr, flush=True)
    
    def set_synthesizer(self, synthesizer):
        """Set the VRSObservationSynthesizer instance to use for generating observations."""
        self.synthesizer = synthesizer
    
    def set_ephemeris_decoder(self, decoder):
        """Set the ephemeris decoder for getting satellite data.
        
        This is the CRITICAL connection: the decoder provides the list of available
        satellites and their ephemeris for observation synthesis.
        """
        self.ephemeris_decoder = decoder
        if decoder:
            print(f"[VRS-OBS-GEN] Ephemeris decoder set - will now generate observations for available satellites", flush=True)
    
    def update_ssr_corrections(self, osr, gps_week=None, gps_sow=None):
        """Update SSR/OSR corrections for pseudorange extrapolation.
        
        This is called by the SSRZ ssr2osr processor to provide orbit and clock
        corrections that can be used to extrapolate pseudoranges from the observation
        time (NTRIP) to the corrections time (SSRZ).
        
        Args:
            osr: OSR object from ssrz_ssr2osr containing orbit, clock, code bias corrections
            gps_week: GPS week when these corrections are valid (epoch time)
            gps_sow: GPS seconds of week when these corrections are valid
        """
        if osr is None:
            return
        
        with self.osr_lock:
            self.osr = osr
            self.osr_time_reference = (gps_week, gps_sow) if gps_week is not None and gps_sow is not None else None
            
            if gps_week is not None and gps_sow is not None:
                print(f"[VRS-OBS-GEN] SSR corrections (OSR) updated: valid at week={gps_week} sow={gps_sow:.1f}s", file=sys.stderr, flush=True)
    
    def start(self):
        """Start the observation generation thread."""
        if self.running:
            return
        
        self.running = True
        self.stop_event.clear()
        self.thread = threading.Thread(target=self._generation_loop, daemon=True)
        self.thread.start()
    
    def stop(self):
        """Stop the observation generation thread."""
        if not self.running:
            return
        
        self.running = False
        self.stop_event.set()
        if self.thread:
            self.thread.join(timeout=5.0)
    
    def _generation_loop(self):
        """Main generation loop running in background thread."""
        from vrs_observations import VRSObservationSynthesizer
        from datetime import datetime
        
        last_gen_time = time.time()
        loop_count = 0
        slow_count = 0
        last_report_time = time.time()
        report_interval = 5.0  # Report statistics every 5 seconds
        
        # Track last synthesis time to ensure rate limiting
        last_synthesis_time = None
        
        # Initialize synthesizer if not set
        if self.synthesizer is None:
            self.synthesizer = VRSObservationSynthesizer(
                self.vrs_lat, self.vrs_lon, self.vrs_height,
                shared_cache=self.shared_cache  # CRITICAL: Pass shared cache to avoid duplicate creation
            )
        
        while self.running and not self.stop_event.is_set():
            try:
                gen_start = time.time()
                loop_count += 1
                
                # CRITICAL RATE CONTROL: Only synthesize at configured generation_rate Hz
                # Don't run as fast as possible (which would be 100s of times per second)
                # This prevents multiple synthesis calls with different GPS times
                time_until_next = self.interval - (gen_start - last_gen_time)
                if time_until_next > 0:
                    self.stop_event.wait(time_until_next)
                    gen_start = time.time()  # Update gen_start after waiting
                
                if not self.running:
                    break
                
                gen_time = time.time()
                last_gen_time = gen_time
                
                # Check if enough time has passed since last synthesis
                # This is a safety check to prevent synthesis faster than generation_rate
                if last_synthesis_time is not None:
                    time_since_synthesis = gen_time - last_synthesis_time
                    if time_since_synthesis < self.interval * 0.8:  # Less than 80% of target interval
                        # Too soon since last synthesis, skip this iteration
                        continue
                
                # Mark that we're about to synthesize
                last_synthesis_time = gen_time
                
                # Get current GPS time with FRACTIONAL SECONDS for accurate multi-observation handling
                # CRITICAL: USE NTRIP STREAM TIME REFERENCE, NOT SYSTEM CLOCK
                # The NTRIP stream provides authoritative GPS time from ephemeris metadata
                # System clock may be unsynchronized (off by hours), causing wrong satellite positions
                # 
                # PREFERENCE ORDER FOR OBSERVATION TIME:
                # 1. corrections.tt from SSRZ stream (ZM009) - MOST AUTHORITATIVE
                # 2. NTRIP input time (from ephemeris decoder)
                # 3. Skip generation if neither available
                
                gps_week = None
                gps_sow = None
                time_source = "NONE"
                
                # First priority: Try to use corrections.tt GPS time (SSRZ authority)
                with self.corrections_time_lock:
                    if self.corrections_gps_week is not None and self.corrections_gps_sow is not None:
                        # Corrections time available - check if it's fresh (within last 10 seconds)
                        time_since_corrections = time.time() - self._last_corrections_time_update
                        if time_since_corrections < 10.0:
                            # SSRZ time is fresh, use it as AUTHORITATIVE source
                            gps_week = self.corrections_gps_week
                            gps_sow = self.corrections_gps_sow
                            time_source = "CORRECTIONS.TT"
                
                # Second priority: Fall back to NTRIP time if corrections not available
                if gps_week is None:
                    with self.gps_time_lock:
                        if self.gps_week is not None and self.gps_sow is not None:
                            # NTRIP time available - check if it's fresh (within last 5 seconds)
                            time_since_update = time.time() - self._last_gps_time_update
                            if time_since_update < 5.0:
                                # NTRIP time is fresh, use it as fallback
                                gps_week = self.gps_week
                                gps_sow = self.gps_sow
                                time_source = "NTRIP"
                            else:
                                # NTRIP time is stale (>5s old)
                                # DO NOT fall back to system clock - skip this generation cycle
                                # Stale observations are worse than no observations
                                time_source = "NTRIP_STALE_SKIP"
                                gps_week = None
                
                # If no authoritative time is available, skip observation generation
                # (don't fall back to system clock which may be hours off!)
                if gps_week is None:
                    if loop_count % 50 == 0:
                        print(f"[VRS-GEN-TIMING] ⚠ Skipping observation generation: No authoritative time available (time_source={time_source})", file=sys.stderr, flush=True)
                    continue  # Skip this generation cycle, wait for time to be available
                
                if loop_count % 100 == 0:
                    print(f"[VRS-GEN-TIME] Using {time_source} GPS time: week={gps_week} sow={gps_sow:.1f}s", file=sys.stderr, flush=True)
                    # CRITICAL DIAGNOSTIC: Show ABSOLUTE time for comparison
                    abs_gps_time = gps_week * 604800.0 + gps_sow
                    print(f"[VRS-GEN-ABSOLUTE-TIME] GPS absolute time={abs_gps_time:.0f}s (source={time_source})", file=sys.stderr, flush=True)
                
                gps_sow_precise = gps_sow
                
                # GET SATELLITES FROM EPHEMERIS DECODER (not from RTKLIB cache!)
                # The decoder is the source of truth for which satellites have current ephemeris
                gps_sats = []
                glonass_sats = []
                galileo_sats = []
                beidou_sats = []
                
                if self.ephemeris_decoder:
                    # Get list of satellites from decoder
                    gps_sat_list = self.ephemeris_decoder.get_available_satellites('GPS')
                    glonass_sat_list = self.ephemeris_decoder.get_available_satellites('GLONASS')
                    galileo_sat_list = self.ephemeris_decoder.get_available_satellites('Galileo')
                    beidou_sat_list = self.ephemeris_decoder.get_available_satellites('BeiDou')
                    
                    # DEBUG: Log GPS satellite PRNs from decoder
                    if loop_count % 10 == 0 and gps_sat_list:
                        print(f"[DEBUG-SAT-LIST] GPS PRNs from decoder: {sorted(gps_sat_list)}", file=sys.stderr, flush=True)
                    
                    # Convert to (sat_id, elev, azim, cnr) tuples
                    # Elevation/azimuth will be computed by synthesizer from ephemeris
                    # CNR is estimated at 40 dBHz for all satellites
                    gps_sats = [(sat_id, 45.0, 0.0, 40.0) for sat_id in gps_sat_list]
                    glonass_sats = [(sat_id, 45.0, 0.0, 40.0) for sat_id in glonass_sat_list]
                    galileo_sats = [(sat_id, 45.0, 0.0, 40.0) for sat_id in galileo_sat_list]
                    beidou_sats = [(sat_id, 45.0, 0.0, 40.0) for sat_id in beidou_sat_list]
                else:
                    # Fallback: get from cached geometry (if decoder not available)
                    with self.geometry_lock:
                        gps_sats = [(int(sid), e, a, c) for sid, e, a, c in self.satellite_geometry['GPS']]
                        glonass_sats = [(int(sid), e, a, c) for sid, e, a, c in self.satellite_geometry['GLONASS']]
                        galileo_sats = [(int(sid), e, a, c) for sid, e, a, c in self.satellite_geometry['Galileo']]
                        beidou_sats = [(int(sid), e, a, c) for sid, e, a, c in self.satellite_geometry['BeiDou']]
                
                # DEBUG: Log current satellite geometry state
                if loop_count % 10 == 0:
                    print(f"[VRS-GEN-GEOM] GPS={len(gps_sats)} GLONASS={len(glonass_sats)} Galileo={len(galileo_sats)} BeiDou={len(beidou_sats)}", file=sys.stderr, flush=True)
                
                # LOG SATELLITE GEOMETRY TO DEBUG CSV (for comparison with RTKLIB)
                if HAS_SAT_DEBUGGER:
                    vrs_debugger = get_vrs_satellite_debugger()
                    if gps_sats:
                        vrs_debugger.log_satellite_geometry(gps_week, gps_sow, 'GPS', gps_sats)
                    if glonass_sats:
                        vrs_debugger.log_satellite_geometry(gps_week, gps_sow, 'GLONASS', glonass_sats)
                    if galileo_sats:
                        vrs_debugger.log_satellite_geometry(gps_week, gps_sow, 'Galileo', galileo_sats)
                    if beidou_sats:
                        vrs_debugger.log_satellite_geometry(gps_week, gps_sow, 'BeiDou', beidou_sats)
                    
                # Debug: Check if satellites are available
                total_sats = len(gps_sats) + len(glonass_sats) + len(galileo_sats) + len(beidou_sats)
                
                generated_count = 0
                sent_count = 0
                if not self.vrs_server:
                    if loop_count % 50 == 0:
                        print(f"[VRS-GEN] ⚠ VRS server is None!", file=sys.stderr, flush=True)
                    
                # Get observation cache for decoupled architecture
                cache = get_observation_cache()
                
                # Periodic statistics reporting (every 5 seconds)
                now = time.time()
                if now - last_report_time >= report_interval:
                    rate = (self.stats['generated'] / (now - last_report_time)) if (now - last_report_time) > 0 else 0
                    print(f"[VRS-GEN] Loop {loop_count} | Satellites: GPS={len(gps_sats)} GLONASS={len(glonass_sats)} GAL={len(galileo_sats)} BDS={len(beidou_sats)} Total={total_sats} | Generated: {self.stats['generated']} @ {rate:.1f} Hz | Sent: {self.stats['sent']}", file=sys.stderr, flush=True)
                    self.stats['generated'] = 0
                    self.stats['sent'] = 0
                    last_report_time = now
                
                # Only synthesize if we have satellites available
                # (don't send empty observations before geometry is loaded)
                if total_sats > 0:
                    # ===== CRITICAL: LOG TIME SOURCE COMPARISON =====
                    # Show if we're using corrections.tt (authoritative) or NTRIP (fallback)
                    # and estimate the time offset between the two sources
                    if loop_count % 20 == 0 and time_source != "NONE":
                        with self.corrections_time_lock:
                            with self.gps_time_lock:
                                # Get values with locks held
                                has_corrections = (self.corrections_gps_week is not None and 
                                                 self.corrections_gps_sow is not None)
                                has_ntrip = (self.gps_week is not None and self.gps_sow is not None)
                                
                                if has_corrections and has_ntrip:
                                    # Both time sources available - show the difference
                                    corrections_time_abs = self.corrections_gps_week * 604800.0 + self.corrections_gps_sow
                                    ntrip_time_abs = self.gps_week * 604800.0 + self.gps_sow
                                    time_offset = ntrip_time_abs - corrections_time_abs
                                    
                                    # Estimate orbital displacement from time offset
                                    # Satellites move at ~3.87 km/s in orbit
                                    sat_velocity = 3.87e3  # m/s
                                    orbital_displacement = abs(time_offset) * sat_velocity / 1000  # km
                                    
                                    if abs(time_offset) > 0.5:  # Only report if >0.5s difference
                                        print(f"[VRS-TIME-COMPARISON] corrections.tt={corrections_time_abs:.0f}s vs NTRIP={ntrip_time_abs:.0f}s | Δ={time_offset:+.1f}s | Using: {time_source} | Orbital_error_if_using_NTRIP: {orbital_displacement:+.1f}km",
                                              file=sys.stderr, flush=True)
                    
                    # Call synthesizer to generate RTCM messages (applies horizon masking, adds ephemeris corrections, etc.)
                    if self.synthesizer:
                        try:
                            # Get OSR corrections (if available) for pseudorange extrapolation
                            osr = None
                            osr_epoch = None
                            with self.osr_lock:
                                if self.osr is not None and self.osr_time_reference is not None:
                                    osr = self.osr
                                    osr_epoch = self.osr_time_reference
                            
                            # CRITICAL: Call synthesize_gps_observations() with GPS satellites only
                            # Use precise GPS SOW (with fractional seconds) for accurate multi-observation-per-sec handling
                            if gps_sats:
                                # DEBUG: Verify what time values we're actually passing
                                if loop_count % 20 == 0:
                                    gps_time_abs = gps_week * 604800.0 + gps_sow_precise
                                    print(f"[VRS-CALLING-SYNTH] About to call synthesize_gps_observations with gps_week={gps_week}, gps_sow_precise={gps_sow_precise:.1f}s (abs_time={gps_time_abs:.0f}s)", file=sys.stderr, flush=True)
                                rtcm_gps = self.synthesizer.synthesize_gps_observations(
                                    gps_week, gps_sow_precise, gps_sats, osr=osr, osr_epoch=osr_epoch
                                )
                                if rtcm_gps:
                                    generated_count += 1
                                    self.stats['generated'] += 1
                                    self.stats['sent'] += 1
                                    
                                    # CRITICAL FIX: Cache pre-synthesized RTCM messages
                                    # Server will relay these directly instead of re-synthesizing
                                    # This ensures GPS time stays consistent (no divergence from multiple fresh_time computations)
                                    mt1001, mt1002 = rtcm_gps
                                    rtcm_msg_dict = {}
                                    if mt1001:
                                        rtcm_msg_dict['mt1001'] = mt1001
                                    if mt1002:
                                        rtcm_msg_dict['mt1002'] = mt1002
                                    cache.update_rtcm_messages('GPS', gps_week, gps_sow_precise, rtcm_msg_dict)
                                
                                # Always update GPS cache regardless of synthesis result
                                cache.update_observations('GPS', gps_week, gps_sow_precise, gps_sats)
                            
                            # CRITICAL: Call synthesize_glonass_observations() with GLONASS satellites only
                            # This ensures GLONASS observations are properly encoded with GLONASS-specific time conversion
                            # Use precise GPS SOW (with fractional seconds) to avoid quantization issues
                            if glonass_sats:
                                rtcm_glonass = self.synthesizer.synthesize_glonass_observations(
                                    gps_week, gps_sow_precise, glonass_sats
                                )
                                if rtcm_glonass:
                                    generated_count += 1
                                    self.stats['generated'] += 1
                                    self.stats['sent'] += 1
                                    
                                    # CRITICAL FIX: Cache pre-synthesized RTCM messages
                                    # Server will relay these directly instead of re-synthesizing
                                    # This ensures GPS time stays consistent (no divergence from multiple fresh_time computations)
                                    mt1010, mt1012 = rtcm_glonass
                                    rtcm_msg_dict = {}
                                    if mt1010:
                                        rtcm_msg_dict['mt1010'] = mt1010
                                    if mt1012:
                                        rtcm_msg_dict['mt1012'] = mt1012
                                    cache.update_rtcm_messages('GLONASS', gps_week, gps_sow_precise, rtcm_msg_dict)
                                
                                # Always update GLONASS cache regardless of synthesis result
                                cache.update_observations('GLONASS', gps_week, gps_sow_precise, glonass_sats)
                        except Exception as e:
                            print(f"[VRS-GEN-ERROR] Error synthesizing observations: {type(e).__name__}: {e}", file=sys.stderr, flush=True)
                    
                    if galileo_sats:
                        try:
                            cache.update_observations('GALILEO', gps_week, gps_sow, galileo_sats)
                            generated_count += 1
                            self.stats['generated'] += 1
                        except Exception as e:
                            print(f"[VRS-GEN-ERROR] Error updating Galileo cache: {type(e).__name__}: {e}", file=sys.stderr, flush=True)
                else:
                    if loop_count % 100 == 0:
                        print(f"[VRS-GEN-DEBUG] Loop {loop_count}: No satellites available (total_sats={total_sats}), waiting for geometry update", file=sys.stderr, flush=True)
                
                # Update statistics
                gen_elapsed = time.time() - gen_time
                self.stats['last_generation_time'] = gen_elapsed
                self.stats['generation_times'].append(gen_elapsed)
                
                # Keep only last 100 generation times
                if len(self.stats['generation_times']) > 100:
                    self.stats['generation_times'].pop(0)
            
            except Exception as e:
                print(f"[VRS-GEN-ERROR] Unexpected error in generation loop: {type(e).__name__}: {e}", file=sys.stderr, flush=True)
                time.sleep(self.interval)
    
    @staticmethod
    def _utc_to_gps_time() -> Tuple[int, float]:
        """
        Convert current UTC time to GPS week and seconds of week.
        GPS epoch: Jan 6, 1980 00:00:00 UTC
        
        Returns:
            (gps_week, gps_sow) where sow is seconds of week (0-604800)
        """
        gps_epoch = datetime(1980, 1, 6, 0, 0, 0)
        utc_now = datetime.utcnow()
        delta = utc_now - gps_epoch
        
        total_seconds = delta.total_seconds()
        gps_week = int(total_seconds // 604800)
        gps_sow = total_seconds % 604800
        
        return gps_week, gps_sow
    
    def get_statistics(self) -> Dict:
        """Return current generation statistics."""
        return {
            'running': self.running,
            'rate': self.generation_rate,
            'generated': self.stats['generated'],
            'sent': self.stats['sent'],
            'last_gen_time_ms': self.stats['last_generation_time'] * 1000 if self.stats['last_generation_time'] else 0,
            'avg_gen_time_ms': (sum(self.stats['generation_times']) / len(self.stats['generation_times']) * 1000) if self.stats['generation_times'] else 0
        }
