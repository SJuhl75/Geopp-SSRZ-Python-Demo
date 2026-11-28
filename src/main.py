"""
    ---------------------------------------------------------------------------
    Copyright (C) 2020 Francesco Darugna <fd@geopp.de>  Geo++ GmbH,
                       Jannes B. Wübbena <jw@geopp.de>  Geo++ GmbH.
    A list of all the historical SSRZ Python Demonstrator contributors in
    CREDITS.info
    The first author has received funding from the European Union's
    Horizon 2020 research and innovation programme under the
    Marie Sklodowska-Curie Grant Agreement No 722023.
    ---------------------------------------------------------------------------

    This program is free software: you can redistribute it and/or modify
    it under the terms of the GNU Affero General Public License as published
    by the Free Software Foundation, either version 3 of the License, or
    (at your option) any LATer version.

    This program is distributed in the hope that it will be useful,
    but WITHOUT ANY WARRANTY; without even the implied warranty of
    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
    GNU Affero General Public License for more details.

    You should have received a copy of the GNU Affero General Public License
    aLONg with this program.  If not, see <https://www.gnu.org/licenses/>.
    ---------------------------------------------------------------------------
    Test script to use the SSRZ Python Demonstrator
    Input:
    - path       : SSRZ binary file path
    - f_in       : SSRZ binary file (i.e. "name.rtc" or "name.bin")
    - NAV_FILE   : RINEX 3.04 navigation file (e.g. BRDC*.rnx)
    - LAT        : user ellipsoidal LATitude [deg]
    - LON        : user ellipsoidal LONgitude [deg]
    - HEIGHT     : user ellipsoidal HEIGHT [m]
    - decoded_out: flag to request decoded msg in txt file output (0/1)
    - OUT_FOLDER : desired folder for the output, if not provided, i.e.==None,
                   the output folder will be 'path//SSRZ_demo//'
    - DECODE_ONLY: decode SSRZ messages without OSR conversion
    - GPSWEEK_START      :
      SOW_START          : set start time for OSR conversion. If both values are set
                           to zero the first decoded epoch will be used
    - GPSWEEK_END        :
      SOW_END            : set end time for OSR conversion. If both values are set to
                           zero the OSR conversion runs until the last decoded epoch
    - do_not_use_msg     : this list indicates which messages should be skipped from
                           decoding (and OSR conversion). Example 'ZM007' or 'RT'
    - do_not_use_gnss    : exclude GNSS ('G', 'R', 'E',...) from OSR conversion
    - print_ssi_after_msg: set a message ('GVI', 'RT',...) after which the OSR
                           conversion shall start. If this is not set, OSR
                           conversion and SSI output will be performed after
                           each received/decoded SSRZ message
    - CSV_OUT            : enables csv output with ssi after RT message
    - DO_SED             : enables solid Earth tides computation
    - ZERO_TIDE          : flag to consider zero tide system for solid Earth tides.
                           Default is a "conventional tide free" system,
                           in conformance with the IERS Conventions.
    Output:
    - name_ssr.txt    : txt file of the decoded SSRZ message
    - name_ssi.txt or
    - name_ssi.csv    : txt file with SSR influence on user location
    - name_gvi.txt    : txt file with computed global vtec ionospheric
                        parameters, e.g. pierce point
    - ssr             : decoded SSRZ parameters class
    - ssi             : class of computed ssr influence
"""
import os
import sys
import do_ssrz_demo
import urllib.request
import urllib.error
import subprocess
import tempfile
import time
import threading
from datetime import datetime, timedelta
try:
    from gepos_status import print_gepos_status
    GEPOS_STATUS_AVAILABLE = True
except ImportError:
    GEPOS_STATUS_AVAILABLE = False
try:
    from ntrip_server import NTRIPServer
    from rtcm_encoder import RTCMEncoder
    NTRIP_SERVER_AVAILABLE = True
except ImportError:
    NTRIP_SERVER_AVAILABLE = False

try:
    from vrs_geometry import get_default_vrs_position
    from vrs_corrections import VRSCorrectionProvider
    from vrs_ntrip_server import VRSNTRIPServer
    from vrs_ephemeris_filter import VRSEphemerisFilter
    VRS_MODULES_AVAILABLE = True
