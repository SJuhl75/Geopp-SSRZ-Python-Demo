# VRS Data Processing Flowcharts

## 1. Ephemeris Data Ingestion Flow

```mermaid
graph TD
    A["ZSS-EPH-DE NTRIP Stream<br/>(RINEX 3.04 Navigation)"]
    B["NTRIP Client<br/>(ntrip_client.py)"]
    C["RINEX Parser<br/>(nav_rinex_reader.py)"]
    
    D{New<br/>Ephemeris?}
    E["Extract: GPS, GLONASS, Galileo<br/>Parse Kepler elements<br/>Parse Clock polynomial<br/>Parse TGD values"]
    
    F["Create Cache Entry:<br/>eph_new = {<br/>  PRN, GPS_week, GPS_SOW,<br/>  TOE, orbital_params,<br/>  clock_polynomial, TGD<br/>}"]
    
    G["Ephemeris Cache<br/>nav_cache[GNSS][PRN]<br/>= [eph_1, eph_2, ...]"]
    
    H{Valid<br/>Ephemeris?}
    
    I["Check: TOE validity<br/>Check: Clock params exist<br/>Validate: Orbital elements"]
    
    J["✓ Cache Updated"]
    K["✗ Reject/Log Warning"]
    
    L["Available for<br/>Satellite Coordinate<br/>Computation"]
    
    A --> B
    B --> C
    C --> D
    D -->|Yes| E
    D -->|No| A
    E --> F
    F --> I
    I --> H
    H -->|Valid| G
    H -->|Invalid| K
    G --> J
    J --> L
    K --> L
```

---

## 2. SSR Correction Data Processing Flow

```mermaid
graph TD
    A["ZSS-SSRZ-BRST-DE NTRIP Stream<br/>(SSRZ Binary Frames)"]
    B["NTRIP Client<br/>(ntrip_eph_euref.py)"]
    C["SSRZ Frame Decoder<br/>(ssrz_decoder.py)"]
    
    D["Parse Message Type<br/>Detect: RT, GVI, SSI, etc."]
    
    E{Message<br/>Type = RT?}
    
    F["Real-Time Orbit/Clock<br/>Corrections"]
    
    G["Extract for each satellite:<br/>- Orbit delta (RAC frame)<br/>  ├─ dR radial<br/>  ├─ dA along-track<br/>  └─ dC cross-track<br/>- Clock delta (dClk)<br/>- IOD reference<br/>- Validity period<br/>- SSRZ epoch"]
    
    H["Create Correction Cache Entry:<br/>corr_epoch = {<br/>  GPS_time, IOD,<br/>  issue_time, validity_period,<br/>  {PRN: {dR, dA, dC, dClk}}<br/>}"]
    
    I["Correction Cache<br/>obs_cache = {<br/>  GPS_time: {<br/>    PRN: corrections<br/>  }, ...<br/>}"]
    
    J["Available for<br/>Satellite Coordinate<br/>Computation"]
    
    K["Other Message<br/>Types (GVI, SSI)"]
    L["Process separately<br/>for ionosphere/troposphere"]
    
    A --> B
    B --> C
    C --> D
    D --> E
    E -->|Yes| F
    E -->|No| K
    F --> G
    G --> H
    H --> I
    I --> J
    K --> L
```

---

## 3. Ephemeris-Correction Matching and Satellite Computation

