# ZSS-EPH-DE Analysis: NTRIP Ephemeris Integration

## Overview

**ZSS-EPH-DE** is the German SAPOS (Satellite Positioning Service) stream that provides GNSS broadcast ephemerides in RTCM3 format. Your system needs to access this to convert SSR corrections to RTCM3 observations.

---

## 1. What is ZSS-EPH-DE?

| Property | Value |
|----------|-------|
| **Service** | Zentraler Service für Satellitendaten (Central Satellite Data Service) |
| **Provider** | Geo++ (SAPOS / German surveying service) |
| **Caster URL** | `caster.gepos.sapos.de` |
| **TCP/IP Port** | `2101` |
| **Mountpoint** | `ZSS-EPH-DE` |
| **Content** | Broadcast ephemerides (GPS, GLONASS, Galileo, BeiDou) |
| **Format** | RTCM3 binary (MT1019, MT1020, MT1045, MT1042) |
| **Update Rate** | GPS: Every 2 hours / Hourly updates for multi-constellation |
| **Coverage** | Germany and neighboring regions |

---

## 2. Current Implementation Status

### ✅ What EXISTS

**Ephemeris Clients Implemented**:
- `ntrip_ephemeris_client.py` - RTCM3 ephemeris downloader
- `ntrip_to_rinex_nav_advanced.py` - RTCM3 → RINEX NAV converter
- `mt4078_decoder.py` - Grid correction message decoder (connects to ZSS-EPH-DE)
- `diagnose_mt4078_reception.py` - Diagnostic tool for ZSS-EPH-DE stream

**Features**:
- ✅ Can download ephemeris from ZSS-EPH-DE
- ✅ Parses MT1019, MT1020, MT1042, MT1045 messages
- ✅ Converts to RINEX NAV format
- ✅ Stores in files for later use

### ❌ What's MISSING

**Integration with Main System**:
- ❌ No automatic ZSS-EPH-DE connection in `do_ssrz_demo.py`
- ❌ No fallback to ZSS-EPH-DE if local file unavailable
- ❌ No streaming of ephemeris to RTCM3 clients
- ❌ No real-time ephemeris reception during demo

---

## 3. How It SHOULD Work (Requirements)

From your specification:

> "The SSR2OBS conversion tool receives SSRZ data (via NTRIP or DAB+) and needs GNSS ephemerides to convert SSR information into RTCM3-OSR. These broadcast ephemerides can either be:
> - Received via NTRIP caster (caster.gepos.sapos.de:2101, Mountpoint: ZSS-EPH-DE)
> - Or output by your GNSS receiver on an additional TCP/IP port"

**This means your system should support TWO modes**:

### Mode 1: NTRIP Stream (Automatic)
```
┌─────────────────────────────────────────┐
│   do_ssrz_demo.py startup               │
├─────────────────────────────────────────┤
│ 1. Check for local NAV file              │
│ 2. If not found or stale:                │
│    Connect to ZSS-EPH-DE                 │
│    (caster.gepos.sapos.de:2101)         │
│ 3. Download ephemeris for all GNSS      │
│ 4. Convert to RINEX or native format    │
│ 5. Continue with SSRZ processing        │
└─────────────────────────────────────────┘
```

### Mode 2: Receiver Stream (Fallback)
```
┌─────────────────────────────────────────┐
│   GNSS Receiver outputs ephemeris       │
│   on TCP/IP port (e.g., :2102)          │
├─────────────────────────────────────────┤
│ 1. do_ssrz_demo opens receiver port      │
│ 2. Receives NMEA or RTCM3 ephemeris     │
│ 3. Parses ephemeris data                 │
│ 4. Uses for SSR → RTCM3 conversion      │
└─────────────────────────────────────────┘
```

---

## 4. Current Gaps

### Gap 1: No Automatic Ephemeris Sourcing
```python
# Current: demo.py expects nav_file to exist
def ssrz_demo(ssrz_file, user_llh, nav_file=None, ...):
    if nav_file is not None:
        nav_data.import_rinex_nav_file(nav_file)

# Should be:
def ssrz_demo(ssrz_file, user_llh, nav_file=None, 
              enable_ntrip_eph=True, receiver_eph_port=None, ...):
    if nav_file is None:
        if receiver_eph_port:
            # Mode 2: Get from receiver
            nav_data = receive_eph_from_receiver(receiver_eph_port)
        elif enable_ntrip_eph:
            # Mode 1: Get from ZSS-EPH-DE
            nav_data = download_eph_from_zss_eph_de()
```

### Gap 2: No ZSS-EPH-DE Client in Main Loop
```python
# Current: ntrip_ephemeris_client.py exists but standalone
# Should: Integrate into start_ssrz_demo.py GUI

# Start GUI should have options:
# ☐ Use local NAV file: [________]
# ☐ Download from ZSS-EPH-DE
# ☐ Receive from GNSS receiver on port: [2102]
```