except ImportError:
    VRS_MODULES_AVAILABLE = False

# Global state for background BRDC download
brdc_download_state = {
    'success': False,
    'done': False,
    'status': 'pending',
    'attempt': 0,
    'max_attempts': 5
}

def _download_brdc_background(output_path, max_retries=5):
    """
    Background thread function to download BRDC with retry logic.
    Updates global brdc_download_state.
    """
    url = "https://igs.bkg.bund.de/root_ftp/NTRIP/BRDC/brdc_last.rnx.Z"
    temp_dir = tempfile.mkdtemp()
    
    for attempt in range(1, max_retries + 1):
        brdc_download_state['attempt'] = attempt
        brdc_download_state['status'] = f"Attempting {attempt}/{max_retries}"
        
        try:
            compressed_file = os.path.join(temp_dir, "brdc_last.rnx.Z")
            
            # Use urlopen with timeout instead of urlretrieve
            brdc_download_state['status'] = f"Downloading ({attempt}/{max_retries})"
            with urllib.request.urlopen(url, timeout=30) as response:
                with open(compressed_file, 'wb') as f:
                    f.write(response.read())
            
            # Decompress
            brdc_download_state['status'] = f"Decompressing"
            result = subprocess.run(
                ['uncompress', '-c', compressed_file],
                capture_output=True,
                timeout=30
            )
            
            if result.returncode == 0:
                with open(output_path, 'wb') as f:
                    f.write(result.stdout)
                brdc_download_state['success'] = True
                brdc_download_state['status'] = "Complete"
                brdc_download_state['done'] = True
                return True
            else:
                # Try gzip fallback
                try:
                    import gzip
                    with gzip.open(compressed_file, 'rb') as f:
                        data = f.read()
                    with open(output_path, 'wb') as f:
                        f.write(data)
                    brdc_download_state['success'] = True
                    brdc_download_state['status'] = "Complete"
                    brdc_download_state['done'] = True
                    return True
                except:
                    brdc_download_state['status'] = f"Decompression failed, retrying"
            
        except Exception as e:
            brdc_download_state['status'] = f"Error: {str(e)[:40]}"
            if attempt < max_retries:
                wait_time = 5 * attempt  # Progressive backoff
                time.sleep(wait_time)
            continue
    
    brdc_download_state['done'] = True
    brdc_download_state['success'] = False
    brdc_download_state['status'] = "Failed"
    return False

def start_brdc_download(output_path, max_retries=5):
    """
    Start BRDC download in background thread.
    Returns immediately; use brdc_download_state to check progress.
    """
    brdc_download_state['success'] = False
    brdc_download_state['done'] = False
    brdc_download_state['status'] = 'pending'
    brdc_download_state['attempt'] = 0
    brdc_download_state['max_attempts'] = max_retries
    
    thread = threading.Thread(
        target=_download_brdc_background,
        args=(output_path, max_retries),
        daemon=True
    )
    thread.start()
    return thread

