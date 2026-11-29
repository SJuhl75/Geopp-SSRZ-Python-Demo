# GEPOS / SSRoverDAB+ – Betriebsnotizen

Stand: 2026-11-29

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

## Feldvergleich Grid (ZM013) – Befund 2026-11-29

Testvektor 2025-04-15, Dump der Grid-Punkte:

| | C++ | Python |
|---|---|---|
| Punkte | 133 | 181 |
| Beispiel | `0.00327, -0.00001` | `54.19665, 9.09147` |
| gemeinsame Punkte | **0** | – |

**Ursache:** Der C++-Rice-Decoder `ZDB001` liefert Werte, die um ca. Faktor 500
zu klein sind (`lat0=-11726` statt ~6,5 Mio. bei `res=1.4e-7`). Zusätzlich
verwendet `MakeGrid` eine **feste** Referenz `REF_LAT_DEG=51°N / REF_LON_DEG=10°E`
statt der absoluten Rice-Werte; der echte Ursprung liegt laut Python bei ca.
54,2°N/9,1°E.

**Konsequenz:** Die C++-Dekodierung der Nutzfelder (ZDB001/ZDB010) ist **nicht
validiert**. Referenz ist der Python-Code (`src/ssrz_blocks.py`, `zdb001`,
`ZDB010`). Die reine Frame-/Typ-Erkennung (97,8 %) ist dagegen belastbar.

Werkzeug: `tools/cmp_grid.py` (GeoJSON + C++-Dump vergleichen).



