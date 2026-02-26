import os
import sys
import json
import time
import locale
import hashlib
import subprocess
from datetime import datetime
from pathlib import Path

ENC = locale.getpreferredencoding(False) or "utf-8"

def script_dir() -> Path:
    """Return the directory where this script lives."""
    return Path(os.path.dirname(os.path.abspath(__file__)))

def safe_write_text(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8", errors="replace")

def run_capture(cmd, outfile: Path, shell: bool = False, timeout: int = 120) -> dict:
    """
    Runs a command and captures stdout+stderr into outfile.
    Returns metadata: returncode, duration, cmd.
    """
    start = time.time()
    meta = {"cmd": cmd if isinstance(cmd, str) else " ".join(cmd), "outfile": str(outfile)}
    try:
        proc = subprocess.run(
            cmd,
            shell=shell,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=timeout
        )
        # Decode safely
        try:
            output = proc.stdout.decode(ENC, errors="replace")
        except Exception:
            output = proc.stdout.decode("utf-8", errors="replace")

        header = f"$ {meta['cmd']}\n\n"
        safe_write_text(outfile, header + output)
        meta["returncode"] = proc.returncode
        meta["duration_sec"] = round(time.time() - start, 2)
        return meta
    except subprocess.TimeoutExpired:
        safe_write_text(outfile, f"$ {meta['cmd']}\n\nERROR: Timed out after {timeout} seconds.\n")
        meta["returncode"] = "TIMEOUT"
        meta["duration_sec"] = round(time.time() - start, 2)
        return meta
    except Exception as e:
        safe_write_text(outfile, f"$ {meta['cmd']}\n\nERROR: {repr(e)}\n")
        meta["returncode"] = "ERROR"
        meta["duration_sec"] = round(time.time() - start, 2)
        return meta

def run_no_capture(cmd, timeout: int = 600) -> dict:
    """
    Runs a command that writes its own output to a file (msinfo32/dxdiag).
    """
    start = time.time()
    meta = {"cmd": cmd if isinstance(cmd, str) else " ".join(cmd)}
    try:
        proc = subprocess.run(cmd, shell=False, timeout=timeout)
        meta["returncode"] = proc.returncode
        meta["duration_sec"] = round(time.time() - start, 2)
        return meta
    except subprocess.TimeoutExpired:
        meta["returncode"] = "TIMEOUT"
        meta["duration_sec"] = round(time.time() - start, 2)
        return meta
    except Exception as e:
        meta["returncode"] = "ERROR"
        meta["error"] = repr(e)
        meta["duration_sec"] = round(time.time() - start, 2)
        return meta

def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()

def ensure_admin_note(outdir: Path):
    note = (
        "NOTE:\n"
        "- For best/complete serial numbers, run Command Prompt as Administrator.\n"
        "- Some NVMe drives may hide serials from older tools; this script tries both WMIC and PowerShell CIM.\n"
        "- IP addresses can change; MAC addresses are better for identity.\n"
    )
    safe_write_text(outdir / "00_README.txt", note)

def powershell_cmd(ps: str):
    return [
        "powershell",
        "-NoProfile",
        "-ExecutionPolicy", "Bypass",
        "-Command", ps
    ]

def generate_html_report(outdir: Path):
    html_path = outdir / "audit_report.html"
    
    html = [
        "<!DOCTYPE html>",
        "<html lang='en'>",
        "<head>",
        "    <meta charset='UTF-8'>",
        "    <meta name='viewport' content='width=device-width, initial-scale=1.0'>",
        "    <title>Hardware Audit Report</title>",
        "    <style>",
        "        :root { --bg: #f8fafc; --text: #0f172a; --card-bg: #ffffff; --border: #cbd5e1; --primary: #2563eb; --hover: #e2e8f0; }",
        "        @media (prefers-color-scheme: dark) { :root { --bg: #0f172a; --text: #f8fafc; --card-bg: #1e293b; --border: #334155; --primary: #3b82f6; --hover: #334155; } }",
        "        body { font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; background: var(--bg); color: var(--text); margin: 0; padding: 20px; line-height: 1.6; }",
        "        .container { max-width: 1100px; margin: 0 auto; }",
        "        .header { text-align: center; padding: 2rem 0; margin-bottom: 2rem; border-bottom: 2px solid var(--border); }",
        "        h1 { margin: 0; color: var(--primary); font-size: 2.5rem; }",
        "        .card { background: var(--card-bg); border: 1px solid var(--border); border-radius: 8px; margin-bottom: 1rem; overflow: hidden; box-shadow: 0 4px 6px -1px rgba(0,0,0,0.1); }",
        "        .card-header { padding: 1.2rem; background: var(--card-bg); cursor: pointer; display: flex; justify-content: space-between; align-items: center; font-weight: 600; font-size: 1.1rem; transition: background 0.2s ease; }",
        "        .card-header:hover { background: var(--hover); }",
        "        .card-content { display: none; padding: 0 1.2rem 1.2rem 1.2rem; border-top: 1px solid var(--border); }",
        "        pre { background: #1e1e1e; color: #d4d4d4; padding: 1.2rem; border-radius: 6px; overflow-x: auto; font-family: 'Consolas', 'Monaco', monospace; font-size: 0.95rem; white-space: pre-wrap; word-wrap: break-word; }",
        "        .badge { background: var(--primary); color: white; padding: 0.3rem 0.8rem; border-radius: 9999px; font-size: 0.85rem; font-weight: normal; }",
        "        .summary { background: var(--card-bg); padding: 1.5rem; border-radius: 8px; border: 1px solid var(--border); margin-bottom: 2rem; box-shadow: 0 4px 6px -1px rgba(0,0,0,0.1); }",
        "        .summary p { margin: 0.5rem 0; }",
        "        .icon { transition: transform 0.3s ease; }",
        "        .active .icon { transform: rotate(180deg); }",
        "    </style>",
        "</head>",
        "<body>",
        "    <div class='container'>",
        "        <div class='header'>",
        "            <h1>🖥️ System Hardware Audit</h1>",
        "            <p>Comprehensive Diagnostic Report</p>",
        "        </div>",
        "        <div class='summary'>",
        "            <h2>📋 Report Overview</h2>",
        f"            <p><strong>Generated On:</strong> {datetime.now().strftime('%B %d, %Y at %I:%M:%S %p')}</p>",
        f"            <p><strong>Source Location:</strong> {outdir}</p>",
        "            <p>Click on any of the hardware categories below to expand and view the detailed logs.</p>",
        "        </div>",
        "        <div class='accordion'>"
    ]

    for p in sorted(outdir.glob("*.txt")):
        if p.name in ("00_README.txt", "hashes_sha256.txt"): continue
        try:
            content = p.read_text(encoding="utf-8", errors="replace")
            content = content.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
            parts = content.split('\n\n', 1)
            cmd_info = ""
            if len(parts) > 1 and parts[0].startswith('$ '):
                cmd_info = parts[0]
                content = parts[1]
                
            title_parts = p.stem.split('_')
            title = ' '.join(title_parts[1:]).title() if len(title_parts) > 1 else p.stem.title()
            help_text = {
                "Systeminfo": "General overview of your computer, including OS version and install date.",
                "Model Wmic": "Basic manufacturer and model name of your computer.",
                "Model Powershell": "Basic manufacturer and model name of your computer.",
                "Uuid Wmic": "A unique identifier (UUID) for your computer's hardware.",
                "Uuid Powershell": "A unique identifier (UUID) for your computer's hardware.",
                "Bios Wmic": "Basic Input/Output System. This contains the core serial number of your computer.",
                "Bios Powershell": "Basic Input/Output System. This contains the core serial number of your computer.",
                "Motherboard Wmic": "The main circuit board of your computer. The serial number here uniquely identifies it.",
                "Motherboard Powershell": "The main circuit board of your computer. The serial number here uniquely identifies it.",
                "Ram Wmic": "Your computer's memory sticks. The serial numbers track individual memory modules.",
                "Ram Powershell": "Your computer's memory sticks. The serial numbers track individual memory modules.",
                "Disks Wmic": "Your hard drives or SSDs. The serial number identifies the specific drive.",
                "Disks Powershell": "Your hard drives or SSDs. The serial number identifies the specific drive.",
                "Volumes Wmic": "The partitions on your disks (like C: drive) and how much space is left.",
                "Volumes Powershell": "The partitions on your disks (like C: drive) and how much space is left.",
                "Mac Getmac": "Media Access Control address. A unique identifier for your network card.",
                "Mac Powershell": "Media Access Control address. A unique identifier for your network card.",
                "Ipconfig": "Your current network IP addresses (Note: these can change when you change Wi-Fi networks).",
                "Pnp Connected": "A list of all devices currently plugged into or connected to your computer.",
                "Tpm": "Trusted Platform Module. A security chip that helps protect your computer.",
                "Secureboot": "A security standard that ensures your computer only boots using software trusted by the manufacturer."
            }
            
            desc = help_text.get(title, "Raw diagnostic output from the command.")
            
            html.extend([
                "            <div class='card'>",
                "                <div class='card-header' onclick='toggleCard(this)'>",
                f"                    <span>📄 {title}</span>",
                "                    <span class='icon'>▼</span>",
                "                </div>",
                "                <div class='card-content'>",
                f"                    <p style='color: #64748b; font-size: 0.95rem; margin-top: 1rem; margin-bottom: 0;'><em>{desc}</em></p>",
                (f"                    <p style='margin-bottom: 0;'><strong>Command Executed:</strong> <code>{cmd_info.replace('$ ', '')}</code></p>" if cmd_info else ""),
                f"                    <pre style='margin-top: 1rem;'>{content}</pre>",
                "                </div>",
                "            </div>"
            ])
        except Exception:
            pass

    html.extend([
        "        </div>",
        "    </div>",
        "    <script>",
        "        function toggleCard(header) {",
        "            const content = header.nextElementSibling;",
        "            const isVisible = content.style.display === 'block';",
        "            content.style.display = isVisible ? 'none' : 'block';",
        "            header.classList.toggle('active', !isVisible);",
        "        }",
        "    </script>",
        "</body>",
        "</html>"
    ])

    safe_write_text(html_path, "\n".join(html))
    return html_path

def main():
    ts = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    outdir = script_dir() / f"HW_AUDIT_{ts}"
    outdir.mkdir(parents=True, exist_ok=True)

    ensure_admin_note(outdir)
    print(f"\n=== Hardware Audit ===")
    print(f"Output folder: {outdir}\n")

    results = []
    results.append({"created_at": datetime.now().isoformat(), "output_dir": str(outdir)})

    # --- BASIC ---
    print("[1/10] System info..."); results.append(run_capture(["systeminfo"], outdir / "01_systeminfo.txt", timeout=180))

    # --- WMIC (if available) ---
    print("[2/10] WMIC queries...")
    results.append(run_capture(["wmic", "computersystem", "get", "model,name,manufacturer"], outdir / "02_model_wmic.txt", timeout=60))
    results.append(run_capture(["wmic", "csproduct", "get", "name,identifyingnumber,uuid,vendor"], outdir / "03_uuid_wmic.txt", timeout=60))
    results.append(run_capture(["wmic", "bios", "get", "serialnumber,version,smbiosbiosversion"], outdir / "04_bios_wmic.txt", timeout=60))
    results.append(run_capture(["wmic", "baseboard", "get", "manufacturer,product,serialnumber,version"], outdir / "05_motherboard_wmic.txt", timeout=60))
    results.append(run_capture(["wmic", "memorychip", "get", "banklabel,devicelocator,manufacturer,partnumber,serialnumber,capacity,speed"], outdir / "06_ram_wmic.txt", timeout=90))
    results.append(run_capture(["wmic", "diskdrive", "get", "model,serialnumber,size,interfacetype,mediatype,firmwarerevision"], outdir / "07_disks_wmic.txt", timeout=90))
    results.append(run_capture(["wmic", "logicaldisk", "get", "deviceid,volumename,filesystem,size,freespace"], outdir / "08_volumes_wmic.txt", timeout=60))

    # --- PowerShell CIM (more reliable on modern Windows) ---
    print("[3/10] PowerShell CIM queries...")
    results.append(run_capture(
        powershell_cmd(
            "Get-CimInstance Win32_ComputerSystem | "
            "Select-Object Manufacturer,Model,Name,TotalPhysicalMemory | "
            "Format-List * | Out-String -Width 4096"
        ),
        outdir / "02_model_powershell.txt",
        timeout=60
    ))
    results.append(run_capture(
        powershell_cmd(
            "Get-CimInstance Win32_ComputerSystemProduct | "
            "Select-Object Name,Vendor,IdentifyingNumber,UUID | "
            "Format-List * | Out-String -Width 4096"
        ),
        outdir / "03_uuid_powershell.txt",
        timeout=60
    ))
    results.append(run_capture(
        powershell_cmd(
            "Get-CimInstance Win32_BIOS | "
            "Select-Object Manufacturer,SMBIOSBIOSVersion,Version,SerialNumber,ReleaseDate | "
            "Format-List * | Out-String -Width 4096"
        ),
        outdir / "04_bios_powershell.txt",
        timeout=60
    ))
    results.append(run_capture(
        powershell_cmd(
            "Get-CimInstance Win32_BaseBoard | "
            "Select-Object Manufacturer,Product,SerialNumber,Version | "
            "Format-List * | Out-String -Width 4096"
        ),
        outdir / "05_motherboard_powershell.txt",
        timeout=60
    ))
    results.append(run_capture(
        powershell_cmd(
            "Get-CimInstance Win32_PhysicalMemory | "
            "Select-Object BankLabel,DeviceLocator,Manufacturer,PartNumber,SerialNumber,Capacity,Speed,ConfiguredClockSpeed | "
            "Format-Table -AutoSize | Out-String -Width 4096"
        ),
        outdir / "06_ram_powershell.txt",
        timeout=90
    ))
    results.append(run_capture(
        powershell_cmd(
            "Get-CimInstance Win32_DiskDrive | "
            "Select-Object Model,SerialNumber,InterfaceType,MediaType,Size,FirmwareRevision,PNPDeviceID | "
            "Format-Table -AutoSize | Out-String -Width 4096"
        ),
        outdir / "07_disks_powershell.txt",
        timeout=90
    ))
    results.append(run_capture(
        powershell_cmd(
            "Get-Volume | Sort-Object DriveLetter | "
            "Select-Object DriveLetter,FileSystemLabel,FileSystem,Size,SizeRemaining,DriveType | "
            "Format-Table -AutoSize | Out-String -Width 4096"
        ),
        outdir / "08_volumes_powershell.txt",
        timeout=60
    ))

    # --- Network identity ---
    print("[4/10] Network identity...")
    results.append(run_capture(["getmac", "/v", "/fo", "list"], outdir / "09_mac_getmac.txt", timeout=60))
    results.append(run_capture(["ipconfig", "/all"], outdir / "10_ipconfig.txt", timeout=60))
    results.append(run_capture(
        powershell_cmd(
            "Get-CimInstance Win32_NetworkAdapter -Filter \"MACAddress IS NOT NULL\" | "
            "Select-Object Name,MACAddress,PNPDeviceID,Manufacturer,NetEnabled | "
            "Format-Table -AutoSize | Out-String -Width 4096"
        ),
        outdir / "09_mac_powershell.txt",
        timeout=60
    ))

    # --- Connected devices (helps catch Wi-Fi/Bluetooth module swap etc.) ---
    print("[5/10] Connected devices...")
    results.append(run_capture(["pnputil", "/enum-devices", "/connected"], outdir / "11_pnp_connected.txt", timeout=180))

    # --- Security signals (TPM/Secure Boot) ---
    print("[6/10] Security signals (TPM/Secure Boot)...")
    results.append(run_capture(
        powershell_cmd("try { Get-Tpm | Format-List * } catch { $_ }"),
        outdir / "12_tpm.txt",
        timeout=60
    ))
    results.append(run_capture(
        powershell_cmd("try { Confirm-SecureBootUEFI } catch { $_ }"),
        outdir / "13_secureboot.txt",
        timeout=60
    ))

    # --- Official reports ---
    print("[7/10] msinfo32 report (may take a minute)...")
    msinfo_path = outdir / "msinfo32.nfo"
    results.append(run_no_capture(["msinfo32", "/nfo", str(msinfo_path)], timeout=120))

    print("[8/10] DxDiag report...")
    dxdiag_path = outdir / "dxdiag.txt"
    results.append(run_no_capture(["dxdiag", "/t", str(dxdiag_path)], timeout=120))

    # --- Save run summary JSON ---
    print("[9/10] Saving run summary...")
    safe_write_text(outdir / "run_summary.json", json.dumps(results, indent=2))

    # --- Hash everything for integrity ---
    print("[10/10] Computing file hashes...")
    hashes = []
    for p in sorted(outdir.glob("*")):
        if p.is_file():
            try:
                hashes.append(f"{sha256_file(p)}  {p.name}")
            except Exception as e:
                hashes.append(f"ERROR_HASHING  {p.name}  {repr(e)}")
    safe_write_text(outdir / "hashes_sha256.txt", "\n".join(hashes) + "\n")

    print("[11/11] Generating HTML presentation...")
    html_report = generate_html_report(outdir)

    print(f"\n✅ DONE. Snapshot folder created:\n{outdir}\n")
    print(f"🌟 A visual HTML report has been generated at: {html_report}\n")
    print("Tip: Open the HTML file in any browser. Zip the folder to keep it safe.")
    return 0

if __name__ == "__main__":
    sys.exit(main())