def download_brdc_with_retry(output_path, max_retries=5):
    """
    Download BKG BRDC broadcast ephemeris with retry logic (blocking).
    Handles network timeouts and connection issues.
    """
    url = "https://igs.bkg.bund.de/root_ftp/NTRIP/BRDC/brdc_last.rnx.Z"
    temp_dir = tempfile.mkdtemp()
    
    for attempt in range(1, max_retries + 1):
        try:
            print(f"[NAV] Downloading BRDC ephemeris (attempt {attempt}/{max_retries})...", end=' ', flush=True)
            
            compressed_file = os.path.join(temp_dir, "brdc_last.rnx.Z")
            
            # Use urlopen with timeout instead of urlretrieve
            with urllib.request.urlopen(url, timeout=30) as response:
                with open(compressed_file, 'wb') as f:
                    f.write(response.read())
            
            size_mb = os.path.getsize(compressed_file) / (1024 * 1024)
            print(f"✓ ({size_mb:.2f} MB)")
            
            # Decompress
            print(f"[NAV] Decompressing...", end=' ', flush=True)
            result = subprocess.run(
                ['uncompress', '-c', compressed_file],
                capture_output=True,
                timeout=30
            )
            
            if result.returncode == 0:
                with open(output_path, 'wb') as f:
                    f.write(result.stdout)
                size_mb = os.path.getsize(output_path) / (1024 * 1024)
                print(f"✓ ({size_mb:.2f} MB)")
                print(f"[NAV] Saved to {output_path}")
                return True
            else:
                # Try gzip fallback
                try:
                    import gzip
                    with gzip.open(compressed_file, 'rb') as f:
                        data = f.read()
                    with open(output_path, 'wb') as f:
                        f.write(data)
                    size_mb = os.path.getsize(output_path) / (1024 * 1024)
                    print(f"✓ ({size_mb:.2f} MB, via gzip)")
                    print(f"[NAV] Saved to {output_path}")
                    return True
                except:
                    pass
            
            print("✗ Decompression failed")
            
        except Exception as e:
            print(f"✗ Error: {e}")
            if attempt < max_retries:
                wait_time = 5 * attempt
                print(f"[NAV] Retrying in {wait_time}s...")
                time.sleep(wait_time)
            continue
    
    print(f"[ERROR] Failed to download BRDC after {max_retries} attempts")
    return False

def check_and_update_brdc(file_path, max_age_hours=2, max_retries=5):
    """
    Check if BRDC file exists and is fresh (< max_age_hours old).
    If not, download a fresh copy.
    Returns True if file is available and fresh, False otherwise.
    """
    if os.path.exists(file_path):
        # Check file age
        file_mod_time = os.path.getmtime(file_path)
        file_age = datetime.now() - datetime.fromtimestamp(file_mod_time)
        age_hours = file_age.total_seconds() / 3600
        
        if age_hours < max_age_hours:
            print(f"[NAV] Using existing file ({age_hours:.1f}h old)")
            return True
        else:
            print(f"[NAV] File is {age_hours:.1f}h old (threshold: {max_age_hours}h), downloading fresh copy...")
            return download_brdc_with_retry(file_path, max_retries)
    else:
        print(f"[NAV] File not found, downloading...")
        return download_brdc_with_retry(file_path, max_retries)

# =============================================================================
#                         Input and output file names
# =============================================================================
full_path = os.path.realpath(__file__)
current_dir = os.path.dirname(full_path)
PATH = os.path.join(current_dir, '..', 'test_data')
os.chdir(PATH)
OUT_FOLDER = None
NAV_FILE = None

# testdata
#SSRZ_FILE = 'FRA1060i.ssz'
#NAV_FILE = "BRDC00IGS_R_20230600000_01D_MN.rnx"
#LAT = 52.5
#LON = 9.5
#HEIGHT = 100.0

# Oslo
#SSRZ_FILE = 'HYPOS_SSRZ_SOER_0812-12-13.ssz'
#NAV_FILE = 'BRDC00IGS_R_20243430000_01D_MN.rnx'
#LAT = 59.5
#LON = 10.4
#HEIGHT = 40

# trom
#SSRZ_FILE = 'HYPOS_SSRZ_NORD_11-12.ssz'
#NAV_FILE = 'BRDC00IGS_R_20242960000_01D_MN.rnx'
#LAT = 69.4
#LON = 18.5
#HEIGHT = 40

#hanc
#SSRZ_FILE = 'HYPOS_SSRZ_NORD_11-12.ssz'
#NAV_FILE = 'BRDC00IGS_R_20242960000_01D_MN.rnx'
#LAT = 69.84382
#LON = 19.62615
#HEIGHT = 50

#somm
#SSRZ_FILE = 'HYPOS_SSRZ_NORD_11-12.ssz'
#NAV_FILE = 'BRDC00IGS_R_20242960000_01D_MN.rnx'
#LAT = 69.63763
#LON = 18.00415
#HEIGHT = 41.7

