# Quick Start: Using SSRZ NTRIP Server with RTKLIB

## 1. Start the SSRZ Demo with NTRIP Server

```bash
cd ~/DEV/Geopp-SSRZ-Python-Demo/src
python3 main.py
```

You should see:
```
[NTRIP-SERVER] Starting NTRIP server on localhost:2102
[SSRZ-DEMO] Processing SSRZ corrections from ntrip://euref-ip.gfz-potsdam.de:2101/ZSS-SSRZ-BRST-DE
[NTRIP-SERVER] New client connected: 127.0.0.1:54321
[RTCM] Streaming MT1057 (orbit), MT1058 (clock), MT1060 (combined)...
```

The server is now **listening on `localhost:2102`** and broadcasting SSRZ corrections as RTCM3.

## 2. Connect RTKLIB

### Option A: RTKLIB GUI (easiest)

1. **Launch RTKLIB:**
   ```bash
   rtklib
   ```

2. **Configure Input Stream 1:**
   - Menu: `Input Stream → NTRIP`
   - Server: `localhost`
   - Port: `2102`
   - Mountpoint: `SSRZ-SSR`
   - Username/Password: (leave blank)
   - Save settings

3. **Set Rover File:**
   - Menu: `File → Rover → RINEX OBS`
   - Select your rover RINEX observation file

4. **Set Base Station (if using SPP+RTK):**
   - Menu: `File → Base → RINEX OBS` (or fixed coordinates)

5. **Run Solver:**
   - Click **Process**
   - Monitor position solution in real-time

### Option B: Command Line (rnx2rtkp)

```bash
# Basic usage: rover obs with NTRIP corrections
rnx2rtkp -i "ntrip://localhost:2102/SSRZ-SSR" \
         -o solution.pos \
         rover.obs

# With base station
rnx2rtkp -i "ntrip://localhost:2102/SSRZ-SSR" \
         -o solution.pos \
         -b base.obs \
         rover.obs

# With configuration file
rnx2rtkp -c rtklib.conf rover.obs
```

### Option C: Configuration File (rtklib.conf)

Create `rtklib.conf`:

```ini
# Input stream 1 (rover observations)
inpstr1-type        =1              ; 0=serial,1=file,2=tcpsvr,3=tcpcli,4=ntrip
inpstr1-path        =rover.obs
inpstr1-format      =2              ; 0=UBX,1=NMEA,2=OEM,3=SWIFTNAV

# Input stream 2 (base station or corrections)
inpstr2-type        =4              ; 4=NTRIP
inpstr2-path        =ntrip://localhost:2102/SSRZ-SSR
inpstr2-format      =0              ; (auto-detected for NTRIP)

# Output solution
outstr1-type        =1              ; 1=file
outstr1-path        =solution.pos

# Processing options
pos1-posmode        =4              ; 4=PPP
pos1-elmask         =10             ; elevation mask (degrees)
pos1-snrmask        =0
pos1-dynamics       =0              ; filter dynamics
pos1-tidecorr       =1              ; tidal correction
pos1-ionoopt        =2              ; ionosphere option (2=broadcast)
pos1-tropopt        =2              ; troposphere option
pos1-sateph         =0              ; satellite ephemeris
pos1-posopt1        =4              ; PPP options
pos1-posopt2        =0
pos1-posopt3        =0
pos1-posopt4        =0
pos1-posopt5        =0
pos1-posopt6        =0
pos1-exclsats       =
pos1-navsys         =7              ; navigation system (1=GPS,2=GLO,4=GAL,8=BDS)

# Output options
out-soltype         =0              ; 0=LLH,1=XYZ,2=ENU
out-nmeaintv        =0
out-outhead         =1
out-outopt          =0
out-outvel          =0
out-timesys         =0              ; 0=GPST,1=UTC,2=JST

# Stats
stats-eratio        =100
stats-errphase      =0.003
stats-errphaseel    =0.003
stats-errphasebiasrange =0
stats-maxtdiff      =30
stats-nf            =3
stats-lock_c1       =0

# EKF-related  
filter-type         =1              ; 1=EKF
filter-initcov      =30 30 30 1e6 1e6 1e6

# Misc
misc-timeoffset     =0
misc-starttime      =
misc-stoptime       =
misc-exsel          =
misc-rnxopt1        =
misc-rnxopt2        =
misc-rnxopt3        =
```

