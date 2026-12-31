from __future__ import annotations

from contextlib import ExitStack
import ctypes as c
import time
from typing import Any, Dict, List
import uuid
import sys


def sample_core_audio_peaks(duration_sec: float = 2.5, interval_sec: float = 0.05) -> Dict[str, Any]:
    """Zero-dependency read-only Windows Core Audio endpoint volume/mute + real-time peak meter.

    Must run inside the interactive desktop session on Windows to reflect user playback peaks.
    Never modifies default endpoints, volume, or mute states; never records audio content.
    """
    if sys.platform != "win32":
        return {"supported": False, "reason": "non_windows", "endpoints": []}

    import winreg

    P = c.c_void_p
    I = c.c_int32
    F = c.c_float
    ref = c.byref

    ole = c.WinDLL("ole32")
    ole.CoInitializeEx.argtypes = [P, I]
    ole.CoCreateInstance.argtypes = [P, P, I, P, c.POINTER(P)]
    ole.CoTaskMemFree.argtypes = [P]
    ole.CoTaskMemFree.restype = None
    ole.CoUninitialize.restype = None

    def make_guid(val: str) -> c.Array[c.c_char]:
        return c.create_string_buffer(uuid.UUID(val).bytes_le, 16)

    def check_hr(hr: int) -> None:
        if hr < 0:
            raise OSError(f"HRESULT 0x{hr & 0xFFFFFFFF:08X}")

    def vtable_fn(obj: Any, slot: int, *types: Any) -> Any:
        table = c.cast(obj, c.POINTER(c.POINTER(P)))[0]
        return c.WINFUNCTYPE(I, P, *types)(table[slot])

    def com_read(obj: Any, slot: int, result_type: Any, types: tuple = (), args: tuple = ()) -> Any:
        val = result_type()
        fn = vtable_fn(obj, slot, *types, c.POINTER(result_type))
        check_hr(fn(obj, *args, ref(val)))
        return val.value

    def get_endpoint_id(dev: Any) -> str:
        ptr = com_read(dev, 5, P)
        try:
            return c.wstring_at(ptr) or ""
        finally:
            ole.CoTaskMemFree(ptr)

    def lookup_friendly_name(dev_id: str) -> str:
        guid_part = dev_id.split(".")[-1]
        reg_path = rf"SOFTWARE\Microsoft\Windows\CurrentVersion\MMDevices\Audio\Render\{guid_part}\Properties"
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, reg_path) as k:
                ep = winreg.QueryValueEx(k, "{a45c254e-df1c-4efd-8020-67d146a850e0},2")[0]
                ad = winreg.QueryValueEx(k, "{b3f8fa53-0004-438e-9003-51a46e139bfc},6")[0]
                return f"{ep} ({ad})"
        except OSError:
            return guid_part

    try:
        hr_init = ole.CoInitializeEx(None, 0)
        need_uninit = hr_init >= 0
        with ExitStack() as stack:
            if need_uninit:
                stack.callback(ole.CoUninitialize)

            def track(ptr: Any) -> Any:
                if not ptr.value:
                    raise OSError("null COM interface")
                stack.callback(vtable_fn(ptr, 2), ptr)
                return ptr

            def com_obj(ptr: Any, slot: int, types: tuple, *args: Any) -> Any:
                return track(P(com_read(ptr, slot, P, types, args)))

            enum_ptr = P()
            check_hr(
                ole.CoCreateInstance(
                    make_guid("BCDE0395-E52F-467C-8E3D-C4579291692E"),
                    None,
                    1,
                    make_guid("A95664D2-9614-4F35-A746-DE8DB63617E6"),
                    ref(enum_ptr),
                )
            )
            track(enum_ptr)

            roles_by_id: Dict[str, List[str]] = {}
            for idx, role_name in enumerate(("console", "multimedia", "communications")):
                try:
                    rdev = com_obj(enum_ptr, 4, (I, I), 0, idx)
                    roles_by_id.setdefault(get_endpoint_id(rdev), []).append(role_name)
                except OSError:
                    pass

            coll = com_obj(enum_ptr, 3, (I, I), 0, 1)  # eRender=0, DEVICE_STATE_ACTIVE=1
            count = int(com_read(coll, 3, I))
            rows: List[Dict[str, Any]] = []
            meters: List[tuple[Any, Dict[str, Any]]] = []

            for i in range(count):
                row: Dict[str, Any] = {
                    "index": i,
                    "name": "",
                    "roles": [],
                    "volume_pct": None,
                    "muted": None,
                    "samples": 0,
                    "nonzero_samples": 0,
                    "peak_max": 0.0,
                    "error": None,
                }
                rows.append(row)
                try:
                    dev = com_obj(coll, 4, (I,), i)
                    did = get_endpoint_id(dev)
                    row["name"] = lookup_friendly_name(did)
                    row["roles"] = roles_by_id.get(did, [])

                    try:
                        vol = com_obj(
                            dev,
                            3,
                            (P, I, P),
                            make_guid("5CDF2C82-841E-4546-9722-0CF74078229A"),
                            23,
                            None,
                        )
                        row["volume_pct"] = round(float(com_read(vol, 9, F)) * 100.0, 1)
                        row["muted"] = bool(com_read(vol, 15, I))
                    except OSError as exc:
                        row["error"] = f"volume_unavailable: {exc}"

                    meter = com_obj(
                        dev,
                        3,
                        (P, I, P),
                        make_guid("C02216F6-8C67-4B5B-9D00-D008E73E0064"),
                        23,
                        None,
                    )
                    meters.append((meter, row))
                except OSError as exc:
                    row["error"] = str(exc)

            deadline = time.monotonic() + max(0.2, duration_sec)
            while meters and time.monotonic() < deadline:
                for meter, row in meters[:]:
                    try:
                        pk = float(com_read(meter, 3, F))
                        row["samples"] += 1
                        if pk > 0.0001:
                            row["nonzero_samples"] += 1
                        if pk > row["peak_max"]:
                            row["peak_max"] = round(pk, 4)
                    except OSError as exc:
                        row["error"] = str(exc)
                        meters.remove((meter, row))
                rem = deadline - time.monotonic()
                if rem > 0:
                    time.sleep(min(interval_sec, rem))

            return {"supported": True, "duration_sec": duration_sec, "endpoints": rows}
    except OSError as exc:
        return {"supported": False, "reason": str(exc), "endpoints": []}


