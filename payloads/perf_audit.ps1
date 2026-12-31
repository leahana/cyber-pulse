param(
    [Parameter(Mandatory=$true)]
    [string]$OutPath
)

$ErrorActionPreference = 'SilentlyContinue'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$sw = [System.Diagnostics.Stopwatch]::StartNew()

Add-Type -TypeDefinition @"
using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;

public class DisplayRefreshProbe {
    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Ansi)]
    public struct DISPLAY_DEVICE {
        public int cb;
        [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 32)]
        public string DeviceName;
        [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 128)]
        public string DeviceString;
        public int StateFlags;
        [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 128)]
        public string DeviceID;
        [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 128)]
        public string DeviceKey;
    }

    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Ansi)]
    public struct DEVMODE {
        [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 32)]
        public string dmDeviceName;
        public short dmSpecVersion;
        public short dmDriverVersion;
        public short dmSize;
        public short dmDriverExtra;
        public int dmFields;
        public int dmPositionX;
        public int dmPositionY;
        public int dmDisplayOrientation;
        public int dmDisplayFixedOutput;
        public short dmColor;
        public short dmDuplex;
        public short dmYResolution;
        public short dmTTOption;
        public short dmCollate;
        [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 32)]
        public string dmFormName;
        public short dmLogPixels;
        public int dmBitsPerPel;
        public int dmPelsWidth;
        public int dmPelsHeight;
        public int dmDisplayFlags;
        public int dmDisplayFrequency;
        public int dmICMMethod;
        public int dmICMIntent;
        public int dmMediaType;
        public int dmDitherType;
        public int dmReserved1;
        public int dmReserved2;
        public int dmPanningWidth;
        public int dmPanningHeight;
    }

    [DllImport("user32.dll", CharSet = CharSet.Ansi)]
    public static extern bool EnumDisplayDevices(string lpDevice, uint iDevNum, ref DISPLAY_DEVICE lpDisplayDevice, uint dwFlags);

    [DllImport("user32.dll", CharSet = CharSet.Ansi)]
    public static extern bool EnumDisplaySettings(string lpszDeviceName, int iModeNum, ref DEVMODE lpDevMode);

    [StructLayout(LayoutKind.Sequential)]
    public struct POINT {
        public int X;
        public int Y;
    }

    [DllImport("user32.dll")]
    public static extern IntPtr MonitorFromPoint(POINT pt, uint dwFlags);

    [DllImport("user32.dll")]
    public static extern IntPtr SetThreadDpiAwarenessContext(IntPtr dpiContext);

    [DllImport("shcore.dll")]
    public static extern int GetDpiForMonitor(IntPtr hmonitor, int dpiType, out uint dpiX, out uint dpiY);

    public static int TryGetScalePctAt(int x, int y) {
        try {
            POINT pt = new POINT();
            pt.X = x + 16;
            pt.Y = y + 16;
            IntPtr hMon = MonitorFromPoint(pt, 2); // MONITOR_DEFAULTTONEAREST = 2
            if (hMon == IntPtr.Zero) return 0;
            uint dx = 96;
            uint dy = 96;
            int hr = GetDpiForMonitor(hMon, 0, out dx, out dy); // MDT_EFFECTIVE_DPI = 0
            if (hr != 0 || dx == 0) return 0;
            return (int)Math.Round(dx * 100.0 / 96.0);
        } catch {
            return 0;
        }
    }

    public class ScreenInfo {
        public string DeviceName;
        public string AdapterName;
        public int PosX;
        public int PosY;
        public int Width;
        public int Height;
        public int ScalePct;
        public int CurrentHz;
        public int MaxHzAtCurrentRes;
        public int MaxHzOverall;
    }

    public static List<ScreenInfo> QueryActiveScreens() {
        List<ScreenInfo> list = new List<ScreenInfo>();
        IntPtr oldCtx = IntPtr.Zero;
        try { oldCtx = SetThreadDpiAwarenessContext(new IntPtr(-4)); } catch {}
        try {
            uint idx = 0;
            while (true) {
                DISPLAY_DEVICE dd = new DISPLAY_DEVICE();
                dd.cb = Marshal.SizeOf(typeof(DISPLAY_DEVICE));
                if (!EnumDisplayDevices(null, idx, ref dd, 0)) break;
                idx++;
                // DISPLAY_DEVICE_ACTIVE = 0x1
                if ((dd.StateFlags & 1) == 0) continue;

                DEVMODE cur = new DEVMODE();
                cur.dmSize = (short)Marshal.SizeOf(typeof(DEVMODE));
                if (!EnumDisplaySettings(dd.DeviceName, -1, ref cur)) continue;

                int maxSameRes = cur.dmDisplayFrequency;
                int maxAny = cur.dmDisplayFrequency;
                int m = 0;
                while (true) {
                    DEVMODE dm = new DEVMODE();
                    dm.dmSize = (short)Marshal.SizeOf(typeof(DEVMODE));
                    if (!EnumDisplaySettings(dd.DeviceName, m, ref dm)) break;
                    m++;
                    if (dm.dmDisplayFrequency > maxAny) maxAny = dm.dmDisplayFrequency;
                    if (dm.dmPelsWidth == cur.dmPelsWidth && dm.dmPelsHeight == cur.dmPelsHeight) {
                        if (dm.dmDisplayFrequency > maxSameRes) maxSameRes = dm.dmDisplayFrequency;
                    }
                }

                ScreenInfo info = new ScreenInfo();
                info.DeviceName = dd.DeviceName;
                info.AdapterName = dd.DeviceString;
                info.PosX = cur.dmPositionX;
                info.PosY = cur.dmPositionY;
                info.Width = cur.dmPelsWidth;
                info.Height = cur.dmPelsHeight;
                info.ScalePct = TryGetScalePctAt(cur.dmPositionX, cur.dmPositionY);
                info.CurrentHz = cur.dmDisplayFrequency;
                info.MaxHzAtCurrentRes = maxSameRes;
                info.MaxHzOverall = maxAny;
                list.Add(info);
            }
        } finally {
            if (oldCtx != IntPtr.Zero) {
                try { SetThreadDpiAwarenessContext(oldCtx); } catch {}
            }
        }
        return list;
    }
}
"@

