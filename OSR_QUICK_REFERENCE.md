# OSR Structure - Visual Quick Reference

## OSR Data Access Pattern (ALL GNSS Use Same Structure)

```
┌─────────────────────────────────────────────────────────────────┐
│                    OSR Object Access Pattern                    │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│  osr.x[ii][jj]   →  X coordinate (ECEF, meters)                │
│  osr.y[ii][jj]   →  Y coordinate (ECEF, meters)                │
│  osr.z[ii][jj]   →  Z coordinate (ECEF, meters)                │
│  osr.vx[ii][jj]  →  X velocity (m/s)                           │
│  osr.vy[ii][jj]  →  Y velocity (m/s)                           │
│  osr.vz[ii][jj]  →  Z velocity (m/s)                           │
│                                                                 │
│  WHERE:                                                         │
│    ii ∈ {0, 1, 2, 3, 4}                                         │
│       0 = GPS       (G)                                         │
│       1 = GLONASS   (R)  ← SAME STRUCTURE AS GPS!              │
│       2 = Galileo   (E)                                         │
│       3 = BeiDou    (C)                                         │
│       4 = QZSS      (J)                                         │
│                                                                 │
│    jj = satellite index within constellation (0-based)          │
│                                                                 │
│  NO DIFFERENCES in field naming or ordering!                   │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

---

## GLONASS vs GPS: Computation Path

```
╔════════════════════════════════╦════════════════════════════════╗
║       GPS Processing           ║      GLONASS Processing        ║
╠════════════════════════════════╬════════════════════════════════╣
║                                ║                                ║
║  Input: Keplerian Elements     ║  Input: State Vectors          ║
║  ├─ Semi-major axis (a)        ║  ├─ X, Y, Z (km)              ║
║  ├─ Eccentricity (e)           ║  ├─ Vx, Vy, Vz (km/s)         ║
║  ├─ Mean anomaly (M)           ║  ├─ Ax, Ay, Az (km/s²)        ║
║  └─ ... (28 more elements)     ║  └─ Clock: tau, gamma         ║
║                                ║                                ║
║  Time Reference:               ║  Time Reference:               ║
║  ├─ GPS time (direct)          ║  ├─ GPS time                  ║
║  └─ GPS week (continuous)      ║  ├─ + Moscow offset (10800s)  ║
║                                ║  └─ 4-year cycle reference    ║
║                                ║                                ║
║  Propagation:                  ║  Propagation:                  ║
║  ├─ Analytical formulas        ║  ├─ RK45 numerical integration║
║  ├─ Kepler equations           ║  ├─ 30-second max step        ║
║  ├─ Returns [X,Y,Z,Vx,Vy,Vz]  ║  ├─ Includes perturbations:   ║
║  └─ Direct computation         ║  │  ├─ Gravity                 ║
║                                ║  │  ├─ Earth rotation          ║
║  Clock Model:                  ║  │  ├─ J2 effects             ║
║  ├─ Polynomial: af0+af1*t+... ║  │  └─ Luni-solar              ║
║  └─ Up to 3rd order           ║  ├─ Returns [X,Y,Z,Vx,Vy,Vz]  ║
║                                ║  └─ After scaling ×1000       ║
║  Frame: WGS84 ECEF            ║                                ║
║                                ║  Clock Model:                  ║
║                                ║  ├─ Linear: -tau + gamma*tk   ║
║                                ║  ├─ tau = clock bias (s)      ║
║                                ║  └─ gamma = freq bias (1/s)   ║
║                                ║                                ║
║                                ║  Frame: PZ-90 ECEF            ║
║                                ║  (≈ WGS84 ± 1 meter)          ║
║                                ║                                ║
╠════════════════════════════════╬════════════════════════════════╣
║           OUTPUTS BOTH:         ║                                ║
║     [X, Y, Z, Vx, Vy, Vz]      ║                                ║
║     in ECEF (meters, m/s)      ║                                ║
║                                ║                                ║
║  Stored identically in OSR:    ║                                ║
║  osr.x[0][jj]  = GPS X         ║  osr.x[1][jj]  = GLO X        ║
║  osr.y[0][jj]  = GPS Y         ║  osr.y[1][jj]  = GLO Y        ║
║  osr.z[0][jj]  = GPS Z         ║  osr.z[1][jj]  = GLO Z        ║
║  ... (same for vx, vy, vz)     ║  ... (same for vx, vy, vz)    ║
║                                ║                                ║
║  ✓ IDENTICAL STORAGE STRUCTURE  ║                                ║
╚════════════════════════════════╩════════════════════════════════╝
```

---

## Key Parameter Differences

```
┌─────────────────────────┬──────────────────┬──────────────────┐
│ Parameter               │ GPS              │ GLONASS          │
├─────────────────────────┼──────────────────┼──────────────────┤
│ Time Offset             │ None (0s)        │ +10800s (Moscow) │
│ Day Reference           │ Continuous       │ 4-year cycle     │
│ Propagation Method      │ Analytical       │ Numerical (RK45) │
│ Ephemeris Input         │ Kepler Elements  │ [X,Y,Z,Vx,Vy,Vz]│
│ Initial State           │ Computed         │ Direct (×1e3)    │
│ Clock Model             │ af0+af1*t+af2*t² │ -tau+gamma*t     │
│ Frame Reference         │ WGS84            │ PZ-90            │
│ Carrier Frequencies     │ Fixed            │ FDMA (variable)  │
│ Field Ordering in OSR   │ [X,Y,Z,Vx...]    │ [X,Y,Z,Vx...]   │
│ OSR Field Names         │ x, y, z, vx, vy, vz (IDENTICAL!)    │
└─────────────────────────┴──────────────────┴──────────────────┘

