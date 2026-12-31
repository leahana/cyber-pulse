$ErrorActionPreference = 'SilentlyContinue'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$verFile = Join-Path $here 'VERSION'
$kitVersion = if (Test-Path -LiteralPath $verFile) { (Get-Content -LiteralPath $verFile -Raw).Trim() } else { 'unknown' }
$DoctorKeyTag = '{{DOCTOR_KEY_TAG}}'

Write-Host ("=== 赛博义诊受助端安全撤场 v{0} ===" -f $kitVersion) -ForegroundColor Cyan

$principal = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    Write-Host "[错误] 请右键使用「以管理员身份运行」stop-support.bat！" -ForegroundColor Red
    Read-Host "按回车键退出"
    exit 1
}

Write-Host "[1/4] 正在停止并禁用 SSH 服务..." -ForegroundColor Cyan
if (Get-Service sshd -ErrorAction SilentlyContinue) {
    Stop-Service sshd -Force
    Set-Service -Name sshd -StartupType Disabled
}

Write-Host "[2/4] 正在移除临时防火墙规则..." -ForegroundColor Cyan
Remove-NetFirewallRule -Name 'EasyTier-CyberClinic-SSH' -ErrorAction SilentlyContinue

Write-Host ("[3/4] 正在移除临时协助公钥（{0}）..." -f $DoctorKeyTag) -ForegroundColor Cyan
if ($DoctorKeyTag -and $DoctorKeyTag -notmatch '\{\{') {
    $pat = [regex]::Escape($DoctorKeyTag)
    foreach ($f in @("$env:ProgramData\ssh\administrators_authorized_keys", "$HOME\.ssh\authorized_keys")) {
        if (Test-Path -LiteralPath $f) {
            $kept = @(Get-Content -LiteralPath $f | Where-Object { $_ -notmatch $pat })
            if ($kept.Count -eq 0) {
                Remove-Item -LiteralPath $f -Force
            } else {
                Set-Content -LiteralPath $f -Value $kept -Encoding ascii
            }
        }
    }
}

Write-Host "[4/4] 正在清理可能残留的临时体检文件..." -ForegroundColor Cyan
Get-ChildItem -LiteralPath 'C:\Users\Public' -Filter 'cyberbox_*' -ErrorAction SilentlyContinue |
    Remove-Item -Recurse -Force -ErrorAction SilentlyContinue

Write-Host ""
Write-Host ("================ 已安全撤场 (v{0}) ================" -f $kitVersion) -ForegroundColor Green
$svc = Get-Service sshd -ErrorAction SilentlyContinue
if ($svc) {
    Write-Host ("SSH 服务状态 : {0} ({1})" -f $svc.Status, $svc.StartType)
} else {
    Write-Host "SSH 服务状态 : 未安装"
}
$listen = Get-NetTCPConnection -LocalPort 22 -State Listen -ErrorAction SilentlyContinue
Write-Host ("22 端口监听  : {0}" -f ([bool]$listen))
Write-Host "已移除防火墙放行规则、临时公钥与临时文件。" -ForegroundColor Green
Write-Host "===================================================" -ForegroundColor Green
Read-Host "按回车键关闭本窗口"
