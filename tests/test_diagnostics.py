"""Diagnostics must never leak serial numbers and must flag what was not understood."""
import json
from pathlib import Path

import pytest

from test_parser import _load, PylontechBattery  # noqa: F401  (loads structs/parser)

helpers = _load("diagnostics_helpers")

FIXTURES = Path(__file__).parent / "fixtures"
SETUPS = sorted(p for p in FIXTURES.iterdir() if p.is_dir())


def _log(setup: Path) -> dict:
    log = {}
    for f in sorted(setup.glob("*.txt")):
        log[f.stem] = {"command": f.stem.replace("_", " "), "raw": f.read_text(errors="ignore"), "at": "x"}
    return log


@pytest.mark.parametrize("setup", SETUPS, ids=lambda p: p.name)
def test_no_serial_numbers_in_report(setup):
    log = _log(setup)
    # Barcodes found in the fixture's own info captures
    secrets = []
    for rec in log.values():
        for line in rec["raw"].splitlines():
            if line.strip().startswith("Barcode") and ":" in line:
                value = line.split(":", 1)[1].strip()
                if value:
                    secrets.append(value)
    report = json.dumps(helpers.build_command_report(log, secrets))
    for s in secrets:
        assert s not in report
    assert "Barcode" not in report or helpers.REDACTED in report


def test_known_barcode_is_removed_everywhere():
    text = "Foo: ABC123XYZ\r\nother ABC123XYZ"
    assert "ABC123XYZ" not in helpers.redact_text(text, ["ABC123XYZ"])


def test_port_redaction():
    assert helpers.redact_port("/dev/ttyUSB0") == "/dev/ttyUSB0"
    assert helpers.redact_port("/dev/serial/by-id/usb-Prolific_1234567") == helpers.REDACTED
    assert helpers.redact_port("socket://192.168.1.5:23") == "socket://" + helpers.REDACTED


def test_unparsed_pwr_row_is_reported():
    raw = (
        "pwr\n\r@\r\nPower Volt   Curr   Tempr  Tlow   Thigh  Vlow   Vhigh  Base.St  Volt.St  Curr.St  Temp.St  Coulomb  Time\r\n"
        "1     50099  -696   16000  14000  14000  3338   3341   Dischg   Normal   Normal   Normal   99%      2026-12-12 12:27:21\r\n"
        "2     50101  -324   17000  14000  15000  3339   3341   Weird    Normal   Normal   Normal   ??       2026-12-12 12:27:20\r\n"
        "3     -      -      -      -      -      -      -      Absent   -        -        -        -        -\r\n"
    )
    a = helpers.analyze_pwr(raw)
    assert a["parsed_module_ids"] == [1]
    assert a["absent_module_ids"] == [3]
    assert len(a["unparsed_rows"]) == 1 and a["unparsed_rows"][0].startswith("2 ")
    assert a["has_header"]


def test_info_analysis_lists_unknown_keys_and_missing_fields():
    raw = "Device address : 1\r\nDevice name : US3000C\r\nNew Field : 5\r\n"
    a = helpers.analyze_info(raw)
    assert "New Field" in a["keys_seen"]
    assert "model" in a["fields_parsed"] and "barcode" in a["fields_missing"]
    assert a["completed"] is False


def test_modules_do_not_include_barcode():
    b = PylontechBattery(1, 0, 0, 0, 0, "", 0, "", 0)
    b.barcode = "SECRET1"
    b.spec = "48V/50AH"
    out = helpers.describe_modules([b])[0]
    assert "SECRET1" not in json.dumps(out)
    assert out["barcode_present"] is True and out["nominal_energy_kwh"] == 2.4
