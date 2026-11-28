# RTKLIB MT1002 Pseudorange Decoding Analysis

## Summary
MT1002 is the RTCM 3.0 message type for "L1 GPS RTK Observables" (Code + L1 Phase). The implementation in RTKLIB correctly combines the 24-bit pseudorange field with the 8-bit ambiguity field to compute full pseudoranges, but **NO explicit range validation checks exist for pseudoranges > 300km**.

---

## 1. Pseudorange Ambiguity Field Handling

### Bit Field Layout (MT1002 per satellite)
Located in [rtcm3.c](rtcm3.c#L311-L327):

```c
static int decode_type1002(rtcm_t *rtcm)
{
    // ... variable declarations ...
    for (j=0;j<nsat&&i+74<=rtcm->len*8;j++) {
        prn  =getbitu(rtcm->buff,i, 6); i+= 6;      // 6 bits
        code =getbitu(rtcm->buff,i, 1); i+= 1;      // 1 bit
        pr1  =getbitu(rtcm->buff,i,24); i+=24;      // 24-bit pseudorange (unsigned)
        ppr1 =getbits(rtcm->buff,i,20); i+=20;      // 20-bit phase pseudorange (signed)
        lock1=getbitu(rtcm->buff,i, 7); i+= 7;      // 7-bit lock time (unsigned)
        amb  =getbitu(rtcm->buff,i, 8); i+= 8;      // 8-bit AMBIGUITY (unsigned) ← KEY FIELD
        cnr1 =getbitu(rtcm->buff,i, 8); i+= 8;      // 8-bit CNR (unsigned)
```

**Total bits per satellite: 6+1+24+20+7+8+8 = 74 bits**

---

## 2. Pseudorange Calculation: Formula & Implementation

### Standard Formula (from RTCM 3.0 spec)
$$PR = (24\text{-bit}_{\text{pr}} \times 0.02\text{ m}) + (amb \times 299792.458\text{ m})$$

### RTKLIB Constants Definition
From [rtcm3.c](rtcm3.c#L55):

```c
#define PRUNIT_GPS  299792.458  /* rtcm ver.3 unit of gps pseudorange (m) */
#define PRUNIT_GLO  599584.916  /* rtcm ver.3 unit of glonass pseudorange (m) */
#define RANGE_MS    (CLIGHT*0.001)      /* range in 1 ms */
```

Where `CLIGHT = 299792458.0` (from rtklib.h), so:
- `PRUNIT_GPS = 299792.458 m` ✓ (exactly as specified)
- `RANGE_MS = 299792.458 m` (speed of light in 1ms)

### Actual Implementation
From [rtcm3.c](rtcm3.c#L339):

```c
pr1=pr1*0.02+amb*PRUNIT_GPS;
rtcm->obs.data[index].P[0]=pr1;
```

**✓ CORRECT:** Implementation matches the standard formula exactly.

### Example Pseudorange Calculation

For a typical observation:
- 24-bit PR field: `0x600000` (6291456 in decimal)
  - Scaled: 6291456 × 0.02 = **125,829.12 m** (125.829 km)
- 8-bit ambiguity: `0x02` (2 in decimal)
  - Ambiguity contribution: 2 × 299792.458 = **599,584.916 m** (599.585 km)
- **Total pseudorange: 125,829.12 + 599,584.916 = 725,414.04 m (725.4 km)**

---

## 3. Range Validation Checks

### Finding: NO Explicit Pseudorange Range Validation

Searches across RTKLIB source for validation:
- **decode_type1002()** ([rtcm3.c#L311-L378](rtcm3.c#L311-L378)): 
  - No range checks on `pr1` after calculation
  - No maximum range threshold
  
- **validobs()** function ([rtkpos.c#L1089](rtkpos.c#L1089)):
  ```c
  static int validobs(int i, int j, int f, int nf, double *y)
  {
      /* check for valid residuals */
      return y[f+i*nf*2]!=0.0&&y[f+j*nf*2]!=0.0;
  }
  ```
  - Only checks if residuals are non-zero
  - No range-based validation

- **obsindex()** function ([rtcm3.c#L223-L240](rtcm3.c#L223-L240)):
  - Only checks for `MAXOBS` array overflow
  - No pseudorange validation
  ```c
  static int obsindex(obs_t *obs, gtime_t time, int sat)
  {
      int i,j;
      for (i=0;i<obs->n;i++) {
          if (obs->data[i].sat==sat) return i;
      }
      if (i>=MAXOBS) return -1; /* overflow */
      // ... initialize observation fields ...
  }
  ```

### Implication
**Any pseudorange value produced by the formula is stored without validation**, including:
- Pseudoranges > 300 km
- Extremely large pseudoranges (up to ~20 million meters due to 24-bit + 8-bit fields)

---

## 4. Maximum Theoretical Pseudorange Range

Given the bit field sizes:

### 24-bit Pseudorange Field Maximum
- Range: 0 to 2²⁴ - 1 = 16,777,215
- Scaled: 16,777,215 × 0.02 = **335,544.3 m** (335.544 km)

### 8-bit Ambiguity Field Maximum
- Range: 0 to 2⁸ - 1 = 255
- Contribution: 255 × 299792.458 = **76,447,176.79 m** (76,447.177 km)

### Absolute Maximum Pseudorange
- Total: 335,544.3 + 76,447,176.79 = **76,782,721.09 m** (~76,783 km)
- This is roughly **19 Earth radii** — obviously unphysical for satellites

---

## 5. Actual Code Sections

### decode_type1002() - Full Function
[rtcm3.c](rtcm3.c#L311-L378):

```c
static int decode_type1002(rtcm_t *rtcm)
{
    double pr1,cnr1,tt,cp1,freq=FREQL1;
    int i=24+64,j,index,nsat,sync,prn,code,sat,ppr1,lock1,amb,sys;

    if ((nsat=decode_head1001(rtcm,&sync))<0) return -1;

    for (j=0;j<nsat&&i+74<=rtcm->len*8;j++) {
        prn  =getbitu(rtcm->buff,i, 6); i+= 6;
        code =getbitu(rtcm->buff,i, 1); i+= 1;
        pr1  =getbitu(rtcm->buff,i,24); i+=24;
        ppr1 =getbits(rtcm->buff,i,20); i+=20;
        lock1=getbitu(rtcm->buff,i, 7); i+= 7;
        amb  =getbitu(rtcm->buff,i, 8); i+= 8;      // ← Ambiguity field
        cnr1 =getbitu(rtcm->buff,i, 8); i+= 8;
        
        if (prn<40) {
            sys=SYS_GPS;
        }
        else {
            sys=SYS_SBS; prn+=80;
        }
        if (!(sat=satno(sys,prn))) {
            trace(2,"rtcm3 1002 satellite number error: prn=%d\n",prn);
            continue;
        }
        tt=timediff(rtcm->obs.data[0].time,rtcm->time);
        if (fabs(tt)>1E-9) rtcm->obs.n=rtcm->obsflag=0;
        if ((index=obsindex(&rtcm->obs,rtcm->time,sat))<0) continue;
        
        // ← PSEUDORANGE CALCULATION (Line 339 - NO validation after this)
        pr1=pr1*0.02+amb*PRUNIT_GPS;
        rtcm->obs.data[index].P[0]=pr1;

        if (ppr1!=(int)0xFFF80000) {
            cp1=adjcp(rtcm,sat,0,ppr1*0.0005*freq/CLIGHT);
            rtcm->obs.data[index].L[0]=pr1*freq/CLIGHT+cp1;
        }
        rtcm->obs.data[index].LLI[0]=lossoflock(rtcm,sat,0,lock1);
        rtcm->obs.data[index].SNR[0]=snratio(cnr1*0.25);
        rtcm->obs.data[index].code[0]=code?CODE_L1P:CODE_L1C;
        
        /* DEBUG: Print decoded observation with stream source (if enabled) */
        extern int rtcm_debug_enabled;
        if (rtcm_debug_enabled) {
            const char *stream_name = (rtcm->stream_idx == 0) ? "ROVER" : 
                                     (rtcm->stream_idx == 1) ? "BASE" : "CORR";
            printf("[RTCM-DEC-%s] MT1002: sat=%3d prn=%2d P1=%.3fm L1=%.3fcyc CNR=%.1fdBHz lock=%3d code=%s\n",
                   stream_name, sat, prn, pr1, rtcm->obs.data[index].L[0], cnr1*0.25, lock1,
                   code?"L1P":"L1C");
            fflush(stdout);
        }
    }
    
    /* DEBUG: Show remaining bits after MT1002 decode (if enabled) */
    extern int rtcm_debug_enabled;
    if (rtcm_debug_enabled) {
        int bits_total = rtcm->len * 8;
        int bits_used = i;
        int bits_remaining = bits_total - bits_used;
        const char *stream_name = (rtcm->stream_idx == 0) ? "ROVER" : 
                                 (rtcm->stream_idx == 1) ? "BASE" : "CORR";
        printf("[RTCM-DEC-%s] MT1002: nsat=%d, bits_used=%d/%d, bits_remaining=%d (%s)\n",
               stream_name, nsat, bits_used, bits_total, bits_remaining,
               bits_remaining > 126 ? "WARNING: Extra satellite data?" : "OK");
        fflush(stdout);
    }
    
    return sync?0:1;
}
```

### Constants Definition
[rtcm3.c](rtcm3.c#L51-L72):

```c
#define PRUNIT_GPS  299792.458  /* rtcm ver.3 unit of gps pseudorange (m) */
#define PRUNIT_GLO  599584.916  /* rtcm ver.3 unit of glonass pseudorange (m) */
#define RANGE_MS    (CLIGHT*0.001)      /* range in 1 ms */

#define P2_10       0.0009765625          /* 2^-10 */
#define P2_28       3.725290298461914E-09 /* 2^-28 */
#define P2_34       5.820766091346740E-11 /* 2^-34 */
#define P2_41       4.547473508864641E-13 /* 2^-41 */
#define P2_46       1.421085471520200E-14 /* 2^-46 */
#define P2_59       1.734723475976810E-18 /* 2^-59 */
#define P2_66       1.355252715606880E-20 /* 2^-66 */
```

### obsindex() - Observation Index Lookup
[rtcm3.c](rtcm3.c#L223-L240):

```c
static int obsindex(obs_t *obs, gtime_t time, int sat)
{
    int i,j;

    for (i=0;i<obs->n;i++) {
        if (obs->data[i].sat==sat) return i; /* field already exists */
    }
    if (i>=MAXOBS) return -1; /* overflow */

    /* add new field */
    obs->data[i].time=time;
    obs->data[i].sat=sat;
    for (j=0;j<NFREQ+NEXOBS;j++) {
        obs->data[i].L[j]=obs->data[i].P[j]=0.0;
        obs->data[i].D[j]=0.0;
        obs->data[i].SNR[j]=obs->data[i].LLI[j]=obs->data[i].code[j]=0;
    }
    obs->n++;
    return i;
}
```

### Similar Logic in decode_type1004() (L1+L2)
[rtcm3.c](rtcm3.c#L404-L426):

Also uses `pr1=pr1*0.02+amb*PRUNIT_GPS` for L1 pseudorange calculation with **no validation**.

---

## 6. Conclusions

| Question | Answer |
|----------|--------|
| **Ambiguity field handling (8-bit)** | ✓ **Correctly extracted** using `getbitu(rtcm->buff,i,8)` and **correctly applied** in formula as `amb*PRUNIT_GPS` |
| **Formula implementation** | ✓ **Correct**: `pr1*0.02 + amb*299792.458` exactly matches RTCM 3.0 standard |
| **Validation for PR > 300 km** | ✗ **NO validation exists** — any calculated pseudorange is accepted without range checks |
| **Max possible PR** | ~76,783 km (physically impossible, but accepted by decoder) |
| **Related checks** | Only `MAXOBS` overflow protection in `obsindex()` and `validobs()` checks non-zero residuals |

### Risk Assessment
- **For nominal data:** Not an issue — real GPS PRs are 20-30 Mm (±20,000 km from Earth center)
- **For malformed data:** Decoder accepts unphysical values and propagates them to positioning engine
- **Recommended fix:** Add validation like:
  ```c
  if (pr1 < 0.0 || pr1 > 300000.0) {  // Reject if > 300 km or negative
      trace(2,"rtcm3 1002 pseudorange out of bounds: pr1=%.1f\n", pr1);
      continue;
  }
  ```

