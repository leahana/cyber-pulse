param(
    [Parameter(Mandatory=$true)]
    [string]$OutPath
)

$ErrorActionPreference = 'SilentlyContinue'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$sw = [System.Diagnostics.Stopwatch]::StartNew()

$cs = Get-CimInstance Win32_ComputerSystem
$os = Get-CimInstance Win32_OperatingSystem
$isInAdminGroup = ([Security.Principal.WindowsIdentity]::GetCurrent().Groups | Where-Object { $_.Value -eq 'S-1-5-32-544' }) -ne $null
$principal = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
$isElevated = $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
$sessionId = (Get-Process -Id $PID).SessionId

# ============================================================================
# 1. Audio Services & audiodg Process Health
# ============================================================================
$audioSrv = Get-Service -Name 'Audiosrv' -ErrorAction SilentlyContinue
$epBuilder = Get-Service -Name 'AudioEndpointBuilder' -ErrorAction SilentlyContinue
$audiodg = Get-Process -Name 'audiodg' -ErrorAction SilentlyContinue | Select-Object -First 1

$svcDict = New-Object System.Collections.Specialized.OrderedDictionary
$svcDict['audiosrv_status']         = if ($audioSrv) { [string]$audioSrv.Status } else { 'Absent' }
$svcDict['audiosrv_start']          = if ($audioSrv) { [string]$audioSrv.StartType } else { 'Absent' }
$svcDict['endpoint_builder_status'] = if ($epBuilder) { [string]$epBuilder.Status } else { 'Absent' }
$svcDict['audiodg_running']         = ($null -ne $audiodg)
$svcDict['audiodg_handles']         = if ($audiodg) { [int]$audiodg.HandleCount } else { 0 }
$svcDict['audiodg_ram_mb']          = if ($audiodg) { [math]::Round($audiodg.WorkingSet64 / 1MB, 1) } else { 0.0 }

# ============================================================================
# 2. Active MMDevices Render & Capture Endpoints + APO SysFx Status
# ============================================================================
function Get-ActiveAudioEndpoints([string]$Flow) {
    $out = New-Object System.Collections.Generic.List[object]
    $root = "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\MMDevices\Audio\$Flow"
    if (-not (Test-Path -LiteralPath $root)) {
        return ,($out.ToArray())
    }
    foreach ($sub in @(Get-ChildItem -LiteralPath $root -ErrorAction SilentlyContinue)) {
        $item = Get-ItemProperty -LiteralPath $sub.PSPath -ErrorAction SilentlyContinue
        if (-not $item -or [int]$item.DeviceState -ne 1) { continue }
        $props = Get-ItemProperty -LiteralPath "$($sub.PSPath)\Properties" -ErrorAction SilentlyContinue
        $fx    = Get-ItemProperty -LiteralPath "$($sub.PSPath)\FxProperties" -ErrorAction SilentlyContinue
        $epName  = if ($props) { [string]$props.'{a45c254e-df1c-4efd-8020-67d146a850e0},2' } else { '' }
        $adapter = if ($props) { [string]$props.'{b3f8fa53-0004-438e-9003-51a46e139bfc},6' } else { '' }
        $disFx   = if ($fx) { $fx.'{1da5d803-d492-4edd-8c23-e0c0ffee7f0e},5' } else { $null }

        $transport = 'other'
        $combined = "$epName $adapter"
        if ($combined -match 'NVIDIA High Definition|AMD High Definition|Intel\(R\) Display Audio|HD Audio Driver for Display') {
            $transport = 'display_dp_hdmi'
        } elseif ($combined -match 'USB|Wireless|HyperX|Razer|Logitech|SteelSeries|ROG|Corsair') {
            $transport = 'usb_or_wireless_dongle'
        } elseif ($combined -match 'Bluetooth|Hands-Free|AirPods|WH-1000|WF-1000') {
            $transport = 'bluetooth'
        } elseif ($combined -match 'Virtual|VB-Audio|Voicemeeter|Steam Streaming|Oculus|Sonar|Broadcast') {
            $transport = 'virtual'
        } elseif ($combined -match 'Realtek|High Definition Audio Device') {
            $transport = 'onboard_analog_spdif'
        }

        $eo = New-Object System.Collections.Specialized.OrderedDictionary
        $eo['endpoint_name']  = $epName
        $eo['adapter_name']   = $adapter
        $eo['transport']      = $transport
        $eo['sysfx_disabled'] = if ($null -ne $disFx) { ([int]$disFx -eq 1) } else { $null }
        $out.Add($eo)
    }
    return ,($out.ToArray())
}