# For NTRIP streaming, use format: ntrip://mountpoint@caster_host:port
# Example: SSRZ_FILE = 'ntrip://ZSS-SSRZ-BRST-DE@caster.gepos.sapos.de:2101'
# Use local test file for testing:
SSRZ_FILE = 'ntrip://ZSS-SSRZ-BRST-DE@caster.gepos.sapos.de:2101'
#SSRZ_FILE = '../test_data/FRA1060i.ssz'
#NAV_FILE = '../test_data/BRDC00IGS_R_20251460000_01D_MN.rnx'
#NAV_FILE = '../test_data/BRDC00IGS_R_20230600000_01D_MN.rnx'
#NAV_FILE = '../test_data/brdc_last.rnx' #testeph.rnx' #galileo_ephemeris.rnx #BRDC00IGS_R_20251460000_01D_MN.rnx'
NAV_FILE = 'ntrip://caster.gepos.sapos.de:2101/ZSS-EPH-DE'
LAT    =  49.0589 # RTKRCV Mannheim position
#49.059 # 52.5 # 69.66272
LON    =   8.791 # RTKRCV Mannheim position
HEIGHT = 253.8   # RTKRCV WGS84 ellipsoidal height (previously 236m or 100.0m)


# Date-time settings
GPSWEEK_START = 0
SOW_START = 0
GPSWEEK_END = 0
SOW_END = 0

# =============================================================================
#                         Download BRDC Ephemeris (Background)
# =============================================================================

# Check GEPOS status before starting
if GEPOS_STATUS_AVAILABLE:
    print("[MAIN] Checking GEPOS service status...", file=sys.stderr, flush=True)
    try:
        print_gepos_status(hours_back=24)
    except Exception as e:
        print(f"[MAIN] ⚠ Could not check GEPOS status: {e}", file=sys.stderr, flush=True)

print("[MAIN] Checking NAV file availability...")
nav_file_path = os.path.join(PATH, 'brdc_last.rnx')

# Preserve NTRIP stream URL if configured
ntrip_eph_url = NAV_FILE if NAV_FILE and NAV_FILE.lower().startswith('ntrip://') else None

# Start background download
brdc_thread = None
if not os.path.exists(nav_file_path):
    print("[NAV] File not found, starting background download...")
    brdc_thread = start_brdc_download(nav_file_path, max_retries=5)
else:
    # Check if existing file is fresh
    file_mod_time = os.path.getmtime(nav_file_path)
    file_age = datetime.now() - datetime.fromtimestamp(file_mod_time)
    age_hours = file_age.total_seconds() / 3600
    
    if age_hours < 2:
        print(f"[NAV] Using existing file ({age_hours:.1f}h old)")
    else:
        print(f"[NAV] File is {age_hours:.1f}h old, starting background update...")
        brdc_thread = start_brdc_download(nav_file_path, max_retries=5)

# Use NTRIP stream if configured, otherwise use file
if ntrip_eph_url:
    NAV_FILE = ntrip_eph_url
    print(f"[NAV] Using NTRIP ephemeris stream: {ntrip_eph_url}")
else:
    NAV_FILE = nav_file_path

# Helper function to get ephemeris status indicator
def get_eph_status():
    """Return current ephemeris download status for progress line"""
    if not brdc_download_state['done']:
        # Still downloading
        att = brdc_download_state.get('attempt', 0)
        max_att = brdc_download_state.get('max_attempts', 5)
        status = brdc_download_state.get('status', 'pending')
        return f"eph: {att}/{max_att} ({status})"
    elif brdc_download_state['success']:
        # Download complete and successful
        return "eph: ✓"
    elif os.path.exists(nav_file_path):
        # Download failed but file exists
        return "eph: ✗ (using old)"
    else:
        # Download failed and no file
        return "eph: ✗"

# Print initial status
print(f"[MAIN] {get_eph_status()}")
print("[MAIN] Starting SSRZ stream processing (ephemeris will be loaded when available)...")
# https://gepos.sapos.de/status/ Check web for service status?

# decode only flag
DECODE_ONLY = 0

# skip SSRZ message(s)
do_not_use_msg = []

# skip GNSS
do_not_use_gnss = []

# print ssi after reception of message
print_ssi_after_msg = ["GT"]

# csv format for ssi output
CSV_OUT = True

