# 赛博老中医 (cyber-pulse) · 亲友远程悬丝诊脉自举与八大实战排障剧本

本手册面向**主治端（协助者）本机的智能体（`Codex` / `Claude Code` / `Antigravity` / `agy-cli`）**。当你的主人希望通过 **EasyTier + 临时限定子网 OpenSSH** 隔空帮联机开黑的朋友做 Windows 电脑只读体检、假性卡顿排障、音频/无线外设排障、C 盘与桌面瘦身监护或游戏网络诊断时，请严格按本手册从零生成**属于你主人自己的独立密钥与组网配置**，并避开以下所有已在实战中踩过的深坑。

> **零预置凭据声明**：本开源仓库未附带任何他人的密钥、网段密码、中继服务器或好友档案。所有安全凭据均须在主治端本机全新生成并由主人自行保管。

---

## 一、远程悬丝架构与四条隔离红线

1. **绝不把受助朋友拉进你自己的私人主网**（如连接家庭 NAS/服务器的常驻内网）；远程义诊统一单开一个随时可销毁的 **EasyTier 虚拟局域网**（本文统一用 `10.188.188.0/24` 作为教学示例）。
2. **绝不开启子网代理（`proxy_networks` / `-n`）**：家用路由器极高概率同为 `192.168.0.0/24` 或 `192.168.1.0/24`，一旦开启子网代理会直接撞路由表断网。需要访问对方局域网内其他设备时，仅临时使用 SSH `ProxyJump`。
3. **绝不混用个人日常 SSH 密钥与主 `known_hosts`**：单独生成一把专用协助密钥（如 `~/.ssh/id_ed25519_cyberclinic`），使用分层配置文件 `~/.ssh/config.cyberclinic` + 独立 `~/.ssh/known_hosts_cyberclinic` + `HostKeyAlias <friend-id>-pc`。
4. **受助端最小暴露面与双向剪线撤场**：
   - 受助端防火墙入站规则**仅放行 `虚拟网段/24 → TCP 22`**（不对公网或家庭局域网开放）；
   - `sshd` 服务设为 `Manual`（重启电脑绝不自启）；
   - 排障结束由受助者双击 `stop-support.bat`（停止并禁用 `sshd`、删防火墙规则、仅移除主治端公钥 tag、清临时文件），主治端必须执行 `python -X utf8 cyberbox.py verify-exit <friend-id>` 做双向撤场核验。

---

## 二、主治端首次自举 4 步流程（由 Agent CLI 协助完成）

### 第 1 步：生成主治端专用协助 SSH 密钥对
在主治端终端执行（**末尾 `-C` 注释标签必须唯一且至少 4 个字符**，撤场脚本靠该 tag 精准移除公钥）：
```powershell
ssh-keygen -t ed25519 -f "$HOME\.ssh\id_ed25519_cyberclinic" -C "cyberclinic-doctor"
```
> 严禁在日志、聊天或代码提交中输出私钥内容！

### 第 2 步：启用分层 SSH 配置并登记受助朋友
1. 确保 `$HOME\.ssh\config` **最顶部**包含一行：
   ```sshconfig
   Include config.cyberclinic
   ```
2. 用内置 CLI 登记朋友（默认每客按 `.20`、`.30`、`.40` 固定分配 IP，自动写入 `~/.ssh/config.cyberclinic`）：
   ```powershell
   python -X utf8 cyberbox.py friends add friend1 --user Administrator --ip 10.188.188.20 --note "首位受助朋友"
   python -X utf8 cyberbox.py friends list
   ```
   等受助者运行 `start-support.bat` 发回真实 Windows `USER=...` 后，再更新用户名：
   ```powershell
   python -X utf8 cyberbox.py friends set-user friend1 <对方真实USER>
   ```

