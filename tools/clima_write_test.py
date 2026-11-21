#!/usr/bin/env python3
"""
CLIMA 20 PLUS+ - kontrollierter Schreibtest (NUR R8 = Nacht-Soll, 18,0 -> 18,5 -> zurück auf den Originalwert)

Hintergrund: Der Regler antwortet auf FC06 (ein Register schreiben) nicht (ESP-Log: "Timeout: func=06 reg=8").
Verwandte OEG/Seltron-Regler (Projekt ced2git/oeg_kmsd) werden mit FC16 (Register-Block schreiben) beschrieben,
dort als Block von 18 Registern ab R6, in dem nur ein Wert geändert wird.

Stufe A: FC16 mit EINEM Register (nur R8).
Stufe B: nur wenn A ohne Wirkung bleibt UND du zusätzlich "JA BLOCK" bestätigst:
         R6 ... R23 einzeln lesen, nur R8 ändern, alle 18 Register mit FC16 zurückschreiben.
         Die anderen 17 Register werden mit ihren gerade gelesenen Werten geschrieben (also unverändert).

Sicherungen
- Es wird ausschließlich der Wert von Register 8 geändert, nur im Bereich 10,0 bis 23,0 °C.
- Vorher werden R6, R7, R8 und R46 gelesen und angezeigt. Der Test läuft nur in der Betriebsart Tag
  (dann ist R8 wirkungslos) und nur, wenn der gelesene R8-Wert im erlaubten Bereich liegt.
- Du musst "JA" eintippen (Stufe B: "JA BLOCK"), sonst passiert nichts.
- Am Ende wird R8 auf den Ausgangswert zurückgesetzt und zurückgelesen.
- Der ESP muss vom Micro-USB des Reglers abgezogen sein, solange das Script läuft.

Voraussetzung:  pip install minimalmodbus
Aufruf:         python clima_write_test.py --port COM5
"""

import argparse
import sys
import time

import minimalmodbus
import serial

REG = 8                   # Nacht-Soll, x0,1 °C
TEST_VALUE = 185          # 18,5 °C
LIMITS = (100, 230)       # 10,0 ... 23,0 °C
MODE_DAY = 1
BLOCK_START = 6
BLOCK_LEN = 18            # R6 ... R23


def make_instrument(port, slave, timeout):
    inst = minimalmodbus.Instrument(port, slave, mode=minimalmodbus.MODE_ASCII)
    inst.serial.baudrate = 9600
    inst.serial.bytesize = 8
    inst.serial.parity = serial.PARITY_NONE
    inst.serial.stopbits = 1
    inst.serial.timeout = timeout
    inst.clear_buffers_before_each_transaction = True
    return inst


def read_reg(inst, reg, tries=3):
    for _ in range(tries):
        try:
            return inst.read_registers(reg, 1, functioncode=3)[0]
        except (minimalmodbus.ModbusException, OSError, ValueError):
            time.sleep(0.3)
    return None


def read_block(inst):
    """R6 ... R23 einzeln lesen (Einzel-Lesen ist die bewährte Variante). None bei jedem Fehler."""
    vals = []
    for r in range(BLOCK_START, BLOCK_START + BLOCK_LEN):
        v = read_reg(inst, r)
        if v is None:
            return None
        vals.append(v)
    return vals


def _call(fn):
    try:
        fn()
        return "ok", "Regler hat den Schreibbefehl bestätigt"
    except minimalmodbus.NoResponseError:
        return "still", "KEINE Antwort (Timeout)"
    except minimalmodbus.ModbusException as e:
        return "fehler", f"{type(e).__name__}: {e}"
    except (OSError, ValueError) as e:
        return "fehler", f"{type(e).__name__}: {e}"


def write_single(inst, value):
    """Stufe A: FC16 mit einem Register (nur R8)."""
    if not (LIMITS[0] <= value <= LIMITS[1]):
        raise SystemExit("Sicherung: R8 nur mit 100...230 erlaubt.")
    return _call(lambda: inst.write_register(REG, value, 0, functioncode=16))


def write_block(inst, base, value):
    """Stufe B: FC16 mit 18 Registern ab R6; gegenüber 'base' ändert sich nur R8."""
    if not (LIMITS[0] <= value <= LIMITS[1]):
        raise SystemExit("Sicherung: R8 nur mit 100...230 erlaubt.")
    new = list(base)
    new[REG - BLOCK_START] = value
    changed = [BLOCK_START + i for i, (a, b) in enumerate(zip(base, new)) if a != b]
    if changed not in ([REG], []) or len(new) != BLOCK_LEN:
        raise SystemExit(f"Sicherung: Block würde mehr als R8 ändern ({changed}). Abbruch.")
    return _call(lambda: inst.write_registers(BLOCK_START, new))


def show(label, v):
    print(f"  {label:<22} {'--' if v is None else v}")


