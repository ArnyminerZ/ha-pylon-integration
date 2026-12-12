#!/usr/bin/env python3
"""Capture raw BMS responses from real hardware into a test fixture directory.

Usage:
    pip install pyserial
    python scripts/capture_fixtures.py /dev/ttyUSB0 my_setup_name
    python scripts/capture_fixtures.py /dev/ttyUSB0 my_setup_name --redact-barcodes

Stop Home Assistant (or disable the integration) first: only one program can
use the serial port at a time. Files are written to
tests/fixtures/<name>/ exactly as received (CR/LF preserved).
"""
import argparse
import re
import sys
import time
from pathlib import Path

import serial

FIXTURES = Path(__file__).resolve().parent.parent / "tests" / "fixtures"


def run(ser, command: str, wait: float = 1.0) -> str:
    ser.reset_input_buffer()
    ser.write(command.encode("ascii") + b"\n")
    time.sleep(wait)
    return ser.read_all().decode("ascii", errors="ignore")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("port")
    ap.add_argument("name", help="fixture directory name, e.g. 3_modules_us3000")
    ap.add_argument("--baud", type=int, default=115200)
    ap.add_argument("--redact-barcodes", action="store_true", help="mask serial numbers (Barcode lines)")
    args = ap.parse_args()

    out = FIXTURES / args.name
    out.mkdir(parents=True, exist_ok=True)

    with serial.Serial(args.port, args.baud, timeout=2) as ser:
        ser.write(b"\n")
        time.sleep(0.2)
        ser.read_all()

        captured = {"pwr": run(ser, "pwr")}
        ids = sorted({int(m) for m in re.findall(r"^(\d+)\s+\d+\s", captured["pwr"], re.M)})
        print(f"modules found in pwr: {ids}")
        for cmd in ("stat", "time", "soh", "help"):
            captured[cmd] = run(ser, cmd)
        for i in ids:
            captured[f"info_{i}"] = run(ser, f"info {i}")
            captured[f"bat_{i}"] = run(ser, f"bat {i}")

    for name, text in captured.items():
        if args.redact_barcodes:
            text = re.sub(r"(Barcode\s*:\s*)\S+", r"\1REDACTED0000000000", text)
        (out / f"{name}.txt").write_bytes(text.encode("ascii"))
        print(f"wrote {out / (name + '.txt')} ({len(text)} bytes)")
    print("Now run: python -m pytest tests --update-snapshots, review expected.json, and open a PR.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