Then run:
```bash
rnx2rtkp -c rtklib.conf
```

## 3. Monitor RTCM Message Flow

In a separate terminal, check the NTRIP server is streaming:

```bash
# Watch server logs
tail -f ~/DEV/Geopp-SSRZ-Python-Demo/src/ntrip_server.log

# Or check for connected clients
netstat -tn | grep 2102

# Or use lsof
lsof -i :2102
```

## 4. Verify Position Solutions

### Check solution file (solution.pos):

```bash
head -20 solution.pos
```

Expected format:
```
 2023/06/01 00:00:00.000  50.089123  8.654321  185.234  0.0234  0.0145  0.0287  1.2  5 0 0  0
```

Columns: Date Time Lat(deg) Lon(deg) Height(m) Q StdN(m) StdE(m) StdU(m) PDOP NumSat NumRefSat MovingStat

### RTKLIB GUI Real-time Plot

In RTKLIB GUI, switch to the **Plot** tab to see:
- Position trajectory (map view)
- Error ellipse over time
- Satellite visibility
- Solution type (Fixed/Float/Single)
- Number of satellites tracked

## 5. Troubleshooting

### "Connection refused" / "No route to host"

**Check NTRIP server is running:**
```bash
ps aux | grep main.py
# Should show: python3 main.py
```

**Check port is bound:**
```bash
netstat -tuln | grep 2102
# Should show: tcp 0 0 127.0.0.1:2102 0.0.0.0:* LISTEN
```

**Restart server if needed:**
```bash
# Kill existing process
pkill -f "python3 main.py"

# Restart
cd ~/DEV/Geopp-SSRZ-Python-Demo/src && python3 main.py &
```

### "No corrections received" / Position not improving

1. **Check SSRZ stream is connected:**
   ```bash
   # Watch stderr output of main.py
   python3 main.py 2>&1 | grep -E "SSRZ|MT4090"
   ```

2. **Verify RTCM messages are flowing:**
   ```bash
   netstat -tn | grep 2102
   # Should show established connection
   ```

3. **Increase RTKLIB processing time:**
   - Set longer observation span (24 hours+)
   - Use multiple observation files

### "Port 2102 already in use"

```bash
# Find what's using it
lsof -i :2102

# Kill the process
kill -9 <PID>

# Or change port in main.py
# Line: NTRIP_SERVER_PORT = 2102
# → Change to: NTRIP_SERVER_PORT = 2103
```

## 6. Performance Tips

1. **Optimal receiver location:**
   - Use geodetically surveyed coordinates if available
   - Ensure clear sky view (>5 degrees elevation)

2. **Configuration tuning:**
   - Increase elevation mask to 15° (for kinematic)
   - Use 2 GNSS systems (GPS + GLONASS) for redundancy
   - Set ionosphere correction to "precise" (requires corrections)

3. **Convergence time:**
   - PPP typically needs 30-60 minutes for convergence
   - RTK with base station: 5-10 minutes
   - Use previous solution as initialization

4. **Message rate:**
   - Increase NTRIP message frequency if position drifts
   - Higher rate = better real-time solution (but higher bandwidth)

## 7. Example Session

```bash
# Terminal 1: Start SSRZ demo with NTRIP server
cd ~/DEV/Geopp-SSRZ-Python-Demo/src
python3 main.py

# (wait for server to start and show: "New client connected")

# Terminal 2: Run RTKLIB with NTRIP input (in another window)
cd ~/DEV/myproject
rtklib

# In RTKLIB GUI:
# - Set Input Stream → NTRIP localhost:2102/SSRZ-SSR
# - Load rover RINEX file
# - Click Process
# - Watch solution plot in real-time

# Terminal 3: Monitor server (optional)
tail -f ~/ntrip_server.log
```

## 8. Next Steps

- See [NTRIP_SERVER_README.md](NTRIP_SERVER_README.md) for architecture details
- Check [../../dab-cmdline/README.md](../../dab-cmdline/README.md) for DAB receiver setup
- Refer to [RTKLIB manual](https://github.com/tomojitakasu/rtklib/wiki) for advanced configuration

---

**Last Updated:** 2024
**Status:** Ready to use with RTKLIB v2.4.2+
