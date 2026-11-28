# OSR and GLONASS Research - Complete Documentation Index

## Quick Answer

**Does the OSR structure have different field ordering for GLONASS vs GPS?**

**NO.** Both use identical field ordering: `[X, Y, Z, Vx, Vy, Vz]` in ECEF coordinates, stored identically as:
```python
osr.x[ii][jj]   = X_position
osr.y[ii][jj]   = Y_position
osr.z[ii][jj]   = Z_position
osr.vx[ii][jj]  = X_velocity
osr.vy[ii][jj]  = Y_velocity
osr.vz[ii][jj]  = Z_velocity
```

The differences are entirely in **how the state vector is computed internally**, not in how it's stored.

---

## Documentation Files Created

### 1. **OSR_RESEARCH_SUMMARY.md** ← START HERE
**Best for:** Quick overview and executive summary
- Key findings summary
- File references
- Code flow comparison
- Conclusion

### 2. **OSR_STRUCTURE_GLONASS_DIFFERENCES.md** ← COMPREHENSIVE REFERENCE
**Best for:** Deep understanding of structure and differences
- Complete OSR class definition
- All field descriptions with units
- GPS vs GLONASS coordinate storage
- Numerical integration details
- Clock bias/drift models
- Unit conversions table
- Detailed comparison table

### 3. **OSR_DATA_FLOW_DIAGRAM.md** ← VISUAL/ALGORITHMIC REFERENCE
**Best for:** Understanding data transformations and flow
- ASCII flowcharts and diagrams
- Time reference system differences
- GLONASS 4-year cycle explanation
- State vector composition
- Clock model comparison
- Coordinate frame transformations
- Scale conversions illustrated

### 4. **OSR_EXACT_CODE_REFERENCES.md** ← IMPLEMENTATION DETAILS
**Best for:** Debugging and finding exact code locations
- File paths and line numbers
- Exact code snippets
- OSR initialization code
- Orbit propagation dispatch logic
- GLONASS numerical integration code
- Extraction function examples

---

## Search Guide

### If you want to know about...

**OSR Field Structure:**
- → OSR_STRUCTURE_GLONASS_DIFFERENCES.md (section "OSR Class Definition")
- → OSR_EXACT_CODE_REFERENCES.md (section "OSR Class Definition")

**GLONASS-Specific Handling:**
- → OSR_STRUCTURE_GLONASS_DIFFERENCES.md (section "GLONASS-Specific Handling")
- → OSR_DATA_FLOW_DIAGRAM.md (section "Detailed Data Flow: GLONASS-Specific Path")

**Time Reference Systems:**
- → OSR_STRUCTURE_GLONASS_DIFFERENCES.md (section 3 "Reference Time System: Moscow Time Correction")
- → OSR_DATA_FLOW_DIAGRAM.md (section "Time Reference System Difference")

**Coordinate Units and Conversions:**
- → OSR_STRUCTURE_GLONASS_DIFFERENCES.md (section "Coordinate Unit Conversions")
- → OSR_DATA_FLOW_DIAGRAM.md (section "Coordinate Transformations")

**Numerical Integration (RK45):**
- → OSR_STRUCTURE_GLONASS_DIFFERENCES.md (section 7 "Numerical Integration for GLONASS")
- → OSR_EXACT_CODE_REFERENCES.md (section 2 "GLONASS: Numerical Integration (RK45)")

**Clock Models:**
- → OSR_STRUCTURE_GLONASS_DIFFERENCES.md (section 4 "Clock Bias/Drift Handling")
- → OSR_DATA_FLOW_DIAGRAM.md (section "Clock Bias/Drift Models")

**Signal Frequencies:**
- → OSR_STRUCTURE_GLONASS_DIFFERENCES.md (section 6 "GLONASS-Specific Signal Frequency Handling")
- → OSR_EXACT_CODE_REFERENCES.md (section 3 "GLONASS Signal Frequency Handling")

**Code Examples:**
- → OSR_EXACT_CODE_REFERENCES.md (all sections with code snippets)

**Data Flow Diagrams:**
- → OSR_DATA_FLOW_DIAGRAM.md (all sections)

---

## Key Findings Summary

### 1. OSR is a Python Object, Not a Struct