function Get-PowerSettingHexPair([string]$SubGuid, [string]$SettingGuid) {
    $out = @(powercfg.exe /query SCHEME_CURRENT $SubGuid $SettingGuid 2>$null)
    $hexVals = New-Object System.Collections.Generic.List[int]
    foreach ($line in $out) {
        if ($line -match '0x([0-9a-fA-F]{1,8})\s*$') {
            try {
                $hexVals.Add([Convert]::ToInt32($Matches[1], 16))
            } catch {}
        }
    }
    $ac = if ($hexVals.Count -ge 1) { $hexVals[0] } else { -1 }
    $dc = if ($hexVals.Count -ge 2) { $hexVals[1] } else { -1 }
    return @($ac, $dc)
}

function Test-LocalPortListening([int]$Port) {
    if ($Port -le 0 -or $Port -gt 65535) { return $false }
    $conn = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
    return [bool]$conn
}

function Format-SanitizedProxy([string]$Raw) {
    if (-not $Raw) { return '' }
    $s = $Raw.Trim()
    $s = $s -replace '(://)([^/@\s]+@)', '$1***@'
    $s = $s -replace '\?[^\s]*$', ''
    return $s
}

$isInAdminGroup = ([Security.Principal.WindowsIdentity]::GetCurrent().Groups | Where-Object { $_.Value -eq 'S-1-5-32-544' }) -ne $null
$principal = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
$isElevated = $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)

$os = Get-CimInstance Win32_OperatingSystem
$cs = Get-CimInstance Win32_ComputerSystem
$cpu = Get-CimInstance Win32_Processor | Select-Object -First 1

# ============================================================================
# 1. Power Plan & CPU Frequency / Throttling Audit
# ============================================================================
$activeSchemeRaw = (powercfg.exe /getactivescheme 2>$null) -join ' '
$schemeGuid = ''
$schemeName = ''
if ($activeSchemeRaw -match '([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})') {
    $schemeGuid = $Matches[1].ToLowerInvariant()
}
if ($activeSchemeRaw -match '\(([^)]+)\)\s*$') {
    $schemeName = $Matches[1].Trim()
}

# Well-known processor sub-group & setting GUIDs
$subProc   = '54533251-82be-4824-96c1-47b60b740d00'
$maxPair   = Get-PowerSettingHexPair $subProc 'bc5038f7-23e0-4960-96da-33abaf5935ec' # PROCTHROTTLEMAX
$minPair   = Get-PowerSettingHexPair $subProc '893dee8e-2bef-41e0-89c6-b55d0929964c' # PROCTHROTTLEMIN
$boostPair = Get-PowerSettingHexPair $subProc 'be337238-0d82-4146-a960-4f3749d470c7' # PERFBOOSTMODE (0=Disabled)
$parkPair  = Get-PowerSettingHexPair $subProc '0cc5b647-c1df-4637-891a-dec35c318583' # CPMINCORES

# PCIe Link State Power Management (ASPM): SUB_PCIEXPRESS 501a4d13-42af-4429-9fd1-a8218c268e20 / ASPM ee12f906-d277-404b-b6da-e5fa1a576df5
$aspmPair  = Get-PowerSettingHexPair '501a4d13-42af-4429-9fd1-a8218c268e20' 'ee12f906-d277-404b-b6da-e5fa1a576df5'

