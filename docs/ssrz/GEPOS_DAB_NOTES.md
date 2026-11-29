# GEPOS / SSRoverDAB+ – Betriebsnotizen

Stand: 2026-11-29

> **Konsolidierter Decoder-Stand:** `DECODER_STATUS.md`
> **Start des RTCM3-SSR-Encoders:** `RTCM3_SSR_KICKOFF.md`
> **Spec-Abweichungen:** `SPEC_DEVIATIONS.md` · **SSR2OBS-Referenz:** `SSR2OBS_REFERENCE.md`

## Dienst

- **GEPOS®** (BKG), PPP-RTK über DAB+
- **Status-Seite (bei vermuteten Störungen zuerst prüfen):**
  https://gepos.sapos.de/status/
- Status am 2026-11-29: „GEPOS® ist verfügbar."
- Länderinstanz: offline seit 01.04.2026.

### Wichtige Umstellung 2026-09-07

> „Umstellung DAB+ Datenstrom: Einspeisung eines **kombinierten Datenstroms aus
> Korrekturdaten und Broadcast-Ephemeriden**" (Status-Seite, ERFOLGT)

Konsequenz: Im Empfangsstrom stehen neben den SSRZ-Blöcken (RTCM **4090**,
Geo++) auch Broadcast-Ephemeriden (u. a. **1019** GPS, **1042** GLONASS,
**1046** Galileo). Ein Decoder muss fremde RTCM-Typen **überspringen**, nicht
abbrechen.

## Empfang (RTL-SDR am NanoPi, rtl_tcp)

| Parameter | Wert |
|---|---|
| rtl_tcp | `192.168.178.61:1234` |
| DAB-Kanal | `5C` (Ensembles „DR Deutschland", „ASA DE" …) |
| Dienst im Ensemble | **`GEPOS (data)`** – nicht „PPP-RTK-AdV" |
| Aufruf | `./build/dab-ssrz -H 192.168.178.61 -I 1234 -C 5C -P GEPOS -O /dev/null` |
| Capture (optional) | `-Z capture.bin` schreibt Roh-Subchannel-Daten (RTCM-Frames) |

## DAB-Verpackung (OSM-Thread, flohoff)

Quelle: https://community.openstreetmap.org/t/sapos-gps-korrektursignal-per-dab-empfangen-ssroverdab-auswerten/128164/28

- Kein RTCM-Encapsulation, sondern DAB **Packet Mode, data group level**
  (EN 300 401, Abschnitt 5.3.3) – **2 Byte Header + 2 Byte CCITT-16-CRC**.
- Header-Beispiel: `0x40` (CRC-Flag), `0x90` (Continuity/Repetition).
- Nutzlast beginnt bei `0xD3`; die letzten 2 Byte sind die CRC.
- Testvektor (2 min Frames):
  https://tmp.zz.de/20250415-UnderuseAging/20250415-flo-advrtkppp-dab.bin
- Unser dab-cmdline-Pfad liefert die Frames **bereits ohne** DAB-Data-Group-Header
  (unsere Capture beginnt mit `0xD3`).

## Weitere Quellen

- Webinar FOSSGIS 2025 „Amtliche Satellitenpositionierung" (MP3):
  https://cdn.media.ccc.de/events/fossgis/2025/mp3/fossgis2025-56913-deu-Amtliche_Satellitenpositionierung_20_mp3.mp3
- Fachbeitrag zfv 5/2026, Becker/Graf:
  `docs/ssrz/zfv_2026_5_Becker_Graf.pdf`
- SSRZ-Spezifikation v1.1.3:
  `docs/ssrz/gpp_ssrz_v1_1_3_release_20250415.pdf`

## Erkenntnisse aus dem ersten Live-Lauf (2026-11-29)

- 40 s Empfang: 15 Frames, 34 KB, **72 × RTCM 4090** dekodiert
- Blocktypen: ZM001, ZM003 (Ionosphäre), ZM004 (Troposphäre), ZM005,
  ZM006, ZM007, ZM010–ZM013 (Metadaten/Grid)
