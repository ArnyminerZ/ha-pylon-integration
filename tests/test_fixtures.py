"""Snapshot tests: parse every raw capture in tests/fixtures/<setup>/ and compare
with that setup's expected.json.

Fixture layout (produced by scripts/capture_fixtures.py):
    pwr.txt, stat.txt, time.txt, info_<n>.txt, bat_<n>.txt
Any file may be missing; only the parsers with an input are checked.
After an intentional parser change run `pytest --update-snapshots` and review
the diff of expected.json.
"""
import json
import re
from dataclasses import asdict
from pathlib import Path

import pytest

from test_parser import PylontechBattery, PylontechParser, PylontechSystem

FIXTURES = Path(__file__).parent / "fixtures"
SETUPS = sorted(p for p in FIXTURES.iterdir() if p.is_dir())


def _read(d: Path, name: str):
    f = d / f"{name}.txt"
    return f.read_text(encoding="ascii", errors="ignore") if f.exists() else None


def build_snapshot(d: Path) -> dict:
    snap: dict = {}
    pwr = _read(d, "pwr")
    system = PylontechParser.parse_pwr(pwr) if pwr else PylontechSystem(0, 0, 0, 0, 0, 0, 0)
    if pwr:
        snap["modules"] = {
            str(b.sys_id): {k: v for k, v in asdict(b).items() if k not in ("raw", "cell_voltages")} | {"cell_voltage_diff": b.cell_voltage_diff}
            for b in system.batteries
        }
    stat = _read(d, "stat")
    if stat:
        PylontechParser.parse_stat(stat, system)
        snap["cycles"] = system.cycles
    t = _read(d, "time")
    if t:
        PylontechParser.parse_time(t, system)
        snap["bms_time"] = system.bms_time
    if pwr:
        snap["system"] = {
            k: getattr(system, k)
            for k in ("voltage", "current", "soc", "power", "cell_voltage_min", "cell_voltage_max",
                      "cell_temp_min", "cell_temp_max")
        }
    for f in sorted(d.glob("info_*.txt")):
        n = int(re.search(r"info_(\d+)", f.name).group(1))
        mod = PylontechParser.parse_info(f.read_text(errors="ignore"), PylontechBattery(n, 0, 0, 0, 0, "", 0, "", 0))
        snap.setdefault("info", {})[str(n)] = {
            k: getattr(mod, k)
            for k in ("manufacturer", "model", "barcode", "fw_version", "hw_version", "spec",
                      "cell_count", "max_charge_current", "max_discharge_current",
                      "nominal_capacity_ah", "nominal_energy_kwh")
        }
    for f in sorted(d.glob("bat_*.txt")):
        n = int(re.search(r"bat_(\d+)", f.name).group(1))
        snap.setdefault("remaining_capacity", {})[str(n)] = PylontechParser.parse_bat(f.read_text(errors="ignore"))
        snap.setdefault("cell_voltages", {})[str(n)] = PylontechParser.parse_bat_cells(f.read_text(errors="ignore"))
    return snap


@pytest.mark.parametrize("setup", SETUPS, ids=lambda p: p.name)
def test_fixture_snapshot(setup, request):
    actual = build_snapshot(setup)
    expected_file = setup / "expected.json"
    if request.config.getoption("--update-snapshots"):
        expected_file.write_text(json.dumps(actual, indent=2, sort_keys=True) + "\n")
        return
    assert expected_file.exists(), f"{expected_file} missing; run pytest --update-snapshots and review it"
    assert actual == json.loads(expected_file.read_text())


def test_fixtures_present():
    assert SETUPS, "no fixtures found in tests/fixtures"
