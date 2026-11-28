# OSR Structure: Exact Code References and Snippets

## Complete File Cross-Reference

### 1. OSR Class Definition
**File:** [src/ssrz_ssr2osr.py](src/ssrz_ssr2osr.py)

#### Class Docstring and Purpose
**Lines 46-76:**
```python
class ssr2osr:
    """
        Class to compute the SSR influence for a user position using
        decoded SSRZ messages.

        Input:
            - ssr: ssr parameters at the considered epoch
            - md:  decoded metadata
            - week: GPS week of the computation
            - epoch: GPS TOW of the computation
            - nav_data: navigation data acquired from navigation RINEX
            - receiver: receiver WGS84 ellipsoidal coordinates and
                        cartesian coordinates
            - f_out_iono: debug file for global vtec computation
            - f_dbg: debug file
            - do_not_use_gnss: list of constellations not to be used
            - csv_out: if True, output SSI in csv format
            - sed_perm: if True, zero_tide tides in solid Earth tides
        Output:
            callable objects for the following SSR influences:
            - orbit
            - clock
            - code bias
            - phase bias
            - global ionosphere
            - global satellite-dependent ionosphere
            - regional ionosphere
            - grid ionosphere
            - regional troposphere
            - grid troposphere
            - shapiro effect
            - wind-up effect
    """
```

#### Field Initialization
**Lines 131-190:**
```python
def __init__(self, ssr, md, week, epoch, nav_data, receiver,
             f_out_iono, f_dbg, do_not_use_gnss=[], csv_out=False,
             do_sed=True, sed_perm=False):
    # ... (setup code)
    
    # ****************************
    # Variable initialization
    # ****************************
    # components initialization
    self.orb = []
    self.nav_clock = []
    self.clk = []
    self.clk_hr = []
    self.cbias = []
    self.pbias = []
    self.gvi = []
    self.gsi = []
    self.gri = []
    self.rsi = []
    self.gt = []
    self.rt = []
    self.grt = []
    self.wup = []
    self.shap = []
    self.el = []
    self.az = []
    # satellite state vector (position and velocity)
    self.x = []   # ADD X coordinates (ECEF)
    self.y = []   # ADD Y coordinates (ECEF)
    self.z = []   # ADD Z coordinates (ECEF)
    self.vx = []  # ADD X velocity
    self.vy = []  # ADD Y velocity
    self.vz = []  # ADD Z velocity
    self.sat_state = []
    # pierce point origins
    self.gsi_ppo = []
    self.rsi_ppo = []
```

#### Satellite State Vector Storage
**Lines 388-416:**
```python
# Compute orbit state vector once per satellite (reuse for all signals)
orbit_p = Orbit(gnss, xyz, epoch, week, ls_val)
# compute satellite state vector correcting for
# the satellite clock, light time and Sagnac effect
sat_clock = True    # ✓ 
light_time = True   # ✓ 
sagnac_eff = True   # ✓ 
sat_state, sat_nav_clk = orbit_p.compute_state_vector(
    ephemeris, sat_clock, light_time, sagnac_eff
)
self.sat_state[ii][jj] = sat_state      # ✓ 
self.nav_clock[ii][jj] = sat_nav_clk    # ✓ 
# Store ECEF coordinates and velocities for VRS extraction
self.x[ii][jj] = sat_state[0]  # X coordinate (meters)
self.y[ii][jj] = sat_state[1]  # Y coordinate (meters)
self.z[ii][jj] = sat_state[2]  # Z coordinate (meters)
self.vx[ii][jj] = sat_state[3]  # X velocity (m/s)
self.vy[ii][jj] = sat_state[4]  # Y velocity (m/s)
self.vz[ii][jj] = sat_state[5]  # Z velocity (m/s)
```

#### repr() Method
**Lines 843-846:**
```python
def __repr__(self):
    return ('OSR objects: week, epoch, sats, orb, clk, clk_hr, ' +
            'cbias, pbias, gsi, rsi, gri, grt, rt, el, az, wup, shap')
```

---

### 2. GPS vs GLONASS Ephemeris Handling

**File:** [src/ephemeris.py](src/ephemeris.py)

#### GLONASS Initialization
**Lines 280-295:**
```python
def __init__(self, gnss, receiver_xyz, epoch, week, ls=None):
    self.gnss = gnss
    self.receiver_xyz = receiver_xyz
    self.ls = ls
    self.epoch = epoch
    self.week = week
    self.c = trafo.Constants().c  # speed of light [m/s]
    self.omega_E = trafo.Constants().omega_e  # Earth rotation rate [rad/s]

    # copied from ssrz_ssr2osr.py
    if self.ls is None:
        if (gnss == "G") | (gnss == "E") | (gnss == "J"):
            self.ls = 0
        elif gnss == "C":
            self.ls = 14
```