def analyze_audio_usb_snapshot(snapshot: Dict[str, Any]) -> Dict[str, Any]:
    """Deterministically analyze an `audio_usb` read-only diagnostic snapshot."""
    if snapshot.get("type") != "audio_usb":
        raise ValueError(f"Expected snapshot type='audio_usb', got {snapshot.get('type')!r}")

    meta = snapshot.get("meta") or {}
    svc = snapshot.get("services") or {}
    renders = snapshot.get("render_endpoints") or []
    captures = snapshot.get("capture_endpoints") or []
    nodes = snapshot.get("pnp_usb_nodes") or []
    events = snapshot.get("events") or {}

    findings: List[Dict[str, str]] = []
    ruled_out: List[str] = []
    notes: List[str] = []

    def add_finding(fid: str, severity: str, title: str, evidence: str, why: str, fix: str) -> None:
        findings.append(
            {
                "id": fid,
                "severity": severity,
                "title": title,
                "evidence": evidence,
                "why": why,
                "fix": fix,
            }
        )

    if str(svc.get("audiosrv_status", "")).lower() != "running" or str(svc.get("endpoint_builder_status", "")).lower() != "running":
        add_finding(
            "audio-service-stopped",
            "HIGH",
            "Windows 核心音频服务未处于运行状态",
            f"Audiosrv={svc.get('audiosrv_status')}, AudioEndpointBuilder={svc.get('endpoint_builder_status')}",
            "核心音频服务停止会导致任务栏小喇叭红叉、全部播放与语音输入设备失效。",
            "核查系统事件日志中服务异常退出原因，经用户确认后恢复 Windows Audio 与 Windows Audio Endpoint Builder 服务。",
        )
    else:
        ruled_out.append("Windows Audio 与 AudioEndpointBuilder 核心音频服务均正常运行。")

    if not renders:
        add_finding(
            "no-active-render-endpoints",
            "HIGH",
            "当前系统未检测到任何活动播放设备（Active Render Endpoint = 0）",
            "MMDevices\\Audio\\Render 中 DeviceState=1 的端点数为 0",
            "声卡/显卡音频驱动未就绪，或外接音箱/耳机/显示器音频端点均处于拔出或禁用状态。",
            "检查设备管理器中的声音/显示音频控制器，确认耳机接收器或音响线材连接。",
        )
    elif len(renders) >= 2:
        ep_summary = "；".join(f"{r.get('endpoint_name')} ({r.get('adapter_name')})[{r.get('transport')}]" for r in renders[:6])
        notes.append(
            f"当前同时在线 {len(renders)} 个音频播放端点（{ep_summary}）：若应用/游戏无声，优先核对默认播放设备、默认通信设备及应用内固定输出路由是否选到了无声显示器或另一副闲置耳机上。"
        )
        dp_eps = [r for r in renders if r.get("transport") == "display_dp_hdmi"]
        if dp_eps:
            notes.append(
                "检测到显示器 DP/HDMI 音频端点在线：注意许多电竞/OLED 高刷显示器并无内置扬声器，仅将声音解码送往显示器背面 3.5mm 孔；排查前务必向受助者问清外接音响信号线接在哪里，并核对显示器自身 OSD 音量与静音状态。"
            )

    bad_nodes = [n for n in nodes if int(n.get("problem_code") or 0) != 0 or str(n.get("status", "OK")).upper() != "OK"]
    for bn in bad_nodes[:8]:
        add_finding(
            f"pnp-device-problem-{bn.get('problem_code')}",
            "HIGH" if bn.get("class") in ("USB", "MEDIA", "AudioEndpoint") else "MEDIUM",
            f"外设或音频节点报告 PnP 故障: {bn.get('friendly_name') or bn.get('instance_id')}",
            f"Class={bn.get('class')}, Status={bn.get('status')}, ProblemCode={bn.get('problem_code')}",
            "PnP 错误码非 0 说明驱动加载失败、USB 描述符请求异常或控制器带宽/供电受限（注意区分无关残留虚拟声卡与当前目标设备）。",
            "对照该设备的 Parent 上游集线器，若插在桌面拓展台/转接头上请换主板原生数据口或翻转 C转A 转接头复测。",
        )
    if not bad_nodes:
        ruled_out.append("当前所有在线 USB 集线器与音频/HID 节点 PnP 状态均为 OK（ProblemCode = 0）。")

    retry_nodes = [n for n in nodes if (n.get("retry_count") or 0) > 0]
    if retry_nodes:
        r_desc = "；".join(f"{n.get('friendly_name')}(Retry={n.get('retry_count')})" for n in retry_nodes[:5])
        add_finding(
            "usb-enumeration-retries",
            "MEDIUM",
            "检测到 USB 设备存在枚举重试记录（EnumerationRetryCount > 0）",
            r_desc,
            "常见于接口接触不良、过长无源延长线压降、劣质转接头或上行集线器供电抖动。",
            "检查对应设备所在物理接口、上行线材与桌面拓展台独立供电。",
        )

    hubs = [n for n in nodes if str(n.get("class")) == "USB" and "HUB" in str(n.get("instance_id", "")).upper() or "集线器" in str(n.get("friendly_name", "")) or "Hub" in str(n.get("friendly_name", ""))]
    empty_ext_hubs = [
        h for h in hubs
        if "ROOT_HUB" not in str(h.get("instance_id", "")).upper() and int(h.get("children_count") or 0) == 0
    ]
    if empty_ext_hubs:
        h_desc = "；".join(f"{h.get('friendly_name')} ({h.get('instance_id')})" for h in empty_ext_hubs[:4])
        notes.append(
            f"检测到在线外接 USB 集线器当前下游子设备数为 0（{h_desc}）：若受助者刚把无线接收器插在桌面拓展台上且指示灯已亮却不识别，极大概率插到了「纯充电口」、未打开分控机械开关，或单面 C转A 转接头插反（翻转 180° 复测）。"
        )

    dongles = [r for r in renders if r.get("transport") == "usb_or_wireless_dongle"]
    if len(dongles) >= 2:
        notes.append(
            f"检测到 {len(dongles)} 路 USB/无线音频端点同时在线：若存在无线耳机断音或爆音，注意两颗 2.4GHz 接收器及 1000Hz+ 无线鼠标接收器之间应拉开 20cm 以上物理距离、远离机箱背部工作中的 USB 3.0 高速存储/采集卡，且切勿在同一块 Single-TT USB 2.0 拓展台上同时插两块 USB 声卡。"
        )

    if int(svc.get("audiodg_handles") or 0) >= 5000:
        notes.append(
            f"系统音频图形隔离进程 audiodg.exe 当前句柄数为 {svc.get('audiodg_handles')}（偏高）：可结合开机时长（{snapshot.get('system', {}).get('uptime_hours', 0)}h）与端点音效增强（APO/SysFx）观察是否存在驱动句柄持续增长。"
        )

    if not meta.get("interactive", True):
        notes.append(
            "当前采集运行在非交互后台会话（如 SSH Session 0）：设备树与注册表端点状态有效，但如需采样实时播放峰值（--meter），请在受助者桌面交互会话执行。"
        )

    warns = events.get("usb_audio_warnings_48h") or []
    if warns:
        notes.append(f"近 48 小时系统日志存在 {len(warns)} 条 USB/音频相关警告或错误记录，详见报告底部时间线。")

    return {"findings": findings, "ruled_out": ruled_out, "notes": notes}


