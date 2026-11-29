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
