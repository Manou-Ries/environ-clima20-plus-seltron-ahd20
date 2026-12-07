# Environ CLIMA 20 PLUS+ (Seltron AHD20) – Modbus-Registerliste

Ermittelt im November 2026 durch Register-Scans (`tools/clima_scan.py`) und gezieltes Umstellen am Regler.

**bestätigt** = durch Umstellen, Schreiben oder Vergleich mit dem Display belegt · **vermutet** = nicht gesichert

## Anschluss und Protokoll

| Punkt | Wert | Status |
|---|---|---|
| Schnittstelle | Micro-USB am Regler, dahinter ein STM32 Virtual ComPort (USB-CDC), VID 0x0483 / PID 0x5740 | bestätigt |
| Pegel | kein RS485/TTL nach außen – der Master muss USB-Host sein (PC oder ESP32-S3) | bestätigt |
| Protokoll | Modbus **ASCII** | bestätigt |
| Seriell | 9600 Baud, 8N1 (über den VCP) | bestätigt |
| Slave-ID | **128 (0x80)** | bestätigt |
| Lesen | FC03 | bestätigt |
| Schreiben | **nur FC16** mit einem Register, FC06 wird nicht beantwortet | bestätigt |

Der USB-Port kann nur von **einem** Host gleichzeitig genutzt werden.

### Lesbare Bereiche

`0–59`, `80–97`, `100–135`, `400–459`, `700–741`, `784–825`, `1000–1799`

`60–79`, `98–99` und alles andere bis 999 liefern eine Fehlerantwort. Jedes nicht lesbare Register kostet beim Abfragen rund 1 s Timeout. Oberhalb von 1799 nicht getestet.

| Bereich | Inhalt |
|---|---|
| 0–135 | Live-Werte: Messwerte, Sollwerte, Status |
| 700–825 | Wochenprogramme |
| 1000–1799 | Einstellparameter (Menüwerte) mit Grenzen |

Alle Werte sind **int16 mit Vorzeichen** (Rohwert ≥ 32768 → minus 65536), sofern nicht anders angegeben.

## Registertabelle

FC: `03` = nur lesen · `03/16` = lesen und mit FC16 schreiben (getestet)

### Uhr (je High-Byte : Low-Byte)

| Reg | FC | Inhalt | Status |
|---|---|---|---|
| R0 | 03 | Minute : Sekunde | bestätigt |
| R1 | 03 | Tag : Stunde | bestätigt |
| R2 | 03 | Jahr (+2000) : Monat | bestätigt |

Die Reglerzeit lief beim Test rund 11 min nach. Ob und wie man sie per Modbus stellen kann, ist offen.

### Betriebsart und Raum-Sollwerte

| Reg | FC | Inhalt | Skalierung | Status |
|---|---|---|---|---|
| R6 | 03/16 | Betriebsart (Low-Byte): 0 Zeitprogramm, 1 Tag, 2 Nacht, 3 Aus | roh | bestätigt |
| R6 Bit 12 | 03 | Statusflagge (Rohwert 4097 statt 1), wahrscheinlich „Wochenprogramm steht auf Tag“ – nie mitschreiben | Bit | vermutet |
| R7 | 03/16 | Raum-Soll Tag | ×0,1 °C | bestätigt |
| R8 | 03/16 | Raum-Soll Nacht | ×0,1 °C | bestätigt |
| R46 | 03 | Raum-Soll **wirksam** (Tag / Nacht / Aus = 6,0 °C Frostschutz) | ×0,01 °C | bestätigt |
| R57 | 03 | Kopie von R46 – **keine** Raumtemperatur | ×0,1 °C | bestätigt |
| R47, R52, R58 | 03 | −500 = kein Raumfühler angeschlossen (Platzhalter) | roh | bestätigt |

