# Environ CLIMA 20 PLUS+ (Seltron AHD20) – Modbus ASCII über USB

Auslesen und Einstellen des Heizkreis- und Mischerreglers **Environ CLIMA 20 PLUS+** (Hersteller Environ, baugleich **Seltron AHD20**) über seine Micro-USB-Buchse – mit einem PC oder mit einem ESP32-S3 und ESPHome/Home Assistant.

Der Hersteller dokumentiert die Schnittstelle nicht. Alles hier wurde durch Register-Scans und gezieltes Umstellen am Regler herausgefunden.

## Inhalt

| Pfad | Inhalt |
|---|---|
| [`docs/Registerliste.md`](docs/Registerliste.md) | Registerkarte: Messwerte, Sollwerte, Bitfelder, Einstellparameter, Schreiben |
| [`esphome/clima-esp-s3.yaml`](esphome/clima-esp-s3.yaml) | ESPHome-Firmware für einen ESP32-S3 als USB-Host, mit Home-Assistant-Entitäten und Schreibfunktion |
| [`tools/clima_scan.py`](tools/clima_scan.py) | Register-Scanner für den PC (nur lesen) |
| [`tools/clima_write_test.py`](tools/clima_write_test.py) | kontrollierter Schreibtest für den PC (nur R8, mit Bestätigung) |

## Das Wichtigste in Kürze

- Micro-USB am Regler = **STM32 Virtual ComPort** (VID 0483 / PID 5740)
- **Modbus ASCII**, 9600 Baud 8N1, Slave-ID **128**
- Lesen mit **FC03**, Schreiben **nur mit FC16** (ein Register) – FC06 wird nicht beantwortet
- Die FC16-Antwort ist nicht normkonform (Byte-Count angehängt, kein CR/LF) → Antwort ignorieren, Erfolg per Zurücklesen prüfen
- Live-Werte in R0–R135, Einstellparameter (Steilheit, Parallelverschiebung, Kesselgrenzen, Menü S2) in R1000–R1799 – Menü S2.n liegt in R(1019 + n)
- Der USB-Port verträgt nur **einen** Host gleichzeitig (PC **oder** ESP)

Details: [`docs/Registerliste.md`](docs/Registerliste.md)

## PC-Werkzeuge

Voraussetzung: Python 3 und

```bash
pip install minimalmodbus pyserial
```

Regler per USB anschließen. Er meldet sich als „Serielles USB-Gerät“ mit eigenem COM-Port.

```bash
# Register 0-135 lesen, alle 3 s wiederholen, nur Änderungen anzeigen
python tools/clima_scan.py --port COM5

# einmal auslesen und als CSV speichern
python tools/clima_scan.py --port COM5 --ranges 0-135,1000-1799 --once --csv dump.csv

# zappelnde Messwerte ausblenden, Änderungen zusätzlich protokollieren
python tools/clima_scan.py --port COM5 --ignore 0,38,39,40,104 --log aenderungen.txt
```

So wurden die Register gefunden: Überwachung starten, am Regler **eine** Einstellung ändern, Änderung notieren, wieder zurückstellen.

`clima_write_test.py` schreibt den Nacht-Sollwert R8 testweise von 18,0 auf 18,5 °C und sofort zurück. Es läuft nur in der Betriebsart Tag und fragt vorher nach `JA`.

## ESPHome-Firmware

Getestet mit einem ESP32-S3-DevKitC-1 (N16R8), Regler am nativen USB-Port des S3, Logger auf UART0. Benötigt ESPHome 2026.10 oder neuer und die externe Komponente [automjordan/esphome-modbus-ascii](https://github.com/automjordan/esphome-modbus-ascii).

Sie liefert unter anderem:

- Vorlauf Ist/Soll, Heizquelle Ist/Soll, Außentemperatur (auch gedämpft), Raum-Soll
- Betriebsart, Reglerzeit und ihre Abweichung zur HA-Zeit, Pumpe, Mischer, Handbetrieb
- Steilheit, Parallelverschiebung, Kesselgrenzen, P-/I-/D-Konstante des Mischventils (S2.8–S2.10)
- **Schreiben** von Betriebsart, Tag-/Nacht-Soll, Steilheit, Parallelverschiebung, Mischer-P/I/D und „Pumpe Hand AUS“ – mit Whitelist und Wertegrenzen, Schreibsperre, „nur bei Änderung schreiben“ und automatischer Rückkehr der Pumpe in die Automatik nach 10 min
- Status-LED (WS2812) für Tag / Nacht / Aus / Störung

Vor dem Kompilieren eine `secrets.yaml` mit `wifi_ssid` und `wifi_password` anlegen (Vorlage: [`esphome/secrets.example.yaml`](esphome/secrets.example.yaml)). Empfehlenswert ist außerdem ein API-Schlüssel (`api: encryption: key: …`) und ein OTA-Passwort, die in der Vorlage-Firmware nicht gesetzt sind.

## Sicherheit

- **Auf eigene Gefahr.** Das hier ist kein Herstellerwerkzeug. Falsche Werte können die Heizung abschalten oder überhitzen.
- Nur Register schreiben, deren Bedeutung bestätigt ist (siehe Registerliste). „Betriebsart Aus“ schaltet den Heizkreis ab.
- Sicherheitstemperaturbegrenzer, Übertemperaturschutz und Pumpenlogik des Kessels müssen **immer** unabhängig von ESP und Home Assistant funktionieren. Eine eigene Regelung darf nie der einzige Schutz sein.
- Nicht zyklisch schreiben – die Werte landen vermutlich im EEPROM des Reglers.

## Lizenz

[MIT](LICENSE)
