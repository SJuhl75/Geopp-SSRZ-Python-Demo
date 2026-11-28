# OSR Data Flow and GLONASS-Specific Processing

## Overview Diagram

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                        SSRZ Message Decoding                                │
│                        (ssr2osr class)                                      │
└─────────────────────────────────────────────────────────────────────────────┘
                                    │
                                    ↓
                    ┌───────────────────────────────┐
                    │  Navigation Ephemeris Data    │
                    │  (from RINEX file)            │
                    └───────────────────────────────┘
                                    │
                    ┌───────────────┴───────────────┐
                    ↓                               ↓
        ┌─────────────────────┐        ┌─────────────────────┐
        │   GPS/Galileo/etc   │        │     GLONASS (R)     │
        │  Ephemeris Format:  │        │  Ephemeris Format:  │
        │  ├─ a (semi-major)  │        │  ├─ X (meters)      │
        │  ├─ e (eccentr.)    │        │  ├─ Y (meters)      │
        │  ├─ i (inclin.)     │        │  ├─ Z (meters)      │
        │  ├─ Ω (RAAN)        │        │  ├─ Vx (m/s)        │
        │  ├─ ω (arg perigee) │        │  ├─ Vy (m/s)        │
        │  ├─ M (mean anom.)  │        │  ├─ Vz (m/s)        │
        │  └─ af0,af1,af2     │        │  ├─ dX, dY, dZ      │
        │  (clock poly.)      │        │  │ (accelerations)   │
        │                     │        │  └─ tau, gamma       │
        │                     │        │  (clock: bias+drift) │
        └─────────────────────┘        └─────────────────────┘
                    │                               │
                    ↓                               ↓
        ┌─────────────────────┐        ┌─────────────────────┐
        │  Orbit Propagation: │        │  Orbit Propagation: │
        │  Kepler Elements    │        │  Numerical RK45     │
        │  ───────────────    │        │  ─────────────────  │
        │  1. Compute from    │        │  1. Scale coords:   │
        │     Kepler elems    │        │     [m] = ephemeris │
        │     to X,Y,Z        │        │     * 1e3            │
        │                     │        │                     │
        │  2. Compute V from  │        │  2. Reference time: │
        │     element rates   │        │     t_glonass =     │
        │                     │        │     t_gps + 10800s  │
        │  3. Apply:          │        │     (Moscow time)   │
        │     - Light-time    │        │                     │
        │     - Sagnac corr   │        │  3. Initial state:  │
        │     - Clock corr    │        │     [x,y,z,vx,vy,vz]│
        │                     │        │     from ephemeris  │
        │  4. Result:         │        │                     │
        │     [X,Y,Z,Vx,Vy,Vz]│       │  4. Numerical integ:│
        │                     │        │     RK45 with 30s   │
        │                     │        │     max step        │
        │                     │        │                     │
        │                     │        │  5. Apply:          │
        │                     │        │     - Luni-solar    │
        │                     │        │       perturbations │
        │                     │        │     - J2 effects    │
        │                     │        │     - Sagnac corr   │
        │                     │        │                     │
        │                     │        │  6. Result:         │
        │                     │        │     [X,Y,Z,Vx,Vy,Vz]│
        └─────────────────────┘        └─────────────────────┘
                    │                               │
                    └───────────────┬───────────────┘
                                    ↓
                    ┌───────────────────────────────┐
                    │   Both produce identical      │
                    │   output format:              │
                    │   State[0:6] = [X,Y,Z,Vx,Vy,Vz]
                    │   in ECEF coordinates         │
                    └───────────────────────────────┘
                                    │
                                    ↓
                    ┌───────────────────────────────┐
                    │   OSR Object Storage          │
                    │   ──────────────────          │
                    │   osr.x[ii][jj]   = X        │
                    │   osr.y[ii][jj]   = Y        │
                    │   osr.z[ii][jj]   = Z        │
                    │   osr.vx[ii][jj]  = Vx       │
                    │   osr.vy[ii][jj]  = Vy       │
                    │   osr.vz[ii][jj]  = Vz       │
                    │   (identical for all GNSS)   │
                    └───────────────────────────────┘
```

---

## Detailed Data Flow: GLONASS-Specific Path

### Time Reference System Difference

```
┌─────────────────────────────────────────────────────────────────┐
│                     GPS Week / GPS Time of Week                 │
│                                                                 │
│  Input:  week = 2340, epoch = 345600.0 seconds                 │
│          (GPS standard reference)                               │
└─────────────────────────────────────────────────────────────────┘
                            │
                ┌───────────┴───────────┐
                ↓                       ↓
    ┌──────────────────────┐  ┌──────────────────────┐
    │   GPS Processing     │  │ GLONASS Processing   │
    │  ──────────────────  │  │ ──────────────────── │
    │  Use epoch AS-IS:    │  │ Add Moscow offset:   │
    │  tf = epoch (direct) │  │ tf = epoch + 10800s  │
    │                      │  │                      │
    │  Result: computation │  │ Result: GLONASS      │
    │  at GPS time 345600s │  │ computes at UTC+3    │
    │                      │  │ time reference       │
    └──────────────────────┘  └──────────────────────┘

    Example: GPS time 345600 = 2:00 PM UTC
             GLONASS offset: 345600 + 10800 = 356400
             = 5:00 PM Moscow Time (UTC+3)
