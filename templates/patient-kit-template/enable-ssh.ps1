param(
    [switch]$SelfCheck
)

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$verFile = Join-Path $here 'VERSION'
$kitVersion = if (Test-Path -LiteralPath $verFile) { (Get-Content -LiteralPath $verFile -Raw).Trim() } else { 'unknown' }

$AllowedSubnetCidr = '{{EASYTIER_SUBNET_CIDR}}'
$SubnetWildcard    = '{{EASYTIER_SUBNET_WILDCARD}}'
$DoctorPubKey      = '{{DOCTOR_SSH_PUBKEY}}'
$DoctorKeyTag      = '{{DOCTOR_KEY_TAG}}'
$FirewallRuleName  = 'EasyTier-CyberClinic-SSH'

Write-Host ("=== 赛博义诊受助端临时通道 v{0} ===" -f $kitVersion) -ForegroundColor Cyan

if ($DoctorPubKey -match '\{\{' -or $AllowedSubnetCidr -match '\{\{') {
    Write-Host "[错误] 本协助包尚处于空白模板状态，请主治端先运行 cyberbox.py render-patient-kit 注入自己的公钥与虚拟网段后再分发！" -ForegroundColor Red
    Read-Host "按回车键退出"
    exit 1
}

function Get-OpenSshState {
    $svc = Get-Service sshd -ErrorAction SilentlyContinue
    $sysExe = "$env:WINDIR\System32\OpenSSH\sshd.exe"
    $pfExe  = "$env:ProgramFiles\OpenSSH\sshd.exe"
    $imgPath = ''
    if ($svc) {
        try {
            $cim = Get-CimInstance Win32_Service -Filter "Name='sshd'" -ErrorAction SilentlyContinue
            if ($cim) { $imgPath = $cim.PathName }
        } catch {}
    }
    return [PSCustomObject]@{
        ServiceExists = [bool]$svc
        Status        = if ($svc) { [string]$svc.Status } else { 'Absent' }
        StartType     = if ($svc) { [string]$svc.StartType } else { 'Absent' }
        PathName      = $imgPath
        HasSystemExe  = (Test-Path -LiteralPath $sysExe)
        HasProgramExe = (Test-Path -LiteralPath $pfExe)
    }
}

function Get-EasyTierInfo {
    $etIps = @(Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue |
        Where-Object { $_.IPAddress -like $SubnetWildcard } |
        Select-Object -ExpandProperty IPAddress)
    $etProcs = @(Get-Process -ErrorAction SilentlyContinue |
        Where-Object { $_.ProcessName -match 'easytier' } |
        Select-Object -ExpandProperty ProcessName -Unique)
    return [PSCustomObject]@{
        IPs       = $etIps
        Processes = $etProcs
    }
}

function Test-KitManifest {
    $mf = Join-Path $here 'manifest.json'
    if (-not (Test-Path -LiteralPath $mf)) {
        Write-Host "[自检] 未找到 manifest.json（跳过完整性校验）" -ForegroundColor Yellow
        return $true
    }
    try {
        $data = Get-Content -LiteralPath $mf -Raw -Encoding UTF8 | ConvertFrom-Json
        $ok = $true
        foreach ($prop in $data.files.PSObject.Properties) {
            $rel = $prop.Name
            $expected = $prop.Value
            $full = Join-Path $here $rel
            if (-not (Test-Path -LiteralPath $full)) {
                Write-Host ("[自检][缺失] {0}" -f $rel) -ForegroundColor Red
                $ok = $false
                continue
            }
            $actual = (Get-FileHash -LiteralPath $full -Algorithm SHA256).Hash.ToLowerInvariant()
            if ($actual -ne $expected.ToLowerInvariant()) {
                Write-Host ("[自检][哈希不符] {0}" -f $rel) -ForegroundColor Red
                $ok = $false
            }
        }
        if ($ok) {
            Write-Host ("[自检] manifest.json 校验通过（包版本 v{0}）" -f $data.version) -ForegroundColor Green
        }
        return $ok
    } catch {
        Write-Host ("[自检] manifest.json 解析失败：{0}" -f $_.Exception.Message) -ForegroundColor Yellow
        return $false
    }
}