# Windows 10/11 Power Mode Overlay slider (HKLM\SYSTEM\CurrentControlSet\Control\Power\User\PowerSchemes -> ActiveOverlayAcPowerScheme)
$overlayGuid = ''
try {
    $pReg = Get-ItemProperty -LiteralPath 'HKLM:\SYSTEM\CurrentControlSet\Control\Power\User\PowerSchemes' -ErrorAction SilentlyContinue
    if ($pReg -and $pReg.ActiveOverlayAcPowerScheme) {
        $overlayGuid = ([string]$pReg.ActiveOverlayAcPowerScheme).ToLowerInvariant()
    }
} catch {}

$perfInfo = Get-CimInstance Win32_PerfFormattedData_Counters_ProcessorInformation -Filter "Name='_Total'" -ErrorAction SilentlyContinue | Select-Object -First 1
$sysQueue = Get-CimInstance Win32_PerfFormattedData_PerfOS_System -ErrorAction SilentlyContinue | Select-Object -First 1
$batList  = @(Get-CimInstance Win32_Battery -ErrorAction SilentlyContinue)
$acOnline = $true
if ($batList.Count -gt 0) {
    # BatteryStatus=1 means discharging (on battery); 2..9 indicate AC/charging states
    $acOnline = ($batList | Where-Object { [int]$_.BatteryStatus -ne 1 }).Count -gt 0
}

$powerCpu = New-Object System.Collections.Specialized.OrderedDictionary
$powerCpu['scheme_guid']          = [string]$schemeGuid
$powerCpu['scheme_name']          = [string]$schemeName
$powerCpu['overlay_ac_guid']      = [string]$overlayGuid
$powerCpu['ac_online']            = [bool]$acOnline
$powerCpu['max_cpu_pct_ac']       = [int]$maxPair[0]
$powerCpu['max_cpu_pct_dc']       = [int]$maxPair[1]
$powerCpu['min_cpu_pct_ac']       = [int]$minPair[0]
$powerCpu['min_cpu_pct_dc']       = [int]$minPair[1]
$powerCpu['boost_mode_ac']        = [int]$boostPair[0]
$powerCpu['core_park_min_ac']     = [int]$parkPair[0]
$powerCpu['pcie_aspm_ac']         = [int]$aspmPair[0]
$powerCpu['cpu_name']             = if ($cpu) { ([string]$cpu.Name).Trim() } else { '' }
$powerCpu['cpu_cores']            = if ($cpu) { [int]$cpu.NumberOfCores } else { 0 }
$powerCpu['cpu_threads']          = if ($cpu) { [int]$cpu.NumberOfLogicalProcessors } else { 0 }
$powerCpu['base_clock_mhz']       = if ($cpu) { [int]$cpu.MaxClockSpeed } else { 0 }
$powerCpu['current_clock_mhz']    = if ($cpu) { [int]$cpu.CurrentClockSpeed } else { 0 }
$powerCpu['proc_perf_pct']        = if ($perfInfo -and $null -ne $perfInfo.PercentProcessorPerformance) { [int]$perfInfo.PercentProcessorPerformance } else { -1 }
$powerCpu['proc_util_pct']        = if ($perfInfo -and $null -ne $perfInfo.PercentProcessorUtility) { [int]$perfInfo.PercentProcessorUtility } else { -1 }
$powerCpu['cpu_queue_len']        = if ($sysQueue -and $null -ne $sysQueue.ProcessorQueueLength) { [int]$sysQueue.ProcessorQueueLength } else { -1 }

# ============================================================================
# 2. Storage Mapping (Drive -> SSD/HDD), Reliability/Latency, Pagefile & TRIM
# ============================================================================
$physByNum = @{}
$physList = New-Object System.Collections.Generic.List[object]
Get-PhysicalDisk | ForEach-Object {
    $pd = $_
    $num = [string]$pd.DeviceId
    $rel = $null
    if ($isElevated) {
        try { $rel = $pd | Get-StorageReliabilityCounter -ErrorAction SilentlyContinue } catch {}
    }
    $entry = New-Object System.Collections.Specialized.OrderedDictionary
    $entry['disk_number']      = $num
    $entry['friendly_name']    = [string]$pd.FriendlyName
    $entry['media_type']       = [string]$pd.MediaType
    $entry['bus_type']         = [string]$pd.BusType
    $entry['health']           = [string]$pd.HealthStatus
    $entry['status']           = [string]$pd.OperationalStatus
    $entry['size_gb']          = [math]::Round($pd.Size / 1GB, 1)
    $entry['temperature_c']    = if ($rel -and $null -ne $rel.Temperature) { [int]$rel.Temperature } else { $null }
    $entry['wear_pct']         = if ($rel -and $null -ne $rel.Wear) { [int]$rel.Wear } else { $null }
    $entry['read_errors']      = if ($rel -and $null -ne $rel.ReadErrorsUncorrected) { [long]$rel.ReadErrorsUncorrected } else { $null }
    $entry['write_errors']     = if ($rel -and $null -ne $rel.WriteErrorsUncorrected) { [long]$rel.WriteErrorsUncorrected } else { $null }
    $entry['read_lat_max_ms']  = if ($rel -and $null -ne $rel.ReadLatencyMax) { [long]$rel.ReadLatencyMax } else { $null }
    $entry['write_lat_max_ms'] = if ($rel -and $null -ne $rel.WriteLatencyMax) { [long]$rel.WriteLatencyMax } else { $null }
    $entry['flush_lat_max_ms'] = if ($rel -and $null -ne $rel.FlushLatencyMax) { [long]$rel.FlushLatencyMax } else { $null }
    $physByNum[$num] = $entry
    $physList.Add($entry)
}