#### GPS vs GLONASS Dispatch
**Lines 297-310:**
```python
def compute_state_vector(
    self,
    ephemeris,
    sat_clock_corrected=False,
    light_time_corrected=True,
    sagnac_corrected=True,
):
    """
    State vector computation. It includes both propagation of
    state vector (GLONASS) and orbit elements.
    """
    if self.gnss == "R":
        # GLONASS: uses propagate_state for numerical integration
```

#### GLONASS: Initial State Vector Extraction
**Lines 335-345:**
```python
# Get initial state vector directly from ephemeris
state_0 = np.array(
    [
        ephemeris.xn,      # X position (meters)
        ephemeris.yn,      # Y position (meters)
        ephemeris.zn,      # Z position (meters)
        ephemeris.dxn,     # X velocity (m/s)
        ephemeris.dyn,     # Y velocity (m/s)
        ephemeris.dzn      # Z velocity (m/s)
    ]
)
# get the luni-solar acc from ephemeris
luni_solar = np.array(
    [ephemeris.ddxn, ephemeris.ddyn, ephemeris.ddzn])
```

**KEY DIFFERENCE:** GLONASS ephemeris contains [x, y, z, vx, vy, vz] directly, not Keplerian elements.

#### GLONASS: Moscow Time Correction
**Lines 475-483:**
```python
def compute_glonass_orbit(
    self,
    tf,
    Rday,
    tb,
    tau,
    gamma,
    dt_tau_c,
    epsilon,
    luni_solar,
    d_xsv,
    td_xsv,
    state_0,
):
    """
    GLONASS orbit computation
    """
    i_day = int((tf + 10800.0 + 0.005) / trafo.Constants().day_seconds)
    t_day = tf + 10800.0 - i_day * trafo.Constants().day_seconds

    # With correction for Moscow time
    [iy, DOY, hh, mm, ss] = trafo.gpsTime2y_doy_hms(
        self.week, tf + 10800.0)
```

**KEY FEATURE:** `+ 10800.0` adds 3 hours (Moscow time offset) to GPS time.

#### GLONASS: 4-Year Cycle Reference
**Lines 484-489:**
```python
if np.mod(iy, 4) != 0:
    DOY = DOY + np.mod(iy, 4) * 365 + 1
i_day = DOY  # day in four years cycle

tk = (i_day - Rday) * trafo.Constants().day_seconds + (t_day - tb)
```

#### GLONASS: Clock Bias/Drift Handling
**Lines 497-502:**
```python
# calculate actual clock drift and bias
dts = -(tau - gamma * tk)
if np.abs(dt_tau_c) < 1.0:  # plausibilty check for TauC
    dts = dts - dt_tau_c

t_day = t_day - dts
```

**KEY DIFFERENCE:** Uses `gamma * tk` (frequency bias) instead of GPS polynomial terms.

#### GLONASS: State Vector Scaling (1000x)
**Lines 535-540:**
```python
state = Orbit.propagate_state(
    self, t0, state_0 * 1e3, luni_solar * 1e3, t_day
)
# Note: Initial state in km, scaled to m (*1e3)
# Luni-solar accelerations also scaled (*1e3)
```

#### GLONASS: Numerical Integration (RK45)
**Lines 565-620:**
```python
def propagate_state(self, t0, y0, parameters, tf):
    """
    Function to propagate the state vector of a satellite from initial
    conditions t0, y0 to the desired time tf. The maximum time step
    used by the integrator is hard coded to 30 seconds.
    Reference: GLONASS ICD, General Description of Code Division
    Multiple Access Signal System. Edition 1.0, Moskow, 2016
    """

    # differential function
    def f(t, y):
        ax_ls = parameters[0]  # luni-solar accelerations [m/s^2]
        ay_ls = parameters[1]
        az_ls = parameters[2]

        # PZ90 data
        gm = trafo.Constants().mu_glo  # [m^3/s^2] gravitational constant
        ae = 6378136.0  # [m]
        J2_0 = 1082625.75e-9  # second degree zonal coefficient
        oe = 7.2921151467e-5  # [rad/s] Earth mean angular velocity

        r = np.sqrt(y[0] ** 2 + y[1] ** 2 + y[2] ** 2)

        v_x = y[3]
        v_y = y[4]
        v_z = y[5]

        r2 = r**2
        r3 = r * r2
        r5 = r3 * r2

        # J20 factors
        J2_factor_1 = (
            -1.5e0 * J2_0 * gm * ae * ae /
            r5 * (1.0 - 5.0 * y[2] ** 2 / r2)
        )
        J2_factor_3 = (
            -1.5e0 * J2_0 * gm * ae * ae /
            r5 * (3.0 - 5.0 * y[2] ** 2 / r2)
        )

        a_x = (
            -gm / r3 * y[0]
            + J2_factor_1 * y[0]
            + oe**2 * y[0]
            + 2 * oe * y[4]
            + ax_ls
        )
        a_y = (
            -gm / r3 * y[1]
            + J2_factor_1 * y[1]
            + oe**2 * y[1]
            - 2 * oe * y[3]
            + ay_ls
        )
        a_z = -gm / r3 * y[2] + J2_factor_3 * y[2] + az_ls

        return [v_x, v_y, v_z, a_x, a_y, a_z]

    integrator = scipy.integrate.RK45(
        fun=f, t0=t0, y0=y0, t_bound=tf, max_step=30.0, atol=1e-12
    )
    while integrator.status != "finished":
        integrator.step()

    return integrator.y
```