**Betriebsart Aus** schaltet den Heizkreis ab: Raum-Soll 6 °C, Vorlauf-Soll 4 °C, der Mischer fährt zu, die Pumpe läuft noch etwa 90 s nach.

### Temperaturen

| Reg | FC | Inhalt | Skalierung | Status |
|---|---|---|---|---|
| R38 | 03 | Vorlauf **Ist** (Mischkreis) | ×0,1 °C | bestätigt |
| R49 | 03 | Vorlauf **Soll** (aus der Heizkurve) | ×0,1 °C | bestätigt |
| R40 | 03 | Heizquelle **Ist** (Kessel/Puffer) | ×0,1 °C | bestätigt |
| R51 | 03 | Heizquelle **Soll** = R49 + R1041 (in Betriebsart Aus = R49) | ×0,1 °C | bestätigt |
| R39 | 03 | Außentemperatur (geht in die Heizkurve ein) | ×0,1 °C | bestätigt |
| R50 | 03 | Außentemperatur, stark gedämpft | ×0,1 °C | bestätigt |
| R41 | 03 | konstant 1500 – vermutlich Fühlereingang ohne Fühler | roh | vermutet |

### Ausgänge und Handbetrieb (Bitfelder)

| Bit | Wert | Ausgang |
|---|---|---|
| 0 | 1 | Heizkreispumpe |
| 1 | 2 | Mischer **Plus** (AUF) |
| 2 | 4 | Mischer **Minus** (ZU) |

| Reg | FC | Inhalt | Status |
|---|---|---|---|
| R33 | 03/16 | Hand-Sollzustand (Bit = 1 → Ausgang per Hand EIN) | bestätigt |
| R34 | 03 | Hand-Maske: Ausgang steht auf Hand (Bit = 1) oder AUTO (0) | bestätigt |
| R35 | 03 | tatsächlich geschaltete Ausgänge | bestätigt |

**Lese- und Schreibseite verhalten sich bei R33/R34 unterschiedlich:**

| Aktion | Wirkung |
|---|---|
| R33 = 1 schreiben | Pumpe geht auf **Hand AUS** (danach: R34 = 1, R33 = 0, R35 Bit 0 = 0) |
| R33 = 0 schreiben | Pumpe zurück auf **AUTO** |
| R34 schreiben | wirkungslos |

Die Wirkung ist nach 4–13 s sichtbar. Die Mischer-Handbits wurden **nicht** geschrieben.

Der Mischer fährt in Impulsen von etwa 4 s. Bit 1/2 in R35 sind deshalb nur Momentaufnahmen und taugen nicht als Mischerstellung.

### Mischer-Regelung

| Reg | FC | Inhalt | Status |
|---|---|---|---|
| R101, R103 | 03 | Stellgröße Mischer, ca. −7 … +7 (plus = AUF, minus = ZU; Betriebsart Aus → −7) | vermutet |
| R102 | 03 | wechselt 0 / 1 / 2 / −1 im Mischertakt | offen |
| R104 | 03 | Taktzähler (~14 s) | vermutet |

### Wochenprogramme

| Bereich | Inhalt | Status |
|---|---|---|
| R700–R741 | Wochenprogramm 1: 7 Tage × 6 Register | vermutet |
| R784–R825 | Wochenprogramm 2, gleich aufgebaut | vermutet |

6 Register × 16 Bit = 96 Bit = 24 h in Viertelstunden. Die ersten 5 Tage (Mo–Fr) waren gleich, die letzten 2 anders. Bitreihenfolge und Polarität sind noch nicht entschlüsselt.

### Einstellparameter (R1000–R1799)

Aufbau: **aktueller Wert = R1000 + x, Minimum = R1400 + x, Maximum = R1600 + x** (an allen fünf Parametern geprüft).

