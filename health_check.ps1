<#
.SYNOPSIS
    Ultra-Deep System Hardware Health Check & Lifespan Benchmark script
.DESCRIPTION
    Scans EVERY major hardware component (Motherboard, BIOS, CPU, GPU, RAM, Disks, Battery, Network, Audio, USBs, Reliability)
    and evaluates it against internet benchmarks / expected lifespan.
    Generates a premium, easy-to-read HTML report with deep comments explaining the metrics.
#>

$ErrorActionPreference = "SilentlyContinue"

# Self-elevate to Administrator (required for WMI battery, Event logs, PhysicalDisk, etc.)
# if (-not ([Security.Principal.WindowsPrincipal] [Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
#   Write-Host "Requesting Administrator privileges for deep hardware access..." -ForegroundColor Yellow
#   $argList = "-NoProfile -ExecutionPolicy Bypass -File `"$PSCommandPath`""
#   Start-Process powershell.exe -Verb RunAs -ArgumentList $argList
#   exit
# }

$ScriptDir = Split-Path -Parent $PSCommandPath
$ts = Get-Date -Format "yyyyMMdd_HHmmss"
$ReportPath = Join-Path $ScriptDir "UltimateHealthReport_$ts.html"

Write-Host "==========================================" -ForegroundColor Cyan
Write-Host "  Starting ULTIMATE System Health Check..." -ForegroundColor White
Write-Host "==========================================" -ForegroundColor Cyan

