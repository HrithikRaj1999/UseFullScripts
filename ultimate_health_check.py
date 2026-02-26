import os
import sys
import json
import time
import subprocess
import datetime
import ctypes
import webbrowser
from pathlib import Path

def is_admin():
    try:
        return ctypes.windll.shell32.IsUserAnAdmin()
    except:
        return False

if not is_admin():
    print("Requesting Administrator privileges for deep hardware access...")
    # Re-run the program with admin rights
    ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, " ".join(sys.argv), None, 1)
    sys.exit()

def run_ps(script):
    """Runs a PowerShell script block and returns the parsed JSON output."""
    cmd = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", 
           f"$ErrorActionPreference = 'SilentlyContinue'; {script} | ConvertTo-Json -Compress -Depth 5"]
    try:
        # Run with utf-8 encoding to avoid symbol corruption
        result = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8')
        if not result.stdout.strip():
            return None
        return json.loads(result.stdout)
    except Exception as e:
        # print(f"Error executing PS: {e}")
        return None

def main():
    print("==========================================")
    print("  Starting ULTIMATE System Health Check...")
    print("==========================================")
    
    html = []
    
    current_time = datetime.datetime.now().strftime("%A, %B %d, %Y @ %I:%M %p")
    
    html.append(f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Ultimate Hardware Health & Lifespan Report</title>
    <style>
        :root {{
            --bg: #f4f7fb; --text: #1e293b; --card-bg: #ffffff;
            --border: #e2e8f0; --primary: #8b5cf6;
            --healthy: #10b981; --warning: #f59e0b; --critical: #ef4444; --info: #3b82f6;
            --healthy-bg: #ecfdf5; --warning-bg: #fffbeb; --critical-bg: #fef2f2; --info-bg: #eff6ff;
        }}
        @media (prefers-color-scheme: dark) {{
            :root {{
                --bg: #0f172a; --text: #f8fafc; --card-bg: #1e293b;
                --border: #334155; --primary: #a78bfa;
                --healthy-bg: #064e3b; --warning-bg: #78350f; --critical-bg: #7f1d1d; --info-bg: #1e3a8a;
            }}
        }}
        body {{ font-family: 'Inter', 'Segoe UI', system-ui, sans-serif; background: var(--bg); color: var(--text); padding: 20px; line-height: 1.6; margin: 0; }}
        .container {{ max-width: 1000px; margin: 0 auto; }}
        .header {{ text-align: center; margin-bottom: 2rem; padding: 2rem 0; border-bottom: 2px solid var(--border); }}
        h1 {{ margin: 0; color: var(--primary); font-size: 2.5rem; }}
        .subtitle {{ color: #64748b; margin-top: 0.5rem; font-size: 1.1rem; }}
        
        .card {{ 
            background: var(--card-bg); border: 1px solid var(--border); border-radius: 12px; 
            padding: 24px; margin-bottom: 24px; box-shadow: 0 4px 6px -1px rgba(0,0,0,0.05);
            display: grid; grid-template-columns: 1fr; gap: 16px; position: relative; overflow: hidden;
        }}
        .card::before {{ content: ''; position: absolute; left: 0; top: 0; bottom: 0; width: 6px; }}
        .card.healthy::before {{ background: var(--healthy); }}
        .card.warning::before {{ background: var(--warning); }}
        .card.critical::before {{ background: var(--critical); }}
        .card.info::before {{ background: var(--info); }}
        
        .status-badge {{
            position: absolute; top: 24px; right: 24px; padding: 4px 12px; border-radius: 9999px; font-weight: 600; font-size: 0.85rem;
        }}
        .healthy .status-badge {{ background: var(--healthy-bg); color: var(--healthy); }}
        .warning .status-badge {{ background: var(--warning-bg); color: var(--warning); }}
        .critical .status-badge {{ background: var(--critical-bg); color: var(--critical); }}
        .info .status-badge {{ background: var(--info-bg); color: var(--info); }}
        
        .card-title {{ font-size: 1.4rem; font-weight: 600; margin: 0; padding-right: 100px; display: flex; align-items: center; gap: 10px; }}
        .card-content {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(250px, 1fr)); gap: 12px; }}
        .data-point {{ background: var(--bg); padding: 12px; border-radius: 8px; border: 1px solid var(--border); }}
        .data-label {{ font-size: 0.80rem; color: #64748b; text-transform: uppercase; letter-spacing: 0.05em; margin-bottom: 4px; display: block; }}
        .data-value {{ font-size: 1.05rem; font-weight: 500; word-break: break-word; }}
        
        .deep-comment {{ 
            margin-top: 16px; padding: 16px; border-radius: 8px; font-size: 0.95rem;
            background: rgba(139, 92, 246, 0.05); border-left: 4px solid var(--primary);
        }}
        .deep-comment strong {{ color: var(--primary); display: block; margin-bottom: 4px; }}
    </style>
</head>
<body>
<div class='container'>
    <div class='header'>
        <h1>[ Ultimate Hardware Health Check ]</h1>
        <div class='subtitle'>Evaluated on: {current_time}</div>
    </div>
""")

    def add_section(icon, title, status, data_pairs, deep_comment):
        status_class = status.lower()
        if status_class == "informational":
            status_class = "info"
            
        frag = f"<div class='card {status_class}'><div class='status-badge'>{status}</div><h2 class='card-title'>{icon} {title}</h2><div class='card-content'>"
        
        for key, val in data_pairs.items():
            if val is None or str(val).strip() == "":
                val = "N/A"
            frag += f"<div class='data-point'><span class='data-label'>{key}</span><span class='data-value'>{val}</span></div>"
            
        frag += f"</div><div class='deep-comment'><strong>💡 Internet Benchmark & Life Expectancy:</strong>{deep_comment}</div></div>"
        html.append(frag)

    # 1. MOTHERBOARD & BIOS
    print("[1/9] Analyzing Motherboard & BIOS...")
    bios = run_ps("Get-CimInstance Win32_BIOS | Select-Object Manufacturer, SMBIOSBIOSVersion, ReleaseDate")
    board = run_ps("Get-CimInstance Win32_BaseBoard | Select-Object Manufacturer, Product")
    
    mb_data = {}
    mb_status = "Healthy"
    bios_age_str = "Unknown"
    bios_date_str = "Unknown"
    
    if board and isinstance(board, dict):
        mb_data["Motherboard Model"] = f"{board.get('Manufacturer', '')} {board.get('Product', '')}".strip()
    
    if bios and isinstance(bios, dict):
        mb_data["BIOS Version"] = bios.get('SMBIOSBIOSVersion', 'Unknown')
        rd = bios.get('ReleaseDate')
        if rd:
            try:
                # WMI Date format: /Date(1629849600000)/ or ISO 8601
                if isinstance(rd, str) and rd.startswith("/Date("):
                    timestamp = int(rd[6:-2]) / 1000.0
                    dt = datetime.datetime.fromtimestamp(timestamp)
                else: # PowerShell ISO string often parsed natively if formatted properly, but ConvertTo-Json handles it
                    dt = datetime.datetime.fromisoformat(rd.replace('Z', '+00:00')[:19])
                    
                bios_date_str = dt.strftime("%Y-%m-%d")
                age_days = (datetime.datetime.now() - dt).days
                if age_days > 0:
                    bios_age_str = f"{round(age_days / 365.0, 1)} Years"
                
                if age_days > 1095: mb_status = "Warning"
                if age_days > 2190: mb_status = "Critical"
            except Exception as e:
                bios_date_str = str(rd)

    mb_data["BIOS Release Date"] = bios_date_str
    mb_data["BIOS Age"] = bios_age_str
    
    mb_comment = "The Motherboard is the central nervous system of your PC. Motherboards can last 7-10+ years. However, BIOS updates are critical for security and stability. A BIOS that is older than 3 years (Warning) means it may lack security patches (like Spectre/Meltdown fixes) or support for modern OS features. If it is 6+ years old (Critical), the laptop is officially reaching its end-of-life support cycle."
    add_section("🏗️", "Motherboard & BIOS", mb_status, mb_data, mb_comment)

    # 2. CPU / PROCESSOR HEALTH
    print("[2/9] Analyzing CPU and System Uptime...")
    cpu_list = run_ps("Get-CimInstance Win32_Processor | Select-Object Name, LoadPercentage, NumberOfCores, NumberOfLogicalProcessors")
    os_info = run_ps("Get-CimInstance Win32_OperatingSystem | Select-Object LastBootUpTime, TotalVisibleMemorySize, FreePhysicalMemory")
    
    cpu = cpu_list[0] if isinstance(cpu_list, list) else cpu_list
    if not cpu: cpu = {}
    if not os_info: os_info = {}
        
    cpu_status = "Healthy"
    load = cpu.get("LoadPercentage", 0) or 0
    if load > 85: cpu_status = "Warning"
    
    uptime_days = 0
    uptime_hours = 0
    lbt = os_info.get("LastBootUpTime")
    if lbt:
        try:
            if isinstance(lbt, str) and lbt.startswith("/Date("):
                timestamp = int(lbt[6:-2]) / 1000.0
                dt = datetime.datetime.fromtimestamp(timestamp)
            else:
                dt = datetime.datetime.fromisoformat(lbt.replace('Z', '+00:00')[:19])
            
            delta = datetime.datetime.now() - dt
            uptime_days = round(delta.total_seconds() / 86400, 1)
            uptime_hours = round(delta.total_seconds() / 3600, 1)
            if uptime_days > 15: cpu_status = "Warning"
            if uptime_days > 35: cpu_status = "Critical"
        except:
            pass

    cpu_data = {
        "Processor Model": cpu.get("Name", "Unknown"),
        "Current Load": f"{load}%",
        "System Uptime": f"{uptime_days} Days ({uptime_hours} Hours)",
        "Cores/Logical": f"{cpu.get('NumberOfCores', '?')} Cores / {cpu.get('NumberOfLogicalProcessors', '?')} Threads"
    }

    cpu_comment = "CPUs are the most robust component in a computer, regularly lasting over 10-15 years before physical failure. An idle load under 15% is perfect. However, system uptime severely affects software stability. Windows thrives on being 'Restarted' (NOT 'Shut Down') every 7-14 days to clear out memory leaks and reset driver states. High uptime causes severe lag."
    add_section("🧠", "Processor (CPU) & OS Health", cpu_status, cpu_data, cpu_comment)

    # 3. GPU (GRAPHICS CARD)
    print("[3/9] Analyzing Video Controllers (GPU)...")
    gpus = run_ps("Get-CimInstance Win32_VideoController | Select-Object Name, AdapterRAM, Status, DriverVersion")
    if isinstance(gpus, dict): gpus = [gpus]
    if not gpus: gpus = []
        
    gpu_status = "Healthy"
    gpu_data = {}
    
    for g in gpus:
        ram = g.get("AdapterRAM", 0) or 0
        ram_mb = round(ram / (1024 * 1024))
        status = g.get("Status", "Unknown")
        if status != "OK": gpu_status = "Critical"
        ver = g.get("DriverVersion", "Unknown")
        name = g.get("Name", "Unknown GPU")
        gpu_data[name] = f"RAM: {ram_mb} MB | Status: {status} | Driver: {ver}"

    gpu_comment = "Dedicated GPUs typically last 4-7 years of heavy gaming/rendering before thermal paste degradation or VRAM failure. Integrated GPUs (built into the CPU) last as long as the CPU (10+ years). Driver version is crucial here - if your status says anything other than 'OK' (like 'Error'), your GPU drivers are corrupt or the physical chip is dying."
    add_section("🎮", "Graphics & Video (GPU)", gpu_status, gpu_data, gpu_comment)

    # 4. SYSTEM MEMORY (RAM)
    print("[4/9] Analyzing Physical Memory (RAM)...")
    ram_status = "Healthy"
    ram_data = {}
    
    tot_kb = os_info.get("TotalVisibleMemorySize", 0) or 0
    free_kb = os_info.get("FreePhysicalMemory", 0) or 0
    
    if tot_kb > 0:
        tot_gb = round(tot_kb / (1024 * 1024), 2)
        free_gb = round(free_kb / (1024 * 1024), 2)
        used_gb = round(tot_gb - free_gb, 2)
        ram_pct = round((used_gb / tot_gb) * 100, 1)
        
        if ram_pct > 80: ram_status = "Warning"
        if ram_pct > 95: ram_status = "Critical"
        
        ram_data = {
            "Total Memory": f"{tot_gb} GB",
            "Used Memory": f"{used_gb} GB ({ram_pct}%)",
            "Available Memory": f"{free_gb} GB"
        }
    else:
        ram_data = {"Status": "Unable to read memory data"}

    ram_comment = "RAM modules rarely die and can last a lifetime. However, having insufficient RAM forces the PC to 'page' (use your storage drive as slow, temporary RAM). Operating constantly above 80% usage places extreme wear-and-tear on your SSD and drastically cuts down its lifespan while causing severe lag. 16GB is the current internet benchmark for a stutter-free Windows experience."
    add_section("⚡", "System Memory (RAM)", ram_status, ram_data, ram_comment)

    # 5. STORAGE HEALTH (SSD/HDD)
    print("[5/9] Analyzing Storage & SMART Data...")
    disks = run_ps("Get-PhysicalDisk -ErrorAction SilentlyContinue | Select-Object FriendlyName, Size, MediaType, HealthStatus")
    vols = run_ps("Get-CimInstance Win32_LogicalDisk -Filter 'DriveType=3' -ErrorAction SilentlyContinue | Select-Object DeviceID, FreeSpace, Size")
    
    if isinstance(disks, dict): disks = [disks]
    if isinstance(vols, dict): vols = [vols]
    if not disks: disks = []
    if not vols: vols = []
        
    storage_data = {}
    disk_status = "Healthy"
    
    for d in disks:
        sz = d.get("Size", 0) or 0
        sz_gb = round(sz / (1024**3), 1)
        st = d.get("HealthStatus", "Unknown")
        mt = d.get("MediaType", "Unknown")
        storage_data[f"Drive ({d.get('FriendlyName', 'Unknown')})"] = f"{sz_gb} GB ({mt}) - Health: {st}"
        if st != "Healthy": disk_status = "Critical"
        
    for v in vols:
        vs = v.get("Size", 0) or 0
        vf = v.get("FreeSpace", 0) or 0
        if vs > 0:
            pct_free = round((vf / vs) * 100, 1)
            free_gb = round(vf / (1024**3), 1)
            storage_data[f"{v.get('DeviceID', 'C:')} Volume"] = f"{pct_free}% Free ({free_gb} GB Left)"
            if pct_free < 15 and disk_status != "Critical": disk_status = "Warning"
            if pct_free < 5: disk_status = "Critical"

    disk_comment = "SSDs degrade based on Terabytes Written (TBW); most modern NVMe SSDs last 5-10 years under normal use. HDDs (spinning disks) typically fail mechanically after 3-5 years. The biggest SSD killer is running out of space: SSD wear-leveling algorithms require at least 15-20% empty space. If you run a drive at 95%+ capacity, you aggressively accelerate its physical death."
    add_section("💾", "Storage & Drive Health", disk_status, storage_data, disk_comment)

    # 6. BATTERY LOGIC
    print("[6/9] Analyzing Battery Degradation...")
    static = run_ps("Get-CimInstance -Namespace root\\wmi -ClassName BatteryStaticData -ErrorAction SilentlyContinue | Select-Object DesignedCapacity")
    full = run_ps("Get-CimInstance -Namespace root\\wmi -ClassName BatteryFullChargedCapacity -ErrorAction SilentlyContinue | Select-Object FullChargedCapacity")
    
    if isinstance(static, list): static = static[0] if static else {}
    if isinstance(full, list): full = full[0] if full else {}
    if not static: static = {}
    if not full: full = {}
    
    design = static.get("DesignedCapacity", 0) or 0
    fullc = full.get("FullChargedCapacity", 0) or 0
    
    if design > 0 and fullc > 0:
        health = round((fullc / design) * 100, 1)
        bat_status = "Healthy"
        if health < 75: bat_status = "Warning"
        if health < 50: bat_status = "Critical"
        
        bat_data = {
            "Original Design Capacity": f"{design} mWh",
            "Current Full Capacity": f"{fullc} mWh",
            "Wear Level / Health": f"{health}%"
        }
        bat_comment = "Lithium-ion batteries chemically degrade over time and cycles. A modern laptop battery retains about 80% of its capacity after 300 to 500 charge cycles (roughly 2-3 years of daily use). A health score below 75% indicates significant wear (shorter unplugged life). Below 50%, the battery may lack the voltage to handle severe CPU spikes, leading to random sudden shutdowns."
        add_section("🔋", "Battery Lifecycle", bat_status, bat_data, bat_comment)
    else:
        bat_data = {"Battery Status": "Not Detected or Desktop PC"}
        bat_comment = "Standard desktop PCs do not have built-in batteries. If you are on a laptop and seeing this, the battery's communication firmware (SMBus/EC) may be failing to report WMI data to Windows, or it is completely dead."
        add_section("🔋", "Battery Lifecycle", "Informational", bat_data, bat_comment)

    # 7. NETWORK ADAPTERS
    print("[7/9] Analyzing Network Adapters...")
    nets = run_ps("Get-NetAdapter | Where-Object { $_.Status -in @('Up', 'Disconnected') -and -not $_.Virtual } | Select-Object InterfaceDescription, Status, LinkSpeed, MacAddress")
    if isinstance(nets, dict): nets = [nets]
    if not nets: nets = []
    
    net_status = "Healthy"
    net_data = {}
    has_up = False
    
    for n in nets:
        st = n.get("Status", "Unknown")
        spd = n.get("LinkSpeed", "Unknown") or "Unknown"
        mac = n.get("MacAddress", "Unknown")
        desc = n.get("InterfaceDescription", "Unknown Adapter")
        net_data[desc] = f"Status: {st} | Speed: {spd} | MAC: {mac}"
        if st == "Up": has_up = True
        
    if not has_up:
        net_status = "Warning"
        net_data["Overall Connection"] = "No physical adapters are currently connected to the internet."
        
    net_comment = "Network Interface Cards (Wi-Fi chips, Ethernet ports) typically outlive the laptop itself. However, Wi-Fi chips can occasionally suffer from driver corruption or heat death. Connecting over 5GHz Wi-Fi should show speeds over 300 Mbps, while Gigabit Ethernet shows 1 Gbps. A 'Disconnected' status simply means you aren't plugged into that specific port/network."
    add_section("🌐", "Network & Connectivity (NIC)", net_status, net_data, net_comment)

    # 8. AUDIO & PERIPHERALS
    print("[8/9] Analyzing Audio & Error Peripherals...")
    audio = run_ps("Get-CimInstance Win32_SoundDevice | Select-Object ProductName, Status")
    if isinstance(audio, dict): audio = [audio]
    if not audio: audio = []
        
    audio_status = "Healthy"
    audio_data = {}
    for a in audio:
        st = a.get("Status", "Unknown")
        nm = a.get("ProductName", "Unknown Audio Device")
        if st != "OK": audio_status = "Warning"
        audio_data[nm] = f"Status: {st}"
        
    bad_devs = run_ps("Get-PnpDevice | Where-Object { $_.Status -in @('Error', 'Degraded') } | Select-Object FriendlyName, Status, Class")
    if isinstance(bad_devs, dict): bad_devs = [bad_devs]
    if bad_devs:
        audio_status = "Critical"
        for d in bad_devs:
            st = d.get("Status", "Unknown")
            cl = d.get("Class", "Unknown")
            nm = d.get("FriendlyName", "Unknown Device")
            audio_data[f"[ERROR] {nm}"] = f"Status: {st} | Class: {cl}"

    audio_comment = "Audio drivers and USB hubs (Bluetooth included) are notorious for software-level failure after major Windows updates. If everything states 'OK', your soundcards and USB chips are functioning perfectly. Any Critical/Warning here indicates a deeply corrupted driver (Code 43) or an explicitly broken/loose accessory plugged into your USB ports."
    add_section("🎧", "Audio & Peripherals (USB/BT)", audio_status, audio_data, audio_comment)

    # 9. RELIABILITY
    print("[9/9] Analyzing Low-Level OS Event Logs (Last 30 Days)...")
    
    # We use PowerShell's Measure-Object to get the count quickly without passing massive arrays over JSON
    kp_cmd = "(Get-WinEvent -FilterHashtable @{LogName='System'; Id=41; StartTime=(Get-Date).AddDays(-30)} -ErrorAction SilentlyContinue).Count"
    us_cmd = "(Get-WinEvent -FilterHashtable @{LogName='System'; Id=6008; StartTime=(Get-Date).AddDays(-30)} -ErrorAction SilentlyContinue).Count"
    wh_cmd = "(Get-WinEvent -FilterHashtable @{LogName='System'; Id=1,17,18,19,46; StartTime=(Get-Date).AddDays(-30)} -ErrorAction SilentlyContinue).Count"
    
    kp_count = run_ps(kp_cmd) or 0
    us_count = run_ps(us_cmd) or 0
    whea_count = run_ps(wh_cmd) or 0

    rel_status = "Healthy"
    if kp_count > 5 or us_count > 5 or whea_count > 0: rel_status = "Warning"
    if kp_count > 15 or whea_count > 10: rel_status = "Critical"
    
    rel_data = {
        "Kernel Power 41 (Abrupt Losses)": kp_count,
        "Event 6008 (Unexpected Shutoffs)": us_count,
        "WHEA (Hardware Faults)": whea_count
    }
    
    rel_comment = "Windows maintains low-level fault logs. 'WHEA' strictly refers to catastrophic physical hardware faults (CPU Cache failures, PCIe bus errors, RAM bit flips). You should ideally see 0 of these. 'Kernel-Power 41' happens when the motherboard forcibly loses power before Windows can save its state. This can be caused by power outages, holding the power button, thermal emergency trips, or a dying power supply. Frequent Power 41s leads to permanent file-system corruption."
    add_section("📉", "Motherboard & Reliability Events", rel_status, rel_data, rel_comment)

    # WRAP UP
    html.append("</div>\n<script>\nconsole.log('Ultimate System Health Report Generated Successfully');\n</script>\n</body>\n</html>")

    report_path = Path(__file__).parent / f"UltimateHealthReport_PY_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.html"
    
    print("\nGenerating Premium HTML File...")
    with open(report_path, "w", encoding="utf-8") as f:
        f.write("\n".join(html))
        
    print("[SUCCESS] Ultimate Deep Health Check Complete!")
    print(f"Opening report: {report_path}")
    webbrowser.open(str(report_path))

if __name__ == "__main__":
    main()
