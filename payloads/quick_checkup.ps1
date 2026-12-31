param(
    [Parameter(Mandatory=$true)]
    [string]$OutPath
)

$ErrorActionPreference = 'SilentlyContinue'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

function Expand-RegPath([string]$p) {
    if (-not $p) { return $null }
    return [Environment]::ExpandEnvironmentVariables($p)
}

function Format-SanitizedProxy([string]$Raw) {
    if (-not $Raw) { return '' }
    $s = $Raw.Trim()
    $s = $s -replace '(://)([^/@\s]+@)', '$1***@'
    $s = $s -replace '\?[^\s]*$', ''
    return $s
}

$os = Get-CimInstance Win32_OperatingSystem
$cs = Get-CimInstance Win32_ComputerSystem
$cpu = Get-CimInstance Win32_Processor | Select-Object -First 1
$up = (Get-Date) - $os.LastBootUpTime

$isInAdminGroup = ([Security.Principal.WindowsIdentity]::GetCurrent().Groups | Where-Object { $_.Value -eq 'S-1-5-32-544' }) -ne $null

$drives = @(Get-CimInstance Win32_LogicalDisk -Filter "DriveType=3" | ForEach-Object {
    $t = [math]::Round($_.Size / 1GB, 2)
    $f = [math]::Round($_.FreeSpace / 1GB, 2)
    $u = [math]::Round(($_.Size - $_.FreeSpace) / 1GB, 2)
    $pct = if ($_.Size -gt 0) { [math]::Round((($_.Size - $_.FreeSpace) / $_.Size) * 100, 1) } else { 0.0 }
    [ordered]@{
        drive   = $_.DeviceID
        label   = [string]$_.VolumeName
        fs      = [string]$_.FileSystem
        total_gb = $t
        used_gb  = $u
        free_gb  = $f
        used_pct = $pct
    }
})

$physDisks = @(Get-PhysicalDisk | ForEach-Object {
    [ordered]@{
        name        = [string]$_.FriendlyName
        media_type  = [string]$_.MediaType
        health      = [string]$_.HealthStatus
        status      = [string]$_.OperationalStatus
        size_gb     = [math]::Round($_.Size / 1GB, 0)
    }
})

$signedDrivers = @(Get-CimInstance Win32_PnPSignedDriver | Where-Object { $_.InfName })
$gpus = @(Get-CimInstance Win32_VideoController | ForEach-Object {
    $gn = $_.Name
    $match = $signedDrivers | Where-Object { $_.DeviceName -eq $gn -and $_.DeviceClass -eq 'DISPLAY' } | Select-Object -First 1
    [ordered]@{
        name         = [string]$gn
        driver_ver   = [string]$_.DriverVersion
        driver_date  = if ($_.DriverDate) { $_.DriverDate.ToString('yyyy-MM-dd') } else { '' }
        status       = [string]$_.Status
        error_code   = [int]$_.ConfigManagerErrorCode
        inf_name     = if ($match) { [string]$match.InfName } else { '' }
    }
})

$badDevices = @(Get-CimInstance Win32_PnPEntity | Where-Object { $_.ConfigManagerErrorCode -ne 0 } | ForEach-Object {
    [ordered]@{
        name       = [string]$_.Name
        class      = [string]$_.Class
        error_code = [int]$_.ConfigManagerErrorCode
    }
})

$shellReg = Get-ItemProperty -LiteralPath 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders'
$userShellFolders = [ordered]@{
    desktop   = Expand-RegPath ([string]$shellReg.Desktop)
    documents = Expand-RegPath ([string]$shellReg.Personal)
    pictures  = Expand-RegPath ([string]$shellReg.'My Pictures')
    videos    = Expand-RegPath ([string]$shellReg.'My Video')
    downloads = Expand-RegPath ([string]$shellReg.'{374DE290-123F-4565-9164-39C4925E467B}')
}

$pagefiles = @(Get-CimInstance Win32_PageFileUsage | ForEach-Object {
    [ordered]@{
        name         = [string]$_.Name
        allocated_mb = [int]$_.AllocatedBaseSize
        current_mb   = [int]$_.CurrentUsage
        peak_mb      = [int]$_.PeakUsage
    }
})

$hibSize = $null
if ([System.IO.File]::Exists('C:\hiberfil.sys')) {
    try { $hibSize = [math]::Round((New-Object System.IO.FileInfo('C:\hiberfil.sys')).Length / 1GB, 2) } catch {}
}
$swapSize = $null
if ([System.IO.File]::Exists('C:\swapfile.sys')) {
    try { $swapSize = [math]::Round((New-Object System.IO.FileInfo('C:\swapfile.sys')).Length / 1GB, 2) } catch {}
}
$shadowRaw = (vssadmin list shadowstorage /for=C: 2>&1) -join "`n"

$topRam = @(Get-Process | Sort-Object WorkingSet64 -Descending | Select-Object -First 15 | ForEach-Object {
    [ordered]@{
        name   = [string]$_.ProcessName
        pid    = [int]$_.Id
        ram_mb = [math]::Round($_.WorkingSet64 / 1MB, 1)
        cpu_s  = [math]::Round($_.CPU, 1)
    }
})

$busyNames = @('TiWorker', 'DISM', 'DismHost', 'TrustedInstaller', 'cleanmgr', 'pnputil')
$busyProcs = @(Get-Process | Where-Object { $busyNames -contains $_.ProcessName } | ForEach-Object {
    [ordered]@{
        name   = [string]$_.ProcessName
        pid    = [int]$_.Id
        cpu_s  = [math]::Round($_.CPU, 1)
        ram_mb = [math]::Round($_.WorkingSet64 / 1MB, 1)
    }
})