**KEY ALGORITHM:** RK45 integrates equations of motion including:
- Gravitational acceleration
- Earth rotation effects (Coriolis)
- J2 perturbations (Earth oblateness)
- Luni-solar perturbations
- Maximum step: 30 seconds

---

### 3. GLONASS Signal Frequency Handling

**File:** [src/ssrz_ssr2osr.py](src/ssrz_ssr2osr.py)

#### Comment: GLONASS Frequencies Depend on Channel
**Line 984:**
```python
# GLONASS frequencies depend on channel number from ephemeris
```

#### Update GLONASS Frequencies After Ephemeris Available
**Lines 390-395:**
```python
# Update GLONASS signal frequencies now that ephemeris is available
if gnss == 'R' and ephemeris is not None:
    signal_frequencies = ssr2osr.compute_signal_frequencies(gnss, sig_list, ephemeris=ephemeris)
    # Format frequencies as "SIG=freq MHz SIG=freq MHz ..."
    freq_parts = [f"{str(k)}={v['freq']/1e6:.3f} MHz" for k, v in signal_frequencies.items() if v['freq'] is not None]
    freq_str = ' '.join(freq_parts)
```

**KEY POINT:** GLONASS is FDMA (Frequency Division Multiple Access) - each satellite has a different carrier frequency based on its channel number from ephemeris.

---

### 4. OSR Access/Extraction Functions

**File:** [src/do_ssrz_demo.py](src/do_ssrz_demo.py)

#### Extract Satellite Coordinates
**Lines 98-150:**
```python
def extract_sat_coordinates(osr, ii, jj):
    """Extract satellite ECEF coordinates from OSR object.
    
    Args:
        osr: OSR object containing satellite state
        ii: GNSS index (0=GPS, 1=GLONASS, etc.)
        jj: Satellite index
        
    Returns:
        Tuple of (x, y, z, vx, vy, vz) or (None, None, None, None, None, None)
    """
    try:
        # Handle both scalar and array cases
        def get_value(attr_name, debug_label=""):
            if not (hasattr(osr, attr_name) and ii < len(getattr(osr, attr_name)) and jj < len(getattr(osr, attr_name)[ii])):
                return None
            val = getattr(osr, attr_name)[ii][jj]
            if val is None:
                return None
            # If it's an array, get first element; if scalar, use directly
            if isinstance(val, (list, tuple)):
                result = val[0] if len(val) > 0 else None
            else:
                result = float(val) if not np.isnan(val) else None
            return result
        
        x = get_value('x', debug_label='x')
        y = get_value('y', debug_label='y')
        z = get_value('z', debug_label='z')
        vx = get_value('vx')
        vy = get_value('vy')
        vz = get_value('vz')
        
        return x, y, z, vx, vy, vz
    except (IndexError, TypeError, AttributeError, ValueError) as e:
        return None, None, None, None, None, None
```

**OBSERVATION:** Extraction code is IDENTICAL for all constellations - no special GLONASS handling.