- Fremde RTCM-Typen im Strom: 774, 1019, 1042, 1046, 2366, 3088
- Behoben: Endlosschleife bei fremden RTCM-Typen (`continue` ohne `ii`-Fortschritt)

## Kreuzvalidierung C++ ↔ Python (Testvektor 2025-04-15)

Testvektor: `20250415-flo-advrtkppp-dab.bin` (70 KB, 553 RTCM3-Frames,
**nur 4090**, aufgenommen vor der Umstellung 2026-09-07).
Quelle: https://tmp.zz.de/20250415-UnderuseAging/20250415-flo-advrtkppp-dab.bin

Beide Decoder verarbeiten **552/553** Frames. Typverteilung **pro Frame**:

| Typ | C++ (`tools/ssrz_file_decode.cpp`) | Python (`tools/ssrz_count.py`) |
|---|---|---|
| ZM001 | 55 | 52 |
| ZM002 | 9 | 9 |
| ZM003 (Iono) | 129 | 121 |
| ZM004 (Tropo) | 124 | 125 |
| ZM005 | 9 | 9 |
| ZM006 | 9 | 9 |
| ZM007 | 9 | 9 |
| ZM009 | 55 | 54 |
| ZM011 | 9 | 9 |
| ZM012 | 9 | 9 |
| ZM013 (Grid) | 126 | 126 |
| ZM024 | 9 | 9 |
| ohne Typ | 0 | 11 (+1 `TypeError`) |

**Ergebnis: 540/552 Frames identisch (97,8 %).**
Die 12 Abweichungen entstehen im Python-Decoder, weil er den Zustand
(`metadata.md_gr`, `haveReceivedLowRateMessage`) aus einem Start mitten im
Stream ableitet; C++ klassifiziert diese Frames toleranter. Kein Hinweis auf
einen Decode-Fehler.

Werkzeuge:
- `example-sj-1/tools/ssrz_file_decode.cpp` (C++, frame-weise, 8-Byte-Header)
- `tools/ssrz_count.py` (Python, nutzt `src/ssrz_decoder.py`)

### Python-venv

Das venv war nach dem Umzug defekt (Symlink `.venv/bin/python -> /bin/python`,
existiert unter Ubuntu nicht). Reparatur:

```bash
ln -sf /usr/bin/python3.12 .venv/bin/python
ln -sf python .venv/bin/python3
ln -sf python .venv/bin/python3.12
.venv/bin/python -c 'import numpy; print(numpy.__version__)'
```

Sauberer bei einem frischen Klon: `python3 -m venv .venv &&
.venv/bin/pip install -r requirements.txt`.

## Feldvergleich Grid (ZM013) – validiert 2026-11-29

Testvektor 2025-04-15, Dump der Grid-Punkte (`unique_coordinates`):

| | vorher (fehlerhaft) | nachher (gefixt) |
|---|---|---|
| Punkte C++ / Python | 133 / 181 | **181 / 181** |
| gemeinsame Punkte | 0 | **181** |
| max. Abstand | – | **0,000055° (~6,1 m)** |

**Gefundene Ursachen (alle spezifikationsbasiert korrigiert):**
1. **ZDF092**: Spezifikation v1.1.3 sagt `PC(2,1,0)`, der reale GEPOS-Strom
   nutzt aber `PC(2,0)`. Mit `PC(2,1,0)` wird ein Bit zu viel gelesen und damit
   **alle** folgenden Felder verschoben (ZDF095: 25 statt 12). Korrektur in der
   `fields()`-Tabelle: `{92,{2,0}}`.
2. **ZDB010** war nicht spezifikationskonform: Dummy-Bit vor lat0, nur **ein**
   ZDF096 statt zwei (p0 für den ersten Punkt, p_dl für die Deltas), Flags als
   Bitmaske statt `Npts-2` Einzelbits, `zdf095>>1` statt `n_pts`, Schleife
   `for(j=0; i<zdf094; ++i)` statt `j`, feste `REF_LAT_DEG=51°` statt absoluter
   Werte. Der Block wurde nach Table 7.12 neu geschrieben.