function Find-OpenSshZip {
    $candidates = @(
        (Join-Path $here 'OpenSSH-Win64.zip'),
        (Join-Path ([Environment]::GetFolderPath('Desktop')) 'OpenSSH-Win64.zip'),
        "$HOME\Desktop\OpenSSH-Win64.zip",
        "$HOME\Downloads\OpenSSH-Win64.zip"
    )
    return ($candidates | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1)
}

$isInAdminGroup = ([Security.Principal.WindowsIdentity]::GetCurrent().Groups | Where-Object { $_.Value -eq 'S-1-5-32-544' }) -ne $null

if ($SelfCheck) {
    Write-Host "[模式] 只读自检（不会修改系统）" -ForegroundColor Cyan
    [void](Test-KitManifest)
    $ssh = Get-OpenSshState
    $et = Get-EasyTierInfo
    $zip = Find-OpenSshZip
    $listen = [bool](Get-NetTCPConnection -LocalPort 22 -State Listen -ErrorAction SilentlyContinue)
    $rule = Get-NetFirewallRule -Name $FirewallRuleName -ErrorAction SilentlyContinue

    Write-Host ("主机名 / 用户 : {0} / {1} (管理员组: {2})" -f $env:COMPUTERNAME, $env:USERNAME, $isInAdminGroup)
    Write-Host ("PowerShell    : {0}" -f $PSVersionTable.PSVersion)
    Write-Host ("OpenSSH 服务  : {0} ({1}) Path={2}" -f $ssh.Status, $ssh.StartType, $ssh.PathName)
    Write-Host ("OpenSSH 文件  : System32={0}, ProgramFiles={1}, 离线包={2}" -f $ssh.HasSystemExe, $ssh.HasProgramExe, $(if ($zip) { $zip } else { '未找到' }))
    Write-Host ("22 端口监听   : {0}" -f $listen)
    Write-Host ("防火墙规则    : {0}" -f $(if ($rule) { "$($rule.Name) (Enabled=$($rule.Enabled))" } else { '未创建' }))
    Write-Host ("EasyTier IP   : {0}" -f $(if ($et.IPs.Count -gt 0) { $et.IPs -join ', ' } else { '未检测到虚拟网卡 IP' }))
    Write-Host ("EasyTier 进程 : {0}" -f $(if ($et.Processes.Count -gt 0) { $et.Processes -join ', ' } else { '未检测到' }))
    if ($et.IPs.Count -eq 0 -and $et.Processes.Count -gt 0) {
        Write-Host "[提示] 检测到 EasyTier 进程但无对应虚拟网卡地址，可能是无网卡(--no-tun)模式。" -ForegroundColor Yellow
    }
    Read-Host "自检完成，按回车键退出"
    exit 0
}

$principal = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    Write-Host "[错误] 请右键使用「以管理员身份运行」start-support.bat！" -ForegroundColor Red
    Read-Host "按回车键退出"
    exit 1
}

[void](Test-KitManifest)

$sshState = Get-OpenSshState
$usableExisting = $sshState.ServiceExists -and ($sshState.HasSystemExe -or $sshState.HasProgramExe)

if ($usableExisting) {
    $srcLabel = if ($sshState.PathName -match 'System32') { '系统自带 OpenSSH' } else { 'Program Files\OpenSSH' }
    Write-Host ("[1/4] 检测到已安装 {0}，直接复用跳过解压。" -f $srcLabel) -ForegroundColor Green
} else {
    $z = Find-OpenSshZip
    if (-not $z) {
        Write-Host "[错误] 未找到 OpenSSH-Win64.zip，请确保它与本脚本在同一目录。" -ForegroundColor Red
        Read-Host "按回车键退出"
        exit 1
    }
    Write-Host ("[1/4] 正在离线解压安装 OpenSSH ({0}) ..." -f $z) -ForegroundColor Cyan
    Stop-Service sshd -ErrorAction SilentlyContinue
    Expand-Archive -LiteralPath $z -DestinationPath "$env:ProgramFiles\" -Force
    if (Test-Path "$env:ProgramFiles\OpenSSH-Win64") {
        if (Test-Path "$env:ProgramFiles\OpenSSH") {
            Remove-Item "$env:ProgramFiles\OpenSSH" -Recurse -Force
        }
        Rename-Item "$env:ProgramFiles\OpenSSH-Win64" "OpenSSH"
    }
    & "$env:ProgramFiles\OpenSSH\install-sshd.ps1"
}

