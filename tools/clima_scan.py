#!/usr/bin/env python3
"""
CLIMA 20 PLUS+ - Register-Scanner (NUR LESEN, Function Code 03)

Zweck: Herausfinden, welche Register sich ändern, wenn du am Regler etwas umstellst
(Tag/Nacht, Pumpe, Mischer, Parallelverschiebung ...).

WICHTIG
- Das Script schreibt nie etwas in den Regler (es nutzt ausschließlich FC03).
- Der USB-Anschluss des Reglers kann nur von EINEM Host genutzt werden.
  ESP32 also vom Micro-USB abziehen, solange dieses Script am PC läuft - danach wieder zurück.
- Das Script und der ESP dürfen nicht gleichzeitig am Regler hängen.

Voraussetzung:  pip install minimalmodbus

Beispiele
  python clima_scan.py --port COM5
      -> Register 0-135 lesen, alle 3 s wiederholen, nur Änderungen anzeigen
  python clima_scan.py --port COM5 --ranges 0-135,1000-1100 --once --csv dump.csv
      -> einmal auslesen und in eine CSV speichern
  python clima_scan.py --port COM5 --ignore 38,39,40,57 --log aenderungen.txt
      -> dauernd zappelnde Messwerte ausblenden, Änderungen zusätzlich in Datei schreiben
"""

import argparse
import csv
import datetime
import sys
import time

import minimalmodbus
import serial


def parse_ranges(text):
    regs = []
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            regs.extend(range(int(a), int(b) + 1))
        else:
            regs.append(int(part))
    return sorted(set(regs))


def make_instrument(port, slave, timeout):
    inst = minimalmodbus.Instrument(port, slave, mode=minimalmodbus.MODE_ASCII)
    inst.serial.baudrate = 9600
    inst.serial.bytesize = 8
    inst.serial.parity = serial.PARITY_NONE
    inst.serial.stopbits = 1
    inst.serial.timeout = timeout
    inst.clear_buffers_before_each_transaction = True
    return inst


RETRIES = 1  # Wiederholungen pro Register (wird in main() aus --retries gesetzt)


def read_single(inst, reg, retries=None):
    """Ein Register lesen. None = Register existiert nicht oder keine Antwort."""
    if retries is None:
        retries = RETRIES
    for _ in range(retries + 1):
        try:
            return inst.read_registers(reg, 1, functioncode=3)[0]
        except (minimalmodbus.NoResponseError, minimalmodbus.InvalidResponseError):
            time.sleep(0.1)  # Timeout / Störung: nochmal versuchen
        except minimalmodbus.ModbusException:
            return None  # Gerät meldet eine Fehlerantwort (z. B. Adresse ungültig)
        except (OSError, ValueError):
            time.sleep(0.1)
    return None


def block_ok(inst, start, n):
    """Prüft, ob Block-Lesen dasselbe liefert wie Einzel-Lesen (manche Geräte liefern dabei Unsinn)."""
    for _ in range(3):
        try:
            a = inst.read_registers(start, n, functioncode=3)
        except (minimalmodbus.ModbusException, OSError, ValueError):
            return False
        b = [read_single(inst, start + k) for k in range(n)]
        if a == b:
            return True
    return False


def read_all(inst, regs, block):
    values = {}
    i = 0
    while i < len(regs):
        start = regs[i]
        n = 1
        while n < block and i + n < len(regs) and regs[i + n] == start + n:
            n += 1
        if n == 1:
            values[start] = read_single(inst, start)
        else:
            try:
                data = inst.read_registers(start, n, functioncode=3)
                for k, v in enumerate(data):
                    values[start + k] = v
            except (minimalmodbus.ModbusException, OSError, ValueError):
                for k in range(n):  # Block gescheitert: einzeln nachlesen
                    values[start + k] = read_single(inst, start + k)
        i += n
    return values


def s16(v):
    return v - 65536 if v >= 32768 else v


def describe(v):
    if v is None:
        return "--"
    s = s16(v)
    return f"{v:5d}  (int16 {s:6d} | x0,1 = {s / 10:8.1f} | x0,01 = {s / 100:8.2f})"


