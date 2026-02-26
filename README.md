# HealthCheckup

A suite of deep system hardware diagnostic and health evaluation tools designed to retrieve exhaustive metrics about your Windows PC, compare them against internet benchmarks, and present the findings in beautifully formatted HTML reports.

## Files Included

### 1. `ultimate_health_check.py`

The flagship Python script that orchestrates a complete system check. It evaluates the health and lifespan of every major PC component:

- **Motherboard & BIOS**: Age, version, and hardware lifecycle.
- **Processor (CPU) & OS**: Uptime metrics and core load.
- **Graphics (GPU)**: VRAM, driver status, and integrity.
- **Memory (RAM)**: Available vs. used metrics to indicate paging issues.
- **Storage Health**: Evaluates SMART data and wear leveling on SSDs/HDDs.
- **Battery Logic**: (Laptops only) Wear levels and cycle impact.
- **Peripherals & Reliability**: Scans for WHEA uncorrectable errors and unexpected Kernel Power events.

**Usage:**

```bash
python ultimate_health_check.py
```

_Note: The script will automatically request Admin privileges._

### 2. `health_check.ps1`

A standalone, pure PowerShell version of the `ultimate_health_check.py` logic. Great if you don't have Python installed or prefer running native Windows scripts. It generates the exact same sleek, styling-heavy HTML report.

**Usage:**

```powershell
.\health_check.ps1
```

_Note: Run from an elevated (Administrator) PowerShell prompt for the best results._

### 3. `audit.py`

A comprehensive hardware inventory tool. Instead of giving a "health rating", this script meticulously gathers serial numbers, UUIDs, MAC addresses, and specific device models using hundreds of low-level `wmic` and `Get-CimInstance` queries.
It outputs raw `.txt` files containing command outputs, hashes them for integrity, and generates a neat accordion-style HTML report (`audit_report.html`) to browse the data efficiently.

**Usage:**

```bash
python audit.py
```

## Requirements

- Windows 10 or 11
- Python 3.7+ (for `.py` scripts)
- Administrator Privileges (Highly Recommended for accessing deep WMI and Event Log data)