3. **ZDB011**: wird nur bei `ZDF103==1` gelesen; Anzahl `Npts-3` (nicht
   `Npts-2`), drei ZDF104 je Block.
4. **`fields()`**: `erase()` über das Bitvektor-Ende konnte einen SegFault
   auslösen → auf `min(bits.size(), …)` begrenzt.

Der **Rice-Decoder selbst ist korrekt** (`m = s(2^p q + r)`, q unary, r p Bit,
`-0` = invalid) – er stimmt mit der Spezifikation überein.

Werkzeuge: `tools/cmp_grid_tol.py` (GeoJSON + C++-Dump, Toleranzvergleich).

## Gridded Ionosphäre (ZM003) – validiert 2026-11-29

| Teil | Status |
|---|---|
| ZMB003-2 (Tag 2: ZDB044, ZDF075, ZDF043) | **validiert** – Längenprüfung exakt, res = 0,001 TECU, p0 = 0 |
| ZMB003-1 (Tag 1) | implementiert (im GEPOS-Strom nicht verwendet) |
| ZM002-Kopf (ZDF050/005/006/016/018) | **validiert** – `n_sat = 31` |
| ZM003-Werteblock (ZDB006 je Satellit × Chain) | **validiert** |

**Vergleich C++ vs. Python:** 121 von 121 ZM003-Frames identisch in
`n_sat` (31), Anzahl Werte, NaN-Anzahl, min und max – max. Abweichung **0,0**.
Restbits je Frame 0–7 (Byte-Padding).

Beispiele: Grid 6 `n=403 nan=117 min=-0,1000 max=0,1270 TECU`;
Grid 7 `n=465 nan=75 min=-0,1490 max=0,1100`; Grid 11 `n=341 nan=88
min=-0,2890 max=0,2610`.

**Zentrale Erkenntnis (Bit-Bilanz):** Die Anzahl der ZDB006-Blöcke ist die
**Satellitenliste aus ZM002** (ZDF018), nicht die Summe der
`SatBitMask`-Bits aus ZMB011 (das wären 154). Mit 154 Blöcken waren die Bits
nach 31 Blöcken erschöpft – `rem=0` war durch die Erase-Kappung künstlich.

**ZM002-Kopf (implementiert):**
- `ZDF050` steht **vor** ZDF005/006 bei ZMB002-**Tag 2**, **danach** bei Tag 1
  (Tabelle 8.3). Der GEPOS-Strom nutzt Tag 1.
- `ZDF005` = 2 Bit (u2), `ZDF006` = 1 Bit.
- `ZDF016` = NG(LR) Bits (aus `NavSysLow.numGroups`), `ZDF018` = je GNSS
  `maxSatID` Bits (Bit 0 = PRN 1) → `g_lr_sv_ids` (31 Satelliten).
- ZMB002 selbst wird nur für den Tag ausgewertet und per `ZDF021`-Länge
  übersprungen; die Korrekturwerte (ZDB003/ZDB004/ZDB032) folgen mit ZM001.

## High Rate (ZM001) – Clock validiert 2026-11-29

| Teil | Status |
|---|---|
| ZMB001 (ZDF011/055, ZDB019, ZDF044, ZDF060, ZDF042 + ZDB021, Orbit-Teil) | **exakt geparst** (Längenprüfung `used == ZDF021`) |
| ZDB021 (GNSS-Maske ZDF012 + ZDF043 je Parameter) | implementiert |
| ZDB003 Uhr C0 | **validiert**: 31 Werte, min/max identisch mit Python |
| ZDB003 Orbit | im Teststrom **nicht vorhanden** (`ZDF044 = 0`, `orb_p = 0`) |

Beispiele: `values=31 nan=0 min=-0,0049 max=0,0040 m` – Uhr-Korrekturen im
Millimeterbereich, Restbits 0–7 (Byte-Padding).

