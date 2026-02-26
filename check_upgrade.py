import json
import subprocess
import sys
from typing import Any, Dict, Iterable, List, Optional


PS_PREFIX = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command"]

KNOWN_OEM_PROFILES: List[Dict[str, Any]] = [
    {
        "name": "Lenovo LOQ 15IRH8",
        "match_terms": ["LENOVO", "82XV", "LOQ 15IRH8"],
        "memory_max_gib": 32,
        "storage_slots": [
            {"slot": "M.2 2242 PCIe 4.0 x4", "max_gib": 1024},
            {"slot": "M.2 2280 PCIe 4.0 x4", "max_gib": 1024},
        ],
        "source_url": "https://psref.lenovo.com/syspool/Sys/PDF/LOQ/LOQ_15IRH8/LOQ_15IRH8_Spec.pdf",
        "source_date": "2025-01-21",
        "source_note": (
            "PSREF limits are based on Lenovo tested offerings; larger capacities may work as technology changes."
        ),
    }
]


def run_ps_text(command: str) -> str:
    proc = subprocess.run(
        PS_PREFIX + [command],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"PowerShell command failed (exit {proc.returncode}):\n{command}\n\n{proc.stderr.strip()}"
        )
    return proc.stdout.strip()


def _extract_json_blob(text: str) -> Optional[str]:
    text = text.strip()
    if not text:
        return None
    if text[0] in "[{":
        return text

    first_obj = text.find("{")
    first_arr = text.find("[")
    starts = [p for p in (first_obj, first_arr) if p != -1]
    if not starts:
        return None
    start = min(starts)
    return text[start:].strip()


def run_ps_json(ps_pipeline: str) -> Any:
    script = (
        "$ErrorActionPreference='Stop'; "
        f"{ps_pipeline} | ConvertTo-Json -Compress -Depth 8"
    )
    raw = run_ps_text(script).strip()
    if not raw:
        return None
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        blob = _extract_json_blob(raw)
        if not blob:
            return None
        return json.loads(blob)


def as_list(value: Any) -> List[Dict[str, Any]]:
    if value is None:
        return []
    if isinstance(value, list):
        return [v for v in value if isinstance(v, dict)]
    if isinstance(value, dict):
        return [value]
    return []


def to_int(value: Any) -> int:
    if value is None:
        return 0
    if isinstance(value, int):
        return value
    s = str(value).strip()
    if not s:
        return 0
    try:
        return int(float(s))
    except (TypeError, ValueError):
        return 0


def bytes_to_gib(value: int) -> float:
    return value / (1024 ** 3)


def bytes_to_gb(value: int) -> float:
    return value / (1000 ** 3)


def format_size(value: int) -> str:
    return f"{bytes_to_gib(value):.2f} GiB ({bytes_to_gb(value):.0f} GB nominal)"


def normalize_capacity_bytes(max_capacity_kb: int, max_capacity_ex: int) -> int:
    if max_capacity_ex > 0:
        # Some systems expose MaxCapacityEx in KB (same scale as MaxCapacity),
        # while others expose it in bytes. Infer from magnitude and consistency.
        if max_capacity_kb > 0:
            delta = abs(max_capacity_ex - max_capacity_kb)
            if delta <= max(1, int(max_capacity_kb * 0.01)):
                return max_capacity_ex * 1024
        if max_capacity_ex >= 10_000_000_000:
            return max_capacity_ex
        return max_capacity_ex * 1024
    if max_capacity_kb > 0:
        return max_capacity_kb * 1024
    return 0


def classify_disk(disk: Dict[str, Any]) -> str:
    model = str(disk.get("Model", "")).upper()
    interface_type = str(disk.get("InterfaceType", "")).upper()
    media_type = str(disk.get("MediaType", "")).upper()
    pnp_id = str(disk.get("PNPDeviceID", "")).upper()

    text = " ".join([model, interface_type, media_type, pnp_id])
    if "USB" in text or "EXTERNAL" in text:
        return "External"
    if "NVME" in text:
        return "NVMe SSD"
    if "SSD" in text or "SOLID STATE" in text:
        return "SSD"
    if "HDD" in text or "ROTATIONAL" in text or "HARD DISK" in text:
        return "HDD"
    return "Unknown"