✗ DIFFERENCES:    Computation method, time references, clock models
✓ IDENTICAL:      Field names, field ordering, data format
```

---

## Data Flow Timeline (Example)

```
GPS Satellite (G01):                 GLONASS Satellite (R02):
───────────────────                  ────────────────────────

Input: Keplerian elements            Input: [X,Y,Z,Vx,Vy,Vz] + accel
       at reference epoch                   at reference epoch
       │                                    │
       ↓                                    ↓
Use GPS time directly            Add Moscow offset: +10800s
t_prop = 345600s                t_prop = 356400s
       │                                    │
       ↓                                    ↓
Analytical propagation           Apply 4-year cycle correction
(Kepler equations)               to reference day
       │                                    │
       ↓                                    ↓
[X,Y,Z,Vx,Vy,Vz]                Numerical integration (RK45)
at transmission time             with 30s max steps
       │                                    │
       ↓                                    ↓
Apply light-time correction      Apply light-time correction
Apply Sagnac effect              Apply Sagnac effect
       │                                    │
       ↓                                    ↓
   FINAL OUTPUT:                     FINAL OUTPUT:
   [X,Y,Z,Vx,Vy,Vz]              [X,Y,Z,Vx,Vy,Vz]
   (ECEF, meters/m/s)            (ECEF, meters/m/s)
       │                                    │
       └──────────────┬──────────────────┘
                      │
                      ↓
           Store in OSR (identical):
           osr.x[0][0] = GPS X       (if index 0 = GPS)
           osr.x[1][0] = GLO X       (if index 1 = GLONASS)
           osr.y[0][0] = GPS Y
           osr.y[1][0] = GLO Y
           ... (identical pattern for all fields)
```

---

## Code: Extract Either GPS or GLONASS

```python
# No difference in extraction code!

def extract_from_osr(osr, ii, jj):
    """Extract satellite position/velocity from OSR
    
    Args:
        ii: GNSS index (0=GPS, 1=GLONASS, 2=Galileo, etc.)
        jj: satellite index
    """
    x = osr.x[ii][jj]      # ← SAME CODE
    y = osr.y[ii][jj]      # ← SAME CODE
    z = osr.z[ii][jj]      # ← SAME CODE
    vx = osr.vx[ii][jj]    # ← SAME CODE
    vy = osr.vy[ii][jj]    # ← SAME CODE
    vz = osr.vz[ii][jj]    # ← SAME CODE
    
    return x, y, z, vx, vy, vz

# Usage - identical for all constellations:
gps_coords = extract_from_osr(osr, ii=0, jj=0)      # GPS satellite 0
glo_coords = extract_from_osr(osr, ii=1, jj=0)      # GLONASS satellite 0
gal_coords = extract_from_osr(osr, ii=2, jj=0)      # Galileo satellite 0