| Reg | FC | Parameter | Skalierung | Grenzen | Status |
|---|---|---|---|---|---|
| R1080 | 03/16 | Steilheit Heizkurve | ×0,01 | 10 … 260 (0,10 … 2,60) | bestätigt |
| R1081 | 03/16 | Parallelverschiebung | ×0,1 K | −150 … 150 | bestätigt |
| R1040 | 03 | S3.1 maximale Kesseltemperatur | 1 °C | 60 … 160 | bestätigt |
| R1041 | 03 | S3.2 Kesseltemperaturerhöhung Mischkreis | 1 K | 0 … 25 | bestätigt |
| R1100 | 03 | minimale Kesseltemperatur | 1 °C | 10 … 90 | bestätigt |
| R1085 | 03 | Wert 50, Grenzen wie Steilheit – zweites Kurvenpaar? | ×0,01? | | vermutet |
| R1086 | 03 | Wert 0, Grenzen wie Parallelverschiebung | ×0,1 K? | | vermutet |

Achtung: Die Parameter sind **unterschiedlich skaliert**.

Wirkung bei rund 4 °C außen und 21 °C Raum-Soll: Steilheit +0,1 ≈ +1,7…1,8 K Vorlauf-Soll, Parallelverschiebung +1,0 K ≈ +1,0 K.

### Menü S2 – Einstellungen des Heizkreises

**Menü S2.n = R(1019 + n)**, Menü S3.n = R(1039 + n). Abgeleitet durch Abgleich von Wert, Minimum (R1400 + x) und Maximum (R1600 + x) mit den Einstellbereichen der Bedienungsanleitung. Alle Grenzen passen exakt.

| Menü | Reg | FC | Parameter (Anleitung) | Skalierung | Grenzen (roh) | Status |
|---|---|---|---|---|---|---|
| S2.1 | R1020 | 03 | Auswirkung der Raumtemperatur | ×0,1 | 0 … 30 | über Grenzen |
| S2.2 | R1021 | 03 | Raumfühlereinfluss T3/T4 (Auto/Ja/Nein) | Auswahl | 0 … 2 | über Grenzen |
| S2.3 | R1022 | 03 | (in der Anleitung nicht beschrieben) | | 0 … 3 | offen |
| S2.4 | R1023 | 03 | Betriebsart der Umwälzpumpe | Auswahl | 0 … 3 | über Grenzen |
| S2.5 | R1024 | 03 | minimale Vorlauftemperatur | 1 °C | 10 … 90 | über Grenzen |
| S2.6 | R1025 | 03 | maximale Vorlauftemperatur | 1 °C | 20 … 150 | über Grenzen |
| S2.7 | R1026 | 03 | Verdrehspiel des Mischventils | 1 s | 0 … 5 | über Grenzen |
| **S2.8** | **R1027** | **03/16** | **P-Konstante des Mischventils** | ×0,1 | 5 … 20 (0,5 … 2,0) | **bestätigt** (Lesen) |
| **S2.9** | **R1028** | **03/16** | **I-Konstante des Mischventils** | ×0,1 | 4 … 25 (0,4 … 2,5) | **bestätigt** (Lesen und Schreiben) |
| **S2.10** | **R1029** | **03/16** | **D-Konstante des Mischventils** | ×0,1 | 4 … 25 (0,4 … 2,5) | **bestätigt** (Lesen) |
| S2.11 | R1030 | 03 | minimale Vorlauftemperatur Kühlung | ×0,1 °C | 100 … 200 | über Grenzen |
| S2.12 | R1031 | 03 | Ausschaltpunktverschiebung | 1 K | −10 … 10 | über Grenzen |
| S2.13 | R1032 | 03 | Differenzbeschränkung Vorlauf/Rücklauf | 1 K | 3 … 30 | über Grenzen |
| S2.14 | R1033 | 03 | konstante Vorlauftemperatur (Nein/Ja) | Auswahl | 0 … 1 | über Grenzen |
| S2.15 | R1034 | 03 | Ausschaltverzögerung Umwälzpumpe | 1 min | 0 … 10 | über Grenzen |
| S2.16 | R1035 | 03 | Auswirkung der Raumtemperatur (Kühlung) | ×0,1 | 0 … 30 | über Grenzen |

