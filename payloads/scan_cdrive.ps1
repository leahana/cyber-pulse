param(
    [Parameter(Mandatory=$true)]
    [string]$OutPath,

    [switch]$SkipDism,

    [string]$TargetsFile = ''
)

$ErrorActionPreference = 'SilentlyContinue'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$sw = [System.Diagnostics.Stopwatch]::StartNew()

Add-Type -TypeDefinition @"
using System;
using System.IO;
using System.Collections.Generic;

public class SinglePassScanner {
    public struct FileEntry {
        public string Path;
        public long Size;
    }

    public class BucketStat {
        public string Path;
        public long Bytes;
        public long Files;
    }

    private struct StackFrame {
        public string DirPath;
        public List<int> BucketIndices;
    }

    public long TotalBytes = 0;
    public long TotalFiles = 0;
    public long SkippedErrors = 0;
    public List<FileEntry> LargeFiles = new List<FileEntry>();
    public List<FileEntry> MediaArchives = new List<FileEntry>();
    public Dictionary<string, BucketStat> TrackedBuckets = new Dictionary<string, BucketStat>(StringComparer.OrdinalIgnoreCase);

    private static string NormalizePath(string p) {
        if (string.IsNullOrEmpty(p)) return "";
        string n = p.TrimEnd('\\');
        if (n.Length == 2 && n[1] == ':') n += "\\";
        return n;
    }

    private static bool IsLargeSkip(string path, string[] skipPrefixes) {
        if (skipPrefixes == null) return false;
        for (int i = 0; i < skipPrefixes.Length; i++) {
            if (path.StartsWith(skipPrefixes[i], StringComparison.OrdinalIgnoreCase)) return true;
        }
        return false;
    }

    private static bool IsMediaArchive(string fileName) {
        string ext = Path.GetExtension(fileName);
        if (string.IsNullOrEmpty(ext)) return false;
        ext = ext.ToLowerInvariant();
        return ext == ".vhdx" || ext == ".vhd" || ext == ".vmdk" || ext == ".iso" ||
               ext == ".wim" || ext == ".esd" || ext == ".zip" || ext == ".7z" ||
               ext == ".rar" || ext == ".mp4" || ext == ".mkv" || ext == ".mov";
    }

