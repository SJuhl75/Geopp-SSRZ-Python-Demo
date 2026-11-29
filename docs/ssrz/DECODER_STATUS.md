# SSRZ-Decoder – konsolidierter Status

Stand: **2026-11-29**. Referenz: **SSRZ Format v1.1.3** (Geo++),
Python-Referenz `GeoppGmbH/Geopp-SSRZ-Python-Demo` (v1.1.4).

## 1. Komponenten

| Komponente | Ort | Zweck |
|---|---|---|
| **C++-Decoder** | `dab-cmdline/example-sj-1/ssrzrcv.cpp` (Branch `ssrzrcv`) | Live (DAB) und offline |
| **Offline-Harness** | `.../tools/ssrz_file_decode.cpp` | `.bin` mit `d3`-Frames → Grid-Dump/Log |
| **Field-Test** | `.../tools/fields_test.cpp` | Prefix-Coding/Rice-Isolierung |
| **Python-Referenz** | `Geopp-SSRZ-Python-Demo/src/*.py` | Vergleichsimplementierung |
| **Zählwerkzeug** | `.../tools/ssrz_count.py` | Message-Statistik je Datei |
| **Vergleichstools** | `.../tools/cmp_grid_tol.py`, `cmp_tropo.py` | Toleranzvergleiche |

## 2. Datenquellen

| Quelle | Zugang | Inhalt | Status |
|---|---|---|---|
| **DAB+ Kanal 5C** | `rtl_tcp 192.168.178.61:1234`, Programm `GEPOS` | SSRZ, 552 Frames/Datei | ✔ live |
| **BKG-NTRIP** | `bkg1.positioning-service.net:2101`, Mount `BKG-SSRZ-BRST-DE` (**frei**) | SSRZ inkl. aller Metadaten | ✔ validiert |
| **BKG-Ephemeriden** | gleicher Host, Mount `BKG-EPH-DE` (**frei**) | RTCM 3.3 (1019/1020/1042–1046) | ✔ verfügbar |
| **Testvektor** | `/tmp/flohoff_20250415.bin` (552 Frames) | GEPOS 2025-04-15 | ✔ Referenz |
| **BKG-Live-Snapshot** | `/tmp/bkg_ssrz.bin` (6894 B, 28 Sat) | 2026-11-29 | ✔ validiert |

## 3. Dekodierte Nachrichten (C++)

| Nachricht | Blöcke | Status |
|---|---|---|
| **ZM001** (High Rate) | ZMH001-1, ZDB003 Uhr | **validiert** (Uhr) |
| **ZM002** (Low Rate) | Kopf, ZDB003 Uhr/Orbit/Velocity, ZDB004 Code-Bias, ZDB032 Phase-Bias, ZDB008 Iono | **validiert** (6/6 Blöcke) |
| **ZM003** (Gridded Iono) | ZMB003-1/-2, ZDB006 | **validiert** (121/121) |
| **ZM004** (Gridded Tropo) | ZMB004-2/-3, ZDB006 | **validiert** (124/124) |
| **ZM012** (Metadaten) | ZMB001, ZMB002, ZMB003, ZMB004 (+ Skip für andere) | **validiert** (Längencheck) |
| **ZM013** (Grid) | ZMB013 → ZDB012 → ZDB010/ZDB011 | **validiert** (181/181) |
| **ZM011** (Sat-Gruppen) | ZDB017 (LIST + GNSS-Modus) | implementiert |
| ZM005–ZM010, ZM024 | Kopf/Typ erkannt | Stub |

## 4. Validierungsergebnisse

| Block | Umfang | Ergebnis |
|---|---|---|
| Grid (ZM013) | 181 Punkte | 181/181, max. **6,1 m** Abstand zu Python |
| Tropo (ZM004) | 124 Frames | 124/124, max. **0,0** |
| Iono (ZM003) | 121 Frames | 121/121, max. **0,0** |
| HR-Uhr (ZM001) | 52 Frames | min/max **identisch** |
| LR-Bias (ZM002, DAB) | 9 Frames | Uhr 31 / Orbit 93 / CB 54 / PB 85 – **exakt** |
| **LR gesamt (BKG)** | 1 Frame, 28 Sat | **28 / 84 / 48 / 76 – exakt** |

## 5. Spec-Abweichungen (Stream vs. Dokument)

