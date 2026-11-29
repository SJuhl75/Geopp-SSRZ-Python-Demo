# RTCM3-SSR-Encoder – Kickoff

**Ziel:** Die mit dem C++-Decoder gewonnenen SSRZ-Korrekturen in
**RTCM-3-SSR-Nachrichten** gießen, sodass sie in **RTKLIB** (Fork
`SJuhl75/RTKLIB`, Annäherung an `rtklibexplorer/RTKLIB`) als
Korrekturdaten nutzbar sind – direkt oder über einen lokalen NTRIP-Caster.

**Vorgänger-Doku:** `docs/ssrz/DECODER_STATUS.md` (Stand des Decoders),
`SPEC_DEVIATIONS.md`, `SSR2OBS_REFERENCE.md`.

---

## 1. Ausgangslage (was bereits funktioniert)

Der C++-Decoder (`dab-cmdline/example-sj-1/ssrzrcv.cpp`, Branch `ssrzrcv`)
liefert aus SSRZ:

| Größe | SSRZ-Quelle | Validierung |
|---|---|---|
| Satellitenliste | ZM002, ZDF018 | 31 (DAB) / 28 (BKG) – exakt |
| Uhr (C0/C1) | ZM002 ZDB003, ZM001 ZDB003 | min/max identisch mit Python |
| Orbit (radial/along/cross) | ZM002 ZDB003 | 3 × N – exakt |
| Velocity | ZM002 ZDB003 | implementiert (im Stream 0) |
| Code-Bias | ZM002 ZDB004 (ZDB022/ZDB020) | 54 / 48 – exakt |
| Phase-Bias | ZM002 ZDB032 (ZDF310–312) | 85 / 76 – exakt |
| Iono (gridded) | ZM003 ZDB006 | 121/121 Frames |
| Tropo (gridded) | ZM004 ZDB006 | 124/124 Frames |
| Grid | ZM013 ZDB010 | 181/181 Punkte, max 6,1 m |

**Auflösungen** (aus ZMB001/ZMB002):
Uhr `1e-4 m`, Orbit `1e-4 m`, Velocity `1e-6 m/s`, Code-Bias `1e-4 m`,
Phase-Bias `ZDF071/2^ZDF072` (≈0,15 mm).

**Datenquellen (frei, reproduzierbar):**
```
BKG-SSRZ : bkg1.positioning-service.net:2101 / BKG-SSRZ-BRST-DE   (SSRZ)
BKG-EPH  : bkg1.positioning-service.net:2101 / BKG-EPH-DE        (RTCM 3.3)
DAB      : rtl_tcp 192.168.178.61:1234, Kanal 5C, Programm "GEPOS"
```

---

## 2. Zielarchitektur

```
SSRZ-Frame ──► Decoder (vorhanden) ──► SSR-Datenmodell
                                          │
Broadcast-Eph ──► RTCM3-Decoder (RTKLIB: rtcm3.c) ──┤
                                          ▼
                              RTCM3-SSR-Encoder (neu)
                                          │
                                          ▼
                        RTCM3-Stream (NTRIP/Seriell/TCP)
                                          │
                                          ▼
                        RTKLIB rtkrcv (SSR-Korrekturen)
```

Zwei sinnvolle Varianten:

- **A) Direkt in RTKLIB** (`src/rtcm3e.c` erweitern, `ssr_t` → MT 1057ff)
- **B) Eigenständiger Konverter** (kleines Tool `ssrz2rtcm`) → `str2str`-tauglicher Stream

Empfehlung: **B** zuerst (schnell testbar, kein RTKLIB-Build-Zwang),
danach optional A.

---

## 3. Datenmodell (Ziel)

RTKLIB nutzt `ssr_t` (`rtklib.h`) mit `ssr_eph_t`, `ssr_clk_t`, `ssr_cbias_t`,
`ssr_pbias_t`, `ssr_ura_t`, `ssr_vtec_t` usw. Der Encoder muss daraus die
RTCM-Nachrichten bauen. Für den SSRZ→RTCM-Weg ist ein **Zwischenmodell** sinnvoll:

