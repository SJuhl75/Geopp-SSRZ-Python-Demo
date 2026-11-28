# OSR Structure Research Summary

## Documents Created

This research produced three comprehensive documentation files analyzing OSR (Orbit and Satellite position Representation) data structure and GLONASS-specific handling:

### 1. [OSR_STRUCTURE_GLONASS_DIFFERENCES.md](OSR_STRUCTURE_GLONASS_DIFFERENCES.md)
**Primary reference document** - Contains:
- Complete OSR class field definitions
- Initialization details
- GPS vs GLONASS coordinate storage differences
- Numerical integration for GLONASS
- Clock bias/drift models
- Unit conversions
- Comprehensive comparison table

### 2. [OSR_DATA_FLOW_DIAGRAM.md](OSR_DATA_FLOW_DIAGRAM.md)
**Visual and algorithmic documentation** - Contains:
- ASCII flowchart showing data transformations
- Detailed GLONASS 4-year cycle explanation
- Time reference system differences (GPS vs Moscow time)
- Clock models visualization
- State vector composition details
- Coordinate frame transformations

### 3. [OSR_EXACT_CODE_REFERENCES.md](OSR_EXACT_CODE_REFERENCES.md)
**Implementation reference** - Contains:
- Exact file paths and line numbers
- Code snippets for all key functions
- OSR initialization code
- Orbit propagation dispatch logic
- GLONASS-specific numerical integration
- Extraction functions and examples

---

## Key Findings

### 1. OSR Structure Definition

**The OSR class is NOT a traditional struct but a dynamic Python object.**