def main():
    ap = argparse.ArgumentParser(description="CLIMA Modbus-ASCII Register-Scanner (nur lesen)")
    ap.add_argument("--port", required=True, help="z. B. COM5 oder /dev/ttyACM0")
    ap.add_argument("--slave", type=int, default=128, help="Slave-ID (Standard 128)")
    ap.add_argument("--ranges", default="0-135", help="z. B. 0-135,1000-1100")
    ap.add_argument("--interval", type=float, default=3.0, help="Pause zwischen zwei Durchläufen in s")
    ap.add_argument("--block", type=int, default=1, help="Register pro Anfrage (1 = sicher)")
    ap.add_argument("--timeout", type=float, default=0.5, help="Antwort-Timeout in s")
    ap.add_argument("--retries", type=int, default=1, help="Wiederholungen pro Register bei fehlender Antwort")
    ap.add_argument("--once", action="store_true", help="nur einmal auslesen und beenden")
    ap.add_argument("--csv", help="Ergebnis des ersten Durchlaufs als CSV speichern")
    ap.add_argument("--log", help="Änderungen zusätzlich an diese Textdatei anhängen")
    ap.add_argument("--ignore", default="", help="Register, deren Änderungen nicht gemeldet werden, z. B. 38,39,40")
    args = ap.parse_args()

    global RETRIES
    RETRIES = max(0, args.retries)
    regs = parse_ranges(args.ranges)
    ignore = set(parse_ranges(args.ignore)) if args.ignore else set()
    inst = make_instrument(args.port, args.slave, args.timeout)

    block = max(1, args.block)
    if block > 1:
        n = min(block, 4)
        if block_ok(inst, regs[0], n):
            print(f"Block-Lesen ({block}) liefert dieselben Werte wie Einzel-Lesen - wird verwendet.")
        else:
            print("Block-Lesen liefert andere Werte als Einzel-Lesen - wechsle auf 1 Register pro Anfrage.")
            block = 1

    print(f"Lese {len(regs)} Register von Slave {args.slave} ...")
    t0 = time.time()
    last = read_all(inst, regs, block)
    print(f"Erster Durchlauf: {time.time() - t0:.1f} s")

    readable = {r: v for r, v in last.items() if v is not None}
    print(f"\nLesbar: {len(readable)} von {len(regs)} Registern. Nicht lesbar: {len(regs) - len(readable)}\n")
    for r in sorted(readable):
        print(f"R{r:<5d} {describe(readable[r])}")

    if args.csv:
        with open(args.csv, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(["register", "raw", "int16"])
            for r in sorted(readable):
                w.writerow([r, readable[r], s16(readable[r])])
        print(f"\nCSV gespeichert: {args.csv}")

    if args.once:
        return

    # Fehlende Register kosten bei jedem Durchlauf Timeout-Zeit -> ab jetzt nur noch die lesbaren beobachten
    regs = sorted(readable)
    last = {r: readable[r] for r in regs}
    print(f"\nÜberwache ab jetzt nur die {len(regs)} lesbaren Register (Strg+C beendet).")
    print("Jetzt am Regler etwas umstellen und die Uhrzeit der Änderung notieren ...\n")
    fails = {r: 0 for r in regs}  # Lesefehler in Folge pro Register
    try:
        while True:
            time.sleep(args.interval)
            cur = read_all(inst, regs, block)
            now = datetime.datetime.now().strftime("%H:%M:%S")
            for r in regs:
                # Einzelne Aussetzer nicht als Änderung melden: alten Wert behalten,
                # erst nach 3 Fehlschlägen in Folge "--" anzeigen
                if cur.get(r) is None:
                    fails[r] += 1
                    if fails[r] < 3:
                        cur[r] = last.get(r)
                else:
                    fails[r] = 0
                if r in ignore:
                    continue
                old, new = last.get(r), cur.get(r)
                if old != new:
                    line = f"{now}  R{r:<5d} {describe(old)}  ->  {describe(new)}"
                    print(line)
                    if args.log:
                        with open(args.log, "a", encoding="utf-8") as f:
                            f.write(line + "\n")
            last = cur
    except KeyboardInterrupt:
        print("\nBeendet.")


if __name__ == "__main__":
    try:
        main()
    except serial.SerialException as e:
        sys.exit(f"Serieller Port nicht nutzbar: {e}\n"
                 "Ist der ESP noch am USB des Reglers oder ein anderes Programm mit dem Port verbunden?")
