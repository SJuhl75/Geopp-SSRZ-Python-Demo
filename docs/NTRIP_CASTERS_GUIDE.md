# NTRIP Casters for Full Ephemeris Collection

## Current Situation
The ZSS-EPH-DE mountpoint on Geo++ SAPOS only sends G15 and E16. To collect your target PRNs, you need to switch to a caster that sends full constellation data.

## Recommended NTRIP Casters

### 1. BKG EUREF-IP (Best for full ephemeris) ⭐ RECOMMENDED
**Pros:** Full constellation (G, R, E, C), no authentication required
**Cons:** May have occasional outages

```bash
cd /home/stefan/DEV/Geopp-SSRZ-Python-Demo/src

python ntrip_to_rinex_nav_advanced.py \
    --host euref-ip.net \
    --port 2101 \
    --mountpoint BCEP00BKG0
```

### 2. BKG Direct (Alternative)
**Pros:** Stable, same BKG data
**Cons:** HTTP port (80) instead of NTRIP

```bash
python ntrip_to_rinex_nav_advanced.py \
    --host ntrip.bkg.bund.de \
    --port 80 \
    --mountpoint BCEP00BKG0
```

### 3. Geo++ SAPOS (Current - Limited)
**Pros:** Free, no auth needed
**Cons:** Only sends G15 and E16

```bash
python ntrip_to_rinex_nav_advanced.py \
    --host caster.gepos.sapos.de \
    --port 2101 \
    --mountpoint ZSS-EPH-DE
```

## Which One to Use?

| Caster | G PRNs | R PRNs | E PRNs | C PRNs | Auth | Availability |
|--------|--------|--------|--------|--------|------|--------------|
| **BKG EUREF** | 32+ | 24+ | 36+ | 37+ | ❌ No | Excellent |
| **BKG Direct** | 32+ | 24+ | 36+ | 37+ | ❌ No | Excellent |
| **Geo++ SAPOS** | 1 (G15) | 0 | 1 (E16) | 0 | ❌ No | Good |

## Quick Test: BKG EUREF-IP

Try this to collect your target PRNs:

```bash
cd /home/stefan/DEV/Geopp-SSRZ-Python-Demo/src

# Test with BKG (should collect full constellation)
python ntrip_to_rinex_nav_advanced.py \
    --host euref-ip.net \
    --port 2101 \
    --mountpoint BCEP00BKG0 \
    --duration 300 \
    --output ephemeris_bkg.rnx
```

Expected output after 30 seconds:
```
[MAIN]     Message types: MT1019:XXX, MT1020:XXX, MT1045:XXX, MT1046:XXX, ...
[MAIN]     PRNs in stream: G: G01, G02, G03, ... G31 | R: R01, R02, ... R24 | E: E01, E02, ... | C: C01, C02, ...
[MAIN]     Target PRNs:   [G 8/8 ✓✓✓✓✓✓✓✓] [R 6/6 ✓✓✓✓✓✓] [E 6/6 ✓✓✓✓✓✓] [C 10/10 ✓✓✓✓✓✓✓✓✓✓]
```

## Other Available NTRIP Services

### IGS MGEX Network (International GNSS Service)
- Endpoints: Various regional casters at https://register.rtcm-ntrip.org/
- Requires registration for most services
- Excellent for research/academic use

### Regional Services
- **Canada:** ntrip.geod.nrcan.gc.ca (port 80)
- **Australia:** ntrip.ga.gov.au
- **Germany:** Multiple BKG endpoints

## Troubleshooting Connection Issues

If connection fails:

1. **Check firewall/network access:**
   ```bash
   # Test connectivity
   nc -zv euref-ip.net 2101
   ```

2. **Try alternative port:**
   - Some firewalls block port 2101
   - HTTP port 80 sometimes works better

3. **Check caster status:**
   - Visit https://register.rtcm-ntrip.org/
   - Verify the caster/mountpoint is online

## Manual Ephemeris Sources

If NTRIP streaming fails, you can download ephemeris manually:
- IGS FTP: ftp://cddis.gsfc.nasa.gov/gnss/data/daily/
- Download RINEX nav files directly

## How to Change Back

To switch back to Geo++ SAPOS (limited but no auth):

```bash
python ntrip_to_rinex_nav_advanced.py
```

Default settings are Geo++ SAPOS for quick testing.
