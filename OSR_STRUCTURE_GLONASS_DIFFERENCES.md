# OSR Data Structure Definition and GLONASS-Specific Handling

## Executive Summary

The OSR (Orbit and Satellite position Representation) is a **Python class** that represents computed satellite corrections and geometry at a user position. The class is NOT a traditional struct but rather a dynamic object that stores lists of corrections and satellite state vectors. **GLONASS and GPS satellites use the SAME OSR field structure**, but differ significantly in how their **state vectors are computed** and their **reference time systems**.

---

## OSR Class Definition

### Primary File
**Location:** [src/ssrz_ssr2osr.py](src/ssrz_ssr2osr.py#L46-L300)

### Class Fields (Initialized in `__init__`)

The OSR class maintains **nested list structures** where the first index corresponds to GNSS constellation index and the second to satellite index:

```python
# Position and Velocity Fields (ECEF coordinates in meters, velocities in m/s)
self.x = []       # X coordinates (ECEF, meters)
self.y = []       # Y coordinates (ECEF, meters)
self.z = []       # Z coordinates (ECEF, meters)
self.vx = []      # X velocity (m/s)
self.vy = []      # Y velocity (m/s)
self.vz = []      # Z velocity (m/s)

# Geometry Fields
self.el = []      # Elevation angle (radians)
self.az = []      # Azimuth angle (radians)
self.sat_state = [] # Complete state vector [x, y, z, vx, vy, vz]

# Satellite Identification
self.sats = []    # List of satellite identifiers per constellation

# Correction Fields
self.orb = []     # Orbit corrections (meters)
self.nav_clock = [] # Navigation clock corrections (meters)
self.clk = []     # Clock corrections from low-rate (meters)
self.clk_hr = []  # Clock corrections from high-rate (meters)
self.cbias = []   # Code bias (meters)
self.pbias = []   # Phase bias (cycles)

# Atmospheric/Environmental Corrections
self.gvi = []     # Global Vertical Ionosphere (TECU or meters)
self.gsi = []     # Global Satellite-dependent Ionosphere (TECU or meters)
self.gri = []     # Grid Ionosphere (TECU or meters)
self.rsi = []     # Regional Satellite-dependent Ionosphere (TECU or meters)
self.gt = []      # Global Troposphere (meters)
self.rt = []      # Regional Troposphere (meters)
self.grt = []     # Grid Troposphere (meters)

# Special Effects
self.wup = []     # Wind-up effect (cycles)
self.shap = []    # Shapiro effect (relativity, meters)

# Pierce Point Origins
self.gsi_ppo = [] # GSI pierce point origins
self.rsi_ppo = [] # RSI pierce point origins

# Meta Information
self.week = 0     # GPS week
self.epoch = 0    # GPS time of week (seconds)
self.rec = []     # Receiver position (ECEF, x/y/z)
```

### Data Structure Layout Example

```
OSR.x = [
    [sat1_x, sat2_x, sat3_x, ...],  # GNSS 0 (e.g., GPS)
    [sat1_x, sat2_x, ...],           # GNSS 1 (e.g., GLONASS)
    [sat1_x, sat2_x, ...],           # GNSS 2 (e.g., Galileo)
    [sat1_x, sat2_x, ...],           # GNSS 3 (e.g., BeiDou)
    [sat1_x, sat2_x, ...]            # GNSS 4 (e.g., QZSS)
]
```

---

## Satellite State Vector Storage

### Location: [src/ssrz_ssr2osr.py](src/ssrz_ssr2osr.py#L406-L416)

The satellite state vector is computed once per satellite and stored in six separate fields:

```python
# Store ECEF coordinates and velocities for VRS extraction
self.x[ii][jj] = sat_state[0]    # X coordinate (meters)
self.y[ii][jj] = sat_state[1]    # Y coordinate (meters)
self.z[ii][jj] = sat_state[2]    # Z coordinate (meters)
self.vx[ii][jj] = sat_state[3]   # X velocity (m/s)
self.vy[ii][jj] = sat_state[4]   # Y velocity (m/s)
self.vz[ii][jj] = sat_state[5]   # Z velocity (m/s)
```

**All positions are in ECEF (Earth-Centered, Earth-Fixed) coordinate frame** - the same for both GPS and GLONASS.

---

## GLONASS-Specific Handling: Key Differences from GPS

### 1. Orbit Propagation Method

#### GPS/Galileo/BeiDou/QZSS:
- **Use:** `propagate_orbit_elements()` 
- **Method:** Kepler orbit element propagation
- **Reference:** Classical orbital elements (a, e, i, Ω, ω, M, etc.)
- **Location:** [src/ephemeris.py](src/ephemeris.py#L400-L450)

#### GLONASS:
- **Use:** `compute_glonass_orbit()` with numerical integration
- **Method:** Runge-Kutta 4th order (RK45) numerical integration
- **Reference:** Direct position/velocity state vectors + accelerations
- **Location:** [src/ephemeris.py](src/ephemeris.py#L470-L560)

### Code Path Difference
```python
# In compute_state_vector():
if self.gnss == "R":  # GLONASS
    # Use numerical propagation
    state = self.compute_glonass_orbit(...)
else:                 # GPS, Galileo, BeiDou, QZSS
    # Use Kepler element propagation
    state = Orbit.propagate_orbit_elements(...)
```

---

### 2. Initial State Vector Extraction

#### GPS and Others:
Extracted from Keplerian orbit elements in ephemeris

#### GLONASS:
**Direct position and velocity from RINEX ephemeris:**
- Location: [src/ephemeris.py](src/ephemeris.py#L335-L345)

```python
# Get initial state vector directly from ephemeris
state_0 = np.array([
    ephemeris.xn,      # X position (meters) - PZ-90 coordinates
    ephemeris.yn,      # Y position (meters)
    ephemeris.zn,      # Z position (meters)
    ephemeris.dxn,     # X velocity (m/s)
    ephemeris.dyn,     # Y velocity (m/s)
    ephemeris.dzn      # Z velocity (m/s)
])

# Luni-solar accelerations
luni_solar = np.array([
    ephemeris.ddxn,    # X acceleration (m/s²)
    ephemeris.ddyn,    # Y acceleration (m/s²)
    ephemeris.ddzn     # Z acceleration (m/s²)
])
```

**Critical:** GLONASS ephemeris stores **[x, y, z, vx, vy, vz]** directly as the state, not Keplerian elements.

---

### 3. Reference Time System: Moscow Time Correction

#### GPS/Galileo/BeiDou/QZSS:
- Use GPS time directly
- No special time correction needed

#### GLONASS:
- **Uses Moscow Time (UTC+3) internally**
- Adds 10,800 seconds (3 hours) to GPS time
- Location: [src/ephemeris.py](src/ephemeris.py#L475-L480)

```python
def compute_glonass_orbit(...):
    """GLONASS orbit computation"""
    
    # Moscow time correction: +10800 seconds (3 hours)
    i_day = int((tf + 10800.0 + 0.005) / trafo.Constants().day_seconds)
    t_day = tf + 10800.0 - i_day * trafo.Constants().day_seconds
    
    # With correction for Moscow time
    [iy, DOY, hh, mm, ss] = trafo.gpsTime2y_doy_hms(
        self.week, tf + 10800.0)
```

**This is the PRIMARY difference in coordinate handling: GLONASS time correction shifts the state vector computation.**

---

### 4. Clock Bias/Drift Handling

#### GPS/Galileo/BeiDou/QZSS:
```python
dt_sv = ephemeris.af0  # Clock bias (first order term)
```

#### GLONASS:
Uses **frequency bias (gamma) and clock bias (tau)** computed together:

```python
# RINEX conventions apply sign inversion
gamma = ephemeris.gamma    # Frequency bias (s/s)
tau = -ephemeris.tau       # Clock bias (s) - note the negation!

# Clock drift is computed during propagation
dts = -(tau - gamma * tk)  # Clock bias + frequency drift effect
```

**Important:** GLONASS uses `gamma` (frequency bias coefficient) while GPS uses only `af0` and `af1`.

---

### 5. Day/Time Reference System

#### GPS:
- Uses continuous GPS week numbering (since Jan 6, 1980)
- Time continuous across day boundaries

#### GLONASS:
- Uses 4-year cycle with day-of-cycle reference
- Resets every 4 years
- Requires conversion:

```python
# GLONASS uses a 4-year (1461-day) cycle
if np.mod(iy, 4) != 0:
    DOY = DOY + np.mod(iy, 4) * 365 + 1
i_day = DOY  # day in four years cycle
```

**This means:** GLONASS satellite coordinates depend on which 4-year cycle you're in, not absolute GPS time.

---

### 6. Coordinate Frame and Field Ordering

**IMPORTANT:** Both GPS and GLONASS use the **SAME field ordering** in OSR:

```python
# Same for ALL constellations in OSR:
state[0] = X (ECEF)
state[1] = Y (ECEF)
state[2] = Z (ECEF)
state[3] = Vx (m/s)
state[4] = Vy (m/s)
state[5] = Vz (m/s)
```

**No reordering occurs.** The difference is:
- **GLONASS ephemeris** delivers [X, Y, Z, Vx, Vy, Vz] directly
- **GPS ephemeris** delivers Keplerian elements that must be propagated to get [X, Y, Z, Vx, Vy, Vz]

---

### 7. Numerical Integration for GLONASS

#### Method: Runge-Kutta 45 (RK45)
- Location: [src/ephemeris.py](src/ephemeris.py#L560-L620)
- Used to propagate state vector from reference epoch to computation epoch
- Includes luni-solar perturbations (as `ax_ls`, `ay_ls`, `az_ls`)
- Maximum time step: 30 seconds

```python
# Differential equations for GLONASS state propagation
def f(t, y):
    # y = [x, y, z, vx, vy, vz]
    # Returns: [vx, vy, vz, ax, ay, az]
    
    # Includes:
    # 1. Gravitational acceleration
    # 2. Earth rotation effects
    # 3. J2 (Earth oblateness) perturbations
    # 4. Luni-solar perturbations (from ephemeris)
```

**GPS does NOT use numerical integration** - it uses analytical Kepler propagation formulas.

---

### 8. Unit System and Coordinate Reference

#### GPS (and others):
- Position: WGS84/ECEF
- Velocity: Computed from Kepler element rates

#### GLONASS:
- Position: **PZ-90 (GLONASS reference frame)**
- **Note:** Modern GLONASS uses PZ-90.02/PZ-90.11 which is very close to WGS84
- Velocity: From direct ephemeris derivatives
- Location: [src/ephemeris.py](src/ephemeris.py#L555)

```python
# PZ90 data
gm = trafo.Constants().mu_glo  # [m³/s²] gravitational constant for GLONASS
ae = 6378136.0  # [m] Earth radius in PZ-90
J2_0 = 1082625.75e-9  # J2 coefficient for PZ-90
```

---

## Coordinate Unit Conversions

### State Vector Units (Same for all GNSS)

| Field | OSR Storage | Input Ephemeris | Conversion |
|-------|-------------|-----------------|-----------|
| X, Y, Z | Meters (ECEF) | GPS: Calculated from elements<br>GLONASS: Meters (from RINEX) | GLONASS: scaled × 1e3 during propagation |
| Vx, Vy, Vz | m/s | GPS: Computed from rates<br>GLONASS: m/s (from RINEX) | Direct storage |
| Clock bias | Meters | Seconds | Multiplied by speed of light (c) |
| Orbit correction | Meters | Depends on message | Direct storage |
| Elevation | Radians | Computed from geometry | Stored as radians in OSR |

### GLONASS-Specific Scaling

Location: [src/ephemeris.py](src/ephemeris.py#L535-L540)

```python
# Initial state vector from ephemeris is in kilometers, convert to meters
state_0 * 1e3  # Multiply by 1000

# Luni-solar accelerations in km/s², convert to m/s²
luni_solar * 1e3  # Multiply by 1000
```

---

## Code Snippets: OSR Extraction vs Creation

### Data Flow for GPS vs GLONASS

#### GPS Satellite Processing:
```python
# ssrz_ssr2osr.py lines 388-416
orbit_p = Orbit(gnss='G', ...)  # GPS
sat_state, sat_nav_clk = orbit_p.compute_state_vector(
    ephemeris,  # Contains Keplerian elements
    sat_clock=True, 
    light_time=True, 
    sagnac_eff=True
)
# sat_state = [X, Y, Z, Vx, Vy, Vz] in ECEF

self.x[ii][jj] = sat_state[0]  # Store X
self.y[ii][jj] = sat_state[1]  # Store Y
self.z[ii][jj] = sat_state[2]  # Store Z
self.vx[ii][jj] = sat_state[3] # Store Vx
self.vy[ii][jj] = sat_state[4] # Store Vy
self.vz[ii][jj] = sat_state[5] # Store Vz
```

#### GLONASS Satellite Processing:
```python
# Same code path! Only internal computation differs
orbit_p = Orbit(gnss='R', ...)  # GLONASS
sat_state, sat_nav_clk = orbit_p.compute_state_vector(
    ephemeris,  # Contains [x, y, z, vx, vy, vz, ddx, ddy, ddz]
    sat_clock=True, 
    light_time=True, 
    sagnac_eff=True
)
# sat_state = [X, Y, Z, Vx, Vy, Vz] in ECEF

# EXACT SAME STORAGE:
self.x[ii][jj] = sat_state[0]   # Store X
self.y[ii][jj] = sat_state[1]   # Store Y
# ... etc
```

---

## References and Source Code Locations

### Main OSR Class Definition
- **File:** [src/ssrz_ssr2osr.py](src/ssrz_ssr2osr.py)
- **Class:** `ssr2osr`
- **Lines:** 46-300 (initialization)
- **Key method:** `__init__()` and `__str__()`

### Ephemeris/Orbit Computation
- **File:** [src/ephemeris.py](src/ephemeris.py)
- **Methods:**
  - `compute_state_vector()` - Dispatches to GPS or GLONASS handler (lines 297-461)
  - `compute_glonass_orbit()` - GLONASS-specific orbit computation (lines 470-560)
  - `propagate_state()` - RK45 numerical integration (lines 565-620)
  - `propagate_orbit_elements()` - GPS/Galileo/etc (separate method)

### OSR Extraction/Access
- **File:** [src/do_ssrz_demo.py](src/do_ssrz_demo.py)
- **Function:** `extract_sat_coordinates()` (lines 98-150)
- **Function:** `format_osr_details()` (lines 651-707)

### Clock Handling
- **GPS:** Uses `af0`, `af1`, `af2` (frequency polynomial)
- **GLONASS:** Uses `tau`, `gamma`, `dt_tau_c` (bias + linear drift)

---

## Summary: GPS vs GLONASS Field Differences

| Aspect | GPS | GLONASS | OSR Field |
|--------|-----|---------|-----------|
| **Ephemeris Type** | Keplerian elements | Position + velocity vectors | N/A (abstracted) |
| **Propagation** | Analytical (Kepler) | Numerical (RK45) | N/A (abstracted) |
| **State Vector** | Computed [X,Y,Z,Vx,Vy,Vz] | Direct [X,Y,Z,Vx,Vy,Vz] | Same storage |
| **Time Reference** | GPS time | GPS time + 3h (Moscow) | GPS week/epoch |
| **Clock Model** | af0, af1, af2 | tau, gamma, dt_tau_c | nav_clock (meters) |
| **Coordinate Frame** | WGS84/ECEF | PZ-90/ECEF | ECEF (same) |
| **Velocity Unit** | Derived m/s | Direct m/s | m/s (same) |
| **Day Reference** | Continuous GPS week | 4-year cycle | N/A (not stored) |
| **Field Ordering** | [X,Y,Z,Vx,Vy,Vz] | [X,Y,Z,Vx,Vy,Vz] | **IDENTICAL** |

---

## Conclusion

**The OSR class uses IDENTICAL field structures for GPS and GLONASS.** All position/velocity data are stored in the same order ([X, Y, Z, Vx, Vy, Vz]) in ECEF coordinates. The differences between constellations are:

1. **Ephemeris input format** (Kepler vs state vector)
2. **Orbit propagation method** (analytical vs numerical)
3. **Time reference system** (Moscow time offset for GLONASS)
4. **Clock model** (polynomial vs bias+drift)
5. **Coordinate reference frame** (WGS84 vs PZ-90, though functionally equivalent in modern systems)

These differences are **completely abstracted away** by the `Orbit` class, so external code accessing OSR sees a uniform interface regardless of constellation.