$renderEps  = Get-ActiveAudioEndpoints 'Render'
$captureEps = Get-ActiveAudioEndpoints 'Capture'

# ============================================================================
# 3. USB Hub & Audio/HID Receiver Parent-Child Topology Snapshot (Vectorized)
# ============================================================================
$usbNodes = New-Object System.Collections.Generic.List[object]
$rawPnp = @(Get-PnpDevice -PresentOnly -Class @('USB', 'MEDIA', 'AudioEndpoint', 'HIDClass') -ErrorAction SilentlyContinue)
$pnpList = @($rawPnp | Where-Object {
    $_.Class -in @('USB', 'MEDIA', 'AudioEndpoint') -or
    ($_.Class -eq 'HIDClass' -and ($_.FriendlyName -match 'headset|audio|wireless|consumer|耳机|音频' -or $_.Status -ne 'OK'))
})

$propsByIid = @{}
if ($pnpList.Count -gt 0) {
    $allIids = @($pnpList | ForEach-Object { [string]$_.InstanceId })
    @(Get-PnpDeviceProperty -InstanceId $allIids -KeyName @(
        'DEVPKEY_Device_Parent',
        'DEVPKEY_Device_Children',
        'DEVPKEY_Device_ProblemCode',
        'DEVPKEY_Device_LastArrivalDate',
        'DEVPKEY_Device_LocationInfo'
    ) -ErrorAction SilentlyContinue) | ForEach-Object {
        $k = [string]$_.InstanceId
        if (-not $propsByIid.ContainsKey($k)) {
            $propsByIid[$k] = @{}
        }
        $propsByIid[$k][$_.KeyName] = $_.Data
    }
}

