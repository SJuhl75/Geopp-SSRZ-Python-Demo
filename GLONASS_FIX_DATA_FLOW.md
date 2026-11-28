# GLONASS Coordinate Scale Fix - Data Flow Diagram

## Before Fix (Bug)

```
┌─────────────────────────────────────────────────────────────────────┐
│                     GLONASS Orbit Computation                      │
└─────────────────────────────────────────────────────────────────────┘

1. Broadcast Ephemeris
   ├─ X, Y, Z: kilometers (GLONASS standard)
   ├─ Vx, Vy, Vz: km/s
   └─ state_0 = [24000, 16000, 12000, 0, 0, 0] km

2. Scale for Integration (ephemeris.py:530)
   ├─ state_0 * 1e3 = [24000000, 16000000, 12000000, 0, 0, 0] m
   └─ Passed to propagate_state() ✓

3. RK45 Numerical Integration
   ├─ Input:  [24000000, 16000000, 12000000, 0, 0, 0] m
   ├─ Output: [26368463, 11512478, 7099761, -1645, -1135, -1898] m
   └─ State is still in METERS ✓

4. RETURN to ssrz_ssr2osr.py
   ├─ state[0:3] = [26368463, 11512478, 7099761]
   ├─ Comments say: "meters" but data is actually METERS
   └─ BUG: No scaling back to kilometers! ✗

5. Store in OSR Object
   ├─ self.x[1][jj] = 26368463  (meant to be 26368.463 km!)
   ├─ self.y[1][jj] = 11512478  (meant to be 11512.478 km!)
   └─ self.z[1][jj] = 7099761   (meant to be 7099.761 km!)

6. Extract to VRS
   ├─ Read x[1][0] = 26368463 m
   └─ Scale check: 26368463 > 4e7? YES → REJECTED ✗
       │
       └─ [SCALE-WARN] GLONASS##: ECEF outside expected range
          └─ Satellite SKIPPED due to invalid coordinates
```

## After Fix (Correct)

```
┌─────────────────────────────────────────────────────────────────────┐
│                  GLONASS Orbit Computation (FIXED)                 │
└─────────────────────────────────────────────────────────────────────┘

1. Broadcast Ephemeris
   ├─ X, Y, Z: kilometers (GLONASS standard)
   ├─ Vx, Vy, Vz: km/s
   └─ state_0 = [24000, 16000, 12000, 0, 0, 0] km

2. Scale for Integration (ephemeris.py:530)
   ├─ state_0 * 1e3 = [24000000, 16000000, 12000000, 0, 0, 0] m
   └─ Passed to propagate_state() ✓

3. RK45 Numerical Integration
   ├─ Input:  [24000000, 16000000, 12000000, 0, 0, 0] m
   ├─ Output: [26368463, 11512478, 7099761, -1645, -1135, -1898] m
   └─ State is still in METERS ✓

4. SCALE BACK (ephemeris.py:532-535) ← FIX APPLIED HERE
   ├─ state[0:3] / 1e3 = [26368.463, 11512.478, 7099.761] km
   ├─ state[3:6] / 1e3 = [-1.6453, -1.1352, -1.8977] km/s
   └─ Convert back to GLONASS convention ✓

5. RETURN to ssrz_ssr2osr.py
   ├─ state[0:3] = [26368.463, 11512.478, 7099.761]
   ├─ Comments say: "kilometers" and data IS in kilometers ✓
   └─ Correct scale for GLONASS ✓

6. Store in OSR Object
   ├─ self.x[1][jj] = 26368.463 km (CORRECT!)
   ├─ self.y[1][jj] = 11512.478 km (CORRECT!)
   └─ self.z[1][jj] = 7099.761 km (CORRECT!)

7. Extract to VRS
   ├─ Read x[1][0] = 26368.463 (km)
   └─ Scale check: 26368.463 < 4e7? YES ✓ ACCEPTED
       │
       └─ [SCALE-CHECK] GLONASS#: scale_ok=True
          └─ Satellite PROCESSED successfully ✓
```

## Comparison Table

| Aspect | Before Fix | After Fix |
|--------|-----------|-----------|
| **Broadcast state** | 24,000 km | 24,000 km |
| **After × 1e3** | 24,000,000 m | 24,000,000 m |
| **After propagation** | 26,368,463 m | 26,368,463 m |
| **Scale back ÷ 1e3** | ❌ NOT DONE | ✅ 26,368.463 km |
| **Stored in OSR** | 26,368,463 ❌ | 26,368.463 ✅ |
| **Scale validation** | FAIL (> 4e7) | PASS (< 4e7) |
| **VRS availability** | GPS only | GPS + GLONASS + Gal + BeiDou |

## Code Location

**File:** [src/ephemeris.py](src/ephemeris.py#L525-L535)  
**Function:** `compute_glonass_orbit()`  
**Lines:** 525-535

```python
if np.size(state) > 6:
    state = state[-1, :]  # last integration time
    # BUG FIX: state from propagate_state is in meters (scaled by 1e3)
    # Convert back to kilometers: [x,y,z] in km, [vx,vy,vz] in km/s
    state[0:3] = state[0:3] / 1e3  # Position: meters → kilometers
    state[3:6] = state[3:6] / 1e3  # Velocity: m/s → km/s
else:
    pass
```

---

**Bug introduced:** When GLONASS RK45 numerical integration was added  
**Bug severity:** Critical - GLONASS unusable  
**Fix complexity:** Low - 2 lines of code  
**Testing:** Scale validation catches the bug automatically
