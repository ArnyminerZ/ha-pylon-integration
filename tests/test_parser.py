"""Tests for PylontechParser.parse_pwr."""
import importlib.util
import sys
import types
from pathlib import Path

PKG = Path(__file__).resolve().parent.parent / "custom_components" / "pylontech_serial"


def _load(name):
    pkg = sys.modules.setdefault("pylontech_serial", types.ModuleType("pylontech_serial"))
    pkg.__path__ = [str(PKG)]
    spec = importlib.util.spec_from_file_location(f"pylontech_serial.{name}", PKG / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[f"pylontech_serial.{name}"] = mod
    spec.loader.exec_module(mod)
    return mod


PylontechBattery = _load("structs").PylontechBattery
PylontechParser = _load("parser").PylontechParser
PylontechSystem = sys.modules["pylontech_serial.structs"].PylontechSystem

OLD = (
    "Power Volt   Curr   Tempr  Tlow   Thigh  Vlow   Vhigh  Base.St  Volt.St  Curr.St  Temp.St  Coulomb  Time                 B.V.St   B.T.St\n"
    "1     50691  3806   17000  13000  14000  3378   3381   Charge   Normal   Normal   Normal   89%      2025-12-21 20:53:06  Normal   Normal\n"
    "2     50673  4087   16000  13000  14000  3377   3380   Charge   Normal   Normal   Normal   87%      2025-12-21 20:53:04  Normal   Normal\n"
    "3     -      -      -      -      -      -      -      Absent   -        -        -        -        -                    -        -\n"
)

# Newer firmware: four extra *.Id columns before Base.St (synthetic, per issue #9)
NEW = (
    "1     50691  3806   17000  13000  14000  3378   3381   1  2  3  4  Charge   Normal   Normal   Normal   89%      2025-12-21 20:53:06  Normal   Normal\n"
    "2     50673  4087   16000  13000  14000  3377   3380   1  2  3  4  Discharge   Normal   Normal   Normal   87%      2025-12-21 20:53:04  Normal   Normal\n"
)


def test_old_layout():
    s = PylontechParser.parse_pwr(OLD)
    assert [(b.sys_id, b.status, b.soc) for b in s.batteries] == [(1, "Charge", 89), (2, "Charge", 87)]


def test_new_layout():
    s = PylontechParser.parse_pwr(NEW)
    assert [(b.sys_id, b.status, b.soc) for b in s.batteries] == [(1, "Charge", 89), (2, "Discharge", 87)]


def test_missing_percent_skipped():
    line = "1     50691  3806   17000  13000  14000  3378   3381   Charge   Normal   Normal   Normal   x  y  z\n"
    assert PylontechParser.parse_pwr(line).batteries == []


def test_cell_voltage_min_max():
    for raw in (OLD, NEW):
        s = PylontechParser.parse_pwr(raw)
        assert [(b.cell_voltage_min, b.cell_voltage_max) for b in s.batteries] == [(3.378, 3.381), (3.377, 3.38)]
        assert (s.cell_voltage_min, s.cell_voltage_max) == (3.377, 3.381)


def test_temp_and_states():
    for raw in (OLD, NEW):
        s = PylontechParser.parse_pwr(raw)
        b = s.batteries[0]
        assert (b.cell_temp_min, b.cell_temp_max) == (13.0, 14.0)
        assert (b.voltage_state, b.current_state, b.temp_state) == ("Normal", "Normal", "Normal")
        assert (s.cell_temp_min, s.cell_temp_max) == (13.0, 14.0)


def test_parse_info_current_limits():
    from_info = (
        "Max Dischg Curr     : -100000mA\n"
        "Max Charge Curr     : 102000mA\n"
    )
    s = PylontechBattery(2, 0, 0, 0, 0, "", 0, "", 0)
    PylontechParser.parse_info(from_info, s)
    assert (s.max_charge_current, s.max_discharge_current) == (102.0, 100.0)


def test_parse_bat_remaining_capacity():
    raw = "bat 1\r\n0   3379  4076  14000  Charge  Normal  Normal  Normal   89%   42586 mAH\r\n"
    assert PylontechParser.parse_bat(raw) == 42.586
    assert PylontechParser.parse_bat("nothing") is None


def test_parse_info_module_identity():
    raw = (
        "info 2\n\r@\r\n\rDevice address      : 2\r\n\rDevice name         : US2KBPL\r\n"
        "\rBoard version       : PHANTOMSAV10R03\r\n\rMain Soft version   : B66.6\r\n"
        "\rBarcode             : PPTBH02400710243\r\n\r\r\n\rSpecification       : 48V/50AH\r\n"
        "\rCell Number         : 15\r\n"
    )
    b = PylontechParser.parse_info(raw, PylontechBattery(2, 0, 0, 0, 0, "", 0, "", 0))
    assert (b.model, b.barcode, b.fw_version, b.hw_version) == ("US2KBPL", "PPTBH02400710243", "B66.6", "PHANTOMSAV10R03")
    assert (b.spec, b.cell_count) == ("48V/50AH", 15)


def test_nominal_capacity_from_spec():
    b = PylontechBattery(1, 0, 0, 0, 0, "", 0, "", 0)
    assert (b.nominal_capacity_ah, b.nominal_energy_kwh) == (None, None)
    b.spec = "48V/50AH"
    assert (b.nominal_capacity_ah, b.nominal_energy_kwh) == (50.0, 2.4)
    b.spec = "48V / 100Ah"
    assert (b.nominal_capacity_ah, b.nominal_energy_kwh) == (100.0, 4.8)
    b.spec = "garbage"
    assert b.nominal_capacity_ah is None


def test_parse_bat_cells():
    raw = (
        "bat 1\r\n@\r\nBattery  Volt     Curr     Tempr    Base State   Volt. State  Curr. State  Temp. State  Coulomb\r\n"
        "0        3338     -684     14000    Dischg       Normal       Normal       Normal        99%      49060 mAH\r\n"
        "1        3339     -684     14000    Dischg       Normal       Normal       Normal        99%      49060 mAH\r\n"
        "Command completed successfully\r\n"
    )
    assert PylontechParser.parse_bat_cells(raw) == [3.338, 3.339]
    assert PylontechParser.parse_bat_cells("nothing") is None