#### Format OSR Details
**Lines 651-707:**
```python
def format_osr_details(osr):
    """Format OSR object satellite and geometry details into a readable string.
    
    Args:
        osr: OSR object containing satellite and geometry data
    
    Returns:
        str: Formatted details string with satellite counts and breakdown by constellation
    """
    osr_details = []
    
    if hasattr(osr, 'sats') and osr.sats:
        # osr.sats is a list of lists: [gps_list, glonass_list, galileo_list, beidou_list, qzss_list]
        osr_gnss = {'G': [], 'R': [], 'E': [], 'C': [], 'J': []}
        total_sats_count = 0
        
        for sat_list in osr.sats:
            if isinstance(sat_list, (list, tuple)):
                for sat_str in sat_list:
                    if isinstance(sat_str, str) and len(sat_str) >= 1:
                        g = sat_str[0]
                        if g in osr_gnss:
                            osr_gnss[g].append(sat_str)
                            total_sats_count += 1
        
        # Count valid geometry (satellites with valid x, y, z)
        valid_geom_count = 0
        if hasattr(osr, 'x') and osr.x:
            for ii, coords_list in enumerate(osr.x):
                if isinstance(coords_list, (list, tuple)):
                    valid_geom_count += sum(1 for c in coords_list if c is not None)
        
        gnss_breakdown = " | ".join([f"{k}({len(v)}):{v[:3]}" for k, v in osr_gnss.items() if len(v) > 0])
        
        if total_sats_count > 0:
            osr_details.append(f"sats={total_sats_count} (geom={valid_geom_count}): {gnss_breakdown}")
        else:
            osr_details.append(f"sats={total_sats_count} (geom={valid_geom_count}):empty_breakdown")
    else:
        osr_details.append(f"sats=NONE")
    
    return ' | '.join(osr_details)
```

---

### 5. Extraction Examples from OSR

**File:** [src/do_ssrz_demo.py](src/do_ssrz_demo.py)

#### Extract from OSR for Satellites
**Lines 1512-1581:**
```python
def extract_satellites_from_osr(osr, vrs_lat, vrs_lon, vrs_alt):
    #...
    for ii in range(len(osr.sats)):
        for jj, sat in enumerate(osr.sats[ii]):
            # Extract satellite coordinates, velocities, delays, and clock
            if jj == 0:
                print(f"[COORD-DEBUG] About to extract coords for {gnss_name}{prn}", file=sys.stderr, flush=True)
                if hasattr(osr, 'x') and ii < len(osr.x) and jj < len(osr.x[ii]):
                    x_val = osr.x[ii][jj]
                    print(f"[COORD-DEBUG] osr.x[{ii}][{jj}] = {x_val} (type={type(x_val).__name__})", file=sys.stderr, flush=True)
            
            try:
                x, y, z, vx, vy, vz = extract_sat_coordinates(osr, ii, jj)
                
                # Add to appropriate constellation list
                if gnss_char == 'G':
                    gps_sats.append(sat_tuple)
                    extract_debug.append(f"G{prn}")
                    print(f"[SAT-ACCEPTED] G{prn}: el={el_deg:.1f}° az={az_deg:.1f}° (ADDED TO GPS LIST)", file=sys.stderr, flush=True)
                elif gnss_char == 'R':
                    glonass_sats.append(sat_tuple)
                    extract_debug.append(f"R{prn}")
                    print(f"[SAT-ACCEPTED] R{prn}: el={el_deg:.1f}° az={az_deg:.1f}° (ADDED TO GLONASS LIST)", file=sys.stderr, flush=True)
```

---

### 6. Leap Second Handling

**File:** [src/ssrz_ssr2osr.py](src/ssrz_ssr2osr.py)

#### Leap Second Assignment per Constellation
**Lines 303-308:**
```python
# Fetch leap second once per GNSS group / Use GNSS-specific value only for BeiDou if needed
if gnss == 'C':
    ls_val = 14  # BeiDou has a *FIXED* offset to GPST
else:
    ls_val = ssr.ls if (hasattr(ssr, 'ls') and ssr.ls is not None) else 18
```

**KEY POINT:** BeiDou (C) uses fixed offset of 14 seconds, while GPS/GLONASS/Galileo/QZSS use variable leap seconds.

---

## Summary: File Structure vs Data Structure

### NO FIELD ORDERING DIFFERENCES

Despite the significant differences in how GLONASS and GPS ephemeris are processed:

1. **Ephemeris input:** GPS uses Keplerian elements, GLONASS uses [X,Y,Z,Vx,Vy,Vz]
2. **Propagation:** GPS uses analytical formulas, GLONASS uses numerical RK45 integration
3. **Time reference:** GPS direct, GLONASS + 3 hours (Moscow time)
4. **Clock model:** GPS polynomial, GLONASS linear (bias + frequency drift)

**Both produce identical OSR field ordering:**
```python
sat_state[0] = X (ECEF meters)
sat_state[1] = Y (ECEF meters)
sat_state[2] = Z (ECEF meters)
sat_state[3] = Vx (m/s)
sat_state[4] = Vy (m/s)
sat_state[5] = Vz (m/s)
```

And stored identically in OSR:
```python
osr.x[ii][jj]  = sat_state[0]
osr.y[ii][jj]  = sat_state[1]
osr.z[ii][jj]  = sat_state[2]
osr.vx[ii][jj] = sat_state[3]
osr.vy[ii][jj] = sat_state[4]
osr.vz[ii][jj] = sat_state[5]
```

**There is NO indication in the OSR structure of how the state vector was computed.**
