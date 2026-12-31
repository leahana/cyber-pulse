from __future__ import annotations

import re
from typing import Any, Dict, List

POWER_SAVER_GUID = "a1841308-3541-4fab-bc81-f71556f20b4a"
BALANCED_GUID = "381b4222-f694-41f0-9685-ff5bb260df2e"
OVERLAY_BEST_EFFICIENCY_GUID = "961cc777-2547-4f9d-8174-7d86181b8a7a"

SEVERITY_ORDER = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}

_PROXY_CRED_RE = re.compile(r"(://)([^/@\s]+@)")
_PROXY_QUERY_RE = re.compile(r"\?[^\s]*$")


def sanitize_proxy_display(raw: Any) -> str:
    """Redact user:pass@ credentials and query parameters from proxy strings."""
    text = str(raw or "").strip()
    if not text:
        return ""
    text = _PROXY_CRED_RE.sub(r"\1***@", text)
    text = _PROXY_QUERY_RE.sub("", text)
    return text


def analyze_perf_snapshot(snapshot: Dict[str, Any]) -> Dict[str, Any]:
    """Deterministically audit a `perf` snapshot for common Windows stutter & misconfiguration root causes."""
    if snapshot.get("type") != "perf":
        raise ValueError(f"Expected snapshot type='perf', got {snapshot.get('type')!r}")

    meta = snapshot.get("meta") or {}
    sys_info = snapshot.get("system") or {}
    power = snapshot.get("power_cpu") or {}
    storage = snapshot.get("storage_io") or {}
    display = snapshot.get("display_gpu") or {}
    sec = snapshot.get("security_bg") or {}
    ev_net = snapshot.get("events_network") or {}

    findings: List[Dict[str, str]] = []
    ruled_out: List[str] = []
    notes: List[str] = []

    def add_finding(fid: str, severity: str, category: str, title: str, evidence: str, why: str, fix: str) -> None:
        findings.append(
            {
                "id": fid,
                "severity": severity,
                "category": category,
                "title": title,
                "evidence": evidence,
                "why": why,
                "fix": fix,
            }
        )

    # ------------------------------------------------------------------
    # 0. Memory & Commit Charge sanity check (tests "not a RAM issue" hypothesis)
    # ------------------------------------------------------------------
    ram_tot = float(sys_info.get("ram_total_gb") or 0.0)
    ram_free = float(sys_info.get("ram_free_gb") or 0.0)
    commit_used = float(sys_info.get("commit_used_gb") or 0.0)
    commit_limit = float(sys_info.get("commit_limit_gb") or 0.0)
    commit_pct = float(sys_info.get("commit_pct") or 0.0)
    nonpaged_mb = float(sys_info.get("nonpaged_pool_mb") or 0.0)

    ram_flagged = False
    if ram_tot > 0:
        used_pct = round(((ram_tot - ram_free) / ram_tot) * 100, 1)
        if ram_free < 2.0 or used_pct >= 88.0:
            ram_flagged = True
            add_finding(
                "ram-pressure",
                "HIGH",
                "内存与提交压力",
                "当前物理内存剩余极低，已接近换页临界区",
                f"总内存 {ram_tot:.2f} GB，当前可用仅 {ram_free:.2f} GB（已用 {used_pct}%）",
                "可用物理内存耗尽会迫使系统频繁读写虚拟内存（pagefile），造成切屏与操作明显顿挫。",
                "结合 quick 快照中的 Top RAM 进程排查高占用后台应用，并确认虚拟内存位于高速 SSD。",
            )

    if commit_limit > 0 and commit_pct >= 88.0:
        ram_flagged = True
        sev = "HIGH" if commit_pct >= 93.0 else "MEDIUM"
        add_finding(
            "commit-charge-pressure",
            sev,
            "内存与提交压力",
            f"系统提交内存（Commit Charge）已达上限的 {commit_pct:.1f}%",
            f"已提交 {commit_used:.2f} / 提交上限 {commit_limit:.2f} GB（物理内存可用 {ram_free:.2f} GB）",
            "即使物理内存表面还有剩余，当「物理内存 + 分页文件」总提交配额逼近上限（常见于手动把虚拟内存改得过小或浏览器/WSL/IDE 句柄泄漏），新内存分配会抖动甚至触发程序闪退。",
            "将高速 SSD 上的虚拟内存恢复为「系统管理的大小」，并检查长时间未重启的高占用进程。",
        )

    if nonpaged_mb >= 2048.0:
        notes.append(
            f"内核非分页池（Nonpaged Pool）当前为 {nonpaged_mb:.0f} MB（偏高）：若开机越久内存占用越涨且任务管理器进程加起来对不上账，可留意网卡/声卡/外设内核驱动是否存在池泄漏。"
        )

    if ram_tot > 0 and not ram_flagged:
        used_pct = round(((ram_tot - ram_free) / ram_tot) * 100, 1)
        commit_note = (
            f"，总提交内存 {commit_used:.2f}/{commit_limit:.2f} GB（{commit_pct:.1f}%）"
            if commit_limit > 0
            else ""
        )
        ruled_out.append(
            f"物理内存余量充足（总 {ram_tot:.2f} GB / 当前可用 {ram_free:.2f} GB，已用 {used_pct}%{commit_note}），支持「非内存容量不足导致卡顿」的判断。"
        )

    # Check firmware-reported memory clock vs module speed (informational hint, never overclaim XMP)
    ram_sticks = sys_info.get("ram_sticks") or []
    slow_sticks = []
    for st in ram_sticks:
        rated = int(st.get("speed_mhz") or 0)
        cfg_mhz = int(st.get("configured_mhz") or 0)
        if rated > 0 and 0 < cfg_mhz < rated and (rated - cfg_mhz) >= 400:
            slow_sticks.append(f"{st.get('locator') or 'DIMM'}: 当前配置 {cfg_mhz} MT/s < 模块标称 {rated} MT/s")
    if slow_sticks:
        notes.append(
            "固件报告的内存配置速度低于内存条标称值（" + "；".join(slow_sticks) + "）：可能处于主板默认 JEDEC 频率、混插降频或未启用 XMP/EXPO，可在 BIOS 核对（若近期有蓝屏则保持默频优先稳定）。"
        )

    # ------------------------------------------------------------------
    # 1. Power Plan & CPU Throttling
    # ------------------------------------------------------------------
    scheme_guid = str(power.get("scheme_guid") or "").lower()
    scheme_name = str(power.get("scheme_name") or "")
    overlay_guid = str(power.get("overlay_ac_guid") or "").lower()
    raw_max_ac = power.get("max_cpu_pct_ac")
    max_ac = int(raw_max_ac) if raw_max_ac is not None else -1
    boost_ac = int(power.get("boost_mode_ac") if power.get("boost_mode_ac") is not None else -1)
    aspm_ac = int(power.get("pcie_aspm_ac") if power.get("pcie_aspm_ac") is not None else -1)
    on_battery = power.get("ac_online") is False

    power_ok = True
    if on_battery:
        raw_max_dc = power.get("max_cpu_pct_dc")
        max_dc = int(raw_max_dc) if raw_max_dc is not None else -1
        dc_note = f"，电池模式最大处理器状态={max_dc}%" if max_dc > 0 else ""
        notes.append(f"当前处于电池供电状态（DC{dc_note}）：若仅在拔掉电源后感觉掉帧或降频，请核对电池供电策略与适配器连接。")

    if scheme_guid == POWER_SAVER_GUID or "节能" in scheme_name or "power saver" in scheme_name.lower():
        power_ok = False
        add_finding(
            "power-saver-plan",
            "HIGH",
            "电源与CPU",
            "当前电源计划处于「节能」模式",
            f"激活电源计划: {scheme_name or scheme_guid}",
            "节能计划会大幅压低 CPU 频率与升频响应速度，桌面交互、浏览器滚动和游戏都会明显卡顿。",
            "在「控制面板 → 电源选项」切回「平衡（Balanced）」或「高性能」。",
        )

    if overlay_guid == OVERLAY_BEST_EFFICIENCY_GUID:
        power_ok = False
        add_finding(
            "power-overlay-efficiency",
            "HIGH",
            "电源与CPU",
            "Windows 电源模式滑块被设为「最佳能效」",
            f"ActiveOverlayAcPowerScheme = {overlay_guid}（最佳能效）",
            "即使传统电源计划是平衡，Windows 10/11 电源模式设为最佳能效也会压制突发负载升频。",
            "在「设置 → 系统 → 电源」将电源模式改为「平衡」或「最佳性能」。",
        )

    if 0 < max_ac < 100:
        power_ok = False
        add_finding(
            "cpu-max-throttled",
            "HIGH",
            "电源与CPU",
            f"高级电源设置中「最大处理器状态」被限制为 {max_ac}%",
            f"PROCTHROTTLEMAX (接通电源) = {max_ac}%",
            "多数 Windows 平台只要最大处理器状态低于 100%（例如常见的 99%“降温偏方”），就会限制或关闭动态加速（Turbo Boost），明显拉低单核突发响应性能。",
            "在高级电源设置 → 处理器电源管理 → 最大处理器状态，改回 100%，并结合散热与实际频率表现核对。",
        )

    if boost_ac == 0:
        power_ok = False
        add_finding(
            "cpu-boost-disabled",
            "HIGH",
            "电源与CPU",
            "处理器性能提升模式（Turbo Boost）被显式禁用",
            "PERFBOOSTMODE (AC) = 0 (Disabled)",
            "CPU 被限制在基础频率及以下，遇到瞬时 UI 渲染、解压、脚本或游戏主线程负载时容易掉帧。",
            "将处理器性能提升模式恢复为默认（Aggressive / Enabled）。",
        )

    if aspm_ac == 2:
        add_finding(
            "pcie-aspm-max-saving",
            "MEDIUM",
            "电源与CPU",
            "PCI Express 链接状态电源管理处于「最大电源节省量」",
            "SUB_PCIEXPRESS / ASPM (AC) = 2 (Maximum Power Savings)",
            "接电状态下开启最大 PCIe 节能，在部分主板上可能导致独显或 NVMe SSD 从低功耗态唤醒时出现微卡顿。",
            "若伴有偶发瞬时顿挫，可在高级电源设置 → PCI Express → 链接状态电源管理中将接通电源设为「关闭」或「中等」做对照验证。",
        )

    if power_ok:
        if max_ac >= 100:
            ruled_out.append(
                f"电源计划与 CPU 性能上限正常（计划: {scheme_name or '默认'}，接电最大处理器状态: {max_ac}%）。"
            )
        else:
            notes.append(
                f"激活电源计划未见节能锁死（计划: {scheme_name or scheme_guid or '未知'}），但最大处理器状态（PROCTHROTTLEMAX）未能读取（未知），未直接归入已排除项。"
            )

    # ------------------------------------------------------------------
    # 2. Storage Mapping, Pagefile on HDD, Low SSD Space, Latency & Health
    # ------------------------------------------------------------------
    drives = storage.get("logical_drives") or []
    phys = storage.get("physical_disks") or []
    pagefiles = storage.get("pagefiles") or []

    c_drive = next((d for d in drives if str(d.get("drive", "")).upper() == "C:"), None)
    if c_drive:
        if str(c_drive.get("media_type", "")).upper() == "HDD":
            add_finding(
                "os-on-hdd",
                "HIGH",
                "存储与虚拟内存",
                "系统盘 C: 安装在机械硬盘（HDD）上",
                f"C: -> {c_drive.get('physical_name')} (MediaType=HDD)",
                "Windows 10/11 日常后台随机读写极高，系统盘在 HDD 上会造成持续卡顿与响应迟缓。",
                "强烈建议将系统迁移至 SSD。",
            )
        elif float(c_drive.get("free_gb") or 100.0) < 15.0 or float(c_drive.get("used_pct") or 0.0) >= 90.0:
            add_finding(
                "c-ssd-nearly-full",
                "HIGH",
                "存储与虚拟内存",
                "系统盘 SSD 剩余空间过低，易触发缓外掉速与写放大",
                f"C: 剩余 {c_drive.get('free_gb')} GB / 总 {c_drive.get('total_gb')} GB（已用 {c_drive.get('used_pct')}%）",
                "绝大多数无缓/TLC SSD 在占用超过 85%~90% 后 SLC 缓存缩水，写入延迟会飙升造成间歇卡顿。",
                "运行 C 盘扫描（local scan --skip-dism）查看可清理缓存，建议为系统 SSD 留出 15%~20% 空闲空间。",
            )

    hdd_pfs = [pf for pf in pagefiles if str(pf.get("media_type", "")).upper() == "HDD"]
    if hdd_pfs:
        names = ", ".join(f"{p.get('name')} ({p.get('allocated_mb')} MB)" for p in hdd_pfs)
        add_finding(
            "pagefile-on-hdd",
            "HIGH",
            "存储与虚拟内存",
            "虚拟内存（pagefile.sys）被配置在机械硬盘（HDD）上！",
            f"位于 HDD 的分页文件: {names}",
            "这是极隐蔽的「内存明明没满却经常卡死几秒」元凶：Windows 即使内存充裕也会把后台冷页换出，一旦落在机械盘寻道上，切窗口就会假死 1~5 秒。",
            "在「高级系统设置 → 性能设置 → 高级 → 虚拟内存」中，取消机械盘分页文件，仅保留在高速 NVMe/SSD 分区（系统管理的大小）。",
        )
    elif pagefiles:
        ruled_out.append(
            "虚拟内存位置正常（"
            + ", ".join(f"{p.get('name')}[{p.get('media_type')}]" for p in pagefiles)
            + "，未误放在机械盘）。"
        )

    if str(storage.get("temp_media_type") or "").upper() == "HDD":
        add_finding(
            "temp-on-hdd",
            "MEDIUM",
            "存储与虚拟内存",
            "用户临时目录 TEMP 被重定向到了机械硬盘（HDD）",
            f"TEMP = {storage.get('temp_path')} (HDD)",
            "浏览器、解压、编译及大量桌面软件会频繁同步写入 TEMP，放在 HDD 会拖慢软件启动与操作响应。",
            "建议将环境变量 TEMP / TMP 放回 SSD 分区。",
        )

    for pd in phys:
        p_name = pd.get("friendly_name") or f"Disk {pd.get('disk_number')}"
        health = str(pd.get("health") or "Healthy")
        r_err = pd.get("read_errors")
        w_err = pd.get("write_errors")
        temp_c = pd.get("temperature_c")
        r_lat = pd.get("read_lat_max_ms")
        w_lat = pd.get("write_lat_max_ms")

        if health.lower() not in ("healthy", "unknown", "") or (r_err and r_err > 0) or (w_err and w_err > 0):
            add_finding(
                f"disk-health-{pd.get('disk_number')}",
                "HIGH",
                "存储与虚拟内存",
                f"物理磁盘 {p_name} 健康状态或读写纠错异常",
                f"Health={health}, ReadErrors={r_err}, WriteErrors={w_err}",
                "磁盘出现坏块或不可纠正错误时，I/O 重试会导致系统整机间歇冻住。",
                "先备份该盘重要数据，再用 CrystalDiskInfo / 厂商工具核查 SMART 明细。",
            )
        if temp_c is not None and int(temp_c) >= 70:
            add_finding(
                f"disk-hot-{pd.get('disk_number')}",
                "HIGH",
                "存储与虚拟内存",
                f"SSD/磁盘 {p_name} 温度过高（{temp_c}°C）",
                f"Temperature = {temp_c}°C",
                "NVMe SSD 超过 70°C 通常触发主控过热保护（Thermal Throttling），读写速度骤降引发卡顿。",
                "检查 M.2 散热马甲、导热垫贴膜及机箱风道。",
            )
        if (r_lat is not None and int(r_lat) >= 800) or (w_lat is not None and int(w_lat) >= 800):
            add_finding(
                f"disk-latency-{pd.get('disk_number')}",
                "MEDIUM",
                "存储与虚拟内存",
                f"磁盘 {p_name} 记录到高历史读写峰值延迟",
                f"ReadLatencyMax={r_lat} ms, WriteLatencyMax={w_lat} ms",
                "历史单次接近 1 秒以上的磁盘峰值延迟可能对应大文件写入、节能唤醒或瞬时 I/O 阻塞（历史极值不等同于硬盘损坏）。",
                "结合事件日志中的 disk/stornvme 记录与后台同步盘/杀软排查。",
            )

    trim_raw = str(storage.get("trim_query_raw") or "")
    if "DisableDeleteNotify = 1" in trim_raw and "NTFS" in trim_raw.upper():
        add_finding(
            "ntfs-trim-disabled",
            "MEDIUM",
            "存储与虚拟内存",
            "NTFS TRIM（DisableDeleteNotify=1）被关闭",
            trim_raw,
            "SSD 长期不执行 TRIM 会导致主控垃圾回收效率下降，写入性能衰减。",
            "确认无特殊数据恢复冻结需求后，可由管理员评估恢复 `fsutil behavior set DisableDeleteNotify 0`。",
        )

    # ------------------------------------------------------------------
    # 3. Display Refresh Rate, GPU Output Port, HAGS / MPO / GameDVR
    # ------------------------------------------------------------------
    screens = display.get("screens") or []
    gpus = display.get("gpus") or []
    has_dgpu = any(
        any(k in str(g.get("name", "")).lower() for k in ("geforce", "rtx", "gtx", "radeon rx", "arc a", "arc b"))
        for g in gpus
    )

    hz_flagged = False
    for sc in screens:
        cur_hz = int(sc.get("current_hz") or 0)
        max_hz = int(sc.get("max_hz_at_current_res") or 0)
        adapter = str(sc.get("adapter_name") or "")
        res_str = f"{sc.get('width')}x{sc.get('height')}"
        if max_hz >= 100 and 0 < cur_hz <= 65:
            hz_flagged = True
            add_finding(
                f"low-refresh-{sc.get('device_name')}",
                "HIGH",
                "显示与显卡设置",
                f"高刷显示器当前仅跑在 {cur_hz}Hz（当前分辨率最高支持 {max_hz}Hz）",
                f"{sc.get('device_name')} ({adapter}, {res_str}): 当前 {cur_hz}Hz / 支持 {max_hz}Hz",
                "高刷屏掉回 60Hz 会让鼠标移动、窗口拖拽和网页滚动在视觉上明显不跟手。",
                "在「设置 → 系统 → 屏幕 → 高级显示器设置」切回最高刷新率。",
            )
        elif max_hz - cur_hz >= 25 and cur_hz > 0:
            hz_flagged = True
            add_finding(
                f"suboptimal-refresh-{sc.get('device_name')}",
                "MEDIUM",
                "显示与显卡设置",
                f"显示器刷新率未开满（当前 {cur_hz}Hz / 支持 {max_hz}Hz）",
                f"{sc.get('device_name')} ({adapter}, {res_str}): 当前 {cur_hz}Hz / 支持 {max_hz}Hz",
                "未运行在显示器原生最高刷新率档位。",
                "在「高级显示器设置」核对是否需要切至最高刷新率（或确认是否为刻意锁帧）。",
            )

        if has_dgpu and any(k in adapter.lower() for k in ("uhd graphics", "iris", "hd graphics", "radeon(tm) graphics")):
            add_finding(
                f"monitor-on-igpu-{sc.get('device_name')}",
                "MEDIUM",
                "显示与显卡设置",
                "检测到独显存在，但显示器信号由核显输出",
                f"{sc.get('device_name')} 输出适配器为: {adapter}",
                "若这是台式机，通常意味着显示器线插到了主板核显口而非独显口，会导致性能受损与跨显卡复制延迟（若是笔记本内屏或扩展坞则可能属正常混合显卡输出）。",
                "台式机请将 DP/HDMI 线改插到独立显卡接口；笔记本请检查是否有「独显直连（MUX Switch）」开关。",
            )

    if screens and not hz_flagged:
        hz_desc = ", ".join(f"{s.get('width')}x{s.get('height')}@{s.get('current_hz')}Hz" for s in screens)
        ruled_out.append(f"显示器刷新率设置正常（{hz_desc}）。")

    bad_gpus = [g for g in gpus if int(g.get("error_code") or 0) != 0]
    for bg in bad_gpus:
        add_finding(
            "gpu-error-code",
            "HIGH",
            "显示与显卡设置",
            f"显卡设备状态异常: {bg.get('name')}",
            f"Status={bg.get('status')}, ConfigManagerErrorCode={bg.get('error_code')}",
            "显卡驱动报错或被系统停用会导致桌面回退软件渲染，整机严重掉帧。",
            "检查设备管理器报错代码，建议用 DDU 或官方安装包执行清洁安装。",
        )

    virt_gpus = [
        g.get("name", "")
        for g in gpus
        if any(k in str(g.get("name", "")).lower() for k in ("virtual", "gameviewer", "mumu", "sunlogin", "todesk", "parsec", "iddsample", "spacedesk"))
    ]
    if virt_gpus:
        notes.append(f"检测到虚拟显示适配器已安装（{', '.join(virt_gpus)}）：若切屏或全屏游戏偶发锁 60Hz/闪屏，可临时禁用未在使用的虚拟屏做 A/B 对照。")

    if display.get("bg_recording_enabled") == 1:
        add_finding(
            "gamedvr-bg-recording",
            "MEDIUM",
            "显示与显卡设置",
            "Windows Game DVR「后台持续录制」处于开启状态",
            "HKCU\\...\\GameDVR\\HistoricalCaptureEnabled = 1",
            "系统会在游戏/全屏应用后台持续编码并写盘，容易引发周期性掉帧与显存/I/O 抖动。",
            "若不需要自动回放录屏，可在「设置 → 游戏 → 摄像（Captures）」关闭后台录制。",
        )

    # 3b. NVIDIA DXCache orphaned locked .nvph detection after online cleanup
    dxc = display.get("nvidia_dxcache") or {}
    if dxc.get("exists"):
        nvph_cnt = int(dxc.get("nvph_count") or 0)
        bin_cnt = int(dxc.get("bin_toc_count") or 0)
        slab_cnt = int(dxc.get("large_slab_count") or 0)
        tot_mb = float(dxc.get("total_mb") or 0.0)
        if (
            nvph_cnt > 0
            and bin_cnt == 0
            and slab_cnt == 0
            and (bool(dxc.get("dir_newer_than_files")) or (bool(dxc.get("dir_modified_after_boot")) and tot_mb < 16.0))
        ):
            add_finding(
                "dxcache-orphaned-after-online-clean",
                "HIGH",
                "显示与显卡设置",
                "NVIDIA DXCache 在线清理后残留孤立 .nvph 索引句柄，着色器数据已失步！",
                f"DXCache 仅存 {nvph_cnt} 个被锁 .nvph 索引头（共 {tot_mb:.2f} MB），>1MB 着色器数据块=0，且目录在本轮开机后发生过删除但尚未重启",
                "dwm.exe、explorer.exe、NVIDIA Overlay 及浏览器/QQ 等常驻进程内存仍攥着旧 .nvph 索引句柄；在线删空数据块后，窗口重绘与双屏 MPO 光标合成按旧索引读取失败，会导致窗口局部/整块黑屏及副屏鼠标光标直接消失。",
                "① 先按 Win + Ctrl + Shift + B（2 秒热重置显卡驱动与 DWM 双屏硬件光标层）；② 若仍有窗口发黑或副屏无鼠标，直接【重启一次电脑】释放常驻进程旧句柄，开机后驱动会自动从零重建配对缓存（100% 根治）。",
            )

    # 3c. Mixed Multi-Monitor (different Hz / DPI scale) + Remote Capture Cursor Hook correlation
    if len(screens) >= 2:
        hz_vals = {int(s.get("current_hz") or 0) for s in screens if int(s.get("current_hz") or 0) > 0}
        scale_vals = {int(s.get("scale_pct") or 0) for s in screens if int(s.get("scale_pct") or 0) > 0}
        is_mixed_hz = len(hz_vals) >= 2
        is_mixed_dpi = len(scale_vals) >= 2
        remote_hook_names = ("gameviewer", "sunlogin", "todesk", "parsec")
        active_remote_hooks = [
            str(s.get("name"))
            for s in (sec.get("flagged_background_suites") or [])
            if any(rk in str(s.get("name", "")).lower() for rk in remote_hook_names)
        ]
        if (is_mixed_hz or is_mixed_dpi) and active_remote_hooks:
            scr_desc = " + ".join(
                f"{s.get('device_name')}[{s.get('width')}x{s.get('height')}@{s.get('current_hz')}Hz"
                + (f"/{s.get('scale_pct')}%缩放" if int(s.get("scale_pct") or 0) > 0 else "")
                + "]"
                for s in screens
            )
            add_finding(
                "mixed-multimon-remote-cursor-hook",
                "MEDIUM",
                "显示与显卡设置",
                "异构双屏（不同刷新率/DPI 缩放）叠加后台远程串流光标钩子驻留",
                f"{scr_desc}；后台驻留远控/串流进程: {', '.join(active_remote_hooks)}",
                "主副屏刷新率或 DPI 缩放不一致时，副屏鼠标依赖 dwm.exe 与显卡 MPO 多平面叠加管线实时缩放合成；后台驻留的远程串流屏幕捕获/光标钩子（如 UU 远程 GameViewer 等）在 DWM 图层重绘或清缓存后极易触发『鼠标移入副屏图标直接消失』或合成掉帧。",
                "若副屏看不到鼠标或跨屏顿挫：先彻底退出后台驻留的远程串流客户端，再按 Win + Ctrl + Shift + B 重建 DWM 双屏硬件光标层（若刚清理过 DXCache 请重启电脑）。",
            )
        elif is_mixed_dpi or is_mixed_hz:
            scr_desc = " / ".join(
                f"{s.get('width')}x{s.get('height')}@{s.get('current_hz')}Hz"
                + (f"({s.get('scale_pct')}%)" if int(s.get("scale_pct") or 0) > 0 else "")
                for s in screens
            )
            notes.append(
                f"当前为多屏异构显示配置（{scr_desc}）：副屏光标与窗口跨屏依赖 DWM + MPO 着色器合成。若日后遇到副屏鼠标隐身或局部黑块，优先按 Win + Ctrl + Shift + B 重置显卡显示层，且清理显卡着色器缓存后务必重启电脑。"
            )

    hags = display.get("hags_hw_sch_mode")
    mpo = display.get("mpo_overlay_test_mode")
    notes.append(
        f"图形合成参考开关：HAGS(HwSchMode)={hags if hags is not None else '系统默认'}, MPO(OverlayTestMode)={mpo if mpo is not None else '默认开启'}。"
        "（若出现浏览器播放视频/双屏切窗口微卡或局部黑块，这两个是经典可逆 A/B 验证项。）"
    )

    # ------------------------------------------------------------------
    # 4. Dual Antivirus, VBS / HVCI & Heavy Background Suites
    # ------------------------------------------------------------------
    avs = sec.get("antivirus_products") or []
    active_avs = [a.get("name", "") for a in avs if a.get("active")]
    if len(active_avs) >= 2:
        add_finding(
            "dual-active-antivirus",
            "HIGH",
            "安全与后台驻留",
            "检测到多个杀毒/实时防护同时处于激活状态",
            "同时激活: " + " + ".join(active_avs),
            "两套实时文件过滤驱动在内核层对同一次文件打开/写入重复拦截互扫，极易造成打开软件慢、保存卡顿与游戏读条掉帧。",
            "只保留一套主力实时防护（卸载或关闭另一套的实时文件监控，切勿裸奔关闭全部防护）。",
        )

    if sec.get("hvci_running") or int(sec.get("vbs_status") or 0) == 2:
        notes.append(
            "内核隔离 / 基于虚拟化的安全性（VBS / HVCI 内存完整性）当前处于开启状态：安全性更高，但在部分 CPU/游戏/模拟器高频调用场景会有约 5%~15% 性能开销（按安全需求自主权衡，勿盲目关闭）。"
        )

    flagged_suites = sec.get("flagged_background_suites") or []
    if flagged_suites:
        suite_desc = ", ".join(
            f"{s.get('name')}(x{s.get('count')}, {s.get('ram_mb')}MB, 累计CPU {s.get('cpu_s')}s)"
            for s in flagged_suites[:8]
        )
        notes.append(f"当前运行的外设驱动/同步/系统后台套件：{suite_desc}（注：CPU 秒数为进程启动以来累计时间，不代表此刻实时占满）。")

    # ------------------------------------------------------------------
    # 5. Stutter Event Log Signals (14d) & Dead Local Proxy
    # ------------------------------------------------------------------
    wininet_srv = sanitize_proxy_display(ev_net.get("wininet_proxy_server"))
    env_srv = sanitize_proxy_display(ev_net.get("env_proxy"))

    if ev_net.get("wininet_proxy_enabled") and ev_net.get("wininet_local_listening") is False:
        add_finding(
            "dead-wininet-proxy",
            "HIGH",
            "网络与系统阻塞",
            "系统代理已开启，但指向的本机代理端口未在监听！",
            f"WinINET ProxyEnable=1, ProxyServer={wininet_srv} (端口未监听)",
            "代理软件已退出却遗留了系统代理开关，会导致所有联网软件、右键菜单云组件和网页每次请求都卡等 TCP 超时才失败，体感像整机频发假死。",
            "在「设置 → 网络和 Internet → 代理」关闭使用代理服务器，或重新打开对应代理客户端。",
        )
    elif env_srv and ev_net.get("env_proxy_local_listening") is False:
        add_finding(
            "dead-env-proxy",
            "MEDIUM",
            "网络与系统阻塞",
            "环境变量 HTTP_PROXY/HTTPS_PROXY 指向的本机端口未监听",
            f"ENV Proxy = {env_srv} (端口未监听)",
            "命令行工具、Agent CLI、Node/Python/Git 等读取环境变量的程序会同步卡超时。",
            "清理失效的全局 HTTP_PROXY / HTTPS_PROXY 环境变量或启动对应本地代理服务。",
        )
    else:
        ruled_out.append("未发现指向本机死端口的残留系统代理或环境变量代理。")

    ev_groups = ev_net.get("stutter_event_groups_14d") or []
    ev_query_ok = ev_net.get("events_query_ok", True)
    ev_truncated = bool(ev_net.get("events_truncated"))
    ev_oldest = str(ev_net.get("events_oldest") or "")

    disk_ev_hits = [
        e for e in ev_groups
        if int(e.get("id") or 0) in (7, 11, 51, 129, 153, 154)
        and any(k in str(e.get("provider", "")).lower() for k in ("disk", "stor", "nvme", "ahci", "iastor"))
    ]
    if disk_ev_hits:
        desc = "; ".join(f"{e.get('provider')}#{e.get('id')} x{e.get('count')} (最近 {e.get('latest')})" for e in disk_ev_hits)
        add_finding(
            "event-disk-io-reset",
            "HIGH",
            "事件日志硬证据",
            "近 14 天系统日志抓到磁盘 I/O 重试或控制器超时重置（Event 129/153 等）",
            desc,
            "这是「电脑毫无征兆卡死 2~10 秒后又恢复、任务管理器磁盘 100% 响应时间几千毫秒」的头号铁证，常见于 SATA 线松动、M.2 接触不良、SSD 固件掉盘或电源节能冲突。",
            "核查对应磁盘编号、重新插拔/更换数据线或 M.2 槽位、升级 SSD 固件，并关闭 PCIe/AHCI 激进节能。",
        )
    elif not ev_query_ok:
        notes.append("系统事件日志读取受限或失败（未知），未能核查近 14 天磁盘 129/153 重置记录。")
    elif ev_truncated:
        notes.append(
            f"本次采样的最近 120 条目标系统事件（最早覆盖至 {ev_oldest or '未知时间'}，因高频事件截断未满 14 天）中未见磁盘超时重置（Event 129/153）。"
        )
    else:
        ruled_out.append("近 14 天有效系统日志范围内未见磁盘超时重置（Event 129/153）硬故障记录。")

    tdr_hits = [
        e for e in ev_groups
        if int(e.get("id") or 0) == 4101
        or ("nvlddmkm" in str(e.get("provider", "")).lower() and int(e.get("id") or 0) in (13, 14, 153))
    ]
    if tdr_hits:
        desc = "; ".join(f"{e.get('provider')}#{e.get('id')} x{e.get('count')} (最近 {e.get('latest')})" for e in tdr_hits)
        add_finding(
            "event-gpu-tdr",
            "HIGH",
            "事件日志硬证据",
            "近 14 天发生过显卡驱动超时崩溃与自动恢复（TDR 4101 / nvlddmkm）",
            desc,
            "显卡驱动无响应超过 2 秒会被 Windows 强制重置，表现为画面突然定格、黑屏闪一下后恢复。",
            "排查显卡超频/降压、电源供电线、HAGS/MPO 兼容性，或用 DDU 清洁重装稳定版显卡驱动。",
        )

    whea_hits = [e for e in ev_groups if "whea" in str(e.get("provider", "")).lower()]
    if whea_hits:
        desc = "; ".join(f"{e.get('provider')}#{e.get('id')} x{e.get('count')} (最近 {e.get('latest')})" for e in whea_hits)
        add_finding(
            "event-whea-hardware",
            "HIGH",
            "事件日志硬证据",
            "近 14 天抓到 WHEA 硬件/PCIe 总线纠错日志",
            desc,
            "特别是 WHEA Event 17（PCIe 可纠正错误刷屏）会在后台持续触发中断重传，导致声音爆音与画面周期性卡顿。",
            "检查显卡延长线（PCIe Gen4 改 Gen3 测试）、M.2 接口及 BIOS PCIe ASPM / CPU 电压设置。",
        )

    fw_throttle = [
        e for e in ev_groups
        if int(e.get("id") or 0) == 37 and "processor-power" in str(e.get("provider", "")).lower()
    ]
    if fw_throttle:
        desc = "; ".join(f"x{e.get('count')} (最近 {e.get('latest')})" for e in fw_throttle)
        add_finding(
            "event-firmware-cpu-limit",
            "HIGH",
            "事件日志硬证据",
            "系统记录到主板固件/BIOS 正在主动限制处理器速度（Event 37）",
            desc,
            "通常由供电不足（适配器功率不够/接触不良）、VRM/CPU 过热或 BIOS BD PROCHOT 触发强制锁低频。",
            "检查笔记本电源适配器/电池策略或用 HWiNFO64 观察 CPU 温度与 Thermal/Power Limit 标志。",
        )

    if not meta.get("is_elevated"):
        notes.append("当前以普通权限运行，部分底层 SMART 峰值延迟计数器与 NTFS TRIM 查询可能缺省；如需完整磁盘延迟数据，可在管理员终端重跑一次只读采集。")

    findings.sort(key=lambda item: SEVERITY_ORDER.get(item["severity"], 99))
    return {
        "findings": findings,
        "ruled_out": ruled_out,
        "notes": notes,
    }