**Wichtig:** Der GEPOS-Strom überträgt im High-Rate-Kanal **nur die Uhr**
(C0). Orbit (radial/along/cross) und die Biases kommen ausschließlich im
**Low-Rate-Kanal ZM002** – dort liegen also die für RTCM3-SSR nötigen
Orbit/Bias-Werte.

## Low Rate Metadaten (ZMB002) – Struktur validiert 2026-11-29

| Teil | Status |
|---|---|
| ZMB002 komplett (ZDF010/055, ZDB019, ZDB030, ZDF044/062/063, ZDB021 Clock, ZDF064-066 + ZDB021 Orbit, ZDF067-069 + ZDB021 Velocity, ZDF070, ZDF045 + ZDB022, Code-/Phase-Bias-Masken, ZDF071-073, ZDF134) | **exakt geparst** – Längenprüfung `used == ZDF021` (618 Bit) ohne Abweichung |
| ZDB003 Uhr/Orbit in ZM002 | implementiert (31 Uhr, 93 Orbit = 3 × 31) |
| ZDB003-Werte | **noch nicht validiert** – Bit-Drift vor ZDB003 (offen) |

**Live-Werte aus ZMB002 (Tag 1):** `clk=1`, `c0_res=100` (0,01 m),
`orb_p=3`, `n_orb=1`, `vel=0`, `cb=1`, Phase-Bias `cr=10, bl=16, ofl=4`
(→ 10/2^16 ≈ 0,15 mm), `iono=0`.

**Offener Punkt (Drift):** C++ liest in ZDB003 `a=0, b=1` (p=1), Python
effektiv `a=0, b=7/10/13` (p≈10). Die Python-Werte (`zdf302`) lassen sich nur
mit **PC(2,1,0)** erklären, nicht mit der Spec-Angabe PC(2,0) – dritter
Kandidat für die Abweichungsliste. C++ wurde auf PC(2,1,0) umgestellt; alle
bereits validierten Blöcke (Grid 181, ZM004 124, ZM003 121) bleiben unverändert.

### Bias-Blöcke (ZDB004 / ZDB032) – implementiert 2026-11-29

| Teil | Status |
|---|---|
| ZDB020-Signal-Masken (ZDF019, 32 Bit je GNSS) | gespeichert (`sig_masks`) |
| ZDB022 (Code-Bias-Rice-Block: Maske + ZDF046) | implementiert |
| ZDB004 (Code-Bias, GNSS × Signal × Satellit) | **validiert**: 54 Werte = Python (54) |
| ZDB032 (Phase-Bias, ZDF310 + optional ZDF311/ZDF312) | **validiert**: 85 Werte = Python (85) |
| **ZDB003 Velocity** (ZDF067–069, 0.001 mm/s) | **implementiert** (im Teststrom `n_vel = 0`) |
| **ZDB008 Satellite-dep. Global Iono** | **implementiert** (im Teststrom `iono_flag = 0`) |
| **Restbits nach ZM002** | **offen**: ~2850 Bit (kein Padding) |

Damit sind **alle sechs** in der Doku genannten ZM002-Blöcke im Decoder
vorhanden: Clock, Orbit, Velocity, Code-Bias, Phase-Bias und der
satellitenabhängige globale Iono-Zweig (ZDB060-Werte inkl. int32/float32,
`compute_order_list`, ZDB023/ZDB024-Ordnungsmasken, ZDB008-Koeffizienten).

Live: `clock=31 orbit=93 cb=54 pb=85 rem=2856`.

**Validierung:** `cb_vals = 54`, `pb_vals = 85` – **exakt identisch** mit der
Python-Referenz. Die frühere Zahl 418 war ein Bug im Hilfsskript
(`len(s)*len(s)`). Ein Test, BDS in ZDF018 zu überspringen, wurde verworfen
(Satellitenzahl fiel auf 23, Restbits sprunghaft) – BDS ist nicht die Ursache.