Write-Host "[2/4] 正在启动 SSH 服务（Manual 手动模式，重启不自启）..." -ForegroundColor Cyan
Set-Service -Name sshd -StartupType Manual
Start-Service sshd

Write-Host ("[3/4] 配置防火墙（仅放行虚拟网段 {0} 的 TCP 22）..." -f $AllowedSubnetCidr) -ForegroundColor Cyan
Remove-NetFirewallRule -Name $FirewallRuleName -ErrorAction SilentlyContinue
New-NetFirewallRule -Name $FirewallRuleName -DisplayName $FirewallRuleName `
    -Direction Inbound -Protocol TCP -LocalPort 22 -RemoteAddress $AllowedSubnetCidr -Profile Any -Action Allow | Out-Null

Write-Host ("[4/4] 写入临时协助公钥（{0}）..." -f $DoctorKeyTag) -ForegroundColor Cyan
if ($isInAdminGroup) {
    $f = "$env:ProgramData\ssh\administrators_authorized_keys"
    New-Item -ItemType Directory -Force -Path (Split-Path $f) | Out-Null
    if (-not (Test-Path -LiteralPath $f) -or -not (Select-String -LiteralPath $f -Pattern ([regex]::Escape($DoctorKeyTag)) -Quiet)) {
        Add-Content -LiteralPath $f -Value $DoctorPubKey -Encoding ascii
    }
    # Use universal SIDs so icacls works across Chinese, English, and all localized Windows editions
    icacls $f /inheritance:r /grant "*S-1-5-32-544:F" /grant "*S-1-5-18:F" | Out-Null
} else {
    $sshDir = Join-Path $HOME ".ssh"
    $f = Join-Path $sshDir "authorized_keys"
    New-Item -ItemType Directory -Force -Path $sshDir | Out-Null
    if (-not (Test-Path -LiteralPath $f) -or -not (Select-String -LiteralPath $f -Pattern ([regex]::Escape($DoctorKeyTag)) -Quiet)) {
        Add-Content -LiteralPath $f -Value $DoctorPubKey -Encoding ascii
    }
    icacls $f /inheritance:r /grant "$($env:USERNAME):(F)" /grant "*S-1-5-18:F" | Out-Null
}

Write-Host ""
Write-Host ("================ 临时协助已开启 (v{0}) ================" -f $kitVersion) -ForegroundColor Green
$svc = Get-Service sshd
$listen = Get-NetTCPConnection -LocalPort 22 -State Listen -ErrorAction SilentlyContinue
$et = Get-EasyTierInfo

Write-Host ("SSH 服务状态 : {0} ({1})" -f $svc.Status, $svc.StartType)
Write-Host ("22 端口监听  : {0}" -f ([bool]$listen))
Write-Host ("主机名       : {0}" -f $env:COMPUTERNAME) -ForegroundColor Cyan
Write-Host ("USER         : {0}" -f $env:USERNAME) -ForegroundColor Cyan

if ($et.IPs.Count -gt 0) {
    Write-Host ("EasyTier IP  : {0}" -f ($et.IPs -join ', ')) -ForegroundColor Cyan
    Write-Host ""
    Write-Host "把下面这行发给协助你的朋友即可：" -ForegroundColor Yellow
    Write-Host ("  KIT=v{0}  IP={1}  USER={2}  HOST={3}" -f $kitVersion, $et.IPs[0], $env:USERNAME, $env:COMPUTERNAME) -ForegroundColor White
} else {
    Write-Host "EasyTier IP  : 未检测到虚拟网卡 IP（若已连接无网卡模式，请把 EasyTier 界面显示的虚拟 IP 发给对方）" -ForegroundColor Yellow
    Write-Host ("  KIT=v{0}  USER={1}  HOST={2}" -f $kitVersion, $env:USERNAME, $env:COMPUTERNAME) -ForegroundColor White
}
Write-Host ""
Write-Host "排查结束后，请务必双击 stop-support.bat 一键关闭并撤场。" -ForegroundColor Green
Write-Host "=======================================================" -ForegroundColor Green
Read-Host "按回车键关闭本窗口"