$startup = @(Get-CimInstance Win32_StartupCommand | ForEach-Object {
    [ordered]@{
        name     = [string]$_.Name
        location = [string]$_.Location
        command  = [string]$_.Command
    }
})

$since = (Get-Date).AddDays(-7)
$events = @(Get-WinEvent -FilterHashtable @{LogName='System'; Level=1,2; StartTime=$since} -MaxEvents 25 | ForEach-Object {
    $msg = ($_.Message -replace '\r?\n', ' ').Trim()
    if ($msg.Length -gt 180) { $msg = $msg.Substring(0, 180) }
    [ordered]@{
        time     = $_.TimeCreated.ToString('yyyy-MM-dd HH:mm:ss')
        level    = [int]$_.Level
        id       = [int]$_.Id
        provider = [string]$_.ProviderName
        message  = $msg
    }
})

$mp = Get-MpComputerStatus
$defender = [ordered]@{
    antivirus_enabled   = [bool]$mp.AntivirusEnabled
    realtime_enabled    = [bool]$mp.RealTimeProtectionEnabled
    sig_last_updated    = if ($mp.AntivirusSignatureLastUpdated) { $mp.AntivirusSignatureLastUpdated.ToString('yyyy-MM-dd HH:mm:ss') } else { '' }
}

$ips = @(Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.IPAddress -notlike '127.*' -and $_.IPAddress -notlike '169.254.*' } | ForEach-Object {
    [ordered]@{
        alias  = [string]$_.InterfaceAlias
        ip     = [string]$_.IPAddress
        prefix = [int]$_.PrefixLength
    }
})
$dns = @(Get-DnsClientServerAddress -AddressFamily IPv4 | Where-Object { $_.ServerAddresses.Count -gt 0 } | ForEach-Object {
    [ordered]@{
        alias   = [string]$_.InterfaceAlias
        servers = @($_.ServerAddresses)
    }
})
$inetReg = Get-ItemProperty -LiteralPath 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings'
$proxy = [ordered]@{
    enabled = ([int]$inetReg.ProxyEnable -eq 1)
    server  = Format-SanitizedProxy ([string]$inetReg.ProxyServer)
}
$etProcs = @(Get-Process | Where-Object { $_.ProcessName -match 'easytier' } | Select-Object -ExpandProperty ProcessName -Unique)

$audioSrv = Get-Service -Name 'Audiosrv' -ErrorAction SilentlyContinue
$epBuilder = Get-Service -Name 'AudioEndpointBuilder' -ErrorAction SilentlyContinue
$renderActive = @(Get-ChildItem -LiteralPath 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\MMDevices\Audio\Render' -ErrorAction SilentlyContinue | Where-Object { (Get-ItemProperty -LiteralPath $_.PSPath -ErrorAction SilentlyContinue).DeviceState -eq 1 }).Count
$captureActive = @(Get-ChildItem -LiteralPath 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\MMDevices\Audio\Capture' -ErrorAction SilentlyContinue | Where-Object { (Get-ItemProperty -LiteralPath $_.PSPath -ErrorAction SilentlyContinue).DeviceState -eq 1 }).Count
$audioUsbSummary = [ordered]@{
    audiosrv             = if ($audioSrv) { [string]$audioSrv.Status } else { 'Absent' }
    endpoint_builder     = if ($epBuilder) { [string]$epBuilder.Status } else { 'Absent' }
    active_render_count  = [int]$renderActive
    active_capture_count = [int]$captureActive
    usb_problem_count    = @($badDevices | Where-Object { $_.class -match 'USB|MEDIA|Audio|HID' }).Count
}

$payload = [ordered]@{
    schema_version = '1.0'
    type           = 'quick'
    collected_at   = (Get-Date).ToString('yyyy-MM-ddTHH:mm:ssK')
    meta = [ordered]@{
        computer = [string]$cs.Name
        user     = [string]$env:USERNAME
        is_admin = [bool]$isInAdminGroup
    }
    system = [ordered]@{
        os_caption     = [string]$os.Caption
        os_version     = [string]$os.Version
        os_build       = [string]$os.BuildNumber
        cpu_name       = if ($cpu) { ([string]$cpu.Name).Trim() } else { '' }
        cpu_cores      = if ($cpu) { [int]$cpu.NumberOfCores } else { 0 }
        cpu_threads    = if ($cpu) { [int]$cpu.NumberOfLogicalProcessors } else { 0 }
        ram_total_gb   = [math]::Round($cs.TotalPhysicalMemory / 1GB, 2)
        ram_free_gb    = [math]::Round($os.FreePhysicalMemory / 1MB, 2)
        uptime_hours   = [math]::Round($up.TotalHours, 1)
        last_boot      = if ($os.LastBootUpTime) { $os.LastBootUpTime.ToString('yyyy-MM-dd HH:mm:ss') } else { '' }
    }
    drives              = $drives
    physical_disks      = $physDisks
    gpus                = $gpus
    problem_devices     = $badDevices
    user_shell_folders  = $userShellFolders
    pagefile_power = [ordered]@{
        pagefiles          = $pagefiles
        hiberfil_gb        = $hibSize
        swapfile_gb        = $swapSize
        shadow_storage_raw = $shadowRaw
    }
    top_ram_procs       = $topRam
    busy_cleanup_procs  = $busyProcs
    startup_items       = $startup
    critical_events_7d  = $events
    defender            = $defender
    audio_usb_summary   = $audioUsbSummary
    network = [ordered]@{
        ipv4           = $ips
        dns            = $dns
        system_proxy   = $proxy
        easytier_procs = $etProcs
    }
}

$json = $payload | ConvertTo-Json -Depth 8
$utf8NoBom = New-Object System.Text.UTF8Encoding($false)
[System.IO.File]::WriteAllText($OutPath, $json, $utf8NoBom)