# Solid Earth Tides
DO_SED = True
ZERO_TIDE = True

# Debug flag to enable detailed debug messages
DEBUG_MODE = True

# Debug flag for NTRIP ephemeris messages ([NTRIP-EPH-FRAME], [DECODE-1019-GPS], etc.)
# Set to True to see detailed ephemeris reception and decoding messages
# Set to False to reduce terminal noise when running long sessions
DEBUG_NTRIP_EPH = False

# =============================================================================
#                        Local NTRIP Server Configuration
# =============================================================================
# Enable local NTRIP server to stream RTCM corrections to RTKLIB clients
ENABLE_NTRIP_SERVER = True
NTRIP_SERVER_HOST = 'localhost'
NTRIP_SERVER_PORT = 2102
NTRIP_MOUNTPOINT = 'SSRZ-SSR'

# Stream these RTCM message types (modify as needed)
RTCM_MESSAGE_TYPES = [
    1057,  # GPS Orbit
    1058,  # GPS Clock
    1060,  # GPS Orbit+Clock Combined
    1063,  # GLONASS Orbit
    1064,  # GLONASS Clock
    1066,  # GLONASS Orbit+Clock Combined
]

# Initialize NTRIP server
ntrip_server = None
rtcm_encoder = None

if ENABLE_NTRIP_SERVER and NTRIP_SERVER_AVAILABLE:
    print(f"[NTRIP] Initializing local NTRIP server on {NTRIP_SERVER_HOST}:{NTRIP_SERVER_PORT}", flush=True)
    ntrip_server = NTRIPServer(host=NTRIP_SERVER_HOST, port=NTRIP_SERVER_PORT, max_clients=100)
    rtcm_encoder = RTCMEncoder()
    
    if ntrip_server.start():
        print(f"[NTRIP] ✓ Server started", flush=True)
        print(f"[NTRIP] Clients can connect to: ntrip://{NTRIP_SERVER_HOST}:{NTRIP_SERVER_PORT}/{NTRIP_MOUNTPOINT}", flush=True)
        print(f"[NTRIP] For RTKLIB: Input stream = ntrip://localhost:2102/SSRZ-SSR", flush=True)
    else:
        print("[NTRIP] ✗ Failed to start NTRIP server", flush=True)
        ntrip_server = None
elif ENABLE_NTRIP_SERVER and not NTRIP_SERVER_AVAILABLE:
    print("[NTRIP] ⚠ NTRIP server modules not available (ntrip_server.py, rtcm_encoder.py)")
else:
    print("[NTRIP] Server disabled (set ENABLE_NTRIP_SERVER=True to enable)")

# =============================================================================
#              Virtual Reference Station (VRS) Configuration
# =============================================================================
# Enable Virtual Reference Station generation and streaming
ENABLE_VRS = True  # Set to True to enable VRS

# VRS uses gridded corrections from SSRZ stream
# Position: Centroid of triangle around Mannheim (49.0667N, 8.8E)
VRS_AUTO_POSITION = True  # Calculate from geometry, or set manually:
# VRS_LAT = 49.0667
# VRS_LON = 8.8
# VRS_HEIGHT = 100.0

# VRS observation synthesis configuration
VRS_NTRIP_HOST = 'localhost'
VRS_NTRIP_PORT = 2103  # Different from SSRZ NTRIP (2102)
VRS_NTRIP_MOUNTPOINT = '/VRS'

# VRS observation interval tuning (seconds)
VRS_OBS_INTERVAL = 0.2  # Send observations every 200ms (5 Hz, matches RTKLIB)
                        # Use 1.0 for balanced throughput vs latency
                        # Use 0.1 for 10 Hz (was previous default)

# VRS ephemeris debugging
VRS_EPH_DEBUG = False   # Set to True to see satellite availability
VRS_EPH_JSON_FILE = 'ephemeris_status.json'  # JSON file written every 5 seconds (set to None to disable)