$driveToDisk = @{}
Get-Partition -ErrorAction SilentlyContinue | Where-Object { $_.DriveLetter } | ForEach-Object {
    $dl = ([string]$_.DriveLetter).ToUpperInvariant() + ':'
    $dn = [string]$_.DiskNumber
    $driveToDisk[$dl] = $dn
}

$logicalList = New-Object System.Collections.Generic.List[object]
Get-CimInstance Win32_LogicalDisk -Filter "DriveType=3" | ForEach-Object {
    $id = ([string]$_.DeviceID).ToUpperInvariant()
    $t = [math]::Round($_.Size / 1GB, 2)
    $f = [math]::Round($_.FreeSpace / 1GB, 2)
    $u = [math]::Round(($_.Size - $_.FreeSpace) / 1GB, 2)
    $pct = if ($_.Size -gt 0) { [math]::Round((($_.Size - $_.FreeSpace) / $_.Size) * 100, 1) } else { 0.0 }
    $dn = if ($driveToDisk.ContainsKey($id)) { $driveToDisk[$id] } else { '' }
    $pd = if ($dn -and $physByNum.ContainsKey($dn)) { $physByNum[$dn] } else { $null }

    $ld = New-Object System.Collections.Specialized.OrderedDictionary
    $ld['drive']         = $id
    $ld['label']         = [string]$_.VolumeName
    $ld['fs']            = [string]$_.FileSystem
    $ld['total_gb']      = $t
    $ld['used_gb']       = $u
    $ld['free_gb']       = $f
    $ld['used_pct']      = $pct
    $ld['disk_number']   = $dn
    $ld['media_type']    = if ($pd) { $pd['media_type'] } else { 'Unknown' }
    $ld['bus_type']      = if ($pd) { $pd['bus_type'] } else { 'Unknown' }
    $ld['physical_name'] = if ($pd) { $pd['friendly_name'] } else { '' }
    $logicalList.Add($ld)
}

$mediaByDrive = @{}
foreach ($ld in $logicalList) { $mediaByDrive[$ld['drive']] = $ld['media_type'] }

$pagefiles = New-Object System.Collections.Generic.List[object]
Get-CimInstance Win32_PageFileUsage | ForEach-Object {
    $pfPath = [string]$_.Name
    $pfDrive = if ($pfPath.Length -ge 2 -and $pfPath[1] -eq ':') { $pfPath.Substring(0, 2).ToUpperInvariant() } else { '' }
    $pfObj = New-Object System.Collections.Specialized.OrderedDictionary
    $pfObj['name']         = $pfPath
    $pfObj['drive']        = $pfDrive
    $pfObj['media_type']   = if ($mediaByDrive.ContainsKey($pfDrive)) { $mediaByDrive[$pfDrive] } else { 'Unknown' }
    $pfObj['allocated_mb'] = [int]$_.AllocatedBaseSize
    $pfObj['current_mb']   = [int]$_.CurrentUsage
    $pfObj['peak_mb']      = [int]$_.PeakUsage
    $pagefiles.Add($pfObj)
}

$tempPath = [System.IO.Path]::GetTempPath()
$tempDrive = if ($tempPath.Length -ge 2 -and $tempPath[1] -eq ':') { $tempPath.Substring(0, 2).ToUpperInvariant() } else { '' }

$trimRaw = ''
if ($isElevated) {
    $trimRaw = (fsutil.exe behavior query DisableDeleteNotify 2>$null) -join ' | '
}

$wsearchSvc = Get-Service -Name 'WSearch' -ErrorAction SilentlyContinue

$storageIo = New-Object System.Collections.Specialized.OrderedDictionary
$storageIo['physical_disks']   = $physList.ToArray()
$storageIo['logical_drives']   = $logicalList.ToArray()
$storageIo['pagefiles']        = $pagefiles.ToArray()
$storageIo['temp_path']        = [string]$tempPath
$storageIo['temp_drive']       = [string]$tempDrive
$storageIo['temp_media_type']  = if ($mediaByDrive.ContainsKey($tempDrive)) { $mediaByDrive[$tempDrive] } else { 'Unknown' }
$storageIo['trim_query_raw']   = [string]$trimRaw
$storageIo['wsearch_status']   = if ($wsearchSvc) { [string]$wsearchSvc.Status } else { 'Absent' }
$storageIo['wsearch_start']    = if ($wsearchSvc) { [string]$wsearchSvc.StartType } else { 'Absent' }