    public void Scan(
        string root,
        string[] expandParents,
        string[] exactTargets,
        string[] largeSkipPrefixes,
        long largeMinBytes,
        long mediaMinBytes
    ) {
        Dictionary<string, bool> expandSet = new Dictionary<string, bool>(StringComparer.OrdinalIgnoreCase);
        if (expandParents != null) {
            for (int i = 0; i < expandParents.Length; i++) {
                string np = NormalizePath(expandParents[i]);
                if (np.Length > 0) expandSet[np] = true;
            }
        }

        List<BucketStat> bucketList = new List<BucketStat>();
        Dictionary<string, int> bucketIndexByPath = new Dictionary<string, int>(StringComparer.OrdinalIgnoreCase);

        if (exactTargets != null) {
            for (int i = 0; i < exactTargets.Length; i++) {
                string np = NormalizePath(exactTargets[i]);
                if (np.Length > 0 && !bucketIndexByPath.ContainsKey(np)) {
                    BucketStat bs = new BucketStat { Path = np, Bytes = 0, Files = 0 };
                    bucketIndexByPath[np] = bucketList.Count;
                    bucketList.Add(bs);
                    TrackedBuckets[np] = bs;
                }
            }
        }

        Stack<StackFrame> stack = new Stack<StackFrame>();
        string normRoot = NormalizePath(root);
        List<int> rootBuckets = new List<int>();
        if (bucketIndexByPath.ContainsKey(normRoot)) {
            rootBuckets.Add(bucketIndexByPath[normRoot]);
        }
        stack.Push(new StackFrame { DirPath = normRoot, BucketIndices = rootBuckets });

        while (stack.Count > 0) {
            StackFrame frame = stack.Pop();
            string current = frame.DirPath;
            List<int> active = frame.BucketIndices;
            bool shouldExpand = expandSet.ContainsKey(current);
            bool skipLarge = IsLargeSkip(current, largeSkipPrefixes);

            string[] files = null;
            try {
                files = Directory.GetFiles(current);
            } catch {
                SkippedErrors++;
            }

            if (files != null) {
                for (int i = 0; i < files.Length; i++) {
                    try {
                        FileInfo fi = new FileInfo(files[i]);
                        if ((fi.Attributes & FileAttributes.ReparsePoint) != 0) continue;
                        long len = fi.Length;
                        TotalBytes += len;
                        TotalFiles++;

                        for (int b = 0; b < active.Count; b++) {
                            bucketList[active[b]].Bytes += len;
                            bucketList[active[b]].Files++;
                        }

                        if (!skipLarge && len >= largeMinBytes) {
                            LargeFiles.Add(new FileEntry { Path = files[i], Size = len });
                        }
                        if (!current.StartsWith("C:\\Windows", StringComparison.OrdinalIgnoreCase) &&
                            len >= mediaMinBytes && IsMediaArchive(files[i])) {
                            MediaArchives.Add(new FileEntry { Path = files[i], Size = len });
                        }
                    } catch {
                        SkippedErrors++;
                    }
                }
            }

            string[] dirs = null;
            try {
                dirs = Directory.GetDirectories(current);
            } catch {
                SkippedErrors++;
            }

            if (dirs != null) {
                for (int i = 0; i < dirs.Length; i++) {
                    try {
                        string sub = dirs[i];
                        FileAttributes attr = File.GetAttributes(sub);
                        if ((attr & FileAttributes.ReparsePoint) != 0) continue;

                        string normSub = NormalizePath(sub);
                        List<int> childActive = active;

                        int matchedIdx = -1;
                        bool hasExact = bucketIndexByPath.TryGetValue(normSub, out matchedIdx);
                        if (hasExact || shouldExpand) {
                            childActive = new List<int>(active);
                            if (hasExact) {
                                if (!childActive.Contains(matchedIdx)) {
                                    childActive.Add(matchedIdx);
                                }
                            } else {
                                BucketStat bs = new BucketStat { Path = normSub, Bytes = 0, Files = 0 };
                                int idx = bucketList.Count;
                                bucketList.Add(bs);
                                bucketIndexByPath[normSub] = idx;
                                TrackedBuckets[normSub] = bs;
                                childActive.Add(idx);
                            }
                        }

                        stack.Push(new StackFrame { DirPath = normSub, BucketIndices = childActive });
                    } catch {
                        SkippedErrors++;
                    }
                }
            }
        }

        LargeFiles.Sort(delegate(FileEntry a, FileEntry b) { return b.Size.CompareTo(a.Size); });
        MediaArchives.Sort(delegate(FileEntry a, FileEntry b) { return b.Size.CompareTo(a.Size); });
    }
}
"@

function Expand-RegPath([string]$p) {
    if (-not $p) { return $null }
    return [Environment]::ExpandEnvironmentVariables($p)
}

