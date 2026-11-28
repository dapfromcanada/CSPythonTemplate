"""Read-only scan of the computer, so Claude knows what it is working with.

Collects: Windows version, CPU, memory, GPU (and CUDA), drives, installed programs,
services and connected devices. Then it matches them against a list of known software
(SDKs and vendor tools), so Claude can say "LUCID Arena SDK 1.0.47 is installed; its
manual is in vendor-html/TDR054S..." and read the right manual.

The known list is a living file: a short built-in list (base/known_software.yaml) plus,
when a manuals folder is known, <manuals folder>/known_software.yaml, which is kept next to
the manuals and grows as they do.

Safety: it only reads. It never installs, changes drivers or settings, and never touches the
network. It does not collect IP addresses, MAC addresses or serial numbers. The report still
names the computer, so it is written to _local/ (never in Git).
"""

from __future__ import annotations

import json
import platform
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

import yaml

BUILTIN_LIST = Path(__file__).with_name("known_software.yaml")
LIST_NAME = "known_software.yaml"
SCAN_TIMEOUT_S = 120
MAX_DETAILS = 3  # per known item in the report; the rest are counted

# One PowerShell call that only reads (Get-* commands). Output is one JSON object.
_PS_SCRIPT = r"""
$ErrorActionPreference = 'SilentlyContinue'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$os  = Get-CimInstance Win32_OperatingSystem
$cs  = Get-CimInstance Win32_ComputerSystem
$cpu = Get-CimInstance Win32_Processor | Select-Object -First 1
$keys = 'HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*',
        'HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*',
        'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*'
@{
  computer = $env:COMPUTERNAME
  os = @{ name = $os.Caption; version = $os.Version; build = $os.BuildNumber }
  cpu = @{ name = $cpu.Name; cores = $cpu.NumberOfCores; threads = $cpu.NumberOfLogicalProcessors }
  memory_gb = [math]::Round($cs.TotalPhysicalMemory / 1GB, 1)
  gpus = @(Get-CimInstance Win32_VideoController | ForEach-Object { @{ name = $_.Name; driver = $_.DriverVersion } })
  drives = @(Get-CimInstance Win32_LogicalDisk -Filter 'DriveType=3 OR DriveType=4' | ForEach-Object {
      @{ drive = $_.DeviceID; label = $_.VolumeName
         size_gb = [math]::Round($_.Size / 1GB, 1); free_gb = [math]::Round($_.FreeSpace / 1GB, 1) } })
  programs = @(Get-ItemProperty $keys | Where-Object DisplayName | ForEach-Object {
      @{ name = $_.DisplayName; version = "$($_.DisplayVersion)"; publisher = "$($_.Publisher)" } })
  services = @(Get-Service | ForEach-Object { @{ name = $_.Name; display = $_.DisplayName; status = "$($_.Status)" } })
  devices = @(Get-CimInstance Win32_PnPEntity | Where-Object Name | ForEach-Object {
      @{ name = $_.Name; kind = "$($_.PNPClass)" } })
} | ConvertTo-Json -Depth 4 -Compress
"""


@dataclass
class Found:
    """One known program / SDK found on this computer, and where it was seen."""

    name: str
    where: str  # "program", "service" or "device"
    detail: str  # e.g. the installed name and version
    manual: str  # where its manual or notes are, from the known list


def load_known(manuals_folder: str | Path | None = None) -> list[dict]:
    """The built-in list plus the manuals folder's list (if there is one). Later names win."""
    entries: dict[str, dict] = {}
    files = [BUILTIN_LIST]
    if manuals_folder:
        files.append(Path(manuals_folder) / LIST_NAME)
    for path in files:
        if path.is_file():
            data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
            for entry in data.get("software", []):
                if isinstance(entry, dict) and entry.get("name") and entry.get("look_for"):
                    entries[entry["name"]] = entry
    return list(entries.values())