# ============================================================================
# 3. Display Refresh Rate, GPU, HAGS, MPO & Game DVR Audit
# ============================================================================
$screens = New-Object System.Collections.Generic.List[object]
try {
    foreach ($sc in [DisplayRefreshProbe]::QueryActiveScreens()) {
        $so = New-Object System.Collections.Specialized.OrderedDictionary
        $so['device_name']            = [string]$sc.DeviceName
        $so['adapter_name']           = [string]$sc.AdapterName
        $so['pos_x']                  = [int]$sc.PosX
        $so['pos_y']                  = [int]$sc.PosY
        $so['width']                  = [int]$sc.Width
        $so['height']                 = [int]$sc.Height
        $so['scale_pct']              = [int]$sc.ScalePct
        $so['current_hz']             = [int]$sc.CurrentHz
        $so['max_hz_at_current_res']  = [int]$sc.MaxHzAtCurrentRes
        $so['max_hz_overall']         = [int]$sc.MaxHzOverall
        $screens.Add($so)
    }
} catch {}

$gpus = New-Object System.Collections.Generic.List[object]
Get-CimInstance Win32_VideoController | ForEach-Object {
    $go = New-Object System.Collections.Specialized.OrderedDictionary
    $go['name']        = [string]$_.Name
    $go['driver_ver']  = [string]$_.DriverVersion
    $go['driver_date'] = if ($_.DriverDate) { (Get-Date $_.DriverDate -Format 'yyyy-MM-dd') } else { '' }
    $go['status']      = [string]$_.Status
    $go['error_code']  = [int]$_.ConfigManagerErrorCode
    $go['current_hz']  = if ($null -ne $_.CurrentRefreshRate) { [int]$_.CurrentRefreshRate } else { 0 }
    $go['max_hz']      = if ($null -ne $_.MaxRefreshRate) { [int]$_.MaxRefreshRate } else { 0 }
    $gpus.Add($go)
}

$gfxReg = Get-ItemProperty -LiteralPath 'HKLM:\SYSTEM\CurrentControlSet\Control\GraphicsDrivers' -ErrorAction SilentlyContinue
$dwmReg = Get-ItemProperty -LiteralPath 'HKLM:\SOFTWARE\Microsoft\Windows\Dwm' -ErrorAction SilentlyContinue
$gcsReg = Get-ItemProperty -LiteralPath 'HKCU:\System\GameConfigStore' -ErrorAction SilentlyContinue
$dvrReg = Get-ItemProperty -LiteralPath 'HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\GameDVR' -ErrorAction SilentlyContinue
$gmReg  = Get-ItemProperty -LiteralPath 'HKCU:\SOFTWARE\Microsoft\GameBar' -ErrorAction SilentlyContinue

$displayGpu = New-Object System.Collections.Specialized.OrderedDictionary
$displayGpu['screens']              = $screens.ToArray()
$displayGpu['gpus']                 = $gpus.ToArray()
$displayGpu['hags_hw_sch_mode']     = if ($gfxReg -and $null -ne $gfxReg.HwSchMode) { [int]$gfxReg.HwSchMode } else { $null } # 2=On, 1=Off
$displayGpu['mpo_overlay_test_mode']= if ($dwmReg -and $null -ne $dwmReg.OverlayTestMode) { [int]$dwmReg.OverlayTestMode } else { $null } # 5=Disabled
$displayGpu['gamedvr_enabled']      = if ($gcsReg -and $null -ne $gcsReg.GameDVR_Enabled) { [int]$gcsReg.GameDVR_Enabled } else { $null }
$displayGpu['app_capture_enabled']  = if ($dvrReg -and $null -ne $dvrReg.AppCaptureEnabled) { [int]$dvrReg.AppCaptureEnabled } else { $null }
$displayGpu['bg_recording_enabled'] = if ($dvrReg -and $null -ne $dvrReg.HistoricalCaptureEnabled) { [int]$dvrReg.HistoricalCaptureEnabled } else { $null }
$displayGpu['auto_game_mode']       = if ($gmReg -and $null -ne $gmReg.AutoGameModeEnabled) { [int]$gmReg.AutoGameModeEnabled } else { $null }