def render_audio_usb_report(
    snapshot: Dict[str, Any],
    analysis: Dict[str, Any],
    meter_result: Dict[str, Any] | None = None,
) -> str:
    meta = snapshot.get("meta") or {}
    sys_info = snapshot.get("system") or {}
    svc = snapshot.get("services") or {}
    renders = snapshot.get("render_endpoints") or []
    captures = snapshot.get("capture_endpoints") or []
    nodes = snapshot.get("pnp_usb_nodes") or []
    warns = (snapshot.get("events") or {}).get("usb_audio_warnings_48h") or []

    lines: List[str] = [
        f"# 赛博老中医 · 音频链路与 USB 外设拓扑脉案：{meta.get('computer', 'LOCAL-PC')}（{meta.get('user', '')}）",
        "",
        f"- **采集时间**：{snapshot.get('collected_at', '')}（耗时 `{meta.get('elapsed_sec', 0)}s`，会话 `Session {meta.get('session_id', '?')}` 交互桌面=`{meta.get('interactive', True)}`）",
        f"- **系统与音频服务**：{sys_info.get('os_caption', '')}（Build `{sys_info.get('os_build', '')}`）｜`Audiosrv={svc.get('audiosrv_status')}`｜`EndpointBuilder={svc.get('endpoint_builder_status')}`｜`audiodg` 句柄 `{svc.get('audiodg_handles', 0)}`",
        "- **性质**：**100% 只读采集**，未切换默认音频设备、未改动音量或 USB 电源设置。",
        "",
        "## 一、核心诊断发现",
        "",
    ]

    findings = analysis.get("findings") or []
    if not findings:
        lines.append("- **未检出服务停止或 PnP 硬件报错**。若仍无声或偶发断音，请重点对照下方「观察项」、实时峰值表与物理接线/2.4GHz 射频隔离建议。")
    else:
        for idx, f in enumerate(findings, 1):
            lines.extend(
                [
                    f"### {idx}. [{f['severity']}] {f['title']}",
                    f"- **实测证据**：`{f['evidence']}`",
                    f"- **影响机理**：{f['why']}",
                    f"- **排查建议**：{f['fix']}",
                    "",
                ]
            )

    lines.extend(["## 二、已排除项", ""])
    for r in analysis.get("ruled_out") or []:
        lines.append(f"- {r}")

    if analysis.get("notes"):
        lines.extend(["", "## 三、老中医问诊提示与物理链路核对项", ""])
        for n in analysis["notes"]:
            lines.append(f"- {n}")

    if meter_result and meter_result.get("supported"):
        lines.extend(
            [
                "",
                f"## 四、Core Audio 实时播放峰值采样（{meter_result.get('duration_sec')}s）",
                "",
                "| 播放端点 | 默认角色 | 音量 | 静音 | 非零采样/总次数 | 峰值 (0~1.0) |",
                "| --- | --- | ---: | :---: | ---: | ---: |",
            ]
        )
        for ep in meter_result.get("endpoints") or []:
            roles = ", ".join(ep.get("roles") or []) or "—"
            lines.append(
                f"| `{ep.get('name')}` | `{roles}` | {ep.get('volume_pct')}% | `{ep.get('muted')}` | {ep.get('nonzero_samples')}/{ep.get('samples')} | **{ep.get('peak_max')}** |"
            )

    lines.extend(
        [
            "",
            "## 五、当前活动音频端点清单",
            "",
            "| 方向 | 端点名称 | 适配器 / 声卡 | 传输类型 | 系统音效增强 (SysFx) |",
            "| :---: | --- | --- | --- | :---: |",
        ]
    )
    for r in renders:
        fx = "已关闭" if r.get("sysfx_disabled") is True else ("开启" if r.get("sysfx_disabled") is False else "默认/未知")
        lines.append(f"| 播放 | `{r.get('endpoint_name')}` | `{r.get('adapter_name')}` | `{r.get('transport')}` | {fx} |")
    for cp in captures:
        fx = "已关闭" if cp.get("sysfx_disabled") is True else ("开启" if cp.get("sysfx_disabled") is False else "默认/未知")
        lines.append(f"| 录音 | `{cp.get('endpoint_name')}` | `{cp.get('adapter_name')}` | `{cp.get('transport')}` | {fx} |")

    if nodes:
        lines.extend(
            [
                "",
                "## 六、USB 集线器与音频/外设拓扑摘要",
                "",
                "| 类别 | 名称 | 状态(错误码) | 子节点数 | 重试计数 | 位置 / 上游父节点 |",
                "| --- | --- | :---: | ---: | ---: | --- |",
            ]
        )
        for n in nodes[:30]:
            retry = n.get("retry_count") if n.get("retry_count") is not None else "—"
            loc = f"{n.get('location_info') or ''} <- {n.get('parent_id') or ''}".strip(" <-")
            lines.append(
                f"| `{n.get('class')}` | `{n.get('friendly_name')}` | `{n.get('status')}({n.get('problem_code')})` | {n.get('children_count')} | {retry} | `{loc}` |"
            )

    if warns:
        lines.extend(["", "## 七、近 48 小时 USB / 音频系统警告事件", ""])
        for w in warns[:15]:
            lines.append(f"- `{w.get('time')}` [{w.get('provider')} #{w.get('id')}]: {w.get('message')}")

    return "\n".join(lines) + "\n"