def render_perf_report(snapshot: Dict[str, Any], analysis: Dict[str, Any]) -> str:
    meta = snapshot.get("meta") or {}
    sys_info = snapshot.get("system") or {}
    power = snapshot.get("power_cpu") or {}
    storage = snapshot.get("storage_io") or {}
    display = snapshot.get("display_gpu") or {}
    sec = snapshot.get("security_bg") or {}

    comp = meta.get("computer", "LOCAL-PC")
    user = meta.get("user", "")
    commit_line = ""
    if float(sys_info.get("commit_limit_gb") or 0.0) > 0:
        commit_line = f"｜提交内存 `{sys_info.get('commit_used_gb', 0)} / {sys_info.get('commit_limit_gb', 0)} GB ({sys_info.get('commit_pct', 0)}%)`"

    lines: List[str] = [
        f"# 赛博老中医 · 望闻问切卡顿与设置只读脉案：{comp}（{user}）",
        "",
        f"- **采集时间**：{snapshot.get('collected_at', '')}（耗时 `{meta.get('elapsed_sec', 0)}s`，管理员提权: `{meta.get('is_elevated', False)}`）",
        f"- **系统**：{sys_info.get('os_caption', '')}（Build `{sys_info.get('os_build', '')}`）｜已开机 `{sys_info.get('uptime_hours', 0)}h`",
        f"- **CPU / 内存**：{power.get('cpu_name', '')}（{power.get('cpu_cores', 0)}C/{power.get('cpu_threads', 0)}T）｜可用物理内存 `{sys_info.get('ram_free_gb', 0)} / {sys_info.get('ram_total_gb', 0)} GB`{commit_line}",
        "- **性质**：**100% 本机只读采集**，未修改任何系统设置、注册表或个人文件。",
        "",
        "## 一、核心脉案：检出的疑似设置异常与卡顿线索",
        "",
    ]

    findings = analysis.get("findings") or []
    if not findings:
        lines.append("- **未检出明显的高危静态设置错误**。建议结合下方「观察项 / 累计 CPU 进程」或在卡顿复现瞬间重跑一次抓现场。")
    else:
        for idx, f in enumerate(findings, 1):
            badge = {"HIGH": "[高嫌疑]", "MEDIUM": "[中嫌疑]", "LOW": "[低嫌疑]"}.get(f["severity"], "[提示]")
            lines.extend(
                [
                    f"### {idx}. {badge} {f['title']}（{f['category']}）",
                    f"- **实测证据**：`{f['evidence']}`",
                    f"- **为什么会卡**：{f['why']}",
                    f"- **验证 / 调整建议**：{f['fix']}",
                    "",
                ]
            )

    lines.extend(["## 二、已排除项（拿实测数据说话）", ""])
    for r in analysis.get("ruled_out") or []:
        lines.append(f"- {r}")

    if analysis.get("notes"):
        lines.extend(["", "## 三、可逆 A/B 对照与观察项", ""])
        for n in analysis["notes"]:
            lines.append(f"- {n}")

    lines.extend(
        [
            "",
            "## 四、关键底座快照（供 Agent CLI 交叉核对）",
            "",
            "### 1. 盘符 ↔ 物理磁盘介质映射",
            "",
            "| 盘符 | 容量（可用/总） | 使用率 | 介质 / 总线 | 物理磁盘 |",
            "| --- | ---: | ---: | --- | --- |",
        ]
    )
    for d in storage.get("logical_drives") or []:
        lines.append(
            f"| **{d.get('drive')}** | {d.get('free_gb')} / {d.get('total_gb')} GB | {d.get('used_pct')}% | `{d.get('media_type')}` / `{d.get('bus_type')}` | {d.get('physical_name')} |"
        )

    screens = display.get("screens") or []
    if screens:
        lines.extend(
            [
                "",
                "### 2. 活动显示器与刷新率 / DPI 缩放",
                "",
                "| 显示器 | 输出显卡 | 分辨率 | DPI 缩放 | 当前刷新率 | 当前分辨率最高支持 |",
                "| --- | --- | --- | ---: | ---: | ---: |",
            ]
        )
        for s in screens:
            sc_pct = f"{s.get('scale_pct')}%" if int(s.get("scale_pct") or 0) > 0 else "—"
            lines.append(
                f"| `{s.get('device_name')}` | {s.get('adapter_name')} | {s.get('width')}x{s.get('height')} | {sc_pct} | **{s.get('current_hz')} Hz** | {s.get('max_hz_at_current_res')} Hz |"
            )

    top_cpu = sec.get("top_cpu_procs") or []
    if top_cpu:
        lines.extend(
            [
                "",
                "### 3. 累计 CPU 时间 Top 10 进程（启动以来累计，非瞬时占用率）",
                "",
                "| 进程名 | PID | 累计 CPU(s) | 内存(MB) | 句柄数 |",
                "| --- | ---: | ---: | ---: | ---: |",
            ]
        )
        for p in top_cpu[:10]:
            lines.append(
                f"| `{p.get('name')}` | {p.get('pid')} | {p.get('cpu_s')} | {p.get('ram_mb')} | {p.get('handles')} |"
            )

    return "\n".join(lines) + "\n"