# Read-only NVIDIA DXCache consistency check (detects orphaned locked .nvph headers after online deletion)
$dxCacheInfo = New-Object System.Collections.Specialized.OrderedDictionary
$dxCacheDir = if ($env:LOCALAPPDATA) { Join-Path $env:LOCALAPPDATA 'NVIDIA\DXCache' } else { '' }
if ($dxCacheDir -and (Test-Path -LiteralPath $dxCacheDir)) {
    $dirItem = Get-Item -LiteralPath $dxCacheDir -Force -ErrorAction SilentlyContinue
    $dxFiles = @(Get-ChildItem -LiteralPath $dxCacheDir -File -Force -ErrorAction SilentlyContinue)
    $nvphCnt = @($dxFiles | Where-Object { $_.Extension -ieq '.nvph' }).Count
    $binTocCnt = @($dxFiles | Where-Object { $_.Extension -in @('.bin', '.nvbin', '.toc') }).Count
    $slabCnt = @($dxFiles | Where-Object { $_.Length -gt 1048576 }).Count
    $totBytes = ($dxFiles | Measure-Object Length -Sum).Sum
    $maxFileTime = if ($dxFiles.Count -gt 0) { ($dxFiles | Sort-Object LastWriteTime -Descending | Select-Object -First 1).LastWriteTime } else { $null }
    $dirAfterBoot = [bool]($dirItem -and $os.LastBootUpTime -and ($dirItem.LastWriteTime -gt $os.LastBootUpTime))
    $dirNewerThanFiles = [bool]($dirItem -and $maxFileTime -and (($dirItem.LastWriteTime - $maxFileTime).TotalSeconds -gt 2))

    $dxCacheInfo['exists']                 = $true
    $dxCacheInfo['total_files']            = [int]$dxFiles.Count
    $dxCacheInfo['nvph_count']             = [int]$nvphCnt
    $dxCacheInfo['bin_toc_count']          = [int]$binTocCnt
    $dxCacheInfo['large_slab_count']       = [int]$slabCnt
    $dxCacheInfo['total_mb']               = if ($totBytes) { [math]::Round($totBytes / 1MB, 2) } else { 0.0 }
    $dxCacheInfo['dir_modified_after_boot']= $dirAfterBoot
    $dxCacheInfo['dir_newer_than_files']   = $dirNewerThanFiles
} else {
    $dxCacheInfo['exists'] = $false
}
$displayGpu['nvidia_dxcache'] = $dxCacheInfo

# ============================================================================
# 4. VBS / HVCI (Memory Integrity), Antivirus Conflict & Heavy Background Apps
# ============================================================================
$dg = Get-CimInstance -Namespace 'root\Microsoft\Windows\DeviceGuard' -ClassName 'Win32_DeviceGuard' -ErrorAction SilentlyContinue | Select-Object -First 1
$vbsStatus = if ($dg -and $null -ne $dg.VirtualizationBasedSecurityStatus) { [int]$dg.VirtualizationBasedSecurityStatus } else { -1 } # 2=Running
$secRunning = if ($dg -and $dg.SecurityServicesRunning) { @($dg.SecurityServicesRunning | ForEach-Object { [int]$_ }) } else { @() }

$avList = New-Object System.Collections.Generic.List[object]
Get-CimInstance -Namespace 'root\SecurityCenter2' -ClassName 'AntiVirusProduct' -ErrorAction SilentlyContinue | ForEach-Object {
    $state = if ($null -ne $_.productState) { [int]$_.productState } else { 0 }
    # Bit 0x1000 indicates active/enabled AV provider in SecurityCenter2
    $enabled = (($state -band 0x1000) -ne 0)
    $avo = New-Object System.Collections.Specialized.OrderedDictionary
    $avo['name']          = [string]$_.displayName
    $avo['product_state'] = $state
    $avo['active']        = [bool]$enabled
    $avList.Add($avo)
}

$allProcs = @(Get-Process -ErrorAction SilentlyContinue)
$topCpu = New-Object System.Collections.Generic.List[object]
$allProcs | Where-Object { $_.CPU -gt 0 } | Sort-Object CPU -Descending | Select-Object -First 12 | ForEach-Object {
    $po = New-Object System.Collections.Specialized.OrderedDictionary
    $po['name']    = [string]$_.ProcessName
    $po['pid']     = [int]$_.Id
    $po['cpu_s']   = [math]::Round($_.CPU, 1)
    $po['ram_mb']  = [math]::Round($_.WorkingSet64 / 1MB, 1)
    $po['handles'] = [int]$_.HandleCount
    $topCpu.Add($po)
}

$topHandles = New-Object System.Collections.Generic.List[object]
$allProcs | Sort-Object HandleCount -Descending | Select-Object -First 8 | ForEach-Object {
    $ho = New-Object System.Collections.Specialized.OrderedDictionary
    $ho['name']    = [string]$_.ProcessName
    $ho['pid']     = [int]$_.Id
    $ho['handles'] = [int]$_.HandleCount
    $ho['ram_mb']  = [math]::Round($_.WorkingSet64 / 1MB, 1)
    $topHandles.Add($ho)
}