```c
typedef struct {
    gtime_t  t0;            // Epoche (aus ZDF050, 15-min-Raster)
    int      iod_ssr;       // aus ZDF309 (BE-IOD) bzw. fortlaufend
    int      n_sat;         // Satelliten der Gruppe
    struct { int sys; int prn; } sat[MAXSAT];
    double   clk[MAXSAT];        // m
    double   orb[MAXSAT][3];     // radial, along, cross [m]
    double   cb[MAXSAT][MAXSIG]; // m  (Signalreihenfolge aus ZDB020)
    double   pb[MAXSAT][MAXSIG]; // m  (ZDB032)
    int      pb_cont[MAXSAT][MAXSIG];
} ssrz_ssr_t;
```

**Wichtig:** Aktuell werden Code-/Phase-Bias nur **gezählt**, nicht zugeordnet.
Für den Encoder ist die **Signal-Zuordnung** (ZDB020/ZDB022-Masken + RINEX-Code
aus Tabelle 10.3) nachzuziehen.

---

## 4. Mapping SSRZ → RTCM3-SSR

| RTCM-MT (gängig) | Inhalt | SSRZ-Quelle | Anmerkung |
|---|---|---|---|
| 1057 / 1240 / 1250 / 1258 | Orbit (radial/along/cross) | ZM002 ZDB003 | SSRZ liefert **RTN**-Komponenten direkt |
| 1058 / 1241 / 1251 / 1259 | Uhr C0 (+ C1) | ZM002/001 ZDB003 | C1 → Driftterm, ggf. `HR-Clock` |
| 1059 / 1242 / 1252 / 1260 | Code-Bias | ZM002 ZDB004 | Signal-Maske → RTCM-Signal-ID (Tabelle 10.3) |
| 1060 / 1243 / 1253 / 1261 | Phase-Bias | ZM002 ZDB032 | inkl. Continuity/Overflow (ZDF312) |
| URA (1065/1244/1254) | URA | **nicht** in SSRZ (BKG-Stream) | optional aus Ephemeride |
| HR-Clock (1066/1245/1255) | hochratige Uhr | ZM001 ZDB003 | eigener Kanal |

**Skalierung:** RTCM erwartet Meter (bzw. m/s) als Integer mit definierten
Skalen. SSRZ liefert bereits physikalische Werte (nach `dx = res · 2^a`) –
die Umrechnung ist ein reiner Faktor je Nachrichtentyp.

**IOD:** RTCM nutzt `SSR IOD` (4 Bit) und `IOD SSR`-Verkettung. SSRZ liefert
`ZDF309` (BE-IOD) und die `ZDF005`-Metadaten-IOD; der Encoder muss einen
konsistenten IOD-Fortlauf erzeugen (oder den SSRZ-IOD mappen).

**Epoche:** `ZDF050` (15-min-Raster) → RTCM `epoch_time` (GPS-Sekunden).
`BKG-EPH-DE` liefert die passenden Broadcast-Ephemeriden.

---

## 5. Roadmap

| # | Schritt | Ergebnis | Aufwand | Status |
|---|---|---|---|---|
| 1 | **Bias-Zuordnung** im Decoder: `sig_b[gnss][signal][sat]` mit RINEX-Code | nutzbares Datenmodell | mittel | **erledigt** (`g_ssr`, `r3_code`, CSV-Dump) |
| 2 | **Zwischenmodell** `ssrz_ssr_t` + Füllung aus ZM001/ZM002 | entkoppelt von RTCM | klein | **erledigt** (`g_ssr`) |
| 3 | **RTCM3-Writer** (Bit-Stream + CRC24Q) – in RTKLIB vorhanden (`rtcm3.c`) | wiederverwenden | klein | offen |
| 4 | **MT 1058/1241** (Uhr) zuerst – einfachster Typ, gut prüfbar | erster SSR-Stream | klein | offen |
| 5 | **MT 1057/1240** (Orbit) | Orbit-Korrekturen | klein | offen |
| 6 | **MT 1059/1242 + 1060/1243** (Bias) | vollständige SSR | mittel | offen |
| 7 | **Validierung**: `str2str` → `rtkrcv -p` mit SSR; Vergleich Position gegen VRS/RTK | Nachweis | mittel | offen |
| 8 | **Integration**: `ssrz2rtcm` als Service oder Erweiterung in `rtklibexplorer`-Fork | produktiv | groß | offen |