Located in: [src/ssrz_ssr2osr.py](src/ssrz_ssr2osr.py#L46-L300)

**Primary fields:**
```python
# Position/Velocity (ECEF, meters and m/s)
self.x, self.y, self.z         # Position coordinates
self.vx, self.vy, self.vz      # Velocity vectors

# Corrections (meters or physical units)
self.orb                        # Orbit corrections
self.nav_clock                  # Navigation clock
self.clk, self.clk_hr          # Clock corrections (low-rate, high-rate)
self.cbias, self.pbias         # Code/phase bias
self.gvi, self.gsi, self.gri   # Ionosphere (global/satellite/grid)
self.rsi                        # Regional satellite ionosphere
self.gt, self.rt, self.grt     # Troposphere (global/regional/grid)
self.wup, self.shap            # Wind-up, Shapiro effect

# Geometry
self.el, self.az               # Elevation/azimuth angles
self.sat_state                 # Complete [x,y,z,vx,vy,vz]

# Identification
self.sats                       # List of satellites per constellation
```

### 2. Data Structure Layout

**OSR uses nested lists with GNSS constellation indexing:**

```
osr.x = [
    [sat1_x, sat2_x, ...],    # Index 0: GPS (G)
    [sat1_x, sat2_x, ...],    # Index 1: GLONASS (R)
    [sat1_x, sat2_x, ...],    # Index 2: Galileo (E)
    [sat1_x, sat2_x, ...],    # Index 3: BeiDou (C)
    [sat1_x, sat2_x, ...]     # Index 4: QZSS (J)
]
```

**Access pattern (identical for all GNSS):**
```python
x_coord = osr.x[ii][jj]        # ii=GNSS index, jj=satellite index
y_coord = osr.y[ii][jj]
z_coord = osr.z[ii][jj]
vx = osr.vx[ii][jj]
vy = osr.vy[ii][jj]
vz = osr.vz[ii][jj]
```

### 3. Field Ordering - NO DIFFERENCES

**Critical Finding:** GPS and GLONASS use IDENTICAL field ordering in OSR.

Both produce state vector in same order:
```python
state[0] = X (ECEF, meters)
state[1] = Y (ECEF, meters)
state[2] = Z (ECEF, meters)
state[3] = Vx (m/s)
state[4] = Vy (m/s)
state[5] = Vz (m/s)
```

**No reordering occurs internally.** The difference is:
- **GPS ephemeris:** Contains Keplerian elements → computed to [X,Y,Z,Vx,Vy,Vz]
- **GLONASS ephemeris:** Contains [X,Y,Z,Vx,Vy,Vz] directly + accelerations

### 4. GLONASS-Specific Handling

#### A. Orbit Propagation Method
- **GPS/Galileo/BeiDou/QZSS:** Analytical Kepler propagation
- **GLONASS:** Numerical Runge-Kutta 4th order (RK45) integration

Location: [src/ephemeris.py](src/ephemeris.py#L297-L461)

#### B. Reference Time System
**GPS:** Uses GPS time directly
**GLONASS:** Adds 10,800 seconds (3 hours) for Moscow time

```python
# GLONASS Moscow time offset
i_day = int((tf + 10800.0 + 0.005) / trafo.Constants().day_seconds)
t_day = tf + 10800.0 - i_day * trafo.Constants().day_seconds
```

#### C. Day Reference System
**GPS:** Continuous GPS week numbering (since 1980)
**GLONASS:** 4-year cycle (1461 days) with day-of-cycle reference

```python
if np.mod(iy, 4) != 0:
    DOY = DOY + np.mod(iy, 4) * 365 + 1
i_day = DOY  # day in four years cycle
```

#### D. Initial State Vector
**GPS:** Derived from Keplerian orbit elements
**GLONASS:** Direct from RINEX ephemeris

```python
# GLONASS: direct extraction
state_0 = np.array([
    ephemeris.xn,      # X position (meters)
    ephemeris.yn,      # Y position (meters)
    ephemeris.zn,      # Z position (meters)
    ephemeris.dxn,     # X velocity (m/s)
    ephemeris.dyn,     # Y velocity (m/s)
    ephemeris.dzn      # Z velocity (m/s)
])
```

#### E. Clock Bias Model
**GPS:** Polynomial: `af0 + af1*Δt + af2*Δt²`
**GLONASS:** Linear: `-tau + gamma*tk` (bias + frequency drift)

```python
# GLONASS clock
dts = -(tau - gamma * tk)
# (Note: tau is negated from RINEX convention)
```

#### F. Numerical Integration
GLONASS uses RK45 to integrate equations of motion including:
- Gravitational acceleration
- Earth rotation effects (Coriolis term)
- J2 perturbations (Earth oblateness)
- Luni-solar perturbations
- Maximum step: 30 seconds

Location: [src/ephemeris.py](src/ephemeris.py#L560-L620)

#### G. Coordinate Frames
**GPS:** WGS84 ECEF
**GLONASS:** PZ-90 ECEF (modern: PZ-90.02/PZ-90.11, transformation ~1m to WGS84)

#### H. Unit Conversions
GLONASS scaling (1000x) for km → m conversion:

```python
state_0 * 1e3         # Scale to meters
luni_solar * 1e3      # Scale accelerations to m/s²
```

### 5. Coordinate Unit Conversions

| Unit | GPS/Others | GLONASS | OSR Storage |
|------|-----------|---------|-------------|
| Position (X,Y,Z) | Computed from Kepler | RINEX in km × 1000 | Meters (ECEF) |
| Velocity (Vx,Vy,Vz) | Computed from rates | RINEX in km/s × 1000 | m/s |
| Acceleration | N/A | RINEX in km/s² × 1000 | m/s² (internal) |
| Clock bias | Seconds | Seconds (negated) | Meters |
| Elevation | Computed | Computed | Radians |

### 6. Signal Frequency Handling

**GPS:** Fixed carrier frequencies (L1, L2, L5)
**GLONASS:** FDMA (Frequency Division Multiple Access) - each satellite has unique frequency based on channel number from ephemeris

Location: [src/ssrz_ssr2osr.py](src/ssrz_ssr2osr.py#L984-L1002)

---

## Code Flow Comparison

### GPS Satellite Processing
```
Ephemeris (Kepler) 
    ↓
propagate_orbit_elements() 
    ↓ (analytical formulas)
[X, Y, Z, Vx, Vy, Vz]
    ↓
Store in OSR.x, y, z, vx, vy, vz
```

### GLONASS Satellite Processing
```
Ephemeris [X, Y, Z, Vx, Vy, Vz] + accelerations
    ↓
compute_glonass_orbit()
    ↓ (Moscow time offset: +10800s)
propagate_state() [RK45 numerical integration]
    ↓ (30s max step)
[X, Y, Z, Vx, Vy, Vz]
    ↓
Store in OSR.x, y, z, vx, vy, vz
```

**Same output format despite different internal processing.**

---

## File References

### Primary Source Files

1. **[src/ssrz_ssr2osr.py](src/ssrz_ssr2osr.py)**
   - OSR class definition: lines 46-300
   - Satellite processing: lines 350-425
   - GLONASS frequency handling: lines 320-395, 984-1002
   - Signal computation: lines 900-1050

2. **[src/ephemeris.py](src/ephemeris.py)**
   - Orbit class: lines 270-600
   - GPS vs GLONASS dispatch: lines 297-310
   - GLONASS orbit computation: lines 470-560
   - Numerical integration (RK45): lines 565-620
   - Propagate orbit elements (GPS): separate method

3. **[src/do_ssrz_demo.py](src/do_ssrz_demo.py)**
   - Extract coordinates: lines 98-150
   - Format OSR details: lines 651-707
   - OSR satellite extraction: lines 1512-1581

### Supporting Files

4. **[docs/CORRECTION_OBJECTS_DETAILED.md](docs/CORRECTION_OBJECTS_DETAILED.md)**
   - OSR field documentation
   - Correction object structures

5. **[docs/VRS_EPHEMERIS_FILTERING.md](docs/VRS_EPHEMERIS_FILTERING.md)**
   - GLONASS ephemeris handling
   - MT1020 format reference

---

## Key Code Snippets

### OSR Field Storage (Identical for All GNSS)
```python
# From ssrz_ssr2osr.py lines 410-416
self.x[ii][jj] = sat_state[0]   # X coordinate (meters)
self.y[ii][jj] = sat_state[1]   # Y coordinate (meters)
self.z[ii][jj] = sat_state[2]   # Z coordinate (meters)
self.vx[ii][jj] = sat_state[3]  # X velocity (m/s)
self.vy[ii][jj] = sat_state[4]  # Y velocity (m/s)
self.vz[ii][jj] = sat_state[5]  # Z velocity (m/s)
```

### GLONASS Time Correction
```python
# From ephemeris.py lines 475-480
# Moscow time correction: +10800 seconds (3 hours)
i_day = int((tf + 10800.0 + 0.005) / trafo.Constants().day_seconds)
t_day = tf + 10800.0 - i_day * trafo.Constants().day_seconds
```

### GLONASS Clock Model
```python
# From ephemeris.py lines 497-502
# Clock bias with frequency drift
gamma = ephemeris.gamma  # Frequency bias (s/s)
tau = -ephemeris.tau    # Clock bias (s) - RINEX convention negated
dts = -(tau - gamma * tk)
```

### GLONASS 4-Year Cycle
```python
# From ephemeris.py lines 484-489
if np.mod(iy, 4) != 0:
    DOY = DOY + np.mod(iy, 4) * 365 + 1
i_day = DOY  # day in four years cycle
```

---

## Conclusion

**The OSR data structure uses uniform field definitions across all GNSS constellations.** Position and velocity are always stored in the same order ([X, Y, Z, Vx, Vy, Vz]) in ECEF coordinates. 

The significant differences between GPS and GLONASS processing—including ephemeris format, propagation method, time reference system, and clock model—are completely abstracted by the `Orbit` class. External code accessing OSR sees no indication of which computation method was used internally.

All three documentation files ([OSR_STRUCTURE_GLONASS_DIFFERENCES.md](OSR_STRUCTURE_GLONASS_DIFFERENCES.md), [OSR_DATA_FLOW_DIAGRAM.md](OSR_DATA_FLOW_DIAGRAM.md), and [OSR_EXACT_CODE_REFERENCES.md](OSR_EXACT_CODE_REFERENCES.md)) together provide complete reference material for understanding OSR structure and GLONASS-specific implementation details.