$bloatRegex = '^(ArmouryCrate.*|Asus.*Service|Razer.*|RzSynapse.*|lghub.*|iCUE.*|wallpaper32|wallpaper64|360Tray|360sd|360rp|QQPCRTP|QQPCTray|HipsDaemon|HipsTray|OneDrive|BaiduNetdisk.*|Quark.*|CompatTelRunner|TiWorker|SearchIndexer|GameViewer.*|SunloginClient.*|ToDesk.*|Parsec.*)$'
$flaggedRunning = New-Object System.Collections.Generic.List[object]
$allProcs | Where-Object { $_.ProcessName -match $bloatRegex } | Group-Object ProcessName | ForEach-Object {
    $ramSum = ($_.Group | Measure-Object WorkingSet64 -Sum).Sum
    $cpuSum = ($_.Group | Measure-Object CPU -Sum).Sum
    $fo = New-Object System.Collections.Specialized.OrderedDictionary
    $fo['name']   = [string]$_.Name
    $fo['count']  = [int]$_.Count
    $fo['ram_mb'] = [math]::Round($ramSum / 1MB, 1)
    $fo['cpu_s']  = [math]::Round($cpuSum, 1)
    $flaggedRunning.Add($fo)
}

$securityBg = New-Object System.Collections.Specialized.OrderedDictionary
$securityBg['hypervisor_present']        = [bool]$cs.HypervisorPresent
$securityBg['vbs_status']                = $vbsStatus
$securityBg['hvci_running']              = ($secRunning -contains 2)
$securityBg['security_services_running'] = $secRunning
$securityBg['antivirus_products']        = $avList.ToArray()
$securityBg['total_process_count']       = $allProcs.Count
$securityBg['top_cpu_procs']             = $topCpu.ToArray()
$securityBg['top_handle_procs']          = $topHandles.ToArray()
$securityBg['flagged_background_suites'] = $flaggedRunning.ToArray()

# ============================================================================
# 5. Stutter Event Log Signals (14d) & Dead Proxy / Sync Blocker Audit
# ============================================================================
$since14d = (Get-Date).AddDays(-14)
$stutterEvents = New-Object System.Collections.Generic.List[object]
$eventsQueryOk = $true
$sysEvents = @()
try {
    $sysEvents = @(Get-WinEvent -FilterHashtable @{
        LogName   = 'System'
        StartTime = $since14d
        Id        = @(7, 11, 13, 14, 17, 18, 19, 37, 41, 51, 129, 153, 154, 1001, 4101)
    } -MaxEvents 120 -ErrorAction Stop)
} catch {
    if ($_.FullyQualifiedErrorId -notmatch 'NoMatchingEventsFound') {
        $eventsQueryOk = $false
    }
}
$eventsTruncated = ($sysEvents.Count -ge 120)
$eventsOldest = if ($sysEvents.Count -gt 0) { $sysEvents[-1].TimeCreated.ToString('yyyy-MM-dd HH:mm:ss') } else { '' }

$countsByKey = @{}
foreach ($ev in $sysEvents) {
    $key = "{0}:{1}" -f $ev.ProviderName, $ev.Id
    if (-not $countsByKey.ContainsKey($key)) {
        $msg = ($ev.Message -replace '\r?\n', ' ').Trim()
        if ($msg.Length -gt 180) { $msg = $msg.Substring(0, 180) }
        $eo = New-Object System.Collections.Specialized.OrderedDictionary
        $eo['provider']   = [string]$ev.ProviderName
        $eo['id']         = [int]$ev.Id
        $eo['level']      = [int]$ev.Level
        $eo['count']      = 1
        $eo['latest']     = $ev.TimeCreated.ToString('yyyy-MM-dd HH:mm:ss')
        $eo['sample_msg'] = $msg
        $countsByKey[$key] = $eo
    } else {
        $countsByKey[$key]['count'] = [int]$countsByKey[$key]['count'] + 1
    }
}
foreach ($v in $countsByKey.Values) { $stutterEvents.Add($v) }

# Proxy dead-port check (sanitize credentials before persisting to JSON)
$inetReg = Get-ItemProperty -LiteralPath 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings' -ErrorAction SilentlyContinue
$proxyEnabled = ([int]$inetReg.ProxyEnable -eq 1)
$rawProxyServer = [string]$inetReg.ProxyServer
$proxyPortListening = $null
if ($proxyEnabled -and $rawProxyServer -match '(?:127\.0\.0\.1|localhost):(\d{2,5})') {
    $proxyPortListening = Test-LocalPortListening ([int]$Matches[1])
}
$rawEnvProxy = [string]$env:HTTPS_PROXY
if (-not $rawEnvProxy) { $rawEnvProxy = [string]$env:HTTP_PROXY }
$envProxyPortListening = $null
if ($rawEnvProxy -match '(?:127\.0\.0\.1|localhost):(\d{2,5})') {
    $envProxyPortListening = Test-LocalPortListening ([int]$Matches[1])
}

