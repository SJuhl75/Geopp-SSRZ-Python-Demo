https://sopac-ftp.ucsd.edu/pub/rinex/2025/146/BRDC00IGS_R_20251460000_01D_MN.rnx.gz

# RINEX Data for Ephemeris Information
- Where to download: [IGS RINEX Data Archive](https://sopac-ftp.ucsd.edu/pub/rinex/)?
- Progressbar?
- RX-Rate NTRIP Datastream?
- ZM0xx message frequency?
- SSI Information?
- System Load?
- SSR Output for RTKLIB?
- Handy-App / C++ Transfer / Integration RTKLIB?
CRC-Check-Rate
- Local NTRIP Server für RTKLIB?

https://www.researchgate.net/publication/313454299_Analysis_of_static_and_dynamic_real-time_precise_point_positioning_and_precision_based_on_SSR_correction

https://openrtk.readthedocs.io/en/latest/algorithms/EphemeridesClocks.html
-> Calculation of satellite positions and clocks from broadcast ephemerides 

https://docs.novatel.com/OEM7/Content/Logs/GLOEPHEMERIS.htm
-> GLONASS Ephemeris Log (Novatel)

Francesco's Work:
https://dgk.badw.de/fileadmin/user_upload/Files/DGK/docs/c-864.pdf

Sirikam Repo has dataset samples of:
Other samples with dataset are also available in a separate repository cssrlib-data including :
-> https://colab.research.google.com/github/hirokawa/cssrlib/blob/main/tutorials/cssrlib.ipynb#scrollTo=dc735380

Galileo-HAS PPP (SIS/IDD) processing example
BDS-PPP processing example
QZSS MADOCA-PPP processing example
QZSS CLAS PPP-RTK processing example
IGS (SP3+BIAS) PPP-AR processing example
(experimental) PPP via SouthPAN (PVS) processing example
Binary message parser for Septentrio receiver (Mosaic/PolaRX5)

What Claude did (better than me):
Changes Made:
[ssrz_decoder.py] - Added defensive metadata checks in multiple message classes:

CorrLr class: Check metadata before accessing lr_md_block properties
IonoGloVtec class: Early return with None fields if glo_vtec metadata unavailable; added str protection
TropoReg class: Early return if reg_tropo metadata unavailable; added str protection
IonoSatReg class: Check if corr.lr is None before looping over it
[ssrz_messages_temp.py] - Added None checks in Corrections.update() method:

Check if self.lr/self.hr/self.rsi/self.gri are None before updating them
Wrap array access in try-except to handle incomplete metadata gracefully
[do_ssrz_demo.py] - Enhanced error handling:

Changed message filter condition to use and instead of bitwise & operators
Expanded exception handling to catch AttributeError, TypeError, KeyError in addition to NotImplementedError
Messages with incomplete metadata are skipped gracefully instead of crashing
[main.py] - Set DEBUG_MODE to False for clean output

Key Implementation Details:
Statistics dictionary tracks: total_frames, crc_pass, crc_fail, decoded, skipped, and msg_types (per-type count)
CRC check results printed during debug mode
Message types with None values (non-SSRZ frames) are filtered out during sorting
All 716 frames processed with 100% CRC pass rate on the test file

Output Behavior:
debug_mode=False (production/streaming): Only shows valid SSRZ message types every 15 seconds in the RX statistics line
debug_mode=True (diagnostics): Shows frame numbers + CRC status, plus each valid SSRZ message type as it's decoded
Statistics: Still tracked for all frames (including None types), printed only in the 15-second RX: line and final report


Für SSRZ (PPP-RTK) gilt:

Ephemeriden = Broadcast Navigation Messages

SSRZ liefert Korrekturen zu diesen Ephemeriden

❗ Precise Orbits (SP3) NICHT verwenden, sonst doppelte Korrektur

SSRZ rechnet:

Broadcast Orbit + ΔOrbit(SSRZ)
Broadcast Clock + ΔClock(SSRZ)


➡️ Du brauchst also saubere, vollständige RINEX-NAV Files.

Empfehlung für Geo++ SSRZ Demonstrator (DE PPP-RTK)

Ganz klar:

IGN_MULTI_GNSS (brdc*.p)


Warum:

SSRZ korrigiert GPS + Galileo

Ein gemeinsames NAV-File vermeidet Zeitinkonsistenzen

Geo++ Tools erwarten i. d. R. vollständige Constellation-Sets

https://igs.org/mgex/data-products/#bce

RTCM3EPH

Aside: It is typical to connect to a RTCM3EPH stream once just after rover power-up (to obtain the data quickly) and then disconnect.  Long term connections can put a usage cost on cellular links to be avoided. The same data is transmitted for long periods without any change until the orbital update (~2hr GPS, ~30min GLO, etc.).



Institution	File name	Constellations	Notes
BKG	BRDC00WRD_S_yyyydddhhmm_01D_MN.rnx.gz	GPS+GLO+GAL+BDS+QZSS+SBAS	Converted from stream RTCM3EPH on
http://mgex.igs-ip.net
IGN	BRDC00IGN_R_yyyydddhhmm_01D_MN.rnx.gz	GPS+GLO+GAL	also files for GPS-only (GN), GLONASS-only (RN) and Galileo-only (EN)
IGS	BRDC00IGS_R_yyyydddhhmm_01D_MN.rnx.gz	GPS+GLO+GAL+BDS
+QZSS+SBAS	Merged from receiver-generated RINEX navigation files
DLR	BRDM00DLR_S_yyyyddd0000_01D_MN.rnx.gz	GPS+GLO+GAL+BDS
+QZSS+IRNSS+SBAS	Merged from streams of about 35 stations, since 1/2013, RINEX 3
DLR	BRD400DLR_S_yyyyddd0000_01D_MN.rnx.gz	GPS+GLO+GAL+BDS
+QZSS+IRNSS+SBAS	Merged from streams of about 35 stations, since 1/2013, RINEX 4

RTCM3EPH = old name for ephemeris data in RTCM format -> BCEP00BKG0

BCEP00BKG0
BKG-DAB-Abgabe
BKG-SSRZ-DE-IB
BKG-SSRZ-DE-RO
DAB-SSRZ-L2SW03

    IW   sourcetable.txt                                                                                                                                       Row 4    Col 1   
SOURCETABLE 200 OK
Server: NTRIP GNSMART_Caster 2.0/1.0
Date: Thu, 15 Jan 2026 06:45:37 GMT
Content-Type: text/plain; charset=ISO-8859-1
Connection: close
Content-Length: 380

CAS;caster.gepos.sapos.de;2101;SAPOS GEPOS;ZSS;0;DEU;50.00;10.00;;0;
NET;GEPOS;ZSS;B;Y;www.gepos.sapos.de;;;
STR;ZSS-SSRZ-BRST-DE;SAPOS-DE;SSRZ;SSRZ (30/5);2;GPS+GLO+GAL+BDS;SAPOS-DE;DEU;51.00;10.00;0;1;GNSMART;none;N;N;3000;none
STR;ZSS-EPH-DE;SAPOS-DE;RTCM3;1019,1020,1042,1045,1046;0;GPS+GLO+GAL+BDS;SAPOS-DE;DEU;51.00;10.00;0;0;GNSMART;none;N;N;10000;none
ENDSOURCETABLE

Das Wandlungstool SSR2OBS empfängt SSRZ-Daten (via NTRIP oder DAB+) und benötigt zur Umwandlung der SSR-Informationen in RTCM3-OSR zusätzlich GNSS-Ephemeriden. Diese Broadcast-Ephemeriden können entweder über den NTRIP-Caster der Länder-Instanz (URL: caster.gepos.sapos.de, TCP/IP-Port: 2101, Mountpoint: ZSS-EPH-DE) empfangen oder durch Ihren GNSS-Empfänger auf einem zusätzlichen TCP/IP-Port ausgegeben und von SSR2OBS angenommen werden.

Bitte beachten Sie, dass es durch die spezielle Taktung der SSRZ-Daten, beim Start von SSR2OBS bis zu 60 Sekunden dauern kann, ehe RTCM3-Beobachtungsdaten ausgesendet werden.

Message type breakdown:
  MT  72:     84 (  3.0%) — RTCM correction
  MT  73:     78 (  2.8%) — RTCM correction
  MT  74:     96 (  3.4%) — RTCM correction
  MT  75:     36 (  1.3%) — RTCM correction
  MT  84:    372 ( 13.3%) — RTCM correction
  MT  85:    206 (  7.3%) — RTCM correction
  MT  86:     57 (  2.0%) — RTCM correction
  MT  88:    384 ( 13.7%) — RTCM correction
  MT  89:    213 (  7.6%) — RTCM correction
  MT  90:     60 (  2.1%) — RTCM correction
  MT4074:    948 ( 33.8%) — Orbit & Clock (Geo++ format)
  MT4076:     96 (  3.4%) — Bias corrections
  MT4077:     90 (  3.2%) — Atmospheric parameters
  MT4078:      9 (  0.3%) — Grid information
  MT4080:     45 (  1.6%) — Ionospheric delay grid
  MT4081:     33 (  1.2%) — Tropospheric correction

Geo++ SSR Message Types Detected:
  MT4074: Orbit/Clock corrections (primary)
  MT4076: Bias corrections
  MT4077: Atmospheric parameters
  Others: Supporting corrections

  But general validity periods are:

GPS: ~4 hours from issue time
GLONASS: ~4 hours from issue time
Galileo: ~2.5 hours from issue time
BeiDou: ~3 hours from issue time

# Terminal 2: Connect RTKLIB
rtklib
# → Input Stream → NTRIP
# → Server: localhost, Port: 2102
# → Mountpoint: SSRZ-SSR


https://github.com/SJuhl75/RTKLIB_DNU_OLD.git


Have to cite https://register.rtcm-ntrip.org/cgi-bin/registration.cgi
We suggest:
Weber G., Dettmering D., Gebhard H.: Networked Transport of RTCM via Internet Protocol (NTRIP). In: Sanso F. (Ed.): A Window on the Future, Proceedings of the IAG General Assembly, Sapporo, Japan, 2003, Springer Verlag, Symposia Series, Vol. 128, p. 60-64, 2005.

https://www.youtube.com/watch?v=-OBq4Dhu8c0