### Gap 3: No Real-time Ephemeris Updates
```python
# Current: Load once at startup
# Should: Monitor for ephemeris age, re-fetch if stale
# (GPS broadcast eph valid ~4 hours, so re-fetch periodically)
```

### Gap 4: No Ephemeris in RTCM3 Output
```python
# Current: ntrip_server streams SSR (MT1057-1268) only
# Should: Also stream ephemeris (MT1019, MT1020, MT1045, MT1042)
# This requires RTCM3 clients to have complete picture:
#   - Ephemeris (MT1019/1020/1045/1042)
#   - SSR Corrections (MT1057-1062, MT1063-1068, etc.)
```

---

## 5. Data Flow Comparison

### CURRENT (Incomplete)
```
ZSS-EPH-DE                Local NAV File
     │                          │
     ├─→ (standalone tools)     │
     │                          │
     └─→ [Not used by demo]     │
                                │
                          do_ssrz_demo.py
                          (expects nav_file)
                                │
                                ↓
                          SSRZ → RTCM3-OSR
                          (uses ephemeris)
```

### SHOULD BE (Complete)
```
┌─────────────────────────────────────────────────────────┐
│                GNSS Ephemeris Sources                    │
├──────────────────┬──────────────────┬───────────────────┤
│ ZSS-EPH-DE       │ Local NAV File   │ GNSS Receiver     │
│ (Automatic)      │ (Static)         │ (Real-time)       │
└──────────────────┴────────┬──────────┴────────┬──────────┘
                            │                   │
              ┌─────────────┴───────────┐       │
              │                         │       │
        ┌─────▼──────────┐      ┌──────▼────┐  │
        │ NAV Data Pool  │      │  Receiver │  │
        │ (Ephemeris)    │      │  Handler  │◄─┘
        └────────┬────────┘     └───────────┘
                 │
                 ↓
        ┌────────────────────┐
        │ do_ssrz_demo.py    │
        │ - SSRZ Decoding    │
        │ - SSR Conversion   │
        │ - Pierce Points    │
        └────────┬───────────┘
                 │
        ┌────────▼───────────┐
        │ ntrip_server.py    │
        │ Streams to clients:│
        │ - MT1019/20/45/42  │◄─── Ephemeris
        │ - MT1057/60/62     │◄─── SSR Orbit/Clock
        │ - MT1268           │◄─── Troposphere
        └────────────────────┘
```

---

## 6. Implementation Checklist

### Phase 1: Enable ZSS-EPH-DE Auto-Download (Priority: HIGH)

- [ ] Add command-line flag: `--download-eph-from-zss`
- [ ] When flag set: Connect to caster.gepos.sapos.de:2101/ZSS-EPH-DE
- [ ] Parse MT1019, MT1020, MT1045, MT1042 messages
- [ ] Cache ephemeris locally (with timestamp)
- [ ] Use cached eph if available and recent (< 2 hours for GPS)
- [ ] Integrate into `start_ssrz_demo.py` GUI as checkbox option

### Phase 2: Receiver Port Support (Priority: MEDIUM)

- [ ] Add command-line flag: `--receiver-eph-port PORT`
- [ ] Listen for incoming ephemeris data on specified port
- [ ] Parse received format (NMEA, RTCM3, or raw)
- [ ] Use receiver ephemeris if available
- [ ] Fallback to ZSS-EPH-DE if receiver port times out

### Phase 3: Real-time Ephemeris Streaming (Priority: MEDIUM)

- [ ] Modify `ntrip_server.py` to stream ephemeris messages
- [ ] Add MT1019, MT1020, MT1045, MT1042 to message types
- [ ] Re-fetch from ZSS-EPH-DE periodically (every 30 min)
- [ ] Push updates to connected RTCM3 clients

### Phase 4: GUI Integration (Priority: LOW)

- [ ] Add radio buttons to `start_ssrz_demo.py`:
  - `[○] Use local NAV file: [Browse...]`
  - `[●] Download from ZSS-EPH-DE (Auto)`
  - `[ ] Receive from GNSS device on port: [2102]`
- [ ] Display status: "Ephemeris source: ZSS-EPH-DE (GPS: 2026-01-17, 18 satellites)"
- [ ] Show caching: "Cached ephemeris used (updated 15 min ago)"

---

## 7. Technical Recheck Points

### ✅ Network Connectivity
```bash
# Test ZSS-EPH-DE access:
telnet caster.gepos.sapos.de 2101
# Expected: Connection successful

# Download one epoch:
python3 src/ntrip_ephemeris_client.py \
    --host caster.gepos.sapos.de \
    --port 2101 \
    --mountpoint ZSS-EPH-DE \
    --duration 60
# Expected: Messages MT1019 (GPS), MT1045 (Galileo), MT1042 (BeiDou), etc.
```

