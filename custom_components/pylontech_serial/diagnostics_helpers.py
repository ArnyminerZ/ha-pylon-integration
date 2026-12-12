"""Pure helpers for the diagnostics download (no Home Assistant imports, unit-testable)."""
import re
from typing import Any, Dict, Iterable, List

from .parser import PylontechParser
from .structs import PylontechBattery

REDACTED = "**REDACTED**"

# Fields 'parse_info' can fill; used to report what a module did not provide.
INFO_FIELDS = (
    "manufacturer", "model", "barcode", "fw_version", "hw_version", "spec",
    "cell_count", "max_charge_current", "max_discharge_current",
)


def redact_text(raw: str, secrets: Iterable[str] = ()) -> str:
    """Remove serial numbers (Barcode lines, and any known barcode anywhere) from raw text."""
    raw = re.sub(r"(Barcode\s*:\s*)\S+", r"\1" + REDACTED, raw, flags=re.IGNORECASE)
    for secret in secrets:
        if secret:
            raw = raw.replace(secret, REDACTED)
    return raw


def redact_port(port: Any) -> str:
    """Keep only the kind of port: /dev/ttyUSB0 is fine, by-id paths and URLs may hold identifiers."""
    port = str(port or "")
    if re.fullmatch(r"/dev/tty[A-Za-z]*\d+", port) or re.fullmatch(r"COM\d+", port):
        return port
    if "://" in port:
        return port.split("://", 1)[0] + "://" + REDACTED
    return REDACTED


def analyze_pwr(raw: str) -> Dict[str, Any]:
    """Describe how a 'pwr' response was understood: header, rows parsed, rows skipped."""
    lines = [l for l in raw.splitlines() if l.strip()]
    header = next((l.split() for l in lines if "Power" in l and "Volt" in l), None)
    parsed_ids = {b.sys_id for b in PylontechParser.parse_pwr(raw).batteries}
    absent, unparsed = [], []
    for line in lines:
        parts = line.split()
        if not parts or not parts[0].isdigit() or len(parts) < 3:
            continue
        if "Absent" in line:
            absent.append(int(parts[0]))
        elif int(parts[0]) not in parsed_ids:
            unparsed.append(line.strip())
    return {
        "header_columns": header,
        "has_header": header is not None,
        "parsed_module_ids": sorted(parsed_ids),
        "absent_module_ids": absent,
        "unparsed_rows": unparsed,
    }


def analyze_info(raw: str) -> Dict[str, Any]:
    """Describe an 'info' response: every key the BMS sent, and which fields we filled."""
    keys = []
    for line in raw.splitlines():
        if ":" in line:
            key = line.split(":", 1)[0].strip()
            if key and len(key) < 40:
                keys.append(key)
    module = PylontechParser.parse_info(raw, PylontechBattery(0, 0, 0, 0, 0, "", 0, "", 0))
    return {
        "keys_seen": keys,
        "fields_parsed": [f for f in INFO_FIELDS if getattr(module, f) is not None],
        "fields_missing": [f for f in INFO_FIELDS if getattr(module, f) is None],
        "completed": "Command completed successfully" in raw,
    }


def analyze_command(key: str, raw: str) -> Dict[str, Any]:
    """Summarise one recorded response so a bad parse is obvious without reading the raw text."""
    result: Dict[str, Any] = {
        "bytes": len(raw),
        "empty": not raw.strip(),
        "completed": "Command completed successfully" in raw,
        "has_error_text": bool(re.search(r"\b(error|invalid|unknown|fail)", raw, re.IGNORECASE)),
    }
    if key == "pwr":
        result.update(analyze_pwr(raw))
    elif key.startswith("info_"):
        result.update(analyze_info(raw))
    elif key.startswith("bat_"):
        result["remaining_capacity_ah"] = PylontechParser.parse_bat(raw)
        result["cell_rows"] = len(re.findall(r"^\s*\d+\s+\d+\s+-?\d+\s", raw, re.M))
    elif key == "stat":
        result["cycles_found"] = re.search(r"CYCLE Times\s*:\s*\d+", raw, re.IGNORECASE) is not None
    elif key == "time":
        result["time_found"] = re.search(r"\d{4}-\d{2}-\d{2}\s\d{2}:\d{2}:\d{2}", raw) is not None
    return result


def build_command_report(command_log: Dict[str, Dict[str, Any]], secrets: Iterable[str]) -> Dict[str, Any]:
    """Redacted raw text plus analysis for every recorded command."""
    secrets = list(secrets)
    report = {}
    for key, rec in sorted(command_log.items()):
        raw = rec.get("raw", "")
        report[key] = {
            "command": rec.get("command"),
            "at": rec.get("at"),
            "analysis": analyze_command(key, raw),
            "raw": redact_text(raw, secrets),
        }
    return report


def describe_modules(batteries: List[PylontechBattery]) -> List[Dict[str, Any]]:
    """Parsed module data without serial numbers; barcode only reported as present/absent."""
    modules = []
    for b in batteries:
        data = {k: v for k, v in b.__dict__.items() if k not in ("raw", "barcode")}
        data["barcode_present"] = bool(b.barcode)
        data["cell_voltage_diff"] = b.cell_voltage_diff
        data["nominal_capacity_ah"] = b.nominal_capacity_ah
        data["nominal_energy_kwh"] = b.nominal_energy_kwh
        data["info_fields_missing"] = [f for f in INFO_FIELDS if getattr(b, f) is None]
        modules.append(data)
    return modules