def main():
    ap = argparse.ArgumentParser(description="CLIMA Schreibtest (nur R8)")
    ap.add_argument("--port", required=True, help="z. B. COM5")
    ap.add_argument("--slave", type=int, default=128)
    ap.add_argument("--timeout", type=float, default=1.0)
    args = ap.parse_args()

    inst = make_instrument(args.port, args.slave, args.timeout)

    print("Ausgangszustand lesen ...")
    r6, r7, r8, r46 = (read_reg(inst, r) for r in (6, 7, 8, 46))
    show("R6 Betriebsart", r6)
    show("R7 Tag-Soll", r7)
    show("R8 Nacht-Soll", r8)
    show("R46 Raum-Soll aktiv", r46)
    if None in (r6, r7, r8, r46):
        sys.exit("Regler antwortet nicht vollständig. Abbruch, es wurde nichts geschrieben.")
    if (r6 & 0xFF) != MODE_DAY:
        sys.exit("Betriebsart ist nicht Tag. Test nur in der Betriebsart Tag. Abbruch, es wurde nichts geschrieben.")
    original = r8
    if not (LIMITS[0] <= original <= LIMITS[1]):
        sys.exit(f"R8 = {original} liegt ausserhalb 100...230. Abbruch, es wurde nichts geschrieben.")

    print(f"\nStufe A: R8 von {original} auf {TEST_VALUE} setzen, mit FC16 und nur diesem einen Register.")
    print(f"Danach sofort zurück auf {original}.")
    if input('Zum Fortfahren "JA" eintippen: ').strip() != "JA":
        sys.exit("Abgebrochen, es wurde nichts geschrieben.")

    method = None   # "single" oder "block"
    status, text = write_single(inst, TEST_VALUE)
    print(f"\nStufe A (FC16, 1 Register): {text}")
    time.sleep(1.5)
    now = read_reg(inst, REG)
    print(f"  R8 beim Zurücklesen: {now}")
    if now == TEST_VALUE:
        print("  -> Stufe A funktioniert: Wert wurde übernommen.")
        method = "single"
    else:
        if status == "ok":
            print("  -> Regler bestätigt, aber der Wert hat sich nicht geändert.")
        base = read_block(inst)
        if base is None:
            print("\nStufe B nicht möglich: R6 ... R23 sind nicht vollständig lesbar.")
        else:
            print(f"\nStufe B: Block R{BLOCK_START} ... R{BLOCK_START + BLOCK_LEN - 1} (aktuelle Werte, die zurückgeschrieben würden):")
            for i, v in enumerate(base):
                reg = BLOCK_START + i
                new = TEST_VALUE if reg == REG else v
                mark = f"   <-- {v} wird zu {new}" if reg == REG else ""
                print(f"  R{reg:<3d} {v:>6d}{mark}")
            if input('\nStufe B mit diesem Block ausführen? Dann "JA BLOCK" eintippen: ').strip() == "JA BLOCK":
                # Block direkt vor dem Schreiben frisch lesen, damit nichts Veraltetes zurückgeschrieben wird
                fresh = read_block(inst)
                if fresh is None or fresh != base:
                    print("  Werte haben sich zwischenzeitlich geändert oder sind nicht lesbar. Stufe B abgebrochen.")
                else:
                    status, text = write_block(inst, fresh, TEST_VALUE)
                    print(f"\nStufe B (FC16, 18 Register): {text}")
                    time.sleep(1.5)
                    now = read_reg(inst, REG)
                    print(f"  R8 beim Zurücklesen: {now}")
                    if now == TEST_VALUE:
                        print("  -> Stufe B funktioniert: Wert wurde übernommen.")
                        method = "block"
                    elif status == "ok":
                        print("  -> Regler bestätigt, aber der Wert hat sich nicht geändert.")
            else:
                print("  Stufe B nicht ausgeführt.")

    print("\nZurücksetzen ...")
    for _ in range(3):
        if read_reg(inst, REG) == original:
            break
        if method == "block":
            fresh = read_block(inst)
            if fresh is None:
                print("  Block nicht lesbar, Zurücksetzen nicht möglich.")
                break
            status, text = write_block(inst, fresh, original)
            print(f"  FC16 Block, R8 auf {original}: {text}")
        else:
            status, text = write_single(inst, original)
            print(f"  FC16 einzeln, R8 auf {original}: {text}")
        time.sleep(1.5)
    final = read_reg(inst, REG)
    print(f"\nR8 am Ende: {final} (Original: {original})")
    if final != original:
        print("ACHTUNG: R8 steht nicht auf dem Originalwert! Bitte am Regler die Nachttemperatur "
              f"von Hand auf {original / 10:.1f} °C stellen und mir das Ergebnis schicken.")
    if method == "single":
        print("\nErgebnis: Schreiben funktioniert mit FC16 und einem einzelnen Register.")
    elif method == "block":
        print("\nErgebnis: Schreiben funktioniert nur mit dem FC16-Block (18 Register ab R6).")
    else:
        print("\nErgebnis: Der Wert wurde weder mit Stufe A noch mit Stufe B übernommen.")


if __name__ == "__main__":
    try:
        main()
    except serial.SerialException as e:
        sys.exit(f"Serieller Port nicht nutzbar: {e}\n"
                 "Ist der ESP noch am USB des Reglers oder ein anderes Programm mit dem Port verbunden?")