```

### State Vector Composition

```
┌─────────────────────────────────────────────────────────────────┐
│                    EPHEMERIS DATA SOURCES                       │
└─────────────────────────────────────────────────────────────────┘

GPS RINEX Ephemeris:
│
├─ Broadcast Ephemeris Header:
│  ├─ SVN (satellite vehicle number)
│  ├─ Epoch of Ephemeris (Toe)
│  └─ Issue of Data Ephemeris (IODE)
│
└─ 8 Lines × 4 values = 32 orbital elements (1st Kepler set):
   ├─ a₀ (semi-major axis related)
   ├─ e (eccentricity)
   ├─ i₀ (inclination at reference time)
   ├─ Ω₀ (right ascension of ascending node)
   ├─ ω (argument of perigee)
   ├─ M₀ (mean anomaly at reference time)
   ├─ Δn (mean motion difference)
   ├─ af₀, af₁, af₂ (clock parameters - polynomial)
   └─ ... (15 more parameters)

GLONASS RINEX Ephemeris:
│
├─ Broadcast Ephemeris Header:
│  ├─ Slot (1-27, not PRN)
│  ├─ Epoch of Ephemeris (Tb) [UTC-based!]
│  └─ Status / Frequency Channel
│
└─ 4 Lines × 4 values = 16 state values:
   Line 1: SVN, Epoch Tb, SVH/Freq, Age
   Line 2: X, Y, Z (position in PZ-90, units: km!)
   ├─ X: x position [km]
   ├─ Y: y position [km]
   └─ Z: z position [km]
   
   Line 3: dX, dY, dZ (velocity, units: km/s)
   ├─ dX: x velocity [km/s]
   ├─ dY: y velocity [km/s]
   └─ dZ: z velocity [km/s]
   
   Line 4: ddX, ddY, ddZ (acceleration, units: km/s²)
   ├─ ddX: x acceleration [km/s²]
   ├─ ddY: y acceleration [km/s²]
   ├─ ddZ: z acceleration [km/s²]
   
   Line 4 (continued): tau, gamma, deltaT
   ├─ tau: Clock bias [seconds] (NEGATED in RINEX!)
   ├─ gamma: Frequency bias [s/s]
   └─ deltaT: Parameter for UTC correction
```

---

## Coordinate Transformations

### Scale Conversions (GLONASS Only)

```
GLONASS Ephemeris Units → OSR Storage Units
────────────────────────────────────────────

Initial State from RINEX:
    X, Y, Z: [kilometers]
    dX, dY, dZ: [km/s]
    ddX, ddY, ddZ: [km/s²]

SCALING IN ephemeris.py compute_glonass_orbit():

    state_0 = [
        ephemeris.xn * 1000,     # [km] → [m]
        ephemeris.yn * 1000,     # [km] → [m]
        ephemeris.zn * 1000,     # [km] → [m]
        ephemeris.dxn * 1000,    # [km/s] → [m/s]
        ephemeris.dyn * 1000,    # [km/s] → [m/s]
        ephemeris.dzn * 1000     # [km/s] → [m/s]
    ]
    
    luni_solar = [
        ephemeris.ddxn * 1000,   # [km/s²] → [m/s²]
        ephemeris.ddyn * 1000,   # [km/s²] → [m/s²]
        ephemeris.ddzn * 1000    # [km/s²] → [m/s²]
    ]

    Final Output to OSR (no further scaling):
    sat_state[0:3] = [X, Y, Z] in [meters] (ECEF)
    sat_state[3:6] = [Vx, Vy, Vz] in [m/s]
```

### Coordinate Frame References

```
GPS/Galileo/BeiDou/QZSS:
  Input Frame: WGS84 ECEF
  Output Frame: WGS84 ECEF (with Sagnac correction)

GLONASS:
  Input Frame: PZ-90 ECEF
  Output Frame: PZ-90 ECEF (with Sagnac correction)
  Note: PZ-90.02/PZ-90.11 transformation to WGS84 
        is < 1 meter, often ignored in modern systems
```

---

## Key Algorithm: GLONASS 4-Year Cycle

```
GLONASS Day-of-Cycle Reference System
─────────────────────────────────────

GPS uses continuous week numbering:
    January 6, 1980 = Week 0, Day 0
    January 13, 1980 = Week 1, Day 0
    ... continuous ...
    (No reset)