# RTCM Message Type Selection
# MT1002_EN: True  = Use MT1002 (GPS L1-only, 74 bits/sat, TESTED & WORKING)
#            False = Use MT1004 (GPS L1+L2 Extended, 125 bits/sat, dual-frequency)
# 
# MT1002 Status: ✅ WORKING - Clean 4-satellite reception, no corruption
#   - Frame size: ~50 bytes
#   - Satellites: L1 C/A only (1C signal)
#   - Documentation: docs/MT1002_IMPLEMENTATION.md
#   - RECOMMENDED: Keep MT1002 until positioning works
#
# MT1004 Status: ❌ BROKEN - Elevation angle encoding corrupted
#   - Frame size: ~82 bytes (125 bits/sat vs 74 bits/sat)
#   - Satellites: L1 C/A (1C) + L2 Semi-codeless (2W)
#   - Issue: RTKLIB sees el=285.4° instead of 19.55° (sign/phase encoding bug)
#   - Root cause: L2 PR_diff or phase encoding is corrupting bitstream
#   - Status: Needs MT1004 encoder debugging in vrs_observations.py
MT1002_EN = True  # SWITCHED: Using MT1002 (L1-only) to work around MT1004 encoding bug

# Ephemeris submission control
# VRS_SUBMIT_EPH: True  = Filter ephemeris for satellites in current observations
#                 False = Forward ALL ephemeris without filtering
# 
# Filtering ephemeris reduces bandwidth but may drop important data
# Set to False to pass all ephemeris messages through without any filtering
VRS_SUBMIT_EPH = False  # DISABLED: Let all ephemeris pass through without filtering

# Multi-constellation support
VRS_CONSTELLATIONS = {
    'gps': True,        # GPS (MT1001/1002)
    'glonass': False,    # GLONASS (MT1009/1010) 
    'galileo': False     # Galileo (MT1021/1022)
}

# Initialize VRS components
vrs_server = None
vrs_correction_provider = None
vrs_eph_filter = None  # Ephemeris filter for selective forwarding
vrs_obs_synth = None  # VRS observation synthesizer
vrs_obs_generator = None  # High-rate observation generator