foreach ($d in $pnpList) {
    $iid = [string]$d.InstanceId
    $propBag = if ($propsByIid.ContainsKey($iid)) { $propsByIid[$iid] } else { @{} }

    $regParams = Get-ItemProperty -LiteralPath "HKLM:\SYSTEM\CurrentControlSet\Enum\$iid\Device Parameters" `
        -Name EnumerationRetryCount, DeviceSelectiveSuspended -ErrorAction SilentlyContinue

    $childrenArr = @()
    if ($null -ne $propBag['DEVPKEY_Device_Children']) {
        $childrenArr = @($propBag['DEVPKEY_Device_Children'] | ForEach-Object { [string]$_ })
    }
    $arrivalStr = ''
    if ($propBag['DEVPKEY_Device_LastArrivalDate'] -is [DateTime]) {
        $arrivalStr = ([DateTime]$propBag['DEVPKEY_Device_LastArrivalDate']).ToString('yyyy-MM-dd HH:mm:ss')
    }

    $no = New-Object System.Collections.Specialized.OrderedDictionary
    $no['class']              = [string]$d.Class
    $no['friendly_name']      = [string]$d.FriendlyName
    $no['status']             = [string]$d.Status
    $no['instance_id']        = $iid
    $no['parent_id']          = [string]$propBag['DEVPKEY_Device_Parent']
    $no['children_count']     = [int]$childrenArr.Count
    $no['location_info']      = [string]$propBag['DEVPKEY_Device_LocationInfo']
    $no['last_arrival']       = $arrivalStr
    $no['problem_code']       = if ($null -ne $propBag['DEVPKEY_Device_ProblemCode']) { [int]$propBag['DEVPKEY_Device_ProblemCode'] } else { 0 }
    $no['retry_count']        = if ($regParams -and $null -ne $regParams.EnumerationRetryCount) { [int]$regParams.EnumerationRetryCount } else { $null }
    $no['selective_suspend']  = if ($regParams -and $null -ne $regParams.DeviceSelectiveSuspended) { [int]$regParams.DeviceSelectiveSuspended } else { $null }
    $usbNodes.Add($no)
}

# ============================================================================
# 4. Recent 48h Audio & PnP Event Summary
# ============================================================================
$since48h = (Get-Date).AddHours(-48)
$audioEvCount = @(Get-WinEvent -FilterHashtable @{
    LogName   = 'Microsoft-Windows-Audio/Operational'
    StartTime = $since48h
} -MaxEvents 100 -ErrorAction SilentlyContinue).Count

$pnpWarnEvents = New-Object System.Collections.Generic.List[object]
@(Get-WinEvent -FilterHashtable @{
    LogName   = 'System'
    StartTime = $since48h
} -MaxEvents 250 -ErrorAction SilentlyContinue) | Where-Object {
    $_.ProviderName -match 'USB|Audio|NVHDA|IntcDAud|Kernel-PnP|UserPnp' -and $_.Level -le 3
} | Select-Object -First 25 | ForEach-Object {
    $msg = ($_.Message -replace '\r?\n', ' ').Trim()
    if ($msg.Length -gt 160) { $msg = $msg.Substring(0, 160) }
    $pe = New-Object System.Collections.Specialized.OrderedDictionary
    $pe['time']     = $_.TimeCreated.ToString('yyyy-MM-dd HH:mm:ss')
    $pe['provider'] = [string]$_.ProviderName
    $pe['id']       = [int]$_.Id
    $pe['level']    = [int]$_.Level
    $pe['message']  = $msg
    $pnpWarnEvents.Add($pe)
}

$sw.Stop()

$metaDict = New-Object System.Collections.Specialized.OrderedDictionary
$metaDict['computer']    = [string]$cs.Name
$metaDict['user']        = [string]$env:USERNAME
$metaDict['is_admin']    = [bool]$isInAdminGroup
$metaDict['is_elevated'] = [bool]$isElevated
$metaDict['session_id']  = [int]$sessionId
$metaDict['interactive'] = ([int]$sessionId -gt 0)
$metaDict['elapsed_sec'] = [math]::Round($sw.Elapsed.TotalSeconds, 2)

$sysDict = New-Object System.Collections.Specialized.OrderedDictionary
$sysDict['os_caption']   = [string]$os.Caption
$sysDict['os_build']     = [string]$os.BuildNumber
$sysDict['uptime_hours'] = if ($os.LastBootUpTime) { [math]::Round(((Get-Date) - $os.LastBootUpTime).TotalHours, 1) } else { 0.0 }

$eventsDict = New-Object System.Collections.Specialized.OrderedDictionary
$eventsDict['audio_operational_48h_sample_count'] = [int]$audioEvCount
$eventsDict['usb_audio_warnings_48h']             = $pnpWarnEvents.ToArray()

$payload = New-Object System.Collections.Specialized.OrderedDictionary
$payload['schema_version']    = '1.0'
$payload['type']              = 'audio_usb'
$payload['collected_at']      = (Get-Date).ToString('yyyy-MM-ddTHH:mm:ssK')
$payload['meta']              = $metaDict
$payload['system']            = $sysDict
$payload['services']          = $svcDict
$payload['render_endpoints']  = $renderEps
$payload['capture_endpoints'] = $captureEps
$payload['pnp_usb_nodes']     = $usbNodes.ToArray()
$payload['events']            = $eventsDict

$json = $payload | ConvertTo-Json -Depth 8
if (-not $json) {
    throw 'ConvertTo-Json returned empty output in audio_usb_audit.ps1'
}
$utf8NoBom = New-Object System.Text.UTF8Encoding($false)
[System.IO.File]::WriteAllText($OutPath, $json, $utf8NoBom)