GLONASS uses 4-year (1461-day) cycles:
    Year 1 (not divisible by 4):  Days 0-364    = 365 days
    Year 2 (not divisible by 4):  Days 365-729  = 365 days
    Year 3 (not divisible by 4):  Days 730-1094 = 365 days
    Year 4 (divisible by 4):      Days 1095-1460= 366 days (leap year)
    ← Cycle repeats →

Algorithm in compute_glonass_orbit():
    1. Convert GPS time to calendar (iy, DOY, hh, mm, ss)
    2. Check if year is divisible by 4:
       if (iy % 4) != 0:  # Not a leap year
           DOY = DOY + (iy % 4) * 365 + 1
       # This adjusts DOY to absolute day in 4-year cycle
    3. Use i_day as GLONASS reference day
    
Example:
    GPS time 2024 (leap year):
    - January 1: iy=2024, DOY=1, (2024%4)=0, i_day = 1
    
    GPS time 2023 (non-leap):
    - January 1: iy=2023, DOY=1, (2023%4)=3
    - i_day = 1 + 3*365 + 1 = 1096 (in 4-year cycle)
```

---

## Clock Bias/Drift Models

### GPS Clock Model

```
dt_gps(t) = af0 + af1 * (t - toc) + af2 * (t - toc)²

Parameters from ephemeris:
    af0: Clock bias [seconds]
    af1: Clock drift [seconds/second]
    af2: Clock drift rate [seconds/second²]
    toc: Clock reference epoch

Application: Direct polynomial evaluation
```

### GLONASS Clock Model

```
dt_glonass(t) = -tau + gamma * tk

Where:
    tau: Clock bias [seconds]
    gamma: Frequency bias coefficient [dimensionless]
    tk: Time offset from reference epoch [seconds]

RINEX convention:
    RINEX stores: tau (WITH SIGN)
    compute_glonass_orbit() uses: tau = -ephemeris.tau
    (Sign is NEGATED in the code!)

Application: Linear model (no quadratic term)
```

---

## Summary Table: Data Structure Access

```
┌─────────────────────────────────────────────────────────────────────┐
│                   OSR Field Access Pattern                          │
├─────────────────────────────────────────────────────────────────────┤
│                                                                     │
│  osr.x[ii][jj]  = Satellite X coordinate (ECEF, meters)            │
│  osr.y[ii][jj]  = Satellite Y coordinate (ECEF, meters)            │
│  osr.z[ii][jj]  = Satellite Z coordinate (ECEF, meters)            │
│  osr.vx[ii][jj] = Satellite X velocity (m/s)                       │
│  osr.vy[ii][jj] = Satellite Y velocity (m/s)                       │
│  osr.vz[ii][jj] = Satellite Z velocity (m/s)                       │
│                                                                     │
│  WHERE:                                                             │
│    ii = GNSS index:                                                 │
│         0 = GPS (G)                                                 │
│         1 = GLONASS (R)                                             │
│         2 = Galileo (E)                                             │
│         3 = BeiDou (C)                                              │
│         4 = QZSS (J)                                                │
│                                                                     │
│    jj = Satellite index within constellation (0-based)              │
│                                                                     │
│  SAME FIELD STRUCTURE for ALL CONSTELLATIONS!                       │
│  (No special handling or reordering for GLONASS)                    │
│                                                                     │
└─────────────────────────────────────────────────────────────────────┘
```

---

## Verification: Extract Coordinates Example

From [src/do_ssrz_demo.py](src/do_ssrz_demo.py#L98-L150):

```python
def extract_sat_coordinates(osr, ii, jj):
    """Extract satellite ECEF coordinates from OSR object.
    
    Returns: (x, y, z, vx, vy, vz)
    """
    
    # Access pattern (IDENTICAL for GPS and GLONASS):
    x = osr.x[ii][jj]      # Read X coordinate
    y = osr.y[ii][jj]      # Read Y coordinate
    z = osr.z[ii][jj]      # Read Z coordinate
    vx = osr.vx[ii][jj]    # Read X velocity
    vy = osr.vy[ii][jj]    # Read Y velocity
    vz = osr.vz[ii][jj]    # Read Z velocity
    
    # No conditional logic based on GNSS type!
    # Structure is completely unified.
    
    return x, y, z, vx, vy, vz

# Example usage:
if ii == 1:  # GLONASS satellite
    x, y, z, vx, vy, vz = extract_sat_coordinates(osr, ii=1, jj=satellite_num)
    # x, y, z are in meters (ECEF)
    # vx, vy, vz are in m/s
```

---

## Conclusion

**The OSR structure treats all GNSS constellations identically at the storage level.** The complexity of GLONASS processing (numerical integration, Moscow time, state vector input format, etc.) is completely encapsulated within the `Orbit` class. External code sees only the unified output: `[X, Y, Z, Vx, Vy, Vz]` in ECEF coordinates, with no indication of which propagation algorithm was used internally.