def collect() -> dict:
    """Gather facts about this computer. Windows: one read-only PowerShell call."""
    facts: dict = {"computer": platform.node(), "os": {"name": platform.platform()},
                   "cpu": {"name": platform.processor()}, "gpus": [], "drives": [],
                   "programs": [], "services": [], "devices": []}
    if platform.system() == "Windows" and shutil.which("powershell"):
        done = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", _PS_SCRIPT],
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=SCAN_TIMEOUT_S)
        if done.returncode == 0 and done.stdout.strip():
            facts.update(json.loads(done.stdout))
    facts["cuda"] = _cuda_version()
    return facts


def _cuda_version() -> str:
    """CUDA version reported by the NVIDIA driver, or "" if there is no NVIDIA GPU."""
    if not shutil.which("nvidia-smi"):
        return ""
    try:
        out = subprocess.run(["nvidia-smi"], capture_output=True, text=True, timeout=30).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""
    match = re.search(r"CUDA Version:\s*([\d.]+)", out)
    return match.group(1) if match else ""


def match(known: list[dict], facts: dict) -> list[Found]:
    """Known software that shows up in the programs, services or devices (case-insensitive)."""
    found = []
    places = [("program", facts.get("programs", []), lambda p: (p.get("name", ""),
               f"{p.get('name', '')} {p.get('version', '')}".strip())),
              ("service", facts.get("services", []), lambda s: (f"{s.get('name', '')} {s.get('display', '')}",
               f"{s.get('display', '')} ({s.get('status', '')})")),
              ("device", facts.get("devices", []), lambda d: (d.get("name", ""), d.get("name", "")))]
    for entry in known:
        words = [w.lower() for w in entry["look_for"]]
        for where, items, view in places:
            for item in items or []:
                text, detail = view(item)
                if any(w in text.lower() for w in words):
                    found.append(Found(entry["name"], where, detail, entry.get("manual", "")))
    return found


def _grouped(found: list[Found]) -> dict[str, list[Found]]:
    groups: dict[str, list[Found]] = {}
    for f in found:
        groups.setdefault(f.name, []).append(f)
    return groups


def render(facts: dict, found: list[Found], known: list[dict]) -> str:
    """The report Claude reads: short, plain markdown."""
    os_info, cpu = facts.get("os") or {}, facts.get("cpu") or {}
    lines = ["# This computer (read-only scan)", "",
             "Local only: never commit this file. Run the scan again after hardware or software changes.", "",
             f"- Computer: {facts.get('computer', '')}",
             f"- Windows: {os_info.get('name', '')} {os_info.get('version', '')}".rstrip(),
             f"- CPU: {cpu.get('name', '')}" + (f" ({cpu.get('cores')} cores)" if cpu.get("cores") else ""),
             f"- Memory: {facts.get('memory_gb', '?')} GB"]
    for gpu in facts.get("gpus") or []:
        lines.append(f"- GPU: {gpu.get('name', '')} (driver {gpu.get('driver', '')})")
    if facts.get("cuda"):
        lines.append(f"- CUDA: {facts['cuda']}")
    lines += ["", "## Drives", ""]
    for d in facts.get("drives") or []:
        label = f" ({d['label']})" if d.get("label") else ""
        lines.append(f"- {d.get('drive')}{label}: {d.get('free_gb')} of {d.get('size_gb')} GB free")
    lines += ["", "## Known software and devices found", ""]
    if found:
        for name, hits in _grouped(found).items():
            details = list(dict.fromkeys(f"{h.detail} ({h.where})" for h in hits))  # no repeats
            shown = "; ".join(details[:MAX_DETAILS]) + (f"; +{len(details) - MAX_DETAILS} more"
                                                         if len(details) > MAX_DETAILS else "")
            lines.append(f"- **{name}**: {shown}" + (f" — manual: {hits[0].manual}" if hits[0].manual else ""))
    else:
        lines.append("- None from the known list.")
    missing = sorted({k["name"] for k in known} - {f.name for f in found})
    if missing:
        lines += ["", "## Known software not found here", "", "- " + ", ".join(missing)]
    return "\n".join(lines) + "\n"