### Stand nach Schritt 1+2 (2026-11-29)

- **`ssrz_ssr_t g_ssr`** füllt sich aus ZM002: `sys`, `prn`, `clk` (C0),
  `orb[3]` (radial/along/cross), `cb[32]`/`pb[32]` (Index = Signal-Bit),
  `pb_cont[32]`, `has_cb`/`has_pb`.
- **`r3_code[7][32]`** (Tabelle 10.3) + `r3_signal_name(sys, bit)`.
- **CSV-Dump**: `/tmp/ssr_dump.csv` – pro Satellit eine Zeile:
  `t15,iod,sys,prn,clk,rad,atr,ctr,"1C=..;5Q=..;","1C=..;"`.
- **Bitbilanz unverändert** (BKG rem 2170, DAB rem 2856) – die Zuordnung liest
  exakt dieselben Bits wie die frühere Zählvariante.
- **Offen bei Skalierung:** Im BKG-Stream erscheinen Code-Bias-Werte wie
  `2W=-1657 m`; die Anzahl (48) stimmt, die physikalische Skalierung ist noch
  zu prüfen (Verdacht: anderer Bezug/`cb_res`).

### Stand nach Schritt 3–6 (2026-11-29)

- **RTCM3-Writer** (`BitWriter`, `crc24q`, `write_rtcm_frame`) im Decoder.
- **9 Frames** aus dem BKG-Stream, **alle CRC-valide**:
  `1058/1057` (GPS), `1064/1063` (GLO), `1241/1240` (GAL), `1253/1252` (BDS)
  plus `1059` (GPS Code-Bias).
- **Ende-zu-Ende verifiziert** (RTCM-Frame → Werte → Vergleich mit CSV-Dump):
  - Uhr: `5:-2.7100 14:6.2100 15:0.0100` = CSV
  - Orbit: `5:r0.0004/a-0.0252/c0.0028` = CSV (4e-4-Rundung)
- **Wichtiger Fix:** `ZDF301` = **PC(2,0)** (nicht PC(2,1,0)) – vorher
  Code-Bias-Werte von `-1657 m`, jetzt `-0.23 m`.
- **RTKLIB-Besonderheit:** `decode_ssr4` (MT 1060) liest **Orbit+Clock
  kombiniert**, nicht Phase-Bias – RTKLIB hat keinen RTCM-SSR-Phase-Bias-Pfad.
  `1060` als PB zu senden würde dort falsch interpretiert.

### TOW (2026-11-29)

`g_gps_tow` wird aus **ZM009 ZDF052** gesetzt und von `ssr_tow()` verwendet
(Fallback `t15 × 900`). Verifiziert: RTCM-Frame 0 enthält `TOW = 34050` –
exakt der Wert aus `ZM009 ZDF052=34050`.

### RTKLIB-Rückrechnung – erledigt (2026-11-29)

`tools/ssr_dec_test.c` liest die Frames mit `input_rtcm3f()` und den
RTKLIB-eigenen Decodern (`decode_ssr1/2/3`). Ergebnis: **12/12 Nachrichten**
dekodiert, Satelliten und Werte stimmen mit dem SSRZ-Dump überein.

