# Abweichungen: SSRZ-Spezifikation vs. realer GEPOS-Datenstrom

Gesammelte Befunde für den Abgleich mit künftigen Spec-Releases bzw. eine
Meldung an Geo++/BKG. Referenz: **SSRZ Format v1.1.3 (2025-04-15)**,
Testvektor `flohoff_20250415.bin` (BKG/GEPOS-Dienst, DAB-Kanal 5C).

## 1. ZDF092 – Prefix-Coding-Parameter (bestätigt 2026-11-29)

| | Wert |
|---|---|
| Spezifikation (Tabelle ZDF092) | `PC(2,1,0)` |
| tatsächlicher Bitstrom | `PC(2,0)` |
| Auswirkung | 1 Bit zu viel gelesen → **alle folgenden Felder** in ZM013/ ZMB002 verschoben |

**Nachweis:** Mit `PC(2,1,0)` liest der Decoder `ZDF095 = 25` (n_pts = 26) und
`lat0 = -1,88°`. Mit `PC(2,0)` ergibt sich `ZDF095 = 12` (n_pts = 13),
`lat0 = 50,7683°`, `lon0 = 6,0882°`. Die daraus rekonstruierten 181 Grid-Punkte
stimmen mit dem Python-Referenzdecoder auf **max. 6,1 m** überein
(Grid-Abstand 25–50 km).

Bemerkenswert: der Python-Referenzcode (`ssrz_fields.py`, `zdf092`) nutzt
ebenfalls `PC(2,0)` – die Abweichung ist also im Encoder/Stream und nicht im
Decoder zu suchen. Alle anderen Prefix-Coding-Felder (ZDF091, 094, 095, 096)
stimmen mit der Spec überein.

**Empfehlung:** Beim nächsten Spec-Release prüfen, ob ZDF092 auf `PC(2,0)`
korrigiert wurde; andernfalls Meldung an Geo++ (Format-Dokumentation) und BKG
(Datenstrom).

## 2. ZDF005 – Prefix-Coding-Parameter (bestätigt 2026-11-29)

| | Wert |
|---|---|
| Spezifikation (Tabelle ZDF005) | `PC(2,2,0)` |
| tatsächlicher Bitstrom | `u2` (2 Bit, fest) |
| Auswirkung | ZM012/ZMB012 nicht dekodierbar, wenn der IOD ≥ 3 ist |

**Nachweis:** Mit `PC(2,2,0)` las der Decoder ein Bit zu viel, `ZDF020`
(Metadata-Tag) wurde dadurch 0 und die ZMB012-Schleife brach sofort ab. Mit
2 festen Bits wird ZMB012 vollständig und exakt (Längenprüfung `used ==
ZDF021`) dekodiert. Der Python-Referenzcode (`ssrz_fields.py`, `zdf005`) nutzt
ebenfalls `u2`.

## 3. ZDF107 – Bit-Reihenfolge (kein Spec-Fehler, aber Falle)

`ZDF107` ist ein 16-Bit-Bitfeld. Bit 0 ist das **erste gesendete Bit**
(MSB-first), nicht das niederwertigste Bit des als Integer gelesenen Werts.
`0x4000` bedeutet also „Komponente 1 (wet)", nicht „Bit 14". Ohne diese
Interpretation wird die falsche Komponente (oder keine) dekodiert.

## 4. ZMB004: Tag 3 statt Tag 2

Der GEPOS-Strom nutzt `ZDF020 = 3` (ZMB004-3, Tabelle 9.14) mit ZDB044 als
Timing-Block, nicht Tag 2 (ZMB004-2 mit ZDB018). Beide Varianten sind im
C++-Decoder implementiert.

## 5. ZDB010 – Struktur (Tabelle 7.12), nur Decoder-Fehler

Kein Spec-Problem, aber dokumentiert, weil es die Validierung blockierte:
zweites ZDF096 (`p_dl`) für die Deltas, Flags ZDF097–100 als `Npts−2`
Einzelbits (keine Bitmaske), kein Dummy-Bit vor `lat0`, absolute Rice-Werte
(keine 51°-Referenz).

## 6. ZDB011 – Anzahl (Tabelle 7.13)

Nur bei `ZDF103 == 1` vorhanden, Anzahl `Npts−3` Blöcke mit je 3 ZDF104.
Im GEPOS-Strom ist `ZDF103 = 0`, der Block tritt also nicht auf.

## 7. ZDB005/ZDF315 – Predictor in Tropo-Daten

`ZDF315 = 1` ist laut Spec nur erlaubt, wenn `ZDF103 == 1` (Grid-Predictor
vorhanden). Im GEPOS-Strom ist `ZDF103 = 0`; ZDB005 besteht daher immer aus
genau einem ZDB002 mit allen `N` Werten. Der Predictor-Pfad ist im C++-Decoder
nicht implementiert (wird bei `ZDF315 = 1` sauber abgelehnt).

## Offene Punkte / zu prüfen bei neuem Release

- ZDF092 und ZDF005 (siehe oben) – Hauptkandidaten für eine Meldung.
- Prefix-Coding-Tabelle allgemein: `PC(n,db,n_max)`-Parameter für alle
  ZDF-Felder gegen den Stream verifizieren (bisher ZDF091–096 geprüft).
- CRC: 2 von 552 Frames haben im C++ einen CRC-Fehler und werden verworfen
  (Python prüft keine CRC). Der dadurch fehlende ZM004-Frame ist erwartet.
