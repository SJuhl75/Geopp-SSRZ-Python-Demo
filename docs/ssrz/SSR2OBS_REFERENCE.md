# SSR2OBS und die begleitenden Datendateien

Quelle: <https://www.geopp.de/ssr2obs/> und „SSR2OBS Manual 2026-05-12"
(liegt als HTML/PDF in `src/`).

## Was SSR2OBS macht

SSR2OBS wandelt einen SSRZ-Strom **plus** Broadcast-Ephemeriden **plus**
Näherungspositionen (GGA) in **RTCM-MSM-Beobachtungen** für Pseudo-Referenz-
Stationen (PRS/VRS) um. Es ist damit der **umgekehrte** Weg zu unserem Decoder:
wir lesen SSRZ und geben die SSR-Korrekturen **direkt** weiter (keine
Obs-Rekonstruktion).

## `igs20.atx`

IGS-Antennenkalibrierungen (Satelliten- und Empfangsantennen, PCV/PCO).
Im Handbuch als `-atx_sv` dokumentiert; die Datei **muss zu der Datei passen,
die der SSRZ-Provider auf seinen Servern verwendet** (beim deutschen GEPOS-
Dienst also genau diese `igs20.atx`).

Bedeutung für uns:
- **Nicht** nötig für den reinen SSR-Durchgriff (SSRZ → RTCM3-SSR).
- **Nötig**, sobald Beobachtungen rekonstruiert werden (VRS/PRS), weil die
  SSR-Korrekturen auf den Antennen-Referenzpunkt der Referenzstationen
  bezogen sind und Satelliten-PCV bei der Obs-Erzeugung herausgerechnet
  werden müssen.

## `etrf_adv-itrf.dat`

Datum-Definition ETRF ↔ ITRF: 14 Parameter (Translation, Rotation, Maßstab
**und Drift**), Quelle RSN2025REF (EUREF-Notation), gültig ab 2025-07-01:

```
FROM=ETRF_R2016 TO=ITRF20 T0=2021.0 ...
FROM=ETRF_R2025 TO=ITRF20 T0=2015.0 ...
```

Bedeutung für uns:
- Der GEPOS-Dienst arbeitet im **ETRF** (Deutschland/ETRS89). RTKLIB und die
  IGS-Produkte arbeiten im **ITRF/IGS14-Frame**.
- Für RTK/VRS-Nutzung müssen die SSR-Referenzkoordinaten daher **in das
  IGS-Frame transformiert** werden (Helmert + Drift, Auswertung zum
  Beobachtungszeitpunkt). Ohne diese Transformation entstehen
  Zentimeter- bis Dezimeterfehler, die mit der Basislinienlänge wachsen.

## Konsequenz für die Roadmap

- Richtung A (C++-RTCM3-SSR-Encoder, direktes Weiterreichen): ATX/ETRF
  **nicht** erforderlich.
- Richtung B (VRS/Obs-Rekonstruktion): `igs20.atx` (Satelliten-PCV) und
  `etrf_adv-itrf.dat` (Frame-Transformation) sind **beide** erforderlich.