def get_cpu_name() -> str:
    return run_ps_text(
        "(Get-CimInstance Win32_Processor | Select-Object -First 1 -ExpandProperty Name)"
    )


def get_system_identity() -> Dict[str, str]:
    cs = run_ps_json(
        "Get-CimInstance Win32_ComputerSystem | "
        "Select-Object Manufacturer,Model,SystemFamily,SystemSKUNumber"
    )
    csp = run_ps_json(
        "Get-CimInstance Win32_ComputerSystemProduct | "
        "Select-Object Name,Version,Vendor,IdentifyingNumber"
    )
    cs = cs if isinstance(cs, dict) else {}
    csp = csp if isinstance(csp, dict) else {}
    return {
        "manufacturer": str(cs.get("Manufacturer", "")).strip(),
        "model": str(cs.get("Model", "")).strip(),
        "family": str(cs.get("SystemFamily", "")).strip(),
        "sku": str(cs.get("SystemSKUNumber", "")).strip(),
        "product_name": str(csp.get("Name", "")).strip(),
        "product_version": str(csp.get("Version", "")).strip(),
        "vendor": str(csp.get("Vendor", "")).strip(),
        "mtm_or_id": str(csp.get("IdentifyingNumber", "")).strip(),
    }


def find_oem_profile(identity: Dict[str, str]) -> Optional[Dict[str, Any]]:
    haystack = " ".join(
        [
            identity.get("manufacturer", ""),
            identity.get("model", ""),
            identity.get("family", ""),
            identity.get("sku", ""),
            identity.get("product_name", ""),
            identity.get("product_version", ""),
            identity.get("vendor", ""),
        ]
    ).upper()
    for profile in KNOWN_OEM_PROFILES:
        terms = [str(t).upper() for t in profile.get("match_terms", [])]
        if terms and all(t in haystack for t in terms):
            return profile
    return None


def get_ram_modules() -> List[Dict[str, Any]]:
    data = run_ps_json(
        "Get-CimInstance Win32_PhysicalMemory | "
        "Select-Object BankLabel,DeviceLocator,Manufacturer,PartNumber,Capacity,Speed,ConfiguredClockSpeed"
    )
    return as_list(data)


def get_memory_arrays() -> List[Dict[str, Any]]:
    data = run_ps_json(
        "Get-CimInstance Win32_PhysicalMemoryArray | "
        "Select-Object MaxCapacity,MaxCapacityEx,MemoryDevices"
    )
    return as_list(data)


def get_system_total_ram_bytes() -> int:
    data = run_ps_json(
        "Get-CimInstance Win32_ComputerSystem | Select-Object -ExpandProperty TotalPhysicalMemory"
    )
    return to_int(data)


def get_disks() -> List[Dict[str, Any]]:
    data = run_ps_json(
        "Get-CimInstance Win32_DiskDrive | "
        "Select-Object Model,InterfaceType,MediaType,Size,SerialNumber,PNPDeviceID"
    )
    return as_list(data)


def get_volumes() -> List[Dict[str, Any]]:
    data = run_ps_json(
        "Get-CimInstance Win32_LogicalDisk -Filter \"DriveType=3\" | "
        "Select-Object DeviceID,VolumeName,FileSystem,Size,FreeSpace"
    )
    return as_list(data)


def get_physical_disks() -> List[Dict[str, Any]]:
    data = run_ps_json(
        "Get-PhysicalDisk -ErrorAction SilentlyContinue | "
        "Select-Object FriendlyName,BusType,MediaType,Size,HealthStatus,PhysicalLocation,SlotNumber"
    )
    return as_list(data)