if ENABLE_VRS:
    if not VRS_MODULES_AVAILABLE:
        print("[VRS] ⚠ VRS modules not available (vrs_geometry.py, vrs_corrections.py, vrs_ntrip_server.py)")
    else:
        try:
            # Initialize ephemeris filter (now forwards ALL ephemeris)
            # REFACTORED: With perfect ZSS-EPH-DE stream (100000 bp fitness),
            # selective filtering is disabled to ensure RTKLIB gets complete initialization data
            vrs_eph_filter = VRSEphemerisFilter(enabled=VRS_SUBMIT_EPH)
            print(f"[VRS-EPH] Ephemeris forwarding: ALL messages (filtering unconditionally DISABLED for ZSS-EPH-DE)", flush=True)
            print(f"[VRS-EPH] Rationale: Perfect stream quality eliminates need for selective filtering", flush=True)
            
            # Get VRS position - SYNCHRONIZED WITH ROVER POSITION (LAT/LON/HEIGHT)
            # VRS observations must be synthesized from the same position for geometric consistency
            vrs_lat = LAT
            vrs_lon = LON
            vrs_height = HEIGHT
            
            print(f"[VRS] Initializing Virtual Reference Station", flush=True)
            print(f"[VRS] Position: {vrs_lat:.6f}°, {vrs_lon:.6f}°, {vrs_height:.1f}m (SYNCHRONIZED with rover)", flush=True)
            
            # Create shared RTKLIB cache ONCE at app level (CRITICAL FIX FOR DUPLICATE INSTANCES)
            # This avoids multiple instances creating separate caches with different populations
            # The cache is shared to all VRSObservationSynthesizer instances via shared_cache parameter
            from vrs_observations import VRSObservationSynthesizer
            from rtklib_sat_cache_v2 import RTKLibSatelliteCacheV2
            import time as time_module
            
            shared_rtklib_cache = None
            try:
                shared_rtklib_cache = RTKLibSatelliteCacheV2()
                shared_rtklib_cache.start()  # Non-blocking: starts background reader thread
                print(f"[VRS] Waiting for RTKLIB cache to populate (3-5 seconds for full constellation)...", flush=True)
                last_sat_count = 0
                stable_count = 0
                for wait_count in range(20):  # Wait up to 10 seconds
                    time_module.sleep(0.5)
                    current_sat_count = len(shared_rtklib_cache.satellites)
                    
                    if current_sat_count == last_sat_count:
                        stable_count += 1
                        if stable_count >= 2:
                            break
                    else:
                        stable_count = 0
                    last_sat_count = current_sat_count
                    
                    if wait_count % 4 == 0:  # Log every 2 seconds
                        print(f"[VRS] ...cache status: {current_sat_count} satellites, {shared_rtklib_cache.message_count} messages", flush=True)
                
                sat_count = len(shared_rtklib_cache.satellites)
                msg_count = shared_rtklib_cache.message_count
                print(f"[VRS] ✓ Shared RTKLIB cache initialized: {sat_count} satellites, {msg_count} messages", flush=True)
            except Exception as e:
                print(f"[VRS] Warning: Could not initialize shared RTKLIB cache: {e}", flush=True)
                shared_rtklib_cache = None
            
            # Create correction provider
            vrs_correction_provider = VRSCorrectionProvider(vrs_lat, vrs_lon, vrs_height)
            
            # Create and start NTRIP server
            vrs_server = VRSNTRIPServer(
                host=VRS_NTRIP_HOST,
                port=VRS_NTRIP_PORT,
                vrs_lat=vrs_lat,
                vrs_lon=vrs_lon,
                vrs_height=vrs_height,
                mountpoint=VRS_NTRIP_MOUNTPOINT,
                max_clients=100,  # Allow more concurrent clients
                shared_cache=shared_rtklib_cache  # CRITICAL: Pass shared cache
            )
            
            vrs_server.start()
            print(f"[VRS] ✓ Server started on {VRS_NTRIP_HOST}:{VRS_NTRIP_PORT}{VRS_NTRIP_MOUNTPOINT}", flush=True)
            print(f"[VRS] For RTKLIB: ntrip://{VRS_NTRIP_HOST}:{VRS_NTRIP_PORT}{VRS_NTRIP_MOUNTPOINT}", flush=True)
            
            # Send MT1005 (reference station position) to RTKLIB immediately
            # This tells RTKLIB where the base station (VRS) is located
            # Pass shared_cache to avoid duplicate cache instantiation
            vrs_obs_synth = VRSObservationSynthesizer(
                vrs_lat, vrs_lon, vrs_height, 
                use_mt1004=(not MT1002_EN),
                shared_cache=shared_rtklib_cache  # CRITICAL: Use app-level cache
            )
            # Ensure server uses the same synthesizer (for MT1004 selection)
            try:
                if vrs_server:
                    vrs_server.set_synthesizer(vrs_obs_synth)
            except Exception:
                pass
            mt1005 = vrs_obs_synth.synthesize_reference_station_position()
            # MT1005 is sent by server on-demand, no need to stream separately
            # (Server queries cache and synthesizes messages on-demand)
            # vrs_server.stream_rtcm_message(mt1005)  # Deprecated in decoupled architecture
            print(f"[VRS] ✓ MT1005 (reference station position) configured in server", flush=True)
            
            # Create and start high-rate observation generator (5 Hz, matches RTKLIB update rate)
            from vrs_observation_generator import VRSObservationGenerator
            vrs_obs_generator = VRSObservationGenerator(
                vrs_lat=vrs_lat,
                vrs_lon=vrs_lon,
                vrs_height=vrs_height,
                generation_rate=5.0,  # 5 Hz (matches RTKLIB)
                vrs_server=vrs_server,
                shared_cache=shared_rtklib_cache,  # For debugging/comparison only
                ephemeris_decoder=None  # Will be set after ephemeris stream starts
            )
            vrs_obs_generator.set_synthesizer(vrs_obs_synth)  # Set BEFORE starting
            vrs_obs_generator.start()  # Start AFTER synthesizer is set
            print(f"[VRS] ✓ High-rate observation generator started (5 Hz, matches RTKLIB)", flush=True)
        except Exception as e:
            print(f"[VRS] ✗ Failed to initialize VRS: {e}", flush=True)
            import traceback
            traceback.print_exc()
            vrs_server = None
            vrs_correction_provider = None
            vrs_obs_generator = None