### 第 3 步：准备离线 `OpenSSH-Win64.zip` 并一键渲染受助端协助包
Windows 10/11 默认在线 `Add-WindowsCapability` 装 OpenSSH 极易卡在更新源，因此**强烈建议离线打包** [微软官方 Win32-OpenSSH Releases](https://github.com/PowerShell/Win32-OpenSSH/releases) 的 `OpenSSH-Win64.zip`：
```powershell
python -X utf8 cyberbox.py render-patient-kit `
  --pubkey-file "$HOME\.ssh\id_ed25519_cyberclinic.pub" `
  --subnet "10.188.188.0/24" `
  --openssh-zip "<下载好的 OpenSSH-Win64.zip 路径>" `
  --out "dist\patient-support-kit.zip"
```
该命令会自动校验公钥格式、注入公钥与网段、强制转换 `.ps1` 为 **UTF-8 with BOM + CRLF**、通过本机 PowerShell 语法解析器校验，并写入带 SHA256 的 `manifest.json`。

### 第 4 步：为受助朋友生成防撞 EasyTier 配置文件
复制 `templates/patient-kit-template/patient-easytier.example.toml` 为 `<friend-id>-easytier.toml`，**每次发给新朋友前必须检查 4 件事**：
1. **`instance_id` 必须重新生成全新 UUID v4**（若直接把主治端自己的 `config.toml` 发给对方而不改 `instance_id`，两端节点 ID 冲突会导致组网异常！）；
2. **`ipv4 = "10.188.188.20/24"` 且 `dhcp = false`**（避免不同朋友先后拿到同一动态地址触发 SSH 主机指纹冲突）；
3. **`listeners = []`**（避免在受助者电脑绑定低位端口失败）；
4. 填入你自己的 `network_name`、`network_secret` 与中继 `[[peer]] uri`（**该 `.toml` 含组网密码，仅私发给对应朋友，切勿提交进 Git**）。

---

## 三、Windows 远程排障 7 大实战防踩坑指南（必读）

### 坑 1：EasyTier Windows 用户态栈 `Test-NetConnection :22` 假阳性
- **现象**：即使受助者已经关掉 `sshd`，从 Windows 主治端跑 `Test-NetConnection 10.188.188.x -Port 22` 依然可能返回 `TcpTestSucceeded: True`（本地用户态栈先完成 TCP 握手随后返回空字节 `b''`）。
- **正解**：**永远使用 `python -X utf8 cyberbox.py probe <friend-id>`**。它会读取 TCP 22 首包校验真实 **`SSH-2.0-`** banner，并结合 ICMP ping 准确区分：
  - `SSH_READY`（真在线且 SSH 已开）
  - `SSH_CLOSED_HOST_UP`（EasyTier 仍在线但 SSH 已彻底关闭 —— 撤场复核的金标准）
  - `OFFLINE_OR_CLOSED`（已关机或已退 EasyTier）

### 坑 2：系统自带 OpenSSH 与离线解压版冲突
- **正解**：模板 `enable-ssh.ps1` 已内置 `Get-OpenSshState`，若检测到受助者系统已注册 `sshd` 且存在 `System32\OpenSSH\sshd.exe` 或 `Program Files\OpenSSH\sshd.exe`，直接复用启动，不盲目覆盖。

### 坑 3：管理员账户公钥写错文件 + `icacls` 中英文组名翻车
- **现象**：公钥写进了 `~\.ssh\authorized_keys`，但对方账户属于管理员组（SID `S-1-5-32-544`），OpenSSH 默认只读 `%ProgramData%\ssh\administrators_authorized_keys` 导致死活连不上；或者脚本写了 `icacls ... /grant "Administrators:F"`，在特定本地化环境下权限不符被 `sshd` 拒绝。
- **正解**：按当前令牌是否含 `S-1-5-32-544` 分支写入，且 `icacls` **一律使用通用 SID**：`/inheritance:r /grant "*S-1-5-32-544:F" /grant "*S-1-5-18:F"`。

### 坑 4：Windows PowerShell 5.1 的三大暗雷（BOM、`OrderedDictionary`、`DISM` 乱码）
1. **UTF-8 无 BOM 中文乱码**：Win10/11 默认 `powershell.exe` 是 5.1，无 BOM 的 UTF-8 中文 `.ps1` 会被当作 GBK 解析直接语法报错。所有远端 `.ps1` 必须保持 **UTF-8 with BOM + CRLF**（可用 `cyberbox.py kit check` 校验）。
2. **大型 `[ordered]@{}` 字面量与单元素数组退化**：Win10 PS 5.1 在大型 `[ordered]@{}` 字面量内调用函数易抛 `System.ArgumentException` 导致输出 0 字节文件；同时 `ConvertTo-Json` 会把 0/1 元素结果退化为 `{}` 而非 `[]`。编写载荷统一用 `New-Object System.Collections.Specialized.OrderedDictionary` 逐键赋值，数组返回统一用 `return ,($list.ToArray())`。
3. **`dism.exe` 输出乱码**：即使设置了 `[Console]::OutputEncoding = UTF8`，`dism.exe` 仍按系统 OEM 代码页（中文 Windows 为 `936` GBK）输出字节。必须用 `System.Diagnostics.ProcessStartInfo` 将 `StandardOutputEncoding` 设为 `InstalledUICulture.TextInfo.OEMCodePage`。

### 坑 5：SSH 命令行双引号嵌套灾难与临时文件残留
- **正解**：绝不用 `ssh friend "powershell -Command \"...\""` 拼复杂命令。统一按 `cyberbox/runner.py` 范式：`scp` 独立 `.ps1` 到 `C:\Users\Public\cyberbox_<随机run_id>.ps1` → `-File` 执行写 UTF-8 JSON → `scp` 拉回本地 `reports/<friend-id>/` → `finally` 块删除远端临时文件。

### 坑 6：SSH `Session 0` 重启受助者桌面 GUI 软件导致界面消失
- **现象**：OpenSSH `sshd` 运行在后台服务会话（`Session 0`）。如果在 SSH 里 `Stop-Process` 关掉受助者正在用的桌面托盘软件（如代理客户端），然后直接在 SSH 里 `Start-Process`，软件会被启动在不可见的 `Session 0`——受助者桌面看不到托盘图标，且用户态 `WinINET` 系统代理开关也不会在桌面会话生效！
- **正解**：必须通过计划任务的 **`Interactive` 登录类型**拉回到受助者当前登录的桌面会话（如 `Session 1/6`），拉起后立即注销临时任务：
  ```powershell
  $me = [Security.Principal.WindowsIdentity]::GetCurrent().Name
  $action = New-ScheduledTaskAction -Execute $ExePath -WorkingDirectory (Split-Path -Parent $ExePath)
  $principal = New-ScheduledTaskPrincipal -UserId $me -LogonType Interactive -RunLevel Highest
  Register-ScheduledTask -TaskName 'CyberClinicRelaunch' -Action $action -Principal $principal -Force | Out-Null
  Start-ScheduledTask -TaskName 'CyberClinicRelaunch'
  Start-Sleep -Seconds 5
  Unregister-ScheduledTask -TaskName 'CyberClinicRelaunch' -Confirm:$false -ErrorAction SilentlyContinue
  ```

### 坑 7：Windows `curl.exe` 测代理出现 5 秒 `000` 假超时
- **现象**：通过 `curl.exe -x http://127.0.0.1:PORT https://...` 测试部分采用 Google Trust Services / Cloudflare 证书的站点时，代理明明是通的，`curl.exe` 却固定卡 5 秒返回 `000`。
- **原因与正解**：Windows 自带 `curl.exe` 基于 Schannel，校验证书吊销（OCSP/CRL）时会**绕过 `-x` 代理直连海外吊销服务器**超时。测试 `.NET` 客户端/插件或浏览器真实代理连通性时，应使用 PowerShell `.NET HttpWebRequest` + `System.Net.WebProxy`（或给 `curl.exe` 加 `--ssl-no-revoke`）。

---

## 四、八大高频远程义诊实战剧本（A～H 证据驱动）

### 剧本 A：高配电脑日常卡顿 / “内存够用但总觉得哪里设置不对”
1. 执行：`python -X utf8 cyberbox.py perf <friend-id>` 与 `python -X utf8 cyberbox.py quick <friend-id>`。
2. 先看 `*-perf-report.md` 的 **「已排除项」**（同时核实物理可用内存与 **Commit Charge 总提交内存占比**，排除或揪出“物理内存表面有余量但提交配额耗尽”的隐形瓶颈）。
3. 按命中率重点核查 5 类高频设置错配：
   - **CPU 被限制动态加速**：高级电源设置里「最大处理器状态」被设成 `99%`（`<100%` 在多数平台会关闭动态睿频），或 Windows 电源模式滑块被拉在「最佳能效」；
   - **虚拟内存错配到机械盘**：系统有多块硬盘时，`pagefile.sys` 或 `TEMP` 落在 `HDD` 上，一旦后台换页整机瞬间假死 1~5 秒；
   - **高刷屏锁 60Hz / 台式机误插主板核显口**：对比当前刷新率与同分辨率最高支持刷新率，检查独显主机是否把显示器插在核显口，留意 Game DVR 后台持续录屏；
   - **双杀软互扫与后台全家桶**：两套实时文件过滤驱动在内核层重复拦截互扫（注意进程表的 CPU 秒数是启动以来累计时间，不代表此刻实时占满）；
   - **硬故障/死端口阻塞**：指向本机未监听死端口的残留 `WinINET`/`ENV` 代理；系统日志近 14 天出现 **`disk`/`stornvme` Event `129`/`153`（掉盘超时重置）**、**`Display` `4101`（显卡驱动恢复）**、**`WHEA-Logger` `17`（PCIe 总线纠错刷屏）**。

### 剧本 B：游戏 PC C 盘告急与并发清理监护
1. 执行：`python -X utf8 cyberbox.py scan <friend-id> --skip-dism`（单遍 C# 扫描自动跳过 `ReparsePoint` 防止目录联接循环统计）。
2. 先看 `User Shell Folders`、`pagefile.sys`、`hiberfil.sys`，避免对已迁往其他盘的目录提无效建议。
3. 重点抓普通清理工具易漏的**玩家与 AI 开发者隐藏大头**（同时严守 16 类禁区）：
   - 显卡与 DirectX 着色器（`AppData\Local\NVIDIA\DXCache` + `D3DSCache`；**关键收尾铁律：在线清理跳过占用文件后，必须提醒受助者【立即重启一次电脑】（或至少先按 `Win+Ctrl+Shift+B` 热重置显卡层）**，否则 `dwm.exe` / `NVIDIA Overlay` 锁住的旧 `.nvph` 索引与已删数据失步会导致窗口发黑与副屏鼠标消失！重启后可在显卡控制面板将着色器缓存上限设为 `10 GB` 防反弹）；
   - `DriverStore` 历史旧版非在用显卡/声卡驱动（**只能对报告标注 `in_use=false` 的旧包用 `pnputil /delete-driver oemXX.inf` 且严禁加 `/force`，绝不可手删 `FileRepository`**）；
   - 启动器/更新包与开发缓存（`Ubisoft\...\patch`、`NVIDIA app\...\ota-artifacts`、`LGHUB\cache`［**严禁动同级 `depots`**］、`uv\cache`、`ms-playwright`、`NuGet\v3-cache`）；
   - **严禁误当缓存清理的核心禁区**：微信 `xwechat_files` / `WeChat Files`、Ollama `.ollama\models`、剪映工程草稿 `JianyingPro Drafts`、Docker/WSL `vhdx` 虚拟磁盘，以及排障期间的 `CrashDumps`。
4. 将生成的 `*-friend-card.txt` 与 `*-guardrail-card.txt` 发给受助者逐项勾选确认；清理完成后重跑 `scan` 并执行 `cyberbox.py diff <前.json> <后.json>` 核验**禁区零受损、在用驱动零丢失**。

### 剧本 C：反复蓝屏（BSOD）Minidump 快速定性
1. 从 `quick` 快照查看近 7~14 天 `WER-SystemErrorReporting`（Event `1001`）与 `C:\Windows\Minidump\*.dmp`。
2. 只读拉回 `.dmp` 后，即使本机没装 WinDbg，也可直接用 Python `struct` 解析 `PAGEDU64`（`TRIAGE_DUMP64`）头部 BugCheck 码、四参数与驱动模块表。
3. **关键判读经验**：
   - 每次固定炸在同一个第三方 `.sys` → 优先更新或卸载该外设/模拟器/旧显卡驱动；
   - 几次蓝屏**分别炸在「内存管理 `0x1A` → 文件系统 `Ntfs/stornvme` → 图形栈 `dxgkrnl/nvlddmkm`」等毫不相干的子系统**，且伴随随机访问违例 → **高度怀疑底层内存不稳定（XMP/EXPO 超频时序、混插或接触不良）**。Windows 自带内存诊断（`mdsched`）漏检率高，优先建议进 BIOS 恢复内存默频观察或用 TestMem5 压测。

### 剧本 D：游戏插件 / 在线 TTS 无声与 Clash / Mihomo 按需分流
1. **先排“假网络故障”冤案**：语音插件不出声时，先只读查看插件本地 `cache/` 目录是否已生成最新时间戳的正常 `.mp3`/`.wav` 文件，并跑 `cyberbox.py audio <friend-id>` 检查是否因同时在线多个播放端点导致播到了无声显示器上，或插件自身 `ttsenabled: false`。
2. **网游机代理黄金模式**：日常保持 **「规则（Rule）模式 + 系统代理」并关闭 TUN（Fake-IP）**，避免虚拟网卡劫持网游本体与加速器流量。
3. **编写增量覆写（Override）的 4 个必查点**：
   - 先核对 `profiles.yaml` 当前订阅实际绑定的专属规则/脚本文件，**保留原订阅引用的主策略组原名**；
   - 过滤 `url-test`/`fallback` 组里的「剩余流量/到期时间」假节点，将 `86400s` 测速周期改为 `300s`，修正非法 `tun.stack` 拼写（`mixed`/`system`/`gvisor`）；
   - **Steam 下载直连排在商店代理之前**：前置 `GEOSITE,steam@cn,DIRECT`、`DOMAIN,steampipe.akamaized.net,DIRECT`、`steamcontent.com,DIRECT`，其后再放 `GEOSITE,steam,<代理组>`；
   - **游戏内插件仓库域名排在游戏进程直连之前**：把插件源域名与 `jsdelivr.net`/`ghcr.io` 放在 `PROCESS-NAME,<游戏主程序>.exe,DIRECT` 之前，末尾用默认 `DIRECT` 在首位的 `🌐 外网兜底` 策略组替换 `MATCH`。

---

### 剧本 E：显示器 / 外接音响突然无声的全链路只读定界
- **典型症状**：系统升级、驱动更新或息屏唤醒后，音量滑块正常且能选中显示器音频端点，但突然没声音。
- **第 1 步（先问清物理接线，切忌过早结案！）**：
  - 查阅显示器准确型号的官方规格页确认是否有 `Built-in Speakers`。
  - **实战铁律**：**查出电竞/OLED 显示器“无内置扬声器”时，严禁直接结案！** 许多高刷显示器支持把 DP/HDMI 数字音频解码送往显示器背面的 **3.5mm 音频孔**——务必先问清朋友：**“你的外接音响音频信号线是插在显示器背面 3.5mm 孔，还是主机后面（USB 是否仅供电）？”**
- **第 2 步（3 秒实时播放峰值定界）**：
  - 让朋友在桌面正常播放一段音乐或视频，在交互桌面会话运行：
    ```powershell
    python -X utf8 cyberbox.py local audio --meter
    ```
  - 对照 `Core Audio 实时播放峰值采样` 表：
    - 目标端点 `nonzero_samples > 0` 且未静音 → **证明 Windows 音频流已正常送到显卡 DP/HDMI 驱动**，故障锁定在下游（显示器自身 OSD 静音/音量归零、输入源不匹配、3.5mm 线松动或音响供电）；
    - 目标端点峰值为 `0` 而另一端点持续有峰值 → 应用固定输出路由或默认播放/默认通信设备选错；
    - 全部端点无峰值或服务未运行 → 核查播放源、独占模式与 `Audiosrv` / `AudioEndpointBuilder`。
- **第 3 步（核对显示器 OSD 与升级日志）**：
  - 请朋友查看显示器 OSD 菜单中的音量、静音开关与音频来源（支持 DDC/CI 的显示器也可用 `dxva2.dll` `GetVCPFeatureAndVCPFeatureReply` 只读查询 VCP `0x62` 音量与 `0x8D` 静音，**严禁在只读阶段调用 `SetVCPFeature`**）；
  - 对照 `Microsoft-Windows-Audio/Operational` 与系统升级时间线，注意区分“无关残留虚拟声卡驱动报错”与“显卡 HD Audio 驱动延迟启动后已恢复正常”。

---

### 剧本 F：2.4GHz 无线游戏耳机断连、爆音与 USB 拓展台不识别
- **适用设备**：带独立 2.4GHz USB 接收器的无线游戏耳机（如 HyperX Cloud III Wireless 等）及无线键鼠/手柄接收器。
- **第 1 步（拆解四类截然不同的“断连/没声”）**：
  运行 `python -X utf8 cyberbox.py audio <friend-id>`，结合问诊区分：
  1. **USB 总线脱线**：接收器从设备树消失、伴随拔插提示音或 `EnumerationRetryCount > 0`（查上行线、拓展台供电或分控开关）；
  2. **2.4GHz 射频丢包**：USB 接收器始终在线（厂商日志与 `Kernel-PnP` 可能完全无报错！），但转头、隔墙或大幅甩动高回报率无线鼠标时断音；
  3. **音频增强（APO/SysFx）异常**：设备在线但爆音、破音或厂商音效组件初始化失败；
  4. **拓展台“亮灯却不认”**：接收器指示灯亮，但外接集线器 `children_count = 0`。
- **第 2 步（2.4GHz 射频物理隔离法）**：
  - 将耳机接收器从机箱背板（有金属遮挡 + 工作中的 USB 3.0 移动固态/采集卡宽频底噪）通过延长座或桌面 USB 2.0 集线器引到桌面无遮挡处；
  - 与 **1000Hz～8000Hz 无线鼠标接收器**及**第二颗无线耳机接收器**拉开 **20cm 以上**距离（闲置接收器建议拔下或用分控开关断电）。
- **第 3 步（桌面 USB 2.0 拓展台 / 机械分控台的三大物理铁律）**：
  1. **Single-TT 集线器单路实时音频上限**：常见桌面 4 口 USB 2.0 拓展台（如 `FE1.1s` Single-TT 芯片）所有全速设备共享周期性等时带宽，**同一拓展台上最多只开 1 路实时 USB 声卡/无线耳机**（可搭配有线手柄/键鼠，切勿同时插两块 USB 声卡或桌面 USB 麦克风，否则必出爆音或“USB 控制器资源不足”）；
  2. **亮灯 ≠ 通数据（纯充电口与机械开关陷阱）**：许多带外接电源的桌面拓展台/增高架混有「纯供电口」与「USB 2.0 数据口」，且带单口机械拨动开关——接收器亮灯只证明通了 5V 电，必须核对集线器子节点枚举；
  3. **单面焊线 `C母转A公` 转接头翻转 180° 验证**：廉价 C转A 小转接头常只做单面 USB 2.0 数据触点（一面仅供电、翻面才通数据）——遇到数据口亮灯不枚举，先将接收器从转接头拔出**翻转 180° 反插**复测！

---

### 剧本 G：40GB+“既乱又不敢动”的桌面与用户目录无损瘦身
- **典型症状**：桌面或默认下载目录塞了几十 GB，混有快捷方式、截图表情包、陈年大型压缩包、便携游戏启动器与活跃开发/游戏插件，朋友想腾 C 盘却一步也不敢动。
- **第 1 步（先识别桌面四重冲突角色与写死路径依赖）**：
  在制定任何移动计划前，先排查桌面目录是否被以下任一活跃链路引用：**① 正在运行的进程路径、② 游戏启动器/插件 JSON 配置中的绝对路径（如本地插件加载目录）、③ 自启动项/服务路径、④ `.lnk` 快捷方式目标与工作目录**。命中任一活跃依赖的目录首轮一律**原位保护**！
- **第 2 步（留意 `User Shell Folders` 迁移后的遗留默认路径）**：
  同时核对注册表 `User Shell Folders` 真实路径与旧 `C:\Users\<User>\Downloads`——即便系统下载目录早已迁往其他盘，部分写死 `%USERPROFILE%\Downloads` 的软件仍会自动重建旧目录并写入新文件，切勿误判为历史重复垃圾一刀切删除。
- **第 3 步（全盘水位勘察 + 热/温/冷三温层分流）**：
  查看全机所有硬盘的剩余空间与介质（避免把几十 GB 冷备份全塞进主力游戏/AI 工作盘导致高速盘水位告急）：
  - **Hot（热层）**：有硬编码插件挂载的启动器与高频入口 → 原位保留；
  - **Warm（温层）**：无硬编码耦合的独立便携工具、近期工程截图 → 迁入高速数据盘并在桌面留 `.lnk` 快捷方式；
  - **Cold（冷层）**：10GB+ 封存模型/备份大包、跨年老录像与旧图库 → 迁入大容量归档备份盘。
- **第 4 步（风险递进四步法与防复胖收尾）**：
  1. **严禁把“清理缓存/重复包”与“搬移程序目录”混在同一批次**（注意：同名 `.zip` 与同名文件夹不等同于完全重复，需确认非部分解压或版本备份）；
  2. **跨盘无损搬运铁律**：必须执行 **「复制到目标盘 → 逐项校验文件总数、相对路径与总字节数 100% 一致（核心资产校验 SHA-256）→ 用户确认无误后再移除桌面源」**，严禁裸调跨盘剪切；
  3. **入口与实体分离**：对仍需保留桌面顺手打开习惯的图库目录，可在原目录安全腾空后经授权建立 NTFS 目录联接（`mklink /J "<Desktop>\图库" "<归档盘>\图库"`，本工具单遍扫描器已自动识别并跳过 `ReparsePoint` 不重复计费）；
  4. **完工五项终验 + 单一收件箱防复胖**：自动复核所有插件配置路径可达、桌面 `.lnk` 零新增死链、软链接连通；并在桌面建立唯一的 **`00_临时中转`** 文件夹承接日常随手保存的散件，每月花 2 分钟归置一次即可彻底告别桌面复胖。

---

### 剧本 H：在线清理显卡着色器（`DXCache`）后窗口黑块 & 异构双屏副屏鼠标消失
- **典型症状**：朋友刚在运行中的 Windows 桌面清理完 `AppData\Local\NVIDIA\DXCache`（选了“跳过正在使用的文件”），紧接着打开浏览器、聊天软件或切换标签页时出现**大量窗口局部或整块黑屏**，且在双显示器环境下**鼠标一移过主副屏边界进入副屏，光标图标直接隐身消失**（实际坐标仍在副屏，右键还能弹出菜单）。
- **核心病根（三层机理叠加，`cyberbox.py perf` 已支持自动检出）**：
  1. **常驻进程锁住的旧 `.nvph` 索引与已删着色器数据块失步**：清理时虽然退出了游戏，但从开机一直运行的 `dwm.exe`（桌面窗口管理器）、`explorer.exe`、`NVIDIA Overlay.exe` 及 Chromium 内核应用（QQ/浏览器等）在内存中仍攥着几十个小的 `.nvph` 着色器索引头文件句柄，而配套的大型编译后着色器数据块已被删光（`>1MB` 数据块降为 `0`）。窗口重绘或图层合成时，显卡驱动按旧索引去磁盘读取已删数据失败，DirectX / Chromium 管线无法绑定着色器而渲染出黑块；
  2. **主副屏异构刷新率 + 异构 DPI 缩放下的 DWM / MPO 光标叠加层失效**：当主屏与副屏刷新率不同（如 `144Hz` + `59/60Hz`）且 DPI 缩放比例不同（如 `100%` + `125%`）时，副屏鼠标无法走原生直通硬件光标，必须依赖 `dwm.exe` 与显卡 **MPO（多平面叠加）** 着色器管线做实时缩放合成。`DXCache` 在线清空导致副屏光标叠加平面绑定失败，鼠标跨入副屏即失去渲染图层；
  3. **后台远程串流光标钩子叠加放大**：若后台驻留了远程控制/游戏串流软件（如网易 UU 远程 `GameViewer`、向日葵、ToDesk、Parsec 等，尤其是曾在副屏建立过远程捕获会话），其屏幕捕获与硬件光标钩子在 DWM 图层异常时会进一步锁死副屏光标隐藏状态。
- **两步立竿见影恢复法（100% 根治且不再复发）**：
  1. **第 1 步（2 秒不关软件急救）**：同时按下键盘 **`Win + Ctrl + Shift + B`**（屏幕会黑闪 1 秒并听到“滴”的一声，Windows 会强制热重置显卡显示管线与 `dwm.exe` 双屏硬件光标层），并彻底退出后台驻留的远程串流客户端；
  2. **第 2 步（彻底释放残缺句柄）**：若热重置后仍有部分窗口发黑或副屏无光标，**直接重启一次电脑**——只有重启才能彻底释放 `dwm.exe`、`explorer.exe`、`NVIDIA Overlay` 锁死的残缺 `.nvph` 文件句柄；开机后显卡驱动会自动从零建立完整配对的全新着色器缓存，黑屏与副屏无鼠标立即彻底消失。