$eventsNet = New-Object System.Collections.Specialized.OrderedDictionary
$eventsNet['stutter_event_groups_14d'] = $stutterEvents.ToArray()
$eventsNet['events_query_ok']          = [bool]$eventsQueryOk
$eventsNet['events_truncated']         = [bool]$eventsTruncated
$eventsNet['events_oldest']            = [string]$eventsOldest
$eventsNet['wininet_proxy_enabled']    = [bool]$proxyEnabled
$eventsNet['wininet_proxy_server']     = Format-SanitizedProxy $rawProxyServer
$eventsNet['wininet_local_listening']  = $proxyPortListening
$eventsNet['env_proxy']                = Format-SanitizedProxy $rawEnvProxy
$eventsNet['env_proxy_local_listening']= $envProxyPortListening

# ============================================================================
# Assemble Root Payload
# ============================================================================
$sw.Stop()

$metaDict = New-Object System.Collections.Specialized.OrderedDictionary
$metaDict['computer']    = [string]$cs.Name
$metaDict['user']        = [string]$env:USERNAME
$metaDict['is_admin']    = [bool]$isInAdminGroup
$metaDict['is_elevated'] = [bool]$isElevated
$metaDict['elapsed_sec'] = [math]::Round($sw.Elapsed.TotalSeconds, 2)

$memPerf = Get-CimInstance Win32_PerfFormattedData_PerfOS_Memory -ErrorAction SilentlyContinue | Select-Object -First 1
$commitLimitGb = if ($os.TotalVirtualMemorySize -gt 0) { [math]::Round($os.TotalVirtualMemorySize / 1MB, 2) } else { 0.0 }
$commitUsedGb  = if ($os.TotalVirtualMemorySize -gt 0) { [math]::Round(($os.TotalVirtualMemorySize - $os.FreeVirtualMemory) / 1MB, 2) } else { 0.0 }
$commitPct     = if ($commitLimitGb -gt 0) { [math]::Round(($commitUsedGb / $commitLimitGb) * 100, 1) } else { 0.0 }
$nonpagedMb    = if ($memPerf -and $null -ne $memPerf.PoolNonpagedBytes) { [math]::Round($memPerf.PoolNonpagedBytes / 1MB, 1) } else { 0.0 }

$ramSticks = New-Object System.Collections.Generic.List[object]
Get-CimInstance Win32_PhysicalMemory -ErrorAction SilentlyContinue | ForEach-Object {
    $ro = New-Object System.Collections.Specialized.OrderedDictionary
    $ro['locator']        = [string]$_.DeviceLocator
    $ro['capacity_gb']    = if ($_.Capacity) { [math]::Round($_.Capacity / 1GB, 1) } else { 0.0 }
    $ro['speed_mhz']      = if ($null -ne $_.Speed) { [int]$_.Speed } else { 0 }
    $ro['configured_mhz'] = if ($null -ne $_.ConfiguredClockSpeed) { [int]$_.ConfiguredClockSpeed } else { 0 }
    $ramSticks.Add($ro)
}

$sysDict = New-Object System.Collections.Specialized.OrderedDictionary
$sysDict['os_caption']       = [string]$os.Caption
$sysDict['os_version']       = [string]$os.Version
$sysDict['os_build']         = [string]$os.BuildNumber
$sysDict['ram_total_gb']     = [math]::Round($cs.TotalPhysicalMemory / 1GB, 2)
$sysDict['ram_free_gb']      = [math]::Round($os.FreePhysicalMemory / 1MB, 2)
$sysDict['commit_used_gb']   = $commitUsedGb
$sysDict['commit_limit_gb']  = $commitLimitGb
$sysDict['commit_pct']       = $commitPct
$sysDict['nonpaged_pool_mb'] = $nonpagedMb
$sysDict['ram_sticks']       = $ramSticks.ToArray()
$sysDict['uptime_hours']     = if ($os.LastBootUpTime) { [math]::Round(((Get-Date) - $os.LastBootUpTime).TotalHours, 1) } else { 0.0 }

$payload = New-Object System.Collections.Specialized.OrderedDictionary
$payload['schema_version'] = '1.0'
$payload['type']           = 'perf'
$payload['collected_at']   = (Get-Date).ToString('yyyy-MM-ddTHH:mm:ssK')
$payload['meta']           = $metaDict
$payload['system']         = $sysDict
$payload['power_cpu']      = $powerCpu
$payload['storage_io']     = $storageIo
$payload['display_gpu']    = $displayGpu
$payload['security_bg']    = $securityBg
$payload['events_network'] = $eventsNet

$json = $payload | ConvertTo-Json -Depth 8
if (-not $json) {
    throw 'ConvertTo-Json returned empty output in perf_audit.ps1'
}
$utf8NoBom = New-Object System.Text.UTF8Encoding($false)
[System.IO.File]::WriteAllText($OutPath, $json, $utf8NoBom)