function Convert-StatMapToList {
    param(
        [Parameter(Mandatory=$true)]$Dict,
        [Parameter(Mandatory=$true)][string]$Parent,
        [int]$Top = 30,
        [double]$MinMB = 20
    )
    $parentNorm = $Parent.TrimEnd('\')
    $raw = New-Object System.Collections.Generic.List[object]
    foreach ($kv in $Dict.GetEnumerator()) {
        $p = [string]$kv.Key
        $dirParent = $null
        try {
            $dirParent = [System.IO.Path]::GetDirectoryName($p)
        } catch {
            continue
        }
        if (-not $dirParent) { continue }
        if ($dirParent.TrimEnd('\') -ieq $parentNorm) {
            $bytes = [long]$kv.Value.Bytes
            $mb = [math]::Round($bytes / 1MB, 1)
            if ($mb -ge $MinMB) {
                $raw.Add([PSCustomObject]@{
                    path  = $p
                    bytes = $bytes
                    gb    = [math]::Round($bytes / 1GB, 2)
                    files = [long]$kv.Value.Files
                })
            }
        }
    }
    $sorted = @($raw | Sort-Object bytes -Descending | Select-Object -First $Top)
    $out = New-Object System.Collections.Generic.List[object]
    foreach ($item in $sorted) {
        $out.Add([ordered]@{
            path  = [string]$item.path
            bytes = [long]$item.bytes
            gb    = [double]$item.gb
            files = [long]$item.files
        })
    }
    return ,($out.ToArray())
}

# 1. Discover real user profiles
$userDirs = @(Get-ChildItem 'C:\Users' -Directory -Force -ErrorAction SilentlyContinue |
    Where-Object { $_.Name -notin @('All Users', 'Default', 'Default User', 'Public') } |
    ForEach-Object { $_.FullName })

# 2. Build expand parents (single pass records immediate child dirs under every parent here!)
$expandParents = New-Object System.Collections.Generic.List[string]
@(
    'C:\',
    'C:\Users',
    'C:\Windows',
    'C:\Windows\System32\DriverStore\FileRepository',
    'C:\Windows\SoftwareDistribution',
    'C:\Windows\Logs',
    'C:\Windows\LiveKernelReports',
    'C:\Windows\Minidump',
    'C:\Program Files',
    'C:\Program Files (x86)',
    'C:\ProgramData'
) | ForEach-Object { $expandParents.Add($_) }

foreach ($ud in $userDirs) {
    $expandParents.Add($ud)
    $expandParents.Add((Join-Path $ud 'AppData'))
    foreach ($sub in @('AppData\Local', 'AppData\Roaming', 'AppData\LocalLow', 'Downloads', 'Desktop', 'Documents', 'Videos', 'Pictures')) {
        $expandParents.Add((Join-Path $ud $sub))
    }
}

# 3. Exact targets (guarded zones + well-known deep paths)
$exactTargets = New-Object System.Collections.Generic.List[string]
$systemExact = @(
    'C:\$Recycle.Bin',
    'C:\DrvPath',
    'C:\Windows\Installer',
    'C:\Windows\WinSxS',
    'C:\Windows\Temp',
    'C:\Windows\Prefetch',
    'C:\Windows\SoftwareDistribution\Download',
    'C:\Windows\ServiceProfiles\NetworkService\AppData\Local\Microsoft\Windows\DeliveryOptimization\Cache',
    'C:\Windows\ServiceProfiles\LocalService\AppData\Local\Temp',
    'C:\Recovery',
    'C:\System Volume Information',
    'C:\Program Files\WindowsApps',
    'C:\Program Files (x86)\Microsoft',
    'C:\Program Files (x86)\Google\GoogleUpdater\crx_cache',
    'C:\ProgramData\Package Cache',
    'C:\ProgramData\NVIDIA\NGX',
    'C:\ProgramData\NVIDIA Corporation\Downloader',
    'C:\ProgramData\NVIDIA Corporation\NVIDIA app\UpdateFramework\ota-artifacts',
    'C:\ProgramData\Ubisoft\Ubisoft Game Launcher\patch',
    'C:\ProgramData\LGHUB\cache',
    'C:\ProgramData\LGHUB\depots',
    'C:\ProgramData\Hogwarts Legacy',
    'C:\ProgramData\Thunder Network',
    'C:\ProgramData\Microsoft\Search\Data',
    'C:\ProgramData\Microsoft\Windows\WER',
    'C:\ProgramData\Microsoft\Windows Defender'
)
foreach ($t in $systemExact) { $exactTargets.Add($t) }

$perUserRel = @(
    'AppData\Local\Temp',
    'AppData\Local\NVIDIA\DXCache',
    'AppData\Local\NVIDIA\GLCache',
    'AppData\Local\D3DSCache',
    'AppData\Local\CrashDumps',
    'AppData\Local\Doubao\User Data\update\update_download',
    'AppData\Local\UC\User Data\updates',
    'AppData\Local\Quark\User Data\updates',
    'AppData\Local\b1\Saved',
    'AppData\Local\Wardogs\Saved',
    'AppData\Local\Borderlands 3\Saved',
    'AppData\Local\NRC\Saved\ProgramBinaryCache',
    'AppData\Local\SquareEnix\FINAL FANTASY XVI',
    'AppData\Local\Discovery_Entrophy\Saved',
    'AppData\Local\oopz_cache',
    'AppData\Local\sogoupdf\ktool_update',
    'AppData\Local\sogoupdf\update',
    'AppData\Local\Quark',
    'AppData\Local\Google\Chrome\User Data',
    'AppData\Local\Microsoft\Edge\User Data',
    'AppData\Local\pip\cache',
    'AppData\Local\npm-cache',
    'AppData\Local\Yarn\Cache',
    'AppData\Local\Docker',
    'AppData\Local\X-mod',
    'AppData\ACLOS\aclos-highlight',
    'AppData\LocalLow\Gamfs\BrownDust II',
    'AppData\Roaming\XIVLauncherCN',
    'AppData\Roaming\XIVLauncherCN\pluginConfigs',
    'AppData\Roaming\XIVLauncherCN\installedPlugins',
    'AppData\Roaming\Tencent',
    'AppData\Roaming\Tencent\xwechat',
    'AppData\Roaming\QQ',
    'AppData\Roaming\QQEX',
    'AppData\Roaming\kingsoft\wps',
    'AppData\Roaming\CCVoiceHub\VideoRecord',
    'AppData\Roaming\Battle.net\Overlay',
    'AppData\Roaming\aliim\Update\0\remote',
    'AppData\Roaming\Telegram Desktop',
    'AppData\Roaming\Code',
    'AppData\Roaming\Adobe'
)
foreach ($ud in $userDirs) {
    foreach ($rel in $perUserRel) {
        $exactTargets.Add((Join-Path $ud $rel))
    }
}

if ($TargetsFile -and (Test-Path -LiteralPath $TargetsFile)) {
    try {
        $extra = Get-Content -LiteralPath $TargetsFile -Raw -Encoding UTF8 | ConvertFrom-Json
        foreach ($ep in $extra) {
            if ($ep) { $exactTargets.Add([string]$ep) }
        }
    } catch {}
}

# 4. Run SINGLE-PASS scan!
$largeSkip = @('C:\Windows\WinSxS', 'C:\Windows\System32', 'C:\Windows\SysWOW64', 'C:\Windows\servicing')
$scanner = New-Object SinglePassScanner
$scanner.Scan(
    'C:\',
    $expandParents.ToArray(),
    $exactTargets.ToArray(),
    $largeSkip,
    300MB,
    100MB
)

# 5. System & Drives & Shell Folders
$os = Get-CimInstance Win32_OperatingSystem
$cs = Get-CimInstance Win32_ComputerSystem
$isInAdminGroup = ([Security.Principal.WindowsIdentity]::GetCurrent().Groups | Where-Object { $_.Value -eq 'S-1-5-32-544' }) -ne $null

$drives = @(Get-CimInstance Win32_LogicalDisk -Filter "DriveType=3" | ForEach-Object {
    $t = [math]::Round($_.Size / 1GB, 2)
    $f = [math]::Round($_.FreeSpace / 1GB, 2)
    $u = [math]::Round(($_.Size - $_.FreeSpace) / 1GB, 2)
    $pct = if ($_.Size -gt 0) { [math]::Round((($_.Size - $_.FreeSpace) / $_.Size) * 100, 1) } else { 0.0 }
    [ordered]@{
        drive    = $_.DeviceID
        label    = [string]$_.VolumeName
        fs       = [string]$_.FileSystem
        total_gb = $t
        used_gb  = $u
        free_gb  = $f
        used_pct = $pct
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

$cSystemFiles = @()
foreach ($sf in @('C:\pagefile.sys','C:\hiberfil.sys','C:\swapfile.sys','C:\DumpStack.log.tmp','C:\Windows\MEMORY.DMP')) {
    try {
        if ([System.IO.File]::Exists($sf)) {
            $fi = New-Object System.IO.FileInfo($sf)
            $cSystemFiles += [ordered]@{
                path       = $sf
                bytes      = [long]$fi.Length
                gb         = [math]::Round($fi.Length / 1GB, 2)
                last_write = $fi.LastWriteTime.ToString('yyyy-MM-dd HH:mm:ss')
            }
        }
    } catch {}
}

$pagefiles = @(Get-CimInstance Win32_PageFileUsage | ForEach-Object {
    [ordered]@{
        name         = [string]$_.Name
        allocated_mb = [int]$_.AllocatedBaseSize
        current_mb   = [int]$_.CurrentUsage
        peak_mb      = [int]$_.PeakUsage
    }
})
$shadowRaw = (vssadmin list shadowstorage /for=C: 2>&1) -join "`n"

# 6. DriverStore mapping (pnputil /enum-drivers + Win32_PnPSignedDriver, EN/ZH safe!)
$inUseMap = @{}
Get-CimInstance Win32_PnPSignedDriver | Where-Object { $_.InfName } | ForEach-Object {
    $k = ([string]$_.InfName).ToLowerInvariant()
    if (-not $inUseMap.ContainsKey($k)) {
        $inUseMap[$k] = New-Object System.Collections.Generic.List[string]
    }
    $dn = [string]$_.DeviceName
    if ($dn -and -not $inUseMap[$k].Contains($dn)) {
        $inUseMap[$k].Add($dn)
    }
}

$repoRoot = 'C:\Windows\System32\DriverStore\FileRepository'
$repoSizes = @{}
foreach ($kv in $scanner.TrackedBuckets.GetEnumerator()) {
    $dp = [System.IO.Path]::GetDirectoryName($kv.Key)
    if ($dp -and ($dp.TrimEnd('\') -ieq $repoRoot)) {
        $leaf = [System.IO.Path]::GetFileName($kv.Key).ToLowerInvariant()
        $repoSizes[$leaf] = [long]$kv.Value.Bytes
    }
}

$driverLines = @(pnputil /enum-drivers 2>$null)
$drivers = New-Object System.Collections.Generic.List[object]
$cur = $null
foreach ($line in $driverLines) {
    $trim = $line.Trim()
    if (-not $trim) {
        if ($cur -and $cur.published) {
            $drivers.Add($cur)
        }
        $cur = $null
        continue
    }
    $idx = $trim.IndexOf(':')
    if ($idx -lt 0) { continue }
    $val = $trim.Substring($idx + 1).Trim()
    if ($trim -match '^(Published Name|发布名称)\s*:') {
        if ($cur -and $cur.published) { $drivers.Add($cur) }
        $cur = [ordered]@{
            published = $val.ToLowerInvariant()
            original  = ''
            provider  = ''
            class     = ''
            version   = ''
            date      = ''
            in_use    = $false
            devices   = @()
            size_mb   = 0.0
        }
    } elseif ($cur) {
        if ($trim -match '^(Original Name|原始名称)\s*:') {
            $cur.original = $val.ToLowerInvariant()
        } elseif ($trim -match '^(Provider Name|提供程序名称)\s*:') {
            $cur.provider = $val
        } elseif ($trim -match '^(Class Name|类名)\s*:') {
            $cur.class = $val
        } elseif ($trim -match '^(Driver Version|驱动程序版本)\s*:') {
            # Usually "MM/DD/YYYY 32.0.16.2147"
            $parts = $val -split '\s+'
            if ($parts.Count -ge 2) {
                $cur.date = $parts[0]
                $cur.version = $parts[1]
            } else {
                $cur.version = $val
            }
        }
    }
}
if ($cur -and $cur.published) { $drivers.Add($cur) }

foreach ($d in $drivers) {
    $pub = $d.published
    if ($inUseMap.ContainsKey($pub)) {
        $d.in_use = $true
        $d.devices = @($inUseMap[$pub] | Select-Object -First 3)
    }
    # Best-effort size match via FileRepository/<original>_...
    # NOTE: if multiple versions share original name, mark exact single match or leave total for group analysis
    if ($d.original) {
        $prefix = $d.original + '_'
        $matched = @($repoSizes.Keys | Where-Object { $_.StartsWith($prefix) })
        if ($matched.Count -eq 1) {
            $d.size_mb = [math]::Round($repoSizes[$matched[0]] / 1MB, 1)
        }
    }
}

$repoTop = Convert-StatMapToList -Dict $scanner.TrackedBuckets -Parent $repoRoot -Top 40 -MinMB 50

# 7. DISM AnalyzeComponentStore (optional, capture raw bytes & decode OEM/GBK properly on Win10/11!)
$dismRaw = ''
$dismSkipped = [bool]$SkipDism
if (-not $SkipDism) {
    try {
        $psi = New-Object System.Diagnostics.ProcessStartInfo
        $psi.FileName = 'dism.exe'
        $psi.Arguments = '/Online /Cleanup-Image /AnalyzeComponentStore'
        $psi.UseShellExecute = $false
        $psi.RedirectStandardOutput = $true
        $psi.RedirectStandardError = $true
        $psi.CreateNoWindow = $true
        $oemCp = [System.Globalization.CultureInfo]::InstalledUICulture.TextInfo.OEMCodePage
        if (-not $oemCp -or $oemCp -le 0) { $oemCp = 936 }
        $psi.StandardOutputEncoding = [System.Text.Encoding]::GetEncoding($oemCp)
        $psi.StandardErrorEncoding  = [System.Text.Encoding]::GetEncoding($oemCp)
        $proc = [System.Diagnostics.Process]::Start($psi)
        $stdOut = $proc.StandardOutput.ReadToEnd()
        $stdErr = $proc.StandardError.ReadToEnd()
        $proc.WaitForExit()
        $dismRaw = ($stdOut + "`n" + $stdErr).Trim()
    } catch {
        $dismRaw = (dism /Online /Cleanup-Image /AnalyzeComponentStore 2>&1) -join "`n"
    }
}

# 8. Exact bucket export (for rule engine & guardrail diff)
$exactMap = [ordered]@{}
foreach ($t in $exactTargets) {
    $norm = $t.TrimEnd('\')
    if ($norm.Length -eq 2 -and $norm[1] -eq ':') { $norm += '\' }
    if ($scanner.TrackedBuckets.ContainsKey($norm)) {
        $st = $scanner.TrackedBuckets[$norm]
        $exactMap[$norm] = [ordered]@{
            bytes = [long]$st.Bytes
            gb    = [math]::Round($st.Bytes / 1GB, 2)
            files = [long]$st.Files
        }
    }
}

# 9. Breakdown sections (assigned as standalone statements for clean PS 5.1 behavior)
$userSections = [ordered]@{}
foreach ($ud in $userDirs) {
    $u_top       = Convert-StatMapToList -Dict $scanner.TrackedBuckets -Parent $ud -Top 30 -MinMB 20
    $u_l1        = Convert-StatMapToList -Dict $scanner.TrackedBuckets -Parent (Join-Path $ud 'AppData') -Top 25 -MinMB 20
    $u_local     = Convert-StatMapToList -Dict $scanner.TrackedBuckets -Parent (Join-Path $ud 'AppData\Local') -Top 35 -MinMB 50
    $u_roaming   = Convert-StatMapToList -Dict $scanner.TrackedBuckets -Parent (Join-Path $ud 'AppData\Roaming') -Top 30 -MinMB 50
    $u_locallow  = Convert-StatMapToList -Dict $scanner.TrackedBuckets -Parent (Join-Path $ud 'AppData\LocalLow') -Top 20 -MinMB 30
    $u_downloads = Convert-StatMapToList -Dict $scanner.TrackedBuckets -Parent (Join-Path $ud 'Downloads') -Top 20 -MinMB 50
    $userSections[$ud] = [ordered]@{
        top        = @($u_top)
        appdata_l1 = @($u_l1)
        local      = @($u_local)
        roaming    = @($u_roaming)
        locallow   = @($u_locallow)
        downloads  = @($u_downloads)
    }
}

$bd_c_root  = Convert-StatMapToList -Dict $scanner.TrackedBuckets -Parent 'C:\' -Top 40 -MinMB 10
$bd_users   = Convert-StatMapToList -Dict $scanner.TrackedBuckets -Parent 'C:\Users' -Top 20 -MinMB 10
$bd_windows = Convert-StatMapToList -Dict $scanner.TrackedBuckets -Parent 'C:\Windows' -Top 30 -MinMB 50
$bd_pf      = Convert-StatMapToList -Dict $scanner.TrackedBuckets -Parent 'C:\Program Files' -Top 25 -MinMB 100
$bd_pfx86   = Convert-StatMapToList -Dict $scanner.TrackedBuckets -Parent 'C:\Program Files (x86)' -Top 25 -MinMB 100
$bd_pdata   = Convert-StatMapToList -Dict $scanner.TrackedBuckets -Parent 'C:\ProgramData' -Top 30 -MinMB 50

$largeFiles = @($scanner.LargeFiles | Select-Object -First 80 | ForEach-Object {
    [ordered]@{
        path  = $_.Path
        bytes = [long]$_.Size
        gb    = [math]::Round($_.Size / 1GB, 2)
    }
})

$mediaArchives = @($scanner.MediaArchives | Select-Object -First 50 | ForEach-Object {
    [ordered]@{
        path  = $_.Path
        bytes = [long]$_.Size
        gb    = [math]::Round($_.Size / 1GB, 2)
    }
})

$regPaths = @(
    'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*',
    'HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*',
    'HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*'
)
$installedApps = @(Get-ItemProperty $regPaths -ErrorAction SilentlyContinue |
    Where-Object { $_.DisplayName -and $_.EstimatedSize -gt 0 } |
    Sort-Object EstimatedSize -Descending |
    Select-Object -First 40 |
    ForEach-Object {
        [ordered]@{
            name    = [string]$_.DisplayName
            version = [string]$_.DisplayVersion
            size_gb = [math]::Round($_.EstimatedSize / 1MB, 2)
            path    = [string]$_.InstallLocation
        }
    })

$busyNames = @('TiWorker', 'DISM', 'DismHost', 'TrustedInstaller', 'cleanmgr', 'pnputil')
$busyProcs = @(Get-Process | Where-Object { $busyNames -contains $_.ProcessName } | ForEach-Object {
    [ordered]@{
        name = [string]$_.ProcessName
        pid  = [int]$_.Id
    }
})

$gpus = @(Get-CimInstance Win32_VideoController | ForEach-Object {
    [ordered]@{
        name       = [string]$_.Name
        driver_ver = [string]$_.DriverVersion
        status     = [string]$_.Status
        error_code = [int]$_.ConfigManagerErrorCode
    }
})

$sw.Stop()

$lastBootStr = ''
try {
    if ($os -and $os.LastBootUpTime) {
        $lastBootStr = (Get-Date $os.LastBootUpTime -Format 'yyyy-MM-dd HH:mm:ss')
    }
} catch {}

$scanStats = New-Object System.Collections.Specialized.OrderedDictionary
$scanStats['elapsed_sec']    = [math]::Round($sw.Elapsed.TotalSeconds, 1)
$scanStats['total_bytes']    = [long]$scanner.TotalBytes
$scanStats['total_gb']       = [math]::Round($scanner.TotalBytes / 1GB, 2)
$scanStats['total_files']    = [long]$scanner.TotalFiles
$scanStats['skipped_errors'] = [long]$scanner.SkippedErrors

$metaDict = New-Object System.Collections.Specialized.OrderedDictionary
$metaDict['computer'] = [string]$cs.Name
$metaDict['user']     = [string]$env:USERNAME
$metaDict['is_admin'] = [bool]$isInAdminGroup

$sysDict = New-Object System.Collections.Specialized.OrderedDictionary
$sysDict['os_caption']   = [string]$os.Caption
$sysDict['os_version']   = [string]$os.Version
$sysDict['os_build']     = [string]$os.BuildNumber
$sysDict['ram_total_gb'] = [math]::Round($cs.TotalPhysicalMemory / 1GB, 2)
$sysDict['last_boot']    = [string]$lastBootStr

$pfDict = New-Object System.Collections.Specialized.OrderedDictionary
$pfDict['pagefiles']          = @($pagefiles)
$pfDict['shadow_storage_raw'] = [string]$shadowRaw

$bdDict = New-Object System.Collections.Specialized.OrderedDictionary
$bdDict['c_root']            = @($bd_c_root)
$bdDict['users_root']        = @($bd_users)
$bdDict['users']             = $userSections
$bdDict['windows']           = @($bd_windows)
$bdDict['program_files']     = @($bd_pf)
$bdDict['program_files_x86'] = @($bd_pfx86)
$bdDict['program_data']      = @($bd_pdata)
$bdDict['driver_repo_top']   = @($repoTop)

$dsDict = New-Object System.Collections.Specialized.OrderedDictionary
$dsDict['packages'] = @($drivers)

$dismDict = New-Object System.Collections.Specialized.OrderedDictionary
$dismDict['skipped'] = [bool]$dismSkipped
$dismDict['raw']     = [string]$dismRaw

$payload = New-Object System.Collections.Specialized.OrderedDictionary
$payload['schema_version']     = '1.0'
$payload['type']               = 'cdrive'
$payload['collected_at']       = (Get-Date).ToString('yyyy-MM-ddTHH:mm:ssK')
$payload['scan_stats']         = $scanStats
$payload['meta']               = $metaDict
$payload['system']             = $sysDict
$payload['drives']             = @($drives)
$payload['user_shell_folders'] = $userShellFolders
$payload['c_system_files']     = @($cSystemFiles)
$payload['pagefile_power']     = $pfDict
$payload['gpus']               = @($gpus)
$payload['busy_cleanup_procs'] = @($busyProcs)
$payload['breakdown']          = $bdDict
$payload['exact_buckets']      = $exactMap
$payload['driver_store']       = $dsDict
$payload['dism']               = $dismDict
$payload['large_files']        = @($largeFiles)
$payload['media_archives']     = @($mediaArchives)
$payload['installed_apps']     = @($installedApps)

$json = $payload | ConvertTo-Json -Depth 10
if (-not $json) {
    throw 'ConvertTo-Json returned empty output'
}
$utf8NoBom = New-Object System.Text.UTF8Encoding($false)
[System.IO.File]::WriteAllText($OutPath, $json, $utf8NoBom)