```mermaid
graph TD
    A["Observation Synthesis Request<br/>(every 100ms)"]
    
    B["Get Current GPS Time<br/>UTC → GPS time<br/>Convert to: week, SOW"]
    
    C["For each satellite in view:<br/>PRN, elevation, azimuth, CN0"]
    
    D["Find Latest Ephemeris<br/>nav_cache[GNSS][PRN]"]
    
    E{Ephemeris<br/>Valid?<br/>TOE ≤ T ≤ TOE+4h}
    
    F["Skip Satellite<br/>No valid ephemeris"]
    
    G["Find Latest Correction<br/>obs_cache {PRN, GPS_time}"]
    
    H{Correction<br/>Valid?<br/>issue_time ≤ T<br/>≤ issue_time+validity}
    
    I["Use Broadcast Only<br/>No SSR correction"]
    
    J["Compute Broadcast Position<br/>(Kepler)"]
    K["Input: Orbital elements,<br/>Clock polynomial<br/>Compute: Time since epoch<br/>Solve: Kepler equation<br/>Output: X_bc, Y_bc, Z_bc,<br/>clock_bc"]
    
    L["Apply SSR Corrections<br/>(if available)"]
    M["RAC → ECEF transform<br/>dX = R_coeff * dR +<br/>     A_coeff * dA +<br/>     C_coeff * dC<br/>X_corrected = X_bc + dX<br/>clock_corr = clock_bc + dClk"]
    
    N["Earth Rotation Correction"]
    O["Compute: Δt = ρ/c<br/>Apply: R_z(ω_e * Δt)<br/>X_final, Y_final, Z_final"]
    
    P["Compute Geometric Range<br/>ρ = sqrt[(X_sat-X_vrs)² +<br/>(Y_sat-Y_vrs)² +<br/>(Z_sat-Z_vrs)²]"]
    
    Q["Synthesize RTCM Observation"]
    R["Pseudorange: PR = ρ + clock*c + delays<br/>Phase: phase = ρ/λ_signal<br/>CN0: Use from cache"]
    
    S["RTCM Message Ready<br/>(Observation object)"]
    
    A --> B
    B --> C
    C --> D
    D --> E
    E -->|Invalid| F
    E -->|Valid| G
    F --> S
    G --> H
    H -->|Invalid| I
    H -->|Valid| J
    I --> K
    J --> K
    K --> L
    L --> M
    M --> N
    N --> O
    O --> P
    P --> Q
    Q --> R
    R --> S
```

---

## 4. RTCM Message Generation and NTRIP Transmission

```mermaid
graph TD
    A["Observation Synthesis Complete<br/>observations = {<br/>  'GPS': [obs1, obs2, ...],<br/>  'GLONASS': [obs3, obs4, ...],<br/>  'GALILEO': [...] <br/>}"]
    
    B["NTRIP Server Query<br/>(every 100ms)"]
    
    C["Get Observation Cache"]
    C1["obs_cache.get_all_observations_merged()"]
    
    D["Split by Constellation"]
    
    E["GPS Observations"]
    F["GLONASS Observations"]
    G["Galileo Observations"]
    
    H["Call: synthesize_gps_observations()<br/>Returns: mt1001, mt1002"]
    I["Call: synthesize_glonass_observations()<br/>Returns: mt1010, mt1012"]
    J["Call: synthesize_galileo_observations()<br/>Returns: mt1021, mt1022<br/>(NOT supported by RTKLIB)"]
    
    K["Filter for RTKLIB Support"]
    L["RTKLIB Supported Types:<br/>✓ MT1002 GPS L1-only<br/>✓ MT1004 GPS L1+L2<br/>✓ MT1010 GLONASS L1-only<br/>✓ MT1012 GLONASS L1+L2<br/>✗ MT1021 Galileo E1<br/>✗ MT1022 Galileo E1+E5"]
    
    M["MT1002: RTCM Frame<br/>Header + Observations"]
    N["MT1010: RTCM Frame<br/>Header + Observations"]
    
    O["Encode RTCM Binary Frame"]
    O1["Add preamble: 0xD3<br/>Add length field<br/>Encode observations<br/>Add CRC-24Q checksum"]
    
    P["NTRIP Server Buffer"]
    P1["Message Queue<br/>mt1002_frame<br/>mt1010_frame"]
    
    Q["Connected NTRIP Clients<br/>(e.g., RTKLIB)"]
    
    R["Transmit over TCP"]
    
    S["RTKLIB Receives RTCM"]
    T["Parse MT1002, MT1010<br/>Extract observations<br/>Add to base station cache<br/>Display: # of satellites base : 4"]
    
    A --> B
    B --> C
    C --> C1
    C1 --> D
    D --> E
    D --> F
    D --> G
    E --> H
    F --> I
    G --> J
    H --> K
    I --> K
    J --> K
    K --> L
    L --> M
    L --> N
    M --> O
    N --> O
    O --> O1
    O1 --> P
    P --> P1
    P1 --> Q
    Q --> R
    R --> S
    S --> T
```

---

## 5. Detailed Kepler Orbit Computation (Sat2Orb Equivalent)