# -------------------------------------------------------------
# HTML STRUCTURE AND PREMIUM CSS
# -------------------------------------------------------------
$html = @()
$html += @'
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Ultimate Hardware Health & Lifespan Report</title>
    <style>
        :root {
            --bg: #f4f7fb; --text: #1e293b; --card-bg: #ffffff;
            --border: #e2e8f0; --primary: #8b5cf6;
            --healthy: #10b981; --warning: #f59e0b; --critical: #ef4444; --info: #3b82f6;
            --healthy-bg: #ecfdf5; --warning-bg: #fffbeb; --critical-bg: #fef2f2; --info-bg: #eff6ff;
        }
        @media (prefers-color-scheme: dark) {
            :root {
                --bg: #0f172a; --text: #f8fafc; --card-bg: #1e293b;
                --border: #334155; --primary: #a78bfa;
                --healthy-bg: #064e3b; --warning-bg: #78350f; --critical-bg: #7f1d1d; --info-bg: #1e3a8a;
            }
        }
        body { font-family: 'Inter', 'Segoe UI', system-ui, sans-serif; background: var(--bg); color: var(--text); padding: 20px; line-height: 1.6; margin: 0; }
        .container { max-width: 1000px; margin: 0 auto; }
        .header { text-align: center; margin-bottom: 2rem; padding: 2rem 0; border-bottom: 2px solid var(--border); }
        h1 { margin: 0; color: var(--primary); font-size: 2.5rem; }
        .subtitle { color: #64748b; margin-top: 0.5rem; font-size: 1.1rem; }
        
        .card { 
            background: var(--card-bg); border: 1px solid var(--border); border-radius: 12px; 
            padding: 24px; margin-bottom: 24px; box-shadow: 0 4px 6px -1px rgba(0,0,0,0.05);
            display: grid; grid-template-columns: 1fr; gap: 16px; position: relative; overflow: hidden;
        }
        .card::before { content: ''; position: absolute; left: 0; top: 0; bottom: 0; width: 6px; }
        .card.healthy::before { background: var(--healthy); }
        .card.warning::before { background: var(--warning); }
        .card.critical::before { background: var(--critical); }
        .card.info::before { background: var(--info); }
        
        .status-badge {
            position: absolute; top: 24px; right: 24px; padding: 4px 12px; border-radius: 9999px; font-weight: 600; font-size: 0.85rem;
        }
        .healthy .status-badge { background: var(--healthy-bg); color: var(--healthy); }
        .warning .status-badge { background: var(--warning-bg); color: var(--warning); }
        .critical .status-badge { background: var(--critical-bg); color: var(--critical); }
        .info .status-badge { background: var(--info-bg); color: var(--info); }
        
        .card-title { font-size: 1.4rem; font-weight: 600; margin: 0; padding-right: 100px; display: flex; align-items: center; gap: 10px; }
        .card-content { display: grid; grid-template-columns: repeat(auto-fit, minmax(250px, 1fr)); gap: 12px; }
        .data-point { background: var(--bg); padding: 12px; border-radius: 8px; border: 1px solid var(--border); }
        .data-label { font-size: 0.80rem; color: #64748b; text-transform: uppercase; letter-spacing: 0.05em; margin-bottom: 4px; display: block; }
        .data-value { font-size: 1.05rem; font-weight: 500; word-break: break-word; }
        
        .deep-comment { 
            margin-top: 16px; padding: 16px; border-radius: 8px; font-size: 0.95rem;
            background: rgba(139, 92, 246, 0.05); border-left: 4px solid var(--primary);
        }
        .deep-comment strong { color: var(--primary); display: block; margin-bottom: 4px; }
    </style>
</head>
<body>
<div class='container'>
    <div class='header'>
        <h1>[ Ultimate Hardware Health Check ]</h1>
    </div>
'@
$html = $html -replace "\[\[DATE\]\]", $(Get-Date -Format 'dddd, MMMM d, yyyy @ h:mm tt')
# Helper to write cards
function Add-Section {
  param($Icon, $Title, $Status, $DataPairs, $DeepComment)
    
  $statusClass = $Status.ToLower()
  if ($statusClass -eq "informational") { $statusClass = "info" }
    
  $displayStatus = $Status
    
  $htmlFrag = "<div class='card $statusClass'><div class='status-badge'>$displayStatus</div><h2 class='card-title'>$Icon $Title</h2><div class='card-content'>"
    
  foreach ($key in $DataPairs.Keys) {
    $val = $DataPairs[$key]
    if ([string]::IsNullOrWhiteSpace($val)) { $val = "N/A" }
    $htmlFrag += "<div class='data-point'><span class='data-label'>$key</span><span class='data-value'>$val</span></div>"
  }
    
  $htmlFrag += "</div><div class='deep-comment'><strong>💡 Internet Benchmark & Life Expectancy:</strong>$DeepComment</div></div>"
  $global:html += $htmlFrag
}

# -------------------------------------------------------------
# 1. MOTHERBOARD & BIOS
# -------------------------------------------------------------
Write-Host "[1/9] Analyzing Motherboard & BIOS..." -ForegroundColor Gray
$bios = Get-CimInstance Win32_BIOS | Select-Object Manufacturer, SMBIOSBIOSVersion, ReleaseDate
$board = Get-CimInstance Win32_BaseBoard | Select-Object Manufacturer, Product, Version

$biosAgeDays = 0
$statusMB = "Healthy"
if ($bios.ReleaseDate) {
  $biosAgeDays = ((Get-Date) - $bios.ReleaseDate).Days
  if ($biosAgeDays -gt 1095) { $statusMB = "Warning" } # Over 3 years old
  if ($biosAgeDays -gt 2190) { $statusMB = "Critical" } # Over 6 years old
}

if ($bios.ReleaseDate) { $biosDateStr = $bios.ReleaseDate.ToString("yyyy-MM-dd") } else { $biosDateStr = "Unknown" }
if ($biosAgeDays -gt 0) { $biosAgeStr = "$([math]::Round($biosAgeDays / 365, 1)) Years" } else { $biosAgeStr = "Unknown" }

$mbData = [ordered]@{ 
  "Motherboard Model" = "$($board.Manufacturer) $($board.Product)"; 
  "BIOS Version"      = $bios.SMBIOSBIOSVersion; 
  "BIOS Release Date" = $biosDateStr;
  "BIOS Age"          = $biosAgeStr
}

$mbComment = "The Motherboard is the central nervous system of your PC. Motherboards can last 7-10+ years. However, BIOS updates are critical for security and stability. A BIOS that is older than 3 years (Warning) means it may lack security patches (like Spectre/Meltdown fixes) or support for modern OS features. If it is 6+ years old (Critical), the laptop is officially reaching its end-of-life support cycle."
Add-Section "[MB]" "Motherboard & BIOS" $statusMB $mbData $mbComment

# -------------------------------------------------------------
# 2. CPU / PROCESSOR HEALTH
# -------------------------------------------------------------
Write-Host "[2/9] Analyzing CPU and System Uptime..." -ForegroundColor Gray
$cpu = Get-CimInstance Win32_Processor | Select-Object -First 1
$os = Get-CimInstance Win32_OperatingSystem | Select-Object LastBootUpTime, TotalVisibleMemorySize, FreePhysicalMemory
$uptime = (Get-Date) - $os.LastBootUpTime
$uptimeDays = [math]::Round($uptime.TotalDays, 1)
$load = $cpu.LoadPercentage

$cpuStatus = "Healthy"
if ($load -gt 85) { $cpuStatus = "Warning" }
if ($uptimeDays -gt 15) { $cpuStatus = "Warning" }
if ($uptimeDays -gt 35) { $cpuStatus = "Critical" }

$cpuData = [ordered]@{ "Processor Model" = $cpu.Name; "Current Load" = "$load%"; "System Uptime" = "$uptimeDays Days ($([math]::Round($uptime.TotalHours, 1)) Hours)"; "Cores/Logical" = "$($cpu.NumberOfCores) Cores / $($cpu.NumberOfLogicalProcessors) Threads" }

$cpuComment = "CPUs are the most robust component in a computer, regularly lasting over 10-15 years before physical failure. An idle load under 15% is perfect. However, system uptime severely affects software stability. Windows thrives on being 'Restarted' (NOT 'Shut Down') every 7-14 days to clear out memory leaks and reset driver states. High uptime causes severe lag."
Add-Section "[CPU]" "Processor (CPU) & OS Health" $cpuStatus $cpuData $cpuComment

# -------------------------------------------------------------
# 3. GPU (GRAPHICS CARD)
# -------------------------------------------------------------
Write-Host "[3/9] Analyzing Video Controllers (GPU)..." -ForegroundColor Gray
$gpus = Get-CimInstance Win32_VideoController
$gpuStatus = "Healthy"
$gpuData = [ordered]@{}

$gpuErrorFound = $false
foreach ($g in $gpus) {
  $ramMB = [math]::Round($g.AdapterRAM / 1MB, 0)
  $status = $g.Status
  if ($status -ne "OK") { $gpuErrorFound = $true; $gpuStatus = "Critical" }
  $ver = $g.DriverVersion
  $gpuData["$($g.Name)"] = "RAM: $ramMB MB | Status: $status | Driver: $ver"
}

$gpuComment = "Dedicated GPUs typically last 4-7 years of heavy gaming/rendering before thermal paste degradation or VRAM failure. Integrated GPUs (built into the CPU) last as long as the CPU (10+ years). Driver version is crucial here - if your status says anything other than 'OK' (like 'Error'), your GPU drivers are corrupt or the physical chip is dying."
Add-Section "[GPU]" "Graphics & Video (GPU)" $gpuStatus $gpuData $gpuComment

# -------------------------------------------------------------
# 4. SYSTEM MEMORY (RAM)
# -------------------------------------------------------------
Write-Host "[4/9] Analyzing Physical Memory (RAM)..." -ForegroundColor Gray
$totalRamGB = [math]::Round($os.TotalVisibleMemorySize / 1MB, 2)
$freeRamGB = [math]::Round($os.FreePhysicalMemory / 1MB, 2)
$usedRamGB = $totalRamGB - $freeRamGB
$ramPercent = [math]::Round(($usedRamGB / $totalRamGB) * 100, 1)

$ramStatus = "Healthy"
if ($ramPercent -gt 80) { $ramStatus = "Warning" }
if ($ramPercent -gt 95) { $ramStatus = "Critical" }

$ramData = [ordered]@{ "Total Memory" = "$totalRamGB GB"; "Used Memory" = "$usedRamGB GB ($ramPercent%)"; "Available Memory" = "$freeRamGB GB" }

$ramComment = "RAM modules rarely die and can last a lifetime. However, having insufficient RAM forces the PC to 'page' (use your storage drive as slow, temporary RAM). Operating constantly above 80% usage places extreme wear-and-tear on your SSD and drastically cuts down its lifespan while causing severe lag. 16GB is the current internet benchmark for a stutter-free Windows experience."
Add-Section "[RAM]" "System Memory (RAM)" $ramStatus $ramData $ramComment

# -------------------------------------------------------------
# 5. STORAGE HEALTH (SSD/HDD)
# -------------------------------------------------------------
Write-Host "[5/9] Analyzing Storage & SMART Data..." -ForegroundColor Gray
$disks = Get-PhysicalDisk -ErrorAction SilentlyContinue
$vols = Get-CimInstance Win32_LogicalDisk -Filter "DriveType=3" -ErrorAction SilentlyContinue

$storageData = [ordered]@{}
$diskStatus = "Healthy"

if ($disks) {
  foreach ($d in $disks) {
    $sizeGB = [math]::Round($d.Size / 1GB, 1)
    $storageData["Drive ($($d.FriendlyName))"] = "$sizeGB GB ($($d.MediaType)) - Health: $($d.HealthStatus)"
    if ($d.HealthStatus -ne "Healthy") { $diskStatus = "Critical" }
  }
}

foreach ($v in $vols) {
  $pctFree = [math]::Round(($v.FreeSpace / $v.Size) * 100, 1)
  $freeGB = [math]::Round($v.FreeSpace / 1GB, 1)
  $storageData["$($v.DeviceID) Volume"] = "$($pctFree)% Free ($($freeGB) GB Left)"
    
  if ($pctFree -lt 15 -and $diskStatus -ne "Critical") { $diskStatus = "Warning" }
  if ($pctFree -lt 5) { $diskStatus = "Critical" }
}

$diskComment = "SSDs degrade based on Terabytes Written (TBW); most modern NVMe SSDs last 5-10 years under normal use. HDDs (spinning disks) typically fail mechanically after 3-5 years. The biggest SSD killer is running out of space: SSD wear-leveling algorithms require at least 15-20% empty space. If you run a drive at 95%+ capacity, you aggressively accelerate its physical death."
Add-Section "[DISK]" "Storage & Drive Health" $diskStatus $storageData $diskComment

# -------------------------------------------------------------
# 6. BATTERY LOGIC (If Laptop)
# -------------------------------------------------------------
Write-Host "[6/9] Analyzing Battery Degradation..." -ForegroundColor Gray
$design = 0; $fullc = 0; $health = 0
$static = Get-CimInstance -Namespace root\wmi -ClassName BatteryStaticData -ErrorAction SilentlyContinue
$full = Get-CimInstance -Namespace root\wmi -ClassName BatteryFullChargedCapacity -ErrorAction SilentlyContinue

if ($static -and $full -and $static.DesignedCapacity -gt 0 -and $full.FullChargedCapacity -gt 0) {
  $design = $static.DesignedCapacity
  $fullc = $full.FullChargedCapacity
  $health = [math]::Round(($fullc / $design) * 100, 1)
    
  $batStatus = "Healthy"
  if ($health -lt 75) { $batStatus = "Warning" }
  if ($health -lt 50) { $batStatus = "Critical" }
    
  $batData = [ordered]@{ "Original Design Capacity" = "$design mWh"; "Current Full Capacity" = "$fullc mWh"; "Wear Level / Health" = "$health%" }
    
  $batComment = "Lithium-ion batteries chemically degrade over time and cycles. A modern laptop battery retains about 80% of its capacity after 300 to 500 charge cycles (roughly 2-3 years of daily use). A health score below 75% indicates significant wear (shorter unplugged life). Below 50%, the battery may lack the voltage to handle severe CPU spikes, leading to random sudden shutdowns."
  Add-Section "[BAT]" "Battery Lifecycle" $batStatus $batData $batComment
}
else {
  $batData = [ordered]@{ "Battery Status" = "Not Detected or Desktop PC" }
  $batComment = "Standard desktop PCs do not have built-in batteries. If you are on a laptop and seeing this, the battery's communication firmware (SMBus/EC) may be failing to report WMI data to Windows, or it is completely dead."
  Add-Section "[BAT]" "Battery Lifecycle" "Informational" $batData $batComment
}

# -------------------------------------------------------------
# 7. NETWORK ADAPTERS (WIFI / ETHERNET)
# -------------------------------------------------------------
Write-Host "[7/9] Analyzing Network Adapters..." -ForegroundColor Gray
$netAdapters = Get-NetAdapter | Where-Object { $_.Status -in @("Up", "Disconnected") -and -not $_.Virtual }
$netData = [ordered]@{}
$netStatus = "Healthy"
$hasUp = $false

foreach ($n in $netAdapters) {
  $spd = "Unknown"
  if ($n.LinkSpeed) { $spd = $n.LinkSpeed }
  $netData["$($n.InterfaceDescription)"] = "Status: $($n.Status) | Speed: $spd | MAC: $($n.MacAddress)"
  if ($n.Status -eq "Up") { $hasUp = $true }
}
if (-not $hasUp) { $netStatus = "Warning"; $netData["Overall Connection"] = "No physical adapters are currently connected to the internet." }

$netComment = "Network Interface Cards (Wi-Fi chips, Ethernet ports) typically outlive the laptop itself. However, Wi-Fi chips can occasionally suffer from driver corruption or heat death. Connecting over 5GHz Wi-Fi should show speeds over 300 Mbps, while Gigabit Ethernet shows 1 Gbps. A 'Disconnected' status simply means you aren't plugged into that specific port/network."
Add-Section "[NET]" "Network & Connectivity (NIC)" $netStatus $netData $netComment

# -------------------------------------------------------------
# 8. AUDIO & PERIPHERALS (USB / BLUETOOTH)
# -------------------------------------------------------------
Write-Host "[8/9] Analyzing Audio & Error Peripherals..." -ForegroundColor Gray
$audio = Get-CimInstance Win32_SoundDevice | Select-Object ProductName, Status
$audioData = [ordered]@{}
$audioStatus = "Healthy"
foreach ($a in $audio) {
  if ($a.Status -ne "OK") { $audioStatus = "Warning" }
  $audioData["$($a.ProductName)"] = "Status: $($a.Status)"
}

# Find devices with errors
$badDevices = Get-PnpDevice | Where-Object { $_.Status -in @("Error", "Degraded") }
if ($badDevices) {
  $audioStatus = "Critical"
  foreach ($d in $badDevices) {
    $audioData["[ERROR] $($d.FriendlyName)"] = "Status: $($d.Status) | Class: $($d.Class)"
  }
}

$audioComment = "Audio drivers and USB hubs (Bluetooth included) are notorious for software-level failure after major Windows updates. If everything states 'OK', your soundcards and USB chips are functioning perfectly. Any Critical/Warning here indicates a deeply corrupted driver (Code 43) or an explicitly broken/loose accessory plugged into your USB ports."
Add-Section "[AUD]" "Audio & Peripherals (USB/BT)" $audioStatus $audioData $audioComment

# -------------------------------------------------------------
# 9. HARDWARE RELIABILITY (WHEA & KERNEL POWER)
# -------------------------------------------------------------
Write-Host "[9/9] Analyzing Low-Level OS Event Logs (Last 30 Days)..." -ForegroundColor Gray
$since = (Get-Date).AddDays(-30)
$kpCount = 0; $usCount = 0; $wheaCount = 0
try { $kpCount = @(Get-WinEvent -FilterHashtable @{LogName = 'System'; Id = 41; StartTime = $since } -ErrorAction SilentlyContinue).Count } catch {}
try { $usCount = @(Get-WinEvent -FilterHashtable @{LogName = 'System'; Id = 6008; StartTime = $since } -ErrorAction SilentlyContinue).Count } catch {}
try { $wheaCount = @(Get-WinEvent -FilterHashtable @{LogName = 'System'; Id = 1, 17, 18, 19, 46; StartTime = $since } -ErrorAction SilentlyContinue).Count } catch {}

$relStatus = "Healthy"
if ($kpCount -gt 5 -or $usCount -gt 5 -or $wheaCount -gt 0) { $relStatus = "Warning" }
if ($kpCount -gt 15 -or $wheaCount -gt 10) { $relStatus = "Critical" }

$relData = [ordered]@{ 
  "Kernel Power 41 (Abrupt Losses)"  = $kpCount; 
  "Event 6008 (Unexpected Shutoffs)" = $usCount; 
  "WHEA (Hardware Faults)"           = $wheaCount 
}

$relComment = "Windows maintains low-level fault logs. 'WHEA' strictly refers to catastrophic physical hardware faults (CPU Cache failures, PCIe bus errors, RAM bit flips). You should ideally see 0 of these. 'Kernel-Power 41' happens when the motherboard forcibly loses power before Windows can save its state. This can be caused by power outages, holding the power button, thermal emergency trips, or a dying power supply. Frequent Power 41s leads to permanent file-system corruption."
Add-Section "[REL]" "Motherboard & Reliability Events" $relStatus $relData $relComment

# -------------------------------------------------------------
# WRAP UP
# -------------------------------------------------------------
$html += "</div>"
$html += "<script>"
$html += "    console.log('Ultimate System Health Report Generated Successfully');"
$html += "</script>"
$html += "</body>"
$html += "</html>"

Write-Host "Generating Premium HTML File..." -ForegroundColor Gray
$html -join "`n" | Out-File $ReportPath -Encoding utf8

Write-Host "[SUCCESS] Ultimate Deep Health Check Complete!" -ForegroundColor Green
Write-Host "Opening report: $ReportPath" -ForegroundColor Cyan
Invoke-Item $ReportPath