| Frame | System | Sats | RTKLIB | CSV-Dump |
|---|---|---|---|---|
| 1058 | GPS | 8 | G05 −2.7100 | −2.7100 |
| 1057 | GPS | 8 | G05 0.0004/−0.0252/0.0028 | identisch |
| 1064 | GLO | 5 | R03 8.0300 | 8.0300 |
| 1063 | GLO | 5 | R03 0.0000/−0.0196/−0.0008 | identisch |
| 1241 | GAL | 7 | E29 15.3300 | 15.3300 |
| 1240 | GAL | 7 | E29 −0.0008/0.0482/0.0000 | identisch |
| 1259 | BDS | 8 | C26 −25.8800 | −25.8800 |
| 1258 | BDS | 8 | C26 0.0000/−0.0204/0.0004 | identisch |
| 1059/1065/1242/1260 | — | 8/5/7/8 | z. B. G05[2W] −0.23 | plausibel |

Drei dabei gefundene und behobene Fehler:

1. **BDS-Nachrichtennummern** waren 1252/1253/1254 – das sind **SBAS** →
   jetzt **1258/1259/1260**.
2. **GLONASS-Epoche** ist ein 17-bit `tod` in GLONASS-Zeit, kein 20-bit TOW →
   `put_ssr_epoch()` rechnet `tod = (TOW + 10800 − 18) mod 86400`.
3. **Test-Build** braucht `-DENAGLO -DENAGAL -DENACMP -DENAQZS`, sonst sind
   `NSATGLO/NSATGAL/NSATCMP` = 0 und `satno()` liefert 0 (sieht wie ein
   Frame-Fehler aus, ist aber ein Compile-Flag).

Die Build-Zeile steht im Header von `tools/ssr_dec_test.c`.

Signal-IDs geprüft: die 5-bit Modi in 1059/1065/1242/1260 entsprechen RTKLIBs
`ssr_sig_*`-Tabellen (GPS-Index 11 = L2W, BDS-Index 3 = L6I usw.). Die Biases
liegen auf den Differenzsignalen (2W/5Q, 2C/2P, 5Q/7Q, 6I), weil die
Referenzsignal-Bias per Definition 0 ist – kein Mapping-Fehler.

**Offen bleibt:** `rtkrcv`-Endtest (SSR-Stream als Input, Rover-Obs als
zweiter Stream), die Phase-Bias-Frage (MT 1060 = Orbit+Clock) und das Fuellen
der IODE aus einer Broadcast-Ephemeridenquelle.

### rtkrcv-Endtest (2026-11-29)

**Build** (lokal, kein Docker):

```bash
cd /opt/GitHub/RTKLIB && ./scripts/build-str2str.sh --rtkrcv
# -> /opt/GitHub/RTKLIB/bin/rtkrcv_static
```

**Behobener Absturz:** `rtksvrinit()` allozierte `nav.eph` und `nav.seph`, aber
nicht `nav.geph`; `update_eph()` griff für GLONASS auf `NULL + prn-1` zu →
SEGV bei der ersten GLONASS-Ephemeride (u-blox SFRBX bzw. RTCM 1020).
Fix in `src/rtksvr.c` (Commit `a2104c86`), verifiziert mit ASAN.

**SSR-Uebernahme:** `update_ssr()` verwirft Korrekturen, solange
`ssr.iode != eph->iode`. Unser Encoder schreibt IODE = 0, deshalb wird ohne
weiteres nichts angewendet. Fuer den Endtest:

```bash
export RTKLIB_SSR_NOIOD=1     # IODE-Pruefung uebergehen (Default: aus)
/opt/GitHub/RTKLIB/bin/rtkrcv_static -nc -w "" -p 5002 -o rtkrcv.conf -t 3
```

Im Trace (`rtkrcv_%Y%m%d%h%M.trace`) steht dann
`update_ssr: stream=N X Sats uebernommen`. Nachweis mit den 12 SSRZ-Frames
als `inpstr3`: mit Schalter 8/5/7/8 Sats, ohne Schalter 0 (Commit `a63f7d7c`).