```mermaid
graph TD
    A["Input:<br/>Broadcast Ephemeris<br/>(Kepler elements)"]
    
    B["Time Since Ephemeris Epoch<br/>tk = GPS_time - TOE<br/>Adjust for week boundary"]
    
    C["Compute Mean Anomaly<br/>M = M0 + sqrt(μ/a³) * tk"]
    
    D["Solve Kepler Equation<br/>(Iterative)"]
    D1["E_new = M + e*sin(E_old)<br/>Repeat until convergence"]
    
    E["Compute True Anomaly<br/>ν = 2*atan2(<br/>  sqrt(1+e)*sin(E/2),<br/>  sqrt(1-e)*cos(E/2) )"]
    
    F["Compute Orbital Radius<br/>r = a*(1 - e*cos(E))"]
    
    G["Orbital Position (X, Y in orbit plane)<br/>X_orb = r*cos(ν)<br/>Y_orb = r*sin(ν)<br/>Z_orb = 0"]
    
    H["Apply Perturbations"]
    H1["Harmonic corrections:<br/>- Argument of Perigee (ω)<br/>- Inclination (i)<br/>- Right Asc. of Node (Ω)<br/>Including rates: ω̇, İ, Ω̇"]
    
    I["ECEF Transformation<br/>Rotation matrices"]
    I1["1. Rotate by inclination i<br/>2. Rotate by argument ω<br/>3. Rotate by RAAN Ω<br/>Result: X_ecef, Y_ecef, Z_ecef"]
    
    J["Satellite Clock Correction<br/>Δt = a0 + a1*(t-tc) + a2*(t-tc)² <br/>+ Relativistic_correction"]
    
    K["Output:<br/>X_sat_bc, Y_sat_bc, Z_sat_bc<br/>(Broadcast position)<br/>clock_bc (clock bias)"]
    
    A --> B
    B --> C
    C --> D
    D --> D1
    D1 --> E
    E --> F
    F --> G
    G --> H
    H --> H1
    H1 --> I
    I --> I1
    I1 --> J
    J --> K
```

---

## 6. SSR Correction Application

```mermaid
graph TD
    A["Broadcast Position<br/>X_bc, Y_bc, Z_bc"]
    
    B["SSR Orbit Correction<br/>RAC Frame<br/>(Radial, Along, Cross)"]
    B1["dR = radial correction<br/>dA = along-track<br/>dC = cross-track"]
    
    C["Compute RAC Basis Vectors<br/>for satellite position"]
    C1["Radial: R = pos/|pos|<br/>Along: A = vel/|vel|<br/>Cross: C = R × A"]
    
    D["RAC → ECEF Conversion"]
    D1["ΔX = dR*R_vec +<br/>     dA*A_vec +<br/>     dC*C_vec"]
    
    E["Apply Orbit Correction<br/>X_corrected = X_bc + ΔX"]
    
    F["SSR Clock Correction<br/>dClk (seconds)"]
    
    G["Apply Clock Correction<br/>clock_corr = clock_bc + dClk"]
    
    H["Output:<br/>X_sat_ssr, Y_sat_ssr, Z_sat_ssr<br/>clock_ssr"]
    
    A --> B
    B --> B1
    B1 --> C
    C --> C1
    C1 --> D
    D --> D1
    D1 --> E
    A --> F
    F --> G
    E --> H
    G --> H
```

---

## 7. Observation Cache State Timeline

```mermaid
graph LR
    T0["T=T0<br/>No data"]
    
    T1["T=T1<br/>Eph arrives<br/>Cache: [EPH1]<br/>Corr: []"]
    
    T2["T=T2<br/>Corr arrives<br/>Cache: [EPH1]<br/>Corr: [COR1]"]
    
    T3["T=T3<br/>Synth obs<br/>Use: EPH1+COR1<br/>→ RTCM1"]
    
    T4["T=T4<br/>New Corr<br/>Cache: [EPH1]<br/>Corr: [COR1, COR2]"]
    
    T5["T=T5<br/>New Eph<br/>Cache: [EPH1, EPH2]<br/>Corr: [COR1, COR2]"]
    
    T6["T=T6<br/>Synth obs<br/>Use: EPH2+COR2<br/>→ RTCM2"]
    
    T7["T=T7<br/>Corr old<br/>Cache: [EPH1, EPH2]<br/>Corr: [COR2, COR3]<br/>COR1 discarded<br/>(> 60s old)"]
    
    T0 --> T1
    T1 --> T2
    T2 --> T3
    T3 --> T4
    T4 --> T5
    T5 --> T6
    T6 --> T7
```

**Key Points:**
- Ephemeris cache grows slowly (hourly updates)
- Correction cache updates frequently (5-10s), maintains rolling window
- Observations can be synthesized once BOTH caches have valid data
- Old entries discarded based on age/validity period