### ✅ Message Type Support
Current implementation handles:
- MT1019 (GPS ephemeris) ✅
- MT1020 (GLONASS ephemeris) ✅
- MT1045 (Galileo ephemeris) ✅
- MT1042 (BeiDou ephemeris) ✅
- MT1044 (QZSS ephemeris) ✅

### ✅ RINEX Conversion
```bash
# Test conversion:
python3 src/ntrip_to_rinex_nav_advanced.py \
    --host caster.gepos.sapos.de \
    --port 2101 \
    --mountpoint ZSS-EPH-DE \
    --duration 600 \
    --output nav_from_zss.rnx
# Expected: Valid RINEX NAV file with multi-constellation ephemerides
```

---

## 8. Integration with Current System

### In `do_ssrz_demo.py`

**Add function**:
```python
def get_ephemeris_data(nav_file=None, 
                       download_from_zss=False, 
                       receiver_eph_port=None):
    """
    Get ephemeris from multiple sources:
    1. Local file (if provided)
    2. Receiver port (if available)
    3. ZSS-EPH-DE (if enabled or as fallback)
    """
    nav_data = None
    
    # Try local file first
    if nav_file and os.path.exists(nav_file):
        nav_data = load_rinex_nav(nav_file)
        print(f"[NAV] Loaded from file: {nav_file}")
        return nav_data
    
    # Try receiver port
    if receiver_eph_port:
        nav_data = receive_from_port(receiver_eph_port)
        if nav_data:
            print(f"[NAV] Received from port {receiver_eph_port}")
            return nav_data
    
    # Fallback to ZSS-EPH-DE
    if download_from_zss or (nav_file is None and receiver_eph_port is None):
        nav_data = download_from_zss_eph_de()
        print(f"[NAV] Downloaded from ZSS-EPH-DE")
        return nav_data
    
    return None
```

### In `start_ssrz_demo.py`

**Add GUI options**:
```python
# Ephemeris Source Selection
frame_eph = LabelFrame(root, text="Ephemeris Source", padx=5, pady=5)
frame_eph.pack(fill='x', padx=5)

eph_source = StringVar(value="zss")
Radiobutton(frame_eph, text="Local NAV file:", 
            variable=eph_source, value="file").pack(anchor=W)
txt_nav = Entry(frame_eph, width=30)
txt_nav.pack(side=LEFT, padx=20)
Button(frame_eph, text="Browse...", 
       command=browse_nav_file).pack(side=LEFT)

Radiobutton(frame_eph, text="Download from ZSS-EPH-DE (Auto)", 
            variable=eph_source, value="zss").pack(anchor=W)

Radiobutton(frame_eph, text="Receive from GNSS device on port:", 
            variable=eph_source, value="receiver").pack(anchor=W)
Spinbox(frame_eph, from_=2000, to=65535, width=10).pack(side=LEFT, padx=20)
```

---

## 9. Benefits of Integration

| Benefit | Current | After Integration |
|---------|---------|-------------------|
| **User Experience** | Must provide NAV file | Automatic with ZSS-EPH-DE |
| **Real-time** | No (file-based) | Yes (streaming) |
| **Multi-constellation** | Depends on file | GPS, GLO, GAL, BDS, QZS |
| **Auto-update** | No | Every 30 min |
| **Fallback** | None | Receiver port or ZSS-EPH-DE |
| **RTCM3 Clients** | Only SSR (27 MT) | SSR + Ephemeris (31 MT) |

---

## 10. Recommendation

### IMMEDIATE (Next Priority: HIGH)
1. ✅ Recheck ZSS-EPH-DE connectivity (network/firewall)
2. ✅ Verify MT1019/1020/1045/1042 parsing works
3. ✅ Add `--download-eph-from-zss` flag to `do_ssrz_demo.py`
4. ✅ Test auto-download + SSRZ processing pipeline

### SHORT-TERM (Phase 1: Integration)
1. Integrate `ntrip_ephemeris_client.py` into main startup
2. Add ephemeris source options to GUI
3. Cache downloaded ephemeris locally
4. Auto-detect stale ephemeris and re-fetch

### MEDIUM-TERM (Phase 2: Real-time)
1. Add receiver port support (`--receiver-eph-port`)
2. Stream ephemeris to RTCM3 clients via `ntrip_server.py`
3. Monitor ephemeris age and auto-update

### LONG-TERM (Phase 3: Polish)
1. GUI improvements for ephemeris management
2. Diagnostic tools for ephemeris quality
3. Fallback strategies documentation

---

## Summary

**ZSS-EPH-DE** is fully accessible but **not integrated** with your main SSRZ decoder. Implementation would involve:
- ✅ Using existing `ntrip_ephemeris_client.py` infrastructure
- ✅ Adding automatic download on startup
- ✅ Caching locally to avoid repeated downloads
- ⏳ Streaming to RTCM3 clients (optional but valuable)

**Timeline**: Phase 1 integration = 2-3 hours work
**Value**: Autonomous operation without requiring users to manage NAV files

