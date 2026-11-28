# Satellite ECEF Position Computation from Ephemeris at Observation Time in RTKLIB

## Overview

RTKLIB computes satellite ECEF (Earth-Centered, Earth-Fixed) positions from broadcast ephemeris using **Kepler orbit integration**. This process is fundamental to:
- Real-time positioning (RTK)
- Azimuth/Elevation angle computation in the `sat` command
- Observation data quality assessment

---

## 1. Main Entry Point: `eph2pos()` Function

**Source**: [ephemeris.c - lines 214+](../RTKLIB/src/ephemeris.c#L214)

The core function is `eph2pos()` which computes satellite position and clock bias at a specified observation time:

```c
extern void eph2pos(gtime_t time, const eph_t *eph, double *rs, double *dts, double *var)
{
    double tk,M,E,Ek,sinE,cosE,u,r,i,O,sin2u,cos2u,x,y,sinO,cosO,cosi,mu,omge;
    
    // Step 1: Compute time offset from ephemeris reference epoch
    tk = timediff(time, eph->toe);
    
    // Step 2: Compute Mean Anomaly at observation time
    M = eph->M0 + (sqrt(mu/(eph->A*eph->A*eph->A)) + eph->deln)*tk;
    
    // Step 3: Solve Kepler's equation using Newton-Raphson iteration
    for (n=0, E=M, Ek=0.0; fabs(E-Ek) > RTOL_KEPLER && n < MAX_ITER_KEPLER; n++) {
        Ek = E;
        E -= (E - eph->e*sin(E) - M) / (1.0 - eph->e*cos(E));
    }
    
    // Step 4: Compute True Anomaly and orbital radius
    sinE = sin(E); cosE = cos(E);
    u = atan2(sqrt(1.0 - eph->e*eph->e)*sinE, cosE - eph->e) + eph->omg;
    r = eph->A * (1.0 - eph->e*cosE);
    
    // Step 5: Apply perturbation corrections (eccentricity and inclination effects)
    sin2u = sin(2.0*u); cos2u = cos(2.0*u);
    u += eph->cus*sin2u + eph->cuc*cos2u;
    r += eph->crs*sin2u + eph->crc*cos2u;
    i = eph->i0 + eph->idot*tk;
    
    // Step 6: Compute satellite position in orbital plane
    x = r*cos(u);
    y = r*sin(u);
    
    // Step 7: Apply Longitude of Ascending Node correction
    O = eph->OMG0 + (eph->OMGd - OMGE)*tk - OMGE*eph->toas;
    
    // Step 8: Transform from orbital plane to ECEF coordinate system
    sinO = sin(O); cosO = cos(O); cosi = cos(i); sini = sin(i);
    
    rs[0] = cosO*x - sinO*y*cosi;           // X in ECEF (meters)
    rs[1] = sinO*x + cosO*y*cosi;           // Y in ECEF (meters)
    rs[2] = y*sin(i);                        // Z in ECEF (meters)
    
    // Step 9: Compute satellite clock bias
    dts[0] = eph->f0 + eph->f1*tk + eph->f2*tk*tk;
    
    // Step 10: Apply relativistic correction to clock bias
    dts[0] -= 2.0*dot3(rs, rs+3)/CLIGHT/CLIGHT;
    
    // Step 11: Compute position variance estimate
    *var = var_uraeph(sys, eph->sva);
}
```

**Input Parameters**:
- `time` - Observation time (GPS time format `gtime_t`)
- `eph` - Ephemeris structure containing orbital parameters
- `rs` - Output: satellite position and velocity `[x, y, z, vx, vy, vz]` in meters
- `dts` - Output: satellite clock bias `[bias, drift]` in seconds
- `var` - Output: position and clock error variance in meters²

---

## 2. Kepler Equation Solution

### 2.1 The Kepler Equation

The Kepler equation relates three anomalies in satellite orbits:

$$E - e \sin(E) = M$$

Where:
- **E** = Eccentric Anomaly (unknown, what we solve for)
- **e** = Eccentricity of the orbit (0 for circular, 0-1 for elliptical)
- **M** = Mean Anomaly at observation time
- The equation describes where the satellite is at time `t`

### 2.2 Mean Anomaly Computation

Before solving Kepler's equation, compute M at the observation time:

$$M = M_0 + \left(\sqrt{\frac{\mu}{a^3}} + \Delta n\right) \cdot t_k$$

Where:
- $M_0$ = Mean Anomaly at Time of Ephemeris (from broadcast message)
- $\mu$ = Gravitational parameter (system-dependent, see Key Variables)
- $a$ = Semi-major axis (sqrt of `A` from ephemeris)
- $\Delta n$ = Mean Motion Correction (`deln` from ephemeris)
- $t_k$ = Time offset from toe: `tk = observation_time - toe`

### 2.3 Newton-Raphson Iteration

RTKLIB uses Newton-Raphson method to solve for E:

```c
for (n=0, E=M, Ek=0.0; fabs(E-Ek) > RTOL_KEPLER && n < MAX_ITER_KEPLER; n++) {
    Ek = E;                                        // Save previous value
    E -= (E - eph->e*sin(E) - M) / (1.0 - eph->e*cos(E));  // Newton step
}
```

**Convergence Criteria**:
- Tolerance: `RTOL_KEPLER = 1e-12` radians (extremely precise)
- Max iterations: `MAX_ITER_KEPLER = 10`
- Usually converges in 2-5 iterations for GPS orbits

**Iteration Formula**:
$$E_{n+1} = E_n - \frac{E_n - e\sin(E_n) - M}{1 - e\cos(E_n)}$$

---

## 3. Coordinate Transformation (Orbital → ECEF)

### 3.1 Orbital Plane Coordinates

After solving for E, compute satellite position in the orbital plane:

```c
// True Anomaly (angle from perigee)
u = atan2(sqrt(1.0 - e²)*sin(E), cos(E) - e) + ω

// Orbital radius (distance from Earth center)
r = a*(1.0 - e*cos(E))

// Perturbations in orbital plane
u += cus*sin(2u) + cuc*cos(2u)
r += crs*sin(2u) + crc*cos(2u)

// Orbital plane position
x = r*cos(u)
y = r*sin(u)
```

Where:
- **u** = Argument of Latitude (angular position in orbit)
- **r** = Radial distance from Earth center
- **ω** = Argument of Perigee (`omg` from ephemeris)
- **cus, cuc, crs, crc** = Harmonic perturbation coefficients

### 3.2 ECEF Transformation

Three rotation matrices transform from orbital plane to Earth-fixed frame:

**1. Rotation by Longitude of Ascending Node (Ω)**
$$\Omega = \Omega_0 + (\dot{\Omega} - \omega_e) t_k - \omega_e \cdot t_{oas}$$

**2. Rotation by Inclination (i)**
$$i = i_0 + \dot{i} \cdot t_k$$

**3. ECEF Transformation Matrix**

The complete transformation is:
$$\begin{bmatrix} X_{ECEF} \\ Y_{ECEF} \\ Z_{ECEF} \end{bmatrix} = \begin{bmatrix} \cos\Omega & -\sin\Omega\cos i & 0 \\ \sin\Omega & \cos\Omega\cos i & 0 \\ 0 & \sin i & 0 \end{bmatrix} \begin{bmatrix} r\cos u \\ r\sin u \\ 0 \end{bmatrix}$$

**Implementation in RTKLIB**:
```c
sinO = sin(O); cosO = cos(O); 
cosi = cos(i); sini = sin(i);

rs[0] = cosO*x - sinO*y*cosi;           // X [meters]
rs[1] = sinO*x + cosO*y*cosi;           // Y [meters]
rs[2] = y*sini;                          // Z [meters]
```

### 3.3 Satellite Velocity

Similarly computed from orbital velocity:
```c
xg = -A*sqrt(mu/(A*A*A))*sinE*vx + sqrt(mu/p)*cosE*vy;
yg = sqrt(1.0 - e*e)*A*sqrt(mu/(A*A*A))*cosE*vx + sqrt(mu/p)*sinE*vy;

rs[3] = cosO*xg - sinO*yg*cosi - sinO*sini*zg;  // vX [m/s]
rs[4] = sinO*xg + cosO*yg*cosi + cosO*sini*zg;  // vY [m/s]
rs[5] = yg*sini + zg*cosi;                       // vZ [m/s]
```

---

## 4. Input Ephemeris Parameters

### 4.1 Orbital Elements (from RTCM 3 or RINEX)

| Parameter | RTCM ID | Description | Units |
|-----------|---------|-------------|-------|
| `sat` | - | Satellite number (PRN) | 1-32 (GPS) |
| `toe` | 216 | **Time of Ephemeris** - Reference epoch | GPS time |
| `toc` | 216 | Time of Clock | GPS time |
| `ttr` | 216 | Transmission Time | GPS time |
| `A` | 216 | **Semi-major axis squared** | $m^2$ |
| `e` | 216 | **Eccentricity** | dimensionless |
| `i0` | 216 | **Inclination at toe** | radians |
| `M0` | 216 | **Mean Anomaly at toe** | radians |
| `OMG0` | 216 | **Longitude of Ascending Node at toe** | radians |
| `omg` | 216 | **Argument of Perigee** | radians |
| `deln` | 216 | Mean Motion Correction | rad/s |
| `OMGd` | 216 | **Rate of RAAN (dΩ/dt)** | rad/s |
| `idot` | 216 | Rate of Inclination (di/dt) | rad/s |

### 4.2 Perturbation Coefficients (Harmonic Corrections)

| Parameter | RTCM ID | Description | Units |
|-----------|---------|-------------|-------|
| `cus` | 216 | Sine correction to argument of latitude | radians |
| `cuc` | 216 | Cosine correction to argument of latitude | radians |
| `crs` | 216 | Sine correction to orbital radius | meters |
| `crc` | 216 | Cosine correction to orbital radius | meters |
| `cis` | 216 | Sine correction to inclination | radians |
| `cic` | 216 | Cosine correction to inclination | radians |

### 4.3 Clock Bias Parameters

| Parameter | RTCM ID | Description | Units |
|-----------|---------|-------------|-------|
| `f0` | 216 | Satellite clock bias | seconds |
| `f1` | 216 | Satellite clock drift | s/s |
| `f2` | 216 | Satellite clock drift rate | s/s² |
| `tgd[0]` | 216 | Group Delay (L1-L2) | seconds |
| `tgd[1]` | 216 | Group Delay 2 | seconds |

### 4.4 Health and Accuracy Indicators

| Parameter | RTCM ID | Description |
|-----------|---------|-------------|
| `sva` | 216 | Satellite vector accuracy (URA index) |
| `svh` | 216 | Satellite health flag |
| `iode` | 216 | Issue of Data (Ephemeris) |
| `iodc` | 216 | Issue of Data (Clock) |

---

## 5. Key Variables Used

### 5.1 Gravitational and Physical Constants

| Variable | Value (GPS) | Value (Galileo) | Value (BeiDou) | Meaning |
|----------|------------|-----------------|-----------------|---------|
| `mu` | $3.9860047 \times 10^{14}$ m³/s² | $3.986004418 \times 10^{14}$ m³/s² | $3.986004418 \times 10^{14}$ m³/s² | Earth gravitational parameter |
| `OMGE` | $7.2921151467 \times 10^{-5}$ rad/s | $7.2921151467 \times 10^{-5}$ rad/s | $7.2921151467 \times 10^{-5}$ rad/s | Earth rotation rate |
| `CLIGHT` | $2.99792458 \times 10^8$ m/s | - | - | Speed of light |

### 5.2 Time Variables

| Variable | Meaning | Critical Notes |
|----------|---------|-----------------|
| `time` | Observation time (GPS time) | Must be at or very close to actual reception |
| `toe` | Time of Ephemeris (from broadcast) | Reference epoch for orbit parameters |
| `tk = time - toe` | **Time offset** | **MUST be within ±4 hours for valid computation** |
| `toc` | Time of Clock (from broadcast) | Reference for clock parameters |

**CRITICAL**: If `tk` is significantly negative or > ±4 hours, the orbit propagation will converge to the **WRONG satellite location**, resulting in:
- Incorrect ECEF position
- Negative/incorrect elevation angles
- Satellites appearing below horizon when they're above

### 5.3 Orbital Mechanics Variables

| Variable | Meaning | Range |
|----------|---------|-------|
| `M` | Mean Anomaly | [0, 2π) radians |
| `E` | Eccentric Anomaly | [0, 2π) radians |
| `u` | Argument of Latitude | [0, 2π) radians |
| `r` | Orbital radius | ~26,600 km for GPS |
| `i` | Inclination angle | ~55° for GPS, ~56° for Galileo |

---

## 6. Context: Where This is Called

### 6.1 In RTK Processing Pipeline

```
RTK Solver Main Loop
  ├─ Read observations at time T
  ├─ For each visible satellite S:
  │   ├─ Call satpos(T, S) 
  │   │   └─ Selects ephemeris source (broadcast, precise, SSR)
  │   │       └─ If broadcast: calls eph2pos(T, ephemeris, &rs, &dts, &var)
  │   │
  │   ├─ Compute baseline to satellite: geodist(rs, receiver_pos, &az_el)
  │   │   └─ Stores result in rtk->ssat[S].azel[0] (azimuth)
  │   │   └─ Stores result in rtk->ssat[S].azel[1] (elevation)
  │   │
  │   ├─ Filter satellite by elevation mask (if el < 0, skip)
  │   └─ Include in positioning solution
  │
  └─ Solve RTK/PPP equations using filtered observations
```

### 6.2 In the `sat` Command Display

When user types `sat` in rtkrcv console:

```
cmd_satellite()                    [rtkrcv.c line 1133]
  ├─ Get RTK solver state: rtk->ssat[i].azel[0] (azimuth)
  │                        rtk->ssat[i].azel[1] (elevation)
  │
  ├─ Convert to degrees: az_deg = azel[0] * R2D
  │                      el_deg = azel[1] * R2D
  │
  └─ Display in table:
      SAT C1  Az   El  L1  L2 ...
      G01 OK  123.5  45.2  OK  OK ...
      G02 OK  234.1 -15.3  -   - ...  (filtered: el < 0°)
```

### 6.3 Time Flow in Observation Processing

```
t = GPS time of observation (from GNSS receiver)
  │
  ├─ RTKLIB receives observation at time t
  │
  ├─ Retrieves ephemeris with toe closest to t
  │   └─ ephemeris.toe ≈ t ± few hours (normal)
  │
  ├─ Computes tk = t - toe
  │   └─ **Should be within ±4 hours**
  │   └─ **In VRS case: if tk < -3600s, ephemeris rejected**
  │
  ├─ Calls eph2pos(t, ephemeris, ...) with tk offset
  │
  └─ If tk is stale (t >> toe) → WRONG satellite position
      └─ Elevation angles become negative
      └─ Satellites appear below horizon
      └─ Observations rejected
```

---

## 7. Critical Detail: The `tk` Offset Problem

### 7.1 Why `tk` Must Be Valid

The Kepler equation solution depends crucially on accurate `tk`:

$$M = M_0 + n \cdot t_k$$

where $n = \sqrt{\frac{\mu}{a^3}} + \Delta n$ (mean motion)

- If `tk` is **accurate**, satellite is computed at **correct orbital location**
- If `tk` is **stale** (observation time much older than needed), satellite computed at **wrong location** 1-4 hours in the past
- Result: Ephemeris propagation converges to wrong point in satellite's orbit

### 7.2 Example: VRS Observation Scenario

**Case 1: CORRECT time synchronization**
```
System time now:        SOW = 90500 seconds
Observation time:       SOW = 90500 seconds  
Ephemeris toe:          SOW = 93600 seconds (2 hours ahead - normal!)
tk = 90500 - 93600 = -3100 seconds (-0.86 hours) ✓

Result: Satellite computed at correct location
        G13: elevation = +31°  ✓
        G20: elevation = +41°  ✓
```

**Case 2: STALE observation time (THE BUG)**
```
System time now:        SOW = 90500 seconds
Observation time:       SOW = 88275 seconds  (cached from 16 min ago)
Ephemeris toe:          SOW = 93600 seconds
tk = 88275 - 93600 = -5325 seconds (-1.48 hours) ✗

Result: Satellite computed at WRONG orbital location
        G13: elevation = -60°  ✗ (FILTERED OUT)
        G20: elevation = -51°  ✗ (FILTERED OUT)
        
        All 31 satellites appear below horizon!
```

### 7.3 Validation Thresholds in VRS Code

From [vrs_observations.py lines 680-694](../src/vrs_observations.py#L680):

```python
# Skip ephemeris if observation is too far before toe
if dt < -14400:  # More than 4 hours before toe
    continue
    
# Skip if observation too far after toe
if dt > 14400:   # More than 4 hours after toe
    continue
```

This represents the **safe validity window** for GPS ephemeris: ±4 hours from toe.

---

## 8. Summary: Complete Data Flow

```
Input Chain:
  Ephemeris (toe, A, e, i0, M0, OMG0, omg, ...)  
       ↓
  Observation Time (t)
       ↓
  Compute tk = t - toe
       ↓
  [CRITICAL CHECK: -14400 < tk < +14400?]
       ↓
Kepler Solver:
  Compute M = M0 + n*tk
       ↓
  Solve E from: E - e*sin(E) = M (Newton-Raphson)
       ↓
  Compute u = atan2(...), r = a*(1 - e*cos(E))
       ↓
  Add perturbations (cus, cuc, crs, crc, cis, cic)
       ↓
ECEF Transformation:
  Rotate by Ω (RAAN)
       ↓
  Rotate by i (inclination)
       ↓
  Result: [X, Y, Z] in ECEF frame
       ↓
Position Computation:
  Compute receiver→satellite vector
       ↓
  geodist() → [distance, az, el]
       ↓
Output:
  rtk->ssat[sat].azel[0] = azimuth (radians)
  rtk->ssat[sat].azel[1] = elevation (radians)
       ↓
Display in `sat` command or use in RTK solution
```

---

## 9. References

- **Source Files**: 
  - [/RTKLIB/src/ephemeris.c](../RTKLIB/src/ephemeris.c) - Core orbit computation
  - [/RTKLIB/src/rtkcmn.c](../RTKLIB/src/rtkcmn.c) - geodist() and geometric functions
  - [/RTKLIB/app/consapp/rtkrcv/rtkrcv.c](../RTKLIB/app/consapp/rtkrcv/rtkrcv.c) - prsatellite() display

- **Standards**:
  - RTCM 3.3 Specification (Differential GNSS Services)
  - GPS Interface Control Document (ICD)
  - RTKLIB Manual and API Documentation

- **Key Papers**:
  - Curtis, H.D. (2013). *Orbital Mechanics for Engineering Students*. Chapter on Kepler's Equation
  - Montenbruck, O., & Eberhard, G. (2005). *Satellite Orbits*. Springer