def print_ram_summary(
    modules: Iterable[Dict[str, Any]],
    arrays: Iterable[Dict[str, Any]],
    usable_bytes: int,
    oem_profile: Optional[Dict[str, Any]],
) -> None:
    modules = list(modules)
    arrays = list(arrays)

    installed_bytes = sum(to_int(m.get("Capacity")) for m in modules if to_int(m.get("Capacity")) > 0)
    max_supported_bytes = sum(
        normalize_capacity_bytes(
            to_int(a.get("MaxCapacity")),
            to_int(a.get("MaxCapacityEx")),
        )
        for a in arrays
    )

    slots_total = sum(to_int(a.get("MemoryDevices")) for a in arrays if to_int(a.get("MemoryDevices")) > 0)
    slots_used = len([m for m in modules if to_int(m.get("Capacity")) > 0])
    slots_free = max(slots_total - slots_used, 0) if slots_total else 0

    print("\nRAM")
    print(f"  Usable by OS: {bytes_to_gib(usable_bytes):.2f} GiB")
    print(f"  Physically installed (DIMM sum): {bytes_to_gib(installed_bytes):.2f} GiB")

    if installed_bytes > 0 and usable_bytes > 0 and installed_bytes > usable_bytes:
        reserved = installed_bytes - usable_bytes
        print(f"  Hardware reserved gap: {bytes_to_gib(reserved):.2f} GiB")

    if max_supported_bytes > 0:
        print(f"  Max supported (SMBIOS): {bytes_to_gib(max_supported_bytes):.2f} GiB")
    else:
        print("  Max supported (SMBIOS): Unknown")

    oem_memory_max_gib = to_int((oem_profile or {}).get("memory_max_gib"))
    if oem_memory_max_gib > 0:
        oem_bytes = oem_memory_max_gib * (1024 ** 3)
        print(f"  Max supported (OEM validated): {bytes_to_gib(oem_bytes):.2f} GiB")
        if max_supported_bytes > 0 and abs(max_supported_bytes - oem_bytes) > (1024 ** 3):
            print(
                f"  Note: SMBIOS reports {bytes_to_gib(max_supported_bytes):.2f} GiB, "
                f"but OEM profile for this exact model says {oem_memory_max_gib} GiB."
            )
        source_url = str((oem_profile or {}).get("source_url", "")).strip()
        source_date = str((oem_profile or {}).get("source_date", "")).strip()
        if source_url:
            date_text = f" ({source_date})" if source_date else ""
            print(f"  OEM source: {source_url}{date_text}")
    else:
        print(
            "  Max supported (OEM validated): Unknown for this exact model "
            "(local profile missing)."
        )

    if slots_total > 0:
        print(f"  Slots: {slots_used}/{slots_total} used ({slots_free} free)")
    else:
        print(f"  Slots: {slots_used} module(s) detected (board did not report slot count)")

    if modules:
        print("  Installed modules:")
        for i, m in enumerate(modules, start=1):
            cap = to_int(m.get("Capacity"))
            if cap <= 0:
                continue
            speed = to_int(m.get("Speed"))
            cfg = to_int(m.get("ConfiguredClockSpeed"))
            loc = (str(m.get("DeviceLocator", "")).strip() or str(m.get("BankLabel", "")).strip() or f"Slot{i}")
            mfg = str(m.get("Manufacturer", "")).strip()
            part = str(m.get("PartNumber", "")).strip()
            speed_text = f"{cfg} MT/s configured" if cfg > 0 else "configured speed N/A"
            if speed > 0:
                speed_text += f", {speed} MT/s rated"
            print(
                f"    - {loc}: {bytes_to_gib(cap):.2f} GiB | {mfg} {part} | {speed_text}"
            )
    else:
        print("  Installed modules: No module details returned by WMI.")

    preferred_limit_bytes = max_supported_bytes
    if oem_memory_max_gib > 0:
        preferred_limit_bytes = oem_memory_max_gib * (1024 ** 3)

    limit_label = "SMBIOS reported"
    if oem_memory_max_gib > 0:
        limit_label = "OEM validated"

    if preferred_limit_bytes > 0 and installed_bytes > 0:
        additional = max(preferred_limit_bytes - installed_bytes, 0)
        if additional == 0:
            print(f"  Upgrade headroom: None (already at {limit_label} limit).")
        elif slots_free > 0:
            print(f"  Upgrade headroom: up to +{bytes_to_gib(additional):.2f} GiB with free slot(s).")
        else:
            print(
                f"  Upgrade headroom: up to +{bytes_to_gib(additional):.2f} GiB, but all slots are occupied (requires replacing DIMMs)."
            )