Location: [src/ssrz_ssr2osr.py](src/ssrz_ssr2osr.py#L46-L300)

The OSR class stores satellite corrections and geometry using nested Python lists. GNSS constellation index on first level, satellite index on second level.

### 2. Identical Field Ordering for All GNSS

**CRITICAL:** GPS and GLONASS store state vectors identically:
```
[X, Y, Z, Vx, Vy, Vz]  in ECEF coordinates
```

No reordering, no special handling in storage layer.

### 3. GLONASS Processing is Completely Different

| Aspect | GPS | GLONASS |
|--------|-----|---------|
| Ephemeris | Keplerian elements | [X,Y,Z,Vx,Vy,Vz] + accelerations |
| Propagation | Analytical (Kepler) | Numerical (RK45) |
| Time Reference | GPS time | GPS time + 10800s (Moscow) |
| Day Reference | GPS week | 4-year cycle |
| Clock | Polynomial (af0,af1,af2) | Linear (tau + gamma*tk) |
| Frequencies | Fixed | FDMA (channel-dependent) |
| Frame | WGS84 | PZ-90 |

### 4. Differences are Abstracted

The `Orbit` class hides all complexity. External code just calls:
```python
orbit_p = Orbit(gnss, ...)
sat_state = orbit_p.compute_state_vector(ephemeris, ...)
# Returns [X,Y,Z,Vx,Vy,Vz] in ECEF regardless of GNSS
```

### 5. Key GLONASS Features

- **Moscow Time:** +10800 seconds added to GPS time for GLONASS orbit propagation
- **4-Year Cycle:** GLONASS day references reset every 4 years (not continuous like GPS)
- **Numerical Integration:** RK45 solver with 30-second max step, includes luni-solar perturbations
- **Direct State Vector:** Ephemeris contains position/velocity directly, not orbit elements
- **FDMA:** Each GLONASS satellite has unique frequency based on channel number

---

## File Cross-References

### OSR Class
- **Definition:** [src/ssrz_ssr2osr.py](src/ssrz_ssr2osr.py#L46-L300)
- **Field Initialization:** [src/ssrz_ssr2osr.py](src/ssrz_ssr2osr.py#L131-L190)
- **State Vector Storage:** [src/ssrz_ssr2osr.py](src/ssrz_ssr2osr.py#L406-L416)
- **repr() Method:** [src/ssrz_ssr2osr.py](src/ssrz_ssr2osr.py#L843-L846)

### Orbit Class
- **Class Definition:** [src/ephemeris.py](src/ephemeris.py#L270-L295)
- **compute_state_vector():** [src/ephemeris.py](src/ephemeris.py#L297-L461)
- **GPS vs GLONASS Dispatch:** [src/ephemeris.py](src/ephemeris.py#L297-L310)
- **compute_glonass_orbit():** [src/ephemeris.py](src/ephemeris.py#L470-L560)
- **propagate_state() [RK45]:** [src/ephemeris.py](src/ephemeris.py#L565-L620)

### OSR Extraction
- **Extract Coordinates:** [src/do_ssrz_demo.py](src/do_ssrz_demo.py#L98-L150)
- **Format OSR Details:** [src/do_ssrz_demo.py](src/do_ssrz_demo.py#L651-L707)
- **Extract from OSR:** [src/do_ssrz_demo.py](src/do_ssrz_demo.py#L1512-L1581)

---

## Technical Specifications

### Coordinate Systems

**GPS/Galileo/BeiDou/QZSS:**
- Frame: WGS84 ECEF
- Units: Meters (position), m/s (velocity)

**GLONASS:**
- Frame: PZ-90 ECEF (modern: PZ-90.02/PZ-90.11)
- Units: Meters (position), m/s (velocity) after scaling
- Scaling: RINEX stores in km, scaled ×1000 during processing

### Time Systems

**GPS Time:**
- Epoch: January 6, 1980, 00:00:00 UTC
- No leap second offset (GPST = UTC + leap seconds)
- Continuous week numbering

**GLONASS Time:**
- Based on GPS time + Moscow offset (UTC+3 = +10800s)
- Uses 4-year cycle for day-of-cycle reference
- Resets every 4 years (1461 days total)

### Reference Standards

- **GPS Ephemeris:** RINEX format (Keplerian elements)
- **GLONASS Ephemeris:** RINEX format (state vectors)
- **GLONASS ICD:** "General Description of Code Division Multiple Access Signal System. Edition 1.0, Moscow, 2016"
- **PZ-90 Reference:** Russian coordinate system (transformation to WGS84 ≈ 1 meter)

---

## Integration Notes

### When Using OSR in External Code

1. **Access pattern is uniform:**
   ```python
   for ii in range(len(osr.sats)):           # GNSS index
       for jj in range(len(osr.sats[ii])):   # Satellite index
           x = osr.x[ii][jj]
           y = osr.y[ii][jj]
           z = osr.z[ii][jj]
           # ... no special GLONASS handling needed
   ```

2. **All positions are ECEF coordinates:**
   - No frame conversions needed internally
   - No reordering of [X,Y,Z] components

3. **Velocity is always in m/s:**
   - Both GPS and GLONASS deliver same units
   - Already scaled to SI units

4. **Constellation identification:**
   - Index ii indicates constellation (0=GPS, 1=GLONASS, etc.)
   - Satellite names in osr.sats[ii] show designator (G01, R02, etc.)

---

## Verification Method

To verify GLONASS vs GPS fields are identical, check:

```python
# Extract GPS satellite
x_gps, y_gps, z_gps = osr.x[0][0], osr.y[0][0], osr.z[0][0]

# Extract GLONASS satellite  
x_glo, y_glo, z_glo = osr.x[1][0], osr.y[1][0], osr.z[1][0]

# Same field names, same structure, same units
# The only difference is HOW these were computed internally
```

No field reordering, no unit differences, no structural differences.

---

## Related Documentation

### In Geopp-SSRZ-Python-Demo Repository

- [docs/CORRECTION_OBJECTS_DETAILED.md](docs/CORRECTION_OBJECTS_DETAILED.md) - OSR field documentation
- [docs/VRS_EPHEMERIS_FILTERING.md](docs/VRS_EPHEMERIS_FILTERING.md) - GLONASS ephemeris handling
- [SATELLITE_DEBUG_GUIDE.md](SATELLITE_DEBUG_GUIDE.md) - Satellite geometry debugging
- [EPHEMERIS_VALIDATION_FIX.md](EPHEMERIS_VALIDATION_FIX.md) - Ephemeris validation details

### External References

- RINEX Format: International GNSS Service specification
- GLONASS ICD: Russian Federation documentation (Edition 1.0, 2016)
- WGS84 Reference: NIMA document TM 8350.2
- PZ-90 Reference: Russian Federal Space Agency (ROSKOSMOS)

---

## Quick Reference Table

| Question | Answer | Location |
|----------|--------|----------|
| What fields does OSR have? | x, y, z, vx, vy, vz, orb, clk, ... | OSR_STRUCTURE_GLONASS_DIFFERENCES.md |
| How is GLONASS different? | Different propagation, time offset | OSR_STRUCTURE_GLONASS_DIFFERENCES.md section 4 |
| Do field names differ? | NO - identical for all GNSS | OSR_STRUCTURE_GLONASS_DIFFERENCES.md section 6 |
| Is there field reordering? | NO - always [X,Y,Z,Vx,Vy,Vz] | OSR_STRUCTURE_GLONASS_DIFFERENCES.md section 2 |
| How to extract coords? | osr.x[ii][jj], osr.y[ii][jj], ... | OSR_EXACT_CODE_REFERENCES.md section 4 |
| What's Moscow time offset? | +10800 seconds (3 hours) | OSR_DATA_FLOW_DIAGRAM.md or section 3 |
| How is GLONASS integrated? | RK45 numerical integration | OSR_STRUCTURE_GLONASS_DIFFERENCES.md section 7 |
| Clock model difference? | GPS: polynomial, GLONASS: linear | OSR_STRUCTURE_GLONASS_DIFFERENCES.md section 4 |
| Unit conversions? | GLONASS: ×1000 (km→m) | OSR_DATA_FLOW_DIAGRAM.md section "Scale Conversions" |

---

## Summary

This research confirms that **the OSR data structure provides a unified interface for all GNSS constellations**. GPS and GLONASS (along with Galileo, BeiDou, and QZSS) all store satellite positions and velocities using identical field names and ordering. The complexity of GLONASS-specific processing—including numerical integration, time zone adjustments, and different reference systems—is completely abstracted from the external interface.

**Four comprehensive documentation files have been created:**
1. **OSR_RESEARCH_SUMMARY.md** - Executive summary
2. **OSR_STRUCTURE_GLONASS_DIFFERENCES.md** - Complete technical reference  
3. **OSR_DATA_FLOW_DIAGRAM.md** - Visual and algorithmic explanations
4. **OSR_EXACT_CODE_REFERENCES.md** - Implementation details with code snippets

All documents cross-reference each other for easy navigation.