Details: `SPEC_DEVIATIONS.md`.

| # | Feld | Spec | Stream/Referenz | Wirkung |
|---|---|---|---|---|
| 1 | **ZDF092** | `PC(2,1,0)` | **`PC(2,0)`** | 1 Bit Drift → alle Grid-Felder |
| 2 | **ZDF005** | `PC(2,2,0)` | **`u2`** | ZMB012 nicht dekodierbar |
| 3 | **ZDF302** | `PC(2,0)` | **`PC(2,1,0)`** | live `zdf302=8` bestätigt |
| 4 | ZDF107 | `bit(16)` | **MSB-first** | falsche Komponente |
| 5 | ZMB004 | Tag 2 | **Tag 3** | ZDB044 statt ZDB018 |
| 6 | CRC | – | 2/552 defekt | 1 Frame fehlt |

Alle drei Prefix-Coding-Abweichungen sind **auch in der Geo++-Referenz** so
implementiert – die Spec-Tabellen sind an diesen Stellen fehlerhaft.

## 6. Datenmodell (C++, global)

```c
static std::map<int, std::vector<int>> g_grid_chains;  // Grid-ID -> n_pts/Chain
static tropo_meta_t g_tropo_meta;   // ZMB004: comps/res/p0
static iono_meta_t  g_iono_meta;    // ZMB003: res/p0/n_lr_groups
static hr_meta_t    g_hr_meta;      // ZMB001: clk_res, rb_clk/orb (Rice-Definitionen)
static lr_meta_t    g_lr_meta;      // ZMB002: clk/orb/vel/CB/PB/Iono-Metadaten
static std::vector<int> g_lr_sv_ids;// Satellitenliste (NavSysId*1000 + PRN)
static std::vector<NavSysInfo_t> g_lr_groups; // ZMB011 LR-Gruppen
```

Wichtige Helper: `fields()` (Prefix-Coding), `ZDB001()` (Rice),
`skip_bits()`, `read_zdb020/021/023/030/060()`, `compute_order_list()`.

**Auflösungen:** Uhr `ZDF062 × 1e-4 m`, Orbit `ZDF064-066 × 1e-4 m`,
Velocity `ZDF067-069 × 1e-6 m/s`, Code-Bias `ZDF070 × 1e-4 m`,
Phase-Bias `ZDF071 / 2^ZDF072` (≈0,15 mm), Iono `ZDF075 × 0,001 TECU`.

## 7. Offene Punkte

1. **Grid-13-Variante** (live): `ZDB010 … -> -11 bits remaining`, `zdf096a=-1`
   → ZDB010-Dekodierung für diese Grid-Variante prüfen.
2. **Bias-Zuordnung**: Anzahl stimmt, Zuordnung (GNSS/Signal/PRN) ist noch
   nicht in eine nutzbare Struktur geschrieben (nur gezählt).
3. **Iono-Zweig (ZDB008)**: implementiert, im Teststrom/BKG aber `iono_flag=0`.
4. **ZM005–ZM010, ZM024**: nur Kopf-/Typ-Erkennung.
5. **Bestehende Validierung bei Änderungen**: immer Grid 181 / ZM004 124 /
   ZM003 121 / ZM001 52 / ZM002 9 (DAB) gegenprüfen.

## 8. Build & Test

```bash
# C++ Offline-Decoder
cd ~/ssrz/src/dab-cmdline/example-sj-1
g++ -O2 -std=c++20 -I.. -o /tmp/ssrz_file_decode tools/ssrz_file_decode.cpp
/tmp/ssrz_file_decode <datei.bin>          # stdout: GRID,lat,lon,hgt  stderr: Details

# DAB-Live (30 s)
./build/dab-ssrz -H 192.168.178.61 -I 1234 -C 5C -P 'GEPOS' -Z /tmp/live.bin

# BKG-NTRIP (frei)
curl -s -H 'Ntrip-Version: Ntrip/2.0' -H 'User-Agent: NTRIP client' \
     -o /tmp/bkg_ssrz.bin --max-time 15 \
     'http://bkg1.positioning-service.net:2101/BKG-SSRZ-BRST-DE'

# Python-Referenz
cd ~/ssrz/src/Geopp-SSRZ-Python-Demo
.venv/bin/python tools/ssrz_count.py <datei.bin>
```
