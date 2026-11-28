# Detailed Guide: SSRZ Correction Objects (lr, hr, grt, gri)

## Overview

The correction objects in the SSRZ decoder represent different spatial and temporal correction models distributed via NTRIP. They are organized hierarchically by:
- **Timing blocks** (Low-Rate and High-Rate have different update intervals)
- **Satellite groups** (separate correction groups for each GNSS constellation)
- **Grid points** (for spatial correction models)

### Correction Class Structure

```python
class Corrections:
    # Low-rate corrections (slower update, broader spatial coverage)
    lr = []      # list[timing_block][sat_group] → CorrLr objects
    hr = []      # list[timing_block][sat_group] → CorrHr objects
    
    # Global ionosphere
    gvi = None   # Global VTEC (Vertical Total Electron Content)
    
    # Regional/Gridded corrections (spatial models)
    rsi = []     # Regional Satellite Ionosphere: list[timing][sat_group]
    gri = []     # Gridded Ionosphere: list[timing][sat_group][grid_num]
    
    # Troposphere corrections
    rt = None    # Regional Troposphere (single global model)
    grt = []     # Gridded Troposphere: list[grid_num]
    
    # Other corrections
    qix = None   # Quadrature phase bias
    zm024 = None # Leap second message
    tt = None    # Time tag
```

---

## Detailed Field Descriptions

### **1. `lr` (Low-Rate Corrections) - `list[1]`**

**Type:** `list[timing_blocks][sat_groups]` where each element is a `CorrLr` object

**What it contains:**
- Satellite orbit corrections (ECEF x, y, z components)
- Satellite clock corrections (c₀ clock bias)
- Code biases (frequency-specific pseudorange corrections)
- Phase biases (frequency-specific carrier phase corrections)
- Ionosphere corrections (per satellite)
- Troposphere corrections (per satellite)

**Structure:**
```python
lr[0]  # First (usually only) timing block for low-rate messages
  ├─ lr[0][0]  # First satellite group (e.g., GPS)
  │   ├─ CorrLr.time_tag_15  # 15-minute time tag
  │   ├─ CorrLr.sv_array      # Satellite IDs: [[G01, G02, ...], [R01, R02, ...], ...]
  │   ├─ CorrLr.orb           # Orbit corrections: {gnss: {sat_id: [dx, dy, dz]}}
  │   ├─ CorrLr.clk           # Clock corrections: {gnss: [c0_sat1, c0_sat2, ...]}
  │   ├─ CorrLr.cbias         # Code biases per frequency
  │   ├─ CorrLr.pbias         # Phase biases per frequency
  │   ├─ CorrLr.iono          # Ionosphere delays per frequency
  │   └─ CorrLr.tropo         # Troposphere delays
  └─ lr[0][1]  # Second satellite group (e.g., GLONASS)
```

**Why `list[1]` in your output:**
- Only **1 timing block** is active for low-rate messages at this epoch
- Each constellation (GPS, GLONASS, Galileo, BeiDou) may have separate satellite groups

**Use Case:**
- Provides the baseline orbit and clock corrections
- Updated every **15-30 minutes** (slow update rate)
- Provides cm-level accuracy for positioning

---

### **2. `hr` (High-Rate Corrections) - `list[1]`**

**Type:** `list[timing_blocks][sat_groups]` where each element is a `CorrHr` object

**What it contains:**
- High-frequency **clock corrections** only (fast-changing component of satellite clocks)
- High-frequency **radial orbit corrections** (radial only, not all 3D axes)
- Referenced against the low-rate corrections (requires `lr` to be valid)

**Structure:**
```python
hr[0]  # First timing block for high-rate messages
  ├─ hr[0][0]  # First satellite group
  │   ├─ CorrHr.time_tag_15   # 15-minute time tag
  │   ├─ CorrHr.sv_array      # Satellite IDs
  │   ├─ CorrHr.clk           # High-rate clock corrections: [c_hr_sat1, c_hr_sat2, ...]
  │   ├─ CorrHr.rad           # High-rate radial orbit: [rad_sat1, rad_sat2, ...]
  │   └─ CorrHr.sv_gr_bit_mask # Which satellite groups are present
  └─ hr[0][1]  # Second satellite group
```

**Key Relationships:**
- High-rate messages **depend on** low-rate messages (same `time_tag_15`)
- If no matching low-rate message exists: `CorrHr.no_lr = 1` and correction is invalid
- Typical update interval: **1-10 seconds** (compared to 15-30 min for low-rate)

**Use Case:**
- Refines the orbit and clock corrections from `lr`
- Tracks rapid clock variations in satellites
- Provides **dm-mm level accuracy** when combined with `lr`

---

### **3. `grt` (Gridded Troposphere) - `list[2]`**

**Type:** `list[grid_instances]` where each element is a `TropoReg` or grid troposphere object

**What it contains:**
- Troposphere delay corrections on a **spatial grid** (e.g., 5°×5° grid points)
- Zenith troposphere delay (ZTD) at each grid point
- Gradients (north/east components) to refine the correction spatially
- Grid definition: latitude/longitude bounds, spacing

**Structure:**
```python
grt[0]  # First grid instance
  ├─ grid_points   # Array of [lat, lon] grid points
  ├─ delays        # ZTD values at each point [m]
  ├─ gradients     # North/East gradient components
  ├─ iod            # Issue of Data (versioning)
  └─ validity_interval  # How long this grid is valid

grt[1]  # Second grid instance
  └─ (same structure for different epoch or region)
```

**Why `list[2]` in your output:**
- **2 grid troposphere instances** are available
  - Typically: Old grid (being phased out) + New grid (current)
  - Allows smooth transition between grid updates
  - Or: Two different geographic regions