**Bestätigung S2.8–S2.10 (Dezember 2026):** Am Regler eingestellte Werte 0,7 / 0,8 / 0,6 wurden genau so gelesen. S2.9 wurde per FC16 von 0,8 auf 0,9 und zurück geschrieben, die Rückmeldung kam nach 30–60 s, die Nachbarregister blieben unverändert. S2.8 und S2.10 wurden nicht einzeln geschrieben.

„Über Grenzen“ heißt: Wert, Minimum und Maximum passen zur Anleitung, am Regler umgestellt wurde der Parameter aber noch nicht.

R1200–R1399 enthält fast nur 1 / 257 (`0x0101`) / 289 (`0x0121`) / 322 (`0x0142`) – vermutlich Konfigurations- oder Zuordnungstabellen. Der übrige Bereich 1000–1799 ist noch nicht zugeordnet. Mit derselben Methode (Grenzen aus der Anleitung gegen R1400 + x / R1600 + x) lassen sich vermutlich auch die Menüs S1 und S4 zuordnen.

### Offen

| Reg | Wert beim Test | Bemerkung |
|---|---|---|
| R3 | 101 | konstant |
| R4 | 221 | konstant |
| R26 | 20728 (`0x50F8`) | konstant |
| R29 | 1 | konstant |
| R400 | 14157 (`0x374D`) | zählt sehr langsam hoch |

## Schreiben

| Funktion | Ergebnis |
|---|---|
| FC06 (Write Single Register) | keine Antwort – **nicht unterstützt** |
| FC16 (Write Multiple Registers) mit 1 Register | Wert wird übernommen |

Mit FC16 hoch und zurück geschrieben und zurückgelesen: R6, R7, R8, R33, R1028, R1080, R1081. Die Rückmeldung im Live-Bereich kommt nach wenigen Sekunden bis etwa 30 s.

### Die FC16-Antwort ist nicht normkonform

```
Anfrage:  :80 10 0008 0001 02 00B9 AC      (R8 = 185)
Antwort:  :80 10 0008 0001 02 65           (ohne \r\n)
```

- Der Regler hängt das **Byte-Count-Feld (`02`) der Anfrage** an seine Antwort an. Laut Norm endet die Antwort nach der Registeranzahl.
- Die LRC (`65`) stimmt, wenn man dieses `02` mitrechnet.
- Das abschließende **`\r\n` fehlt**.

Standard-Bibliotheken (z. B. minimalmodbus) melden deshalb einen Fehler, obwohl der Wert geschrieben wurde. Lösung: einen rohen FC16-Rahmen senden, die Antwort ignorieren und den Erfolg per FC03 **zurücklesen**. So macht es die ESPHome-Firmware in `esphome/`.

### Modbus-ASCII-Rahmen

Aufbau: `:` + Hex-Text von [Slave, FC, Daten …, LRC] + CR LF
LRC = (0x100 − Summe aller Bytes von Slave bis Datenende) & 0xFF

| Rahmen | Inhalt |
|---|---|
| `:8010000800010200B9AC` | FC16, R8 = 185 |
| `:8010002200010200014A` | FC16, R34 = 1 (wirkungslos) |
| `:80030026000156` | FC03, R38 lesen, 1 Register (nur berechnet, nicht mitgeschnitten) |

### Empfehlungen

- Nur Register schreiben, deren Bedeutung bestätigt ist. Nicht beschrieben wurden R34, die Mischer-Handbits, R1040, R1041, R1100, R1085/R1086 und die Wochenprogramme.
- Nur schreiben, wenn sich der Wert ändert – die Werte landen vermutlich im EEPROM des Reglers.
- Bit 12 in R6 nie mitschreiben, nur das Low-Byte vergleichen.