def print_disk_summary(
    disks: Iterable[Dict[str, Any]],
    volumes: Iterable[Dict[str, Any]],
    physical_disks: Iterable[Dict[str, Any]],
    oem_profile: Optional[Dict[str, Any]],
) -> None:
    disks = list(disks)
    volumes = list(volumes)
    physical_disks = list(physical_disks)

    print("\nStorage")
    if not disks:
        print("  Physical disks: none detected")
    else:
        print("  Physical disks:")
        for d in disks:
            model = str(d.get("Model", "")).strip() or "Unknown model"
            size = to_int(d.get("Size"))
            disk_type = classify_disk(d)
            serial = str(d.get("SerialNumber", "")).strip()
            serial_text = f" | SN: {serial}" if serial else ""
            size_text = format_size(size) if size > 0 else "Unknown size"
            print(f"    - {model}: {size_text} | {disk_type}{serial_text}")

    nvme_count = len(
        [d for d in physical_disks if str(d.get("BusType", "")).strip().upper() == "NVME"]
    )
    print(f"  Internal NVMe drives detected: {nvme_count}")

    slot_profiles = (oem_profile or {}).get("storage_slots", [])
    slot_profiles = [s for s in slot_profiles if isinstance(s, dict)]
    if slot_profiles:
        print("  SSD slot layout (OEM validated):")
        for slot in slot_profiles:
            slot_name = str(slot.get("slot", "")).strip() or "M.2 slot"
            max_gib = to_int(slot.get("max_gib"))
            max_text = f"up to {max_gib} GiB" if max_gib > 0 else "max not specified"
            print(f"    - {slot_name}: {max_text}")
        free_slots = max(len(slot_profiles) - nvme_count, 0)
        print(f"  SSD slots in use/free (from OEM layout): {nvme_count}/{free_slots}")

        source_url = str((oem_profile or {}).get("source_url", "")).strip()
        source_date = str((oem_profile or {}).get("source_date", "")).strip()
        source_note = str((oem_profile or {}).get("source_note", "")).strip()
        if source_url:
            date_text = f" ({source_date})" if source_date else ""
            print(f"  OEM source: {source_url}{date_text}")
        if source_note:
            print(f"  OEM note: {source_note}")
    else:
        print(
            "  SSD slot layout (OEM validated): Unknown for this exact model "
            "(Windows does not expose slot topology reliably)."
        )

    if not volumes:
        print("  Volumes: none detected")
        return

    print("  Volumes:")
    for v in volumes:
        drive = str(v.get("DeviceID", "")).strip() or "?"
        label = str(v.get("VolumeName", "")).strip()
        fs = str(v.get("FileSystem", "")).strip()
        total = to_int(v.get("Size"))
        free = to_int(v.get("FreeSpace"))
        pct_free = (free / total * 100) if total > 0 else 0
        status = "OK"
        if pct_free < 15:
            status = "LOW"
        if pct_free < 5:
            status = "CRITICAL"
        print(
            f"    - {drive} ({label or 'NoLabel'}, {fs or 'UnknownFS'}): "
            f"{bytes_to_gib(free):.2f}/{bytes_to_gib(total):.2f} GiB free "
            f"({pct_free:.1f}%) [{status}]"
        )


def main() -> int:
    try:
        identity = get_system_identity()
        oem_profile = find_oem_profile(identity)
        cpu = get_cpu_name()
        modules = get_ram_modules()
        arrays = get_memory_arrays()
        usable_ram_bytes = get_system_total_ram_bytes()
        disks = get_disks()
        volumes = get_volumes()
        physical_disks = get_physical_disks()
    except Exception as exc:
        print(f"Error: {exc}")
        return 1

    print("Upgrade Readiness Snapshot")
    print("==========================")
    print(
        "System: "
        f"{identity.get('manufacturer', 'Unknown')} {identity.get('family', '')} "
        f"({identity.get('model', 'Unknown model')})"
    )
    print(f"CPU: {cpu}")
    print_ram_summary(modules, arrays, usable_ram_bytes, oem_profile)
    print_disk_summary(disks, volumes, physical_disks, oem_profile)
    return 0


if __name__ == "__main__":
    sys.exit(main())