**Kein Base-Stream noetig:** Der Endtest laeuft als PPP –
`pos1-posmode=ppp-kine`, `pos1-sateph=brdc+ssrapc`; Rover-UBX liefert
Beobachtungen und Broadcast-Ephemeriden selbst.


1. **Code-Bias für GLO/GAL/BDS** (RTCM-Signalreihenfolgen `ssr_sig_glo/gal/bds`).
2. **TOW** aus ZM009 statt `t15 × 900`.
3. **Phase-Bias** (1060): nur sinnvoll, wenn der Empfänger ihn erwartet – bei
   RTKLIB aktuell **nicht**.
4. **RTKLIB-Rückrechnung** über `decode_ssr1/2/3` (Bitlayout-Gegenprobe).

**Erster Test ohne Encoder:** `BKG-EPH-DE` + `BKG-SSRZ-BRST-DE` parallel in
`rtkrcv` geben (SSRZ wird von RTKLIB **nicht** verstanden – dient nur als
Gegenprobe der Ephemeriden).

---

## 6. Code-Einstiegspunkte

| Thema | Datei / Stelle |
|---|---|
| SSRZ-Decoder (C++) | `dab-cmdline/example-sj-1/ssrzrcv.cpp` – `ssrz_listener()`, ZM002-Zweig |
| Metadaten-Strukturen | ebd. `g_lr_meta`, `g_hr_meta`, `read_zmb002/001()` |
| Rice/Prefix | ebd. `fields()`, `ZDB001()` |
| RTCM3-Encoder (RTKLIB) | `src/rtcm3e.c` (`gen_ssr()`, `gen_*_ssr()`) |
| RTCM3-Reader | `src/rtcm3.c` (`decode_ssr*()`) |
| SSR-Struktur | `src/rtklib.h` (`ssr_t`, `ssr_eph_t`, `ssr_clk_t`, `ssr_cbias_t`) |
| Stream-Anbindung | `src/stream.c` (`str2str`) |

**Wiederverwendung:** RTKLIB kann SSR **dekodieren** (`decode_ssr1/2`) – der
Encoder sollte die **Spiegelbild-Funktionen** in `rtcm3e.c` nutzen
(`gen_ssr_*`), damit Bit-Layout und Skalen automatisch stimmen.

---

## 7. Konventionen für den neuen Chat

- **Terminal:** `timeout` + `</dev/null`, kein interaktives Kommando,
  lange Läufe per `nohup` + Polling (siehe Projektregeln).
- **Build C++:** `g++ -O2 -std=c++20 -I.. -o /tmp/ssrz_file_decode tools/ssrz_file_decode.cpp`
- **Regression vor jedem Commit:** Grid 181 / ZM004 124 / ZM003 121 /
  ZM001 52 / ZM002 9 (DAB-Testvektor) – Vergleich mit Python.
- **Testdaten:** `/tmp/flohoff_20250415.bin` (552 Frames),
  `/tmp/bkg_ssrz.bin` (28 Sat), Live-Streams siehe Abschnitt 1.
- **Keine Spekulation:** Spec-Abweichungen sind dokumentiert; im Zweifel
  gegen die **Python-Referenz** und den **Stream** prüfen, nicht gegen die
  PDF-Tabelle.

---

## 8. Erfolgskriterien

1. `ssrz2rtcm` erzeugt aus `BKG-SSRZ-BRST-DE` einen RTCM3-Stream, den
   `rtkrcv` als SSR akzeptiert (`decode_ssr1/2` ohne Fehler).
2. Die dekodierten Werte stimmen mit dem SSRZ-Original überein
   (Rückrechnung über `decode_ssr*` → Vergleich mit Python).
3. Eine RTK-Lösung mit SSR-Korrekturen erreicht cm-Genauigkeit gegen eine
   bekannte Referenz (z. B. Iffezheim/SAPOS-HEPS).