else:
    print("[VRS] Disabled (set ENABLE_VRS=True to enable)", flush=True)

# =============================================================================
#                                Call
# =============================================================================
[ssr, ssi] = do_ssrz_demo.ssrz_demo(SSRZ_FILE, [LAT, LON, HEIGHT], NAV_FILE,
                                    DECODE_ONLY,
                                    OUT_FOLDER,
                                    GPSWEEK_START, SOW_START,
                                    GPSWEEK_END, SOW_END, do_not_use_msg,
                                    do_not_use_gnss, print_ssi_after_msg,
                                    CSV_OUT, DO_SED, ZERO_TIDE, DEBUG_MODE,
                                    brdc_download_state=brdc_download_state,
                                    ntrip_server=ntrip_server,
                                    rtcm_encoder=rtcm_encoder,
                                    enable_vrs=ENABLE_VRS,
                                    vrs_correction_provider=vrs_correction_provider,
                                    vrs_server=vrs_server,
                                    vrs_constellations=VRS_CONSTELLATIONS,
                                    vrs_obs_interval=VRS_OBS_INTERVAL,
                                    vrs_obs_generator=vrs_obs_generator,
                                    vrs_mt1002_en=MT1002_EN,
                                    vrs_eph_filter=vrs_eph_filter,
                                    vrs_obs_synth=vrs_obs_synth,
                                    eph_debug=VRS_EPH_DEBUG,
                                    eph_json_file=VRS_EPH_JSON_FILE,
                                    debug_ntrip_eph=DEBUG_NTRIP_EPH)

# Shutdown VRS observation generatorS
if vrs_obs_generator and vrs_obs_generator.running:
    print("[VRS] Stopping high-rate observation generator...", flush=True)
    vrs_obs_generator.stop()

# Shutdown NTRIP servers
if ntrip_server and ntrip_server.running:
    print("[NTRIP] Streaming complete, shutting down SSRZ NTRIP server...")
    ntrip_server.stop()
    stats = ntrip_server.get_stats()
    print(f"[NTRIP] Server served {stats['clients']} clients")

if vrs_server and vrs_server.is_running:
    print("[VRS] Streaming complete, shutting down VRS server...")
    vrs_server.stop()
    stats = vrs_server.get_statistics()
    print(f"[VRS] Server served {stats['current_clients']} clients, sent {stats['messages_sent']} messages")


# Print SSI summary in structured format
if False is True and ssi is not None and len(ssi) > 0:
    print("\n" + "="*80)
    print("SSI (SSR Influence) SUMMARY")
    print("="*80)
    for idx, osr in enumerate(ssi):
        if osr is None:
            continue
        print(f"\n[OSR Object #{idx}]")
        print(f"  Week: {osr.week}")
        print(f"  Epoch: {osr.epoch}")
        print(f"  Satellites processed: {len(osr.sats) if hasattr(osr, 'sats') else 'N/A'}")
        print(f"  Data categories:")
        for attr in ['orb', 'clk', 'clk_hr', 'cbias', 'pbias', 'gsi', 'rsi', 
                     'gri', 'grt', 'rt', 'gt', 'wup', 'shap', 'el', 'az']:
            if hasattr(osr, attr):
                val = getattr(osr, attr)
                if isinstance(val, list):
                    print(f"    - {attr}: {len(val)} entries")
                else:
                    print(f"    - {attr}: {type(val).__name__}")
    print("\n" + "="*80)
else:
    print("[INFO] No SSI data available")

# Write final GeoJSON file with all collected coordinates
try:
    import ssrz_decoder
    if len(ssrz_decoder.unique_coordinates) > 0:
        if ssrz_decoder.write_geojson():
            print("[Final Output] GeoJSON file written to ssrz_grid.geojson")
        else:
            print("[Final Output] No new grid points to write (file already up to date)")
    else:
        print("[Final Output] No grid points collected, skipping GeoJSON file creation")
except Exception as e:
    print(f"[Warning] Could not write final GeoJSON file: {e}")