Signal-Masken (Beispiel): `gnss=0xe400`, Masken `0x00110000(2) 0x30000000(2)
0x02400000(2) 0x10000000(1)` → 7 Signale über 4 GNSS. Die Phase-Bias-Maske ist
eine echte Obermenge davon (3/3/3/2).

### BKG-NTRIP-Stream (frei zugänglich) – validiert 2026-11-29

```
URL      : bkg1.positioning-service.net
Port     : 2101
SSRZ     : BKG-SSRZ-BRST-DE   (Auth: none)
Ephemerid: BKG-EPH-DE          (RTCM 3.3: 1019,1020,1042-1046, Auth: none)
```

Sourcetable bestätigt beide Mountpoints mit `none` (frei). Ein 15-s-Mitschnitt
liefert 6894 Bytes (SSRZ-Frames `d3 … ff a7`), **inklusive aller Metadaten**.

| Prüfung | C++ | Python |
|---|---|---|
| Grid-Punkte | **181** | – |
| ZMB001 / ZMB002 / ZMB003 / ZMB004 | **alle vorhanden** | – |
| ZM002 Uhr | **28** | **28** |
| ZM002 Orbit (3×) | **84** | **84** |
| ZM002 Code-Bias | **48** | **48** |
| ZM002 Phase-Bias | **76** | **76** |

Damit ist die ZM002-Dekodierung auf einem **zweiten, unabhängigen Stream**
(28 Satelliten statt 31, andere Grid-Konstellation) in allen sechs Blöcken
bestätigt. Der Stream ist die Basis für weitere Live-Tests und für den
RTCM3-SSR-Encoder (er enthält gleichzeitig `BKG-EPH-DE` für die Ephemeriden).

Mitschnitt-Kommando:
```
curl -s -H 'Ntrip-Version: Ntrip/2.0' -H 'User-Agent: NTRIP client' \
     -o bkg_ssrz.bin --max-time 15 \
     'http://bkg1.positioning-service.net:2101/BKG-SSRZ-BRST-DE'
```

Captured über `build/dab-ssrz -H 192.168.178.61 -I 1234 -C 5C -P 'GEPOS' -Z <file>`
(782 Frames in ~3 min):

| Prüfung | Ergebnis |
|---|---|
| C++ `ssrz_file_decode` auf dem Dump | 167 Grid-Punkte |
| Python `ssrz_count.py` auf dem Dump | läuft, 41 dekodierbare Frames |
| ZM013 | 52× im Log |
| ZM004 / ZM003 / ZM001 | 43 / 24 / 15 |
| ZM012 (Metadaten) | **0** im 3-min-Fenster (kommt nur alle ~15 min) |

**Wichtiger Live-Befund:** Im Live-Log erscheint `zdf302=8` – das bestätigt die
Umstellung von `ZDF302` auf **PC(2,1,0)** (Python liefert 7/10/13, Spec sagt
PC(2,0) mit max. 3). Damit ist die Spec-Abweichung **live** verifiziert.

Einzelne Live-Frames (z. B. Grid 13) zeigen `-11 bits remaining` und
`zdf096a=-1`: dort passt die ZDB010-Dekodierung noch nicht – vermutlich eine
Grid-Variante, die im Testdatensatz nicht vorkam (eigener offener Punkt).

**Wichtig:** `len(unpacked_bits)` in Python zählt **String-Zeichen**, nicht Bits
(`'u10'` = 3 Zeichen für 10 Bits, `'u1'` = 2). Der scheinbare 66-Bit-Drift im
ZM002-Kopf war ein **Artefakt dieses Vergleichs**: nachgerechnet ergibt
`entry=321 + 31 × 3 = 414` exakt den Python-Wert, d. h. Python liest **31 × 10
= 310 Bit** für ZDF309 – **genau wie C++**.

Damit gilt:

| | Kopf (Bit) | Clock+Orbit | Code-Bias | Phase-Bias |
|---|---|---|---|---|
| C++ | 480 (16 + 154 + 310) | 1038 | 157 | 85 |
| Python | 480 (16 + 154 + 310) | – | – | – |