**Use Case:**
- Spatial model of atmospheric troposphere delay
- Better accuracy than single regional model
- Especially useful for **long baseline PPP** or **network RTK**
- Grid is typically updated every **30 minutes - 1 hour**

---

### **4. `gri` (Gridded Ionosphere) - `list[1]`**

**Type:** `list[timing_blocks]` where each contains `gri[timing][sat_group][grid_num]`

**What it contains:**
- Ionosphere delay corrections on a **spatial grid** (slant ionosphere delay or STEC)
- VTEC (Vertical Total Electron Content) interpolated to grid points
- Per-frequency ionosphere corrections
- Often includes multiple grid densities (coarse + fine grids)

**Structure:**
```python
gri[0]  # First timing block
  ├─ gri[0][0]  # First satellite group
  │   ├─ gri[0][0][0]  # First grid instance
  │   │   ├─ grid_points   # [lat, lon] grid nodes
  │   │   ├─ vtec_values   # VTEC at each node [TECU]
  │   │   ├─ std_dev       # Uncertainty per node
  │   │   ├─ iod           # Issue of Data
  │   │   └─ epoch         # Grid valid at this epoch
  │   └─ gri[0][0][1]  # Second grid (finer resolution?)
  └─ gri[0][1]  # Second satellite group (different constellation)
```

**Why `list[1]` in your output:**
- Only **1 timing block** has ionosphere grid data at this epoch
- Multiple satellite groups may exist (one per GNSS constellation)
- Multiple grids per group (coarse + fine, or historical + current)

**Grid Hierarchy** (typical):
- **Coarse grid:** ~5°×5° spacing (broad regional coverage)
- **Fine grid:** ~1°×1° spacing (local detail)
- Users interpolate between points for arbitrary locations

**Use Case:**
- Spatial ionosphere model for **PPP-AR** (ambiguity resolution)
- Better than single regional or global model
- Critical for high-accuracy real-time GNSS
- Grid updated every **5-15 minutes** depending on data density

---

## Comparison Table

| Field | Type | Update Rate | Spatial | Accuracy | Dependency |
|-------|------|------------|---------|----------|------------|
| **lr** | Satellite corrections | 15-30 min | Per satellite | cm | None (baseline) |
| **hr** | Clock/radial refine | 1-10 sec | Per satellite | dm-mm | Depends on `lr` |
| **grt** | Troposphere grid | 30-60 min | Grid points (5°×5°) | mm | None (independent) |
| **gri** | Ionosphere grid | 5-15 min | Grid points (1°-5°) | mm | None (independent) |

---

## Diagnostic Output Interpretation

When you see:
```
[OSR-REQ-DEBUG] latest_corr attributes (11): gri, grt, gvi, hr, lr, qix, rsi, rt, tt, update, zm024
[OSR-REQ-DEBUG]   lr: list[1]
[OSR-REQ-DEBUG]   hr: list[1]
[OSR-REQ-DEBUG]   grt: list[2]
[OSR-REQ-DEBUG]   gri: list[1]
```

This means:
- ✅ **1 active low-rate timing block** with satellite orbit/clock corrections
- ✅ **1 active high-rate timing block** with refined clock/radial corrections
- ✅ **2 grid troposphere instances** (likely old + new for smooth transition)
- ✅ **1 ionosphere grid** with spatial VTEC values
- ❌ No regional ionosphere (`rsi`) or troposphere (`rt`) detected
- ❌ No global ionosphere (`gvi`) detected (gridded model is being used instead)

---

## Code Examples

### Accessing Low-Rate Corrections
```python
if latest_corr.lr and latest_corr.lr[0]:
    lr_obj = latest_corr.lr[0][0]  # First timing block, first sat group
    print(f"Orbit corrections: {lr_obj.orb}")
    print(f"Clock corrections: {lr_obj.clk}")
    print(f"Satellites: {lr_obj.sv_array}")
```

### Checking High-Rate Validity
```python
if latest_corr.hr and latest_corr.hr[0]:
    hr_obj = latest_corr.hr[0][0]
    if hr_obj.no_lr == 1:
        print("WARNING: No matching low-rate message - HR invalid!")
    else:
        print(f"HR clock refinement: {hr_obj.clk}")
        print(f"HR radial refinement: {hr_obj.rad}")
```

### Accessing Grid Troposphere
```python
for idx, grt_obj in enumerate(latest_corr.grt):
    print(f"Grid troposphere {idx}:")
    print(f"  Grid points: {grt_obj.grid_points.shape}")
    print(f"  ZTD range: {grt_obj.delays.min():.3f} - {grt_obj.delays.max():.3f} m")
    print(f"  Validity: {grt_obj.iod}")
```

### Accessing Grid Ionosphere
```python
if latest_corr.gri and latest_corr.gri[0]:
    for sat_gr_idx, sat_gr in enumerate(latest_corr.gri[0]):
        print(f"Satellite group {sat_gr_idx}:")
        for grid_idx, grid_obj in enumerate(sat_gr):
            print(f"  Grid {grid_idx}: {grid_obj.grid_points.shape} points")
            print(f"  VTEC range: {grid_obj.vtec_values.min():.1f} - {grid_obj.vtec_values.max():.1f} TECU")
```

---

## References

- **SSRZ Specification:** Grid-based corrections per RTCM SSR (Spatial Reference Correction Zero)
- **MT1019-1046:** RTCM message types for corrections
- **MT4078:** State Space Representation (SSR) corrections
- **VTEC:** Vertical Total Electron Content - ionosphere measure (1 TECU = 10¹⁶ electrons/m²)
- **ZTD:** Zenith Troposphere Delay - atmosphere model parameter