# Same extraction function, same field names, same data format!
```

---

## Field Organization Diagram

```
OSR Object (Python nested lists)
│
├── osr.sats = [[G01, G02, ...], [R01, R02, ...], [E01, ...], ...]
│              └─ GNSS 0: GPS    └─ GNSS 1: GLONASS  ...
│
├── osr.x = [[gps_x...], [glo_x...], [gal_x...], ...]
├── osr.y = [[gps_y...], [glo_y...], [gal_y...], ...]
├── osr.z = [[gps_z...], [glo_z...], [gal_z...], ...]
├── osr.vx = [[gps_vx...], [glo_vx...], [gal_vx...], ...]
├── osr.vy = [[gps_vy...], [glo_vy...], [gal_vy...], ...]
├── osr.vz = [[gps_vz...], [glo_vz...], [gal_vz...], ...]
│
├── osr.orb = [[gps_orb...], [glo_orb...], ...]
├── osr.clk = [[gps_clk...], [glo_clk...], ...]
│   ... (all other correction fields follow same pattern)
│
├── osr.week = 2340
├── osr.epoch = 345600.0
└── osr.rec = [receiver_x, receiver_y, receiver_z]

GNSS Index ii:    0=GPS, 1=GLONASS, 2=Galileo, 3=BeiDou, 4=QZSS
Satellite Index jj: 0, 1, 2, ... (per constellation)
```

---

## Access Pattern Examples

```python
# ALL use IDENTICAL access pattern:

# Get GPS satellite 0 position
x, y, z = osr.x[0][0], osr.y[0][0], osr.z[0][0]

# Get GLONASS satellite 2 position
x, y, z = osr.x[1][2], osr.y[1][2], osr.z[1][2]

# Get Galileo satellite 5 velocity
vx, vy, vz = osr.vx[2][5], osr.vy[2][5], osr.vz[2][5]

# Iterate all satellites (any constellation)
for ii in range(len(osr.sats)):
    for jj in range(len(osr.sats[ii])):
        x = osr.x[ii][jj]      # ← Works for GPS, GLONASS, Galileo, etc.
        y = osr.y[ii][jj]
        z = osr.z[ii][jj]
        # Process satellite...
```

---

## Moscow Time Offset Illustration

```
GPS Time:        345600 seconds
Interpretation:  Monday, Jan 8, 1990, 2:00 PM UTC
                 
                 ↓ (GLONASS only)
                 
Add +10800:      345600 + 10800 = 356400 seconds
Interpretation:  Monday, Jan 8, 1990, 5:00 PM Moscow Time (UTC+3)
                 
Used for:        GLONASS orbit propagation only
Storage:         No difference - both result in same ECEF coordinates
```

---

## Summary Box

```
┌─────────────────────────────────────────────────────────────┐
│  ✓ OSR STRUCTURE IS IDENTICAL FOR ALL GNSS                 │
│                                                             │
│  Field Names:     x, y, z, vx, vy, vz, ...                │
│  Field Order:     [X, Y, Z, Vx, Vy, Vz]                    │
│  Coordinates:     ECEF (meters, m/s)                       │
│  Access Pattern:  osr.x[ii][jj] (uniform)                  │
│                                                             │
│  DIFFERENCES are ONLY in HOW the state vector is computed: │
│  ├─ GPS:     Kepler propagation → analytical               │
│  ├─ GLONASS: RK45 numerical integration                     │
│  ├─ Time:    GLONASS has +10800s Moscow offset             │
│  ├─ Clock:   GPS polynomial vs GLONASS linear              │
│  └─ ... but all differences are ABSTRACTED AWAY            │
│                                                             │
│  EXTERNAL CODE SEES NO DIFFERENCE!                         │
└─────────────────────────────────────────────────────────────┘
```

---

## Files for More Information

```
Quick Start:
  └─ OSR_DOCUMENTATION_INDEX.md (this guide)

Implementation Details:
  ├─ OSR_STRUCTURE_GLONASS_DIFFERENCES.md (comprehensive)
  ├─ OSR_DATA_FLOW_DIAGRAM.md (visual)
  └─ OSR_EXACT_CODE_REFERENCES.md (code snippets)

Executive Summary:
  └─ OSR_RESEARCH_SUMMARY.md

Source Code:
  ├─ src/ssrz_ssr2osr.py (OSR class)
  ├─ src/ephemeris.py (GPS vs GLONASS computation)
  └─ src/do_ssrz_demo.py (extraction examples)
```

---

**Bottom Line:** GPS and GLONASS satellite data in OSR uses identical field structures and storage. The complex differences in computation are completely hidden from external code—both constellations produce `[X, Y, Z, Vx, Vy, Vz]` in ECEF coordinates stored the same way.