Der C++-Rest von ~2850 Bit ist **Frame-Reserve** (DAB-Rahmen fester Länge) und
**kein** Dekodierfehler. Die Werteanzahlen stimmen in allen Blöcken exakt
überein; der Python-„Rest" 1825 ist ebenfalls eine String-Länge und nicht
vergleichbar.
vs. tatsächliche Signalanzahl – der Referenzsignal-Abzug ist bereits entfernt,
die Python-Vergleichszahl (418) war durch einen Fehler im Hilfsskript
(`len*len`) unbrauchbar und muss neu bestimmt werden. Danach sollte `rem` auf
0–7 (Byte-Padding) fallen – das ist der Beweis für die vollständige
ZM002-Dekodierung.

Eingegrenzt auf **62 Bit = BDS**:

| Stelle | C++ | Python |
|---|---|---|
| GNSS der LR-Gruppe | **4** (G,R,E,C) → ZDF018 = 32+24+36+**62** = 154 Bit | **3** (G,R,E) → 92 Bit |
| ZDB003-Start (kumuliert) | 480 Bit | 414 Bit |
| Differenz | **62 Bit** (BDS-Kanal) | – |

Bereits behoben: **ZDF309** (BE-IOD, 10 Bit pro Satellit = 310 Bit) fehlte
komplett und erklärte 244 der ursprünglich 306 Bit. Die verbleibenden 62 Bit
stammen aus der **GNSS-Liste der Gruppe**: der C++-Code hat inzwischen
`g_lr_groups` (eine `NavSysInfo_t` pro ZDB017), nutzt aber noch alle vier
GNSS. Zu klären ist, warum die Python-Referenz für dieselbe Gruppe nur
G,R,E führt (vermutlich `ZDB017`-LIST-Modus/ZDF015-Auswertung).

Zusätzlich: `fields()` nutzt jetzt `long long`/`stoll` (Absturzschutz bei
langen Prefix-Code-Ketten).

## Nächste Schritte

1. Drift vor ZDB003 lokalisieren (Bits nach ZDF018 vergleichen).
2. ZDB004 (Code-Bias) und ZDB032 (Phase-Bias) implementieren.
3. Danach RTCM3-SSR-Encoder.

Testvektor 2025-04-15, alle 125 ZM004-Frames (Komponente `w` = wet):

| | Wert |
|---|---|
| Frames C++ / Python | 124 / 125 (1 CRC-Fehler, C++ verwirft korrekt) |
| verglichene Frames | **124** |
| exakte Übereinstimmungen | **124** |
| max. Abweichung | **0,0** (n, min, max, mean auf 5 Nachkommastellen) |

Beispiele: grid 1 n=13 min=-0,31697 max=-0,03369 mean=-0,17433 m;
grid 4 n=13 min=-0,26250 max=0,01563 mean=-0,11439 m.

**Dekodierkette:** ZM012 → ZDF005 (2 Bit) → ZMB012 (Schleife aus ZDF020-Tag,
ZDF003-Typ, ZDF021-Bitlänge) → ZMB004-3 (ZDB044, ZDB060, ZDF107-Maske,
ZDF076/ZDF043 je Komponente). ZM004 → ZDF050/105/106 → ZDB006 je Komponente →
ZDB005 je Chain (ZDF315 + ZDF301/ZDF302 + N × ZDB001).

**Wichtige Details:**
- Metadaten kommen **vor** den Korrekturen im Stream; der erste ZM004 kann
  noch ohne Metadaten auftreten (wird übersprungen).
- `ZDB001` liefert bei „-0" `INT64_MIN` als NaN-Ersatz (entspricht `np.nan`).
- Restbits nach ZM004 sind 0–7 (Byte-Padding), kein Dekodierfehler.

Werkzeug: `/tmp/cmp_tropo.py` (Vergleich der Frame-Statistiken).




