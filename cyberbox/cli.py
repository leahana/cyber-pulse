from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from .analyzer import analyze_snapshot, render_reports
from .audio_usb import analyze_audio_usb_snapshot, render_audio_usb_report, sample_core_audio_peaks
from .diff import diff_snapshots, render_diff_markdown
from .perf import analyze_perf_snapshot, render_perf_report
from .runner import run_local_payload, run_remote_payload

_HERE = Path(__file__).resolve().parent
HAS_REMOTE_MODULES = (_HERE / "config_friends.py").exists() and (_HERE / "probe.py").exists()
HAS_PATIENT_KIT_MODULE = (_HERE / "patient_kit.py").exists()
HAS_KIT_MODULE = (_HERE / "kit.py").exists()
HAS_STANDALONE_MODULE = (_HERE / "standalone.py").exists()


def _write_reports(snap_path: Path, out_dir: Path | None = None) -> tuple[Path, Path, Path]:
    snap = json.loads(snap_path.read_text(encoding="utf-8"))
    analysis = analyze_snapshot(snap)
    md, friend_card, guard_card = render_reports(snap, analysis)

    target_dir = out_dir or snap_path.parent
    target_dir.mkdir(parents=True, exist_ok=True)
    stem = snap_path.stem
    p_md = target_dir / f"{stem}-report.md"
    p_fc = target_dir / f"{stem}-friend-card.txt"
    p_gc = target_dir / f"{stem}-guardrail-card.txt"
    p_md.write_text(md, encoding="utf-8", newline="\n")
    p_fc.write_text(friend_card, encoding="utf-8", newline="\n")
    p_gc.write_text(guard_card, encoding="utf-8", newline="\n")
    return p_md, p_fc, p_gc


def _write_perf_report(snap_path: Path, out_dir: Path | None = None) -> tuple[Path, dict]:
    snap = json.loads(snap_path.read_text(encoding="utf-8"))
    analysis = analyze_perf_snapshot(snap)
    md = render_perf_report(snap, analysis)

    target_dir = out_dir or snap_path.parent
    target_dir.mkdir(parents=True, exist_ok=True)
    p_md = target_dir / f"{snap_path.stem}-report.md"
    p_md.write_text(md, encoding="utf-8", newline="\n")
    return p_md, analysis


def _write_audio_report(
    snap_path: Path,
    out_dir: Path | None = None,
    with_meter: bool = False,
) -> tuple[Path, dict]:
    snap = json.loads(snap_path.read_text(encoding="utf-8"))
    analysis = analyze_audio_usb_snapshot(snap)
    meter = sample_core_audio_peaks() if with_meter else None
    md = render_audio_usb_report(snap, analysis, meter_result=meter)

    target_dir = out_dir or snap_path.parent
    target_dir.mkdir(parents=True, exist_ok=True)
    p_md = target_dir / f"{snap_path.stem}-report.md"
    p_md.write_text(md, encoding="utf-8", newline="\n")
    return p_md, analysis


def _print_audio_summary(snap_path: Path, report_path: Path, analysis: dict) -> None:
    snap = json.loads(snap_path.read_text(encoding="utf-8"))
    meta = snap.get("meta") or {}
    renders = snap.get("render_endpoints") or []
    findings = analysis.get("findings") or []
    print(
        f"\n=== 音频链路与 USB 外设拓扑摘要：{meta.get('computer')} "
        f"(播放端点={len(renders)}, Session={meta.get('session_id')}, {meta.get('elapsed_sec')}s) ==="
    )
    if not findings:
        print("检出异常 : 0 项服务或 PnP 硬件报错（详见报告观察项与物理接线提示）")
    else:
        for f in findings:
            print(f"  - [{f['severity']}] {f['title']} | 证据: {f['evidence']}")
    print(f"JSON 快照: {snap_path}")
    print(f"详细报告 : {report_path}")


def _print_perf_summary(snap_path: Path, report_path: Path, analysis: dict) -> None:
    snap = json.loads(snap_path.read_text(encoding="utf-8"))
    meta = snap.get("meta") or {}
    findings = analysis.get("findings") or []
    print(
        f"\n=== 卡顿与系统设置审计摘要：{meta.get('computer')} "
        f"({meta.get('user')}, elevated={meta.get('is_elevated')}, {meta.get('elapsed_sec')}s) ==="
    )
    if not findings:
        print("检出异常 : 0 项高/中危静态设置异常（详见报告中的观察项与已排除项）")
    else:
        print(f"检出线索 : 共 {len(findings)} 项")
        for f in findings:
            print(f"  - [{f['severity']}] {f['title']} | 证据: {f['evidence']}")
    for ok in (analysis.get("ruled_out") or [])[:4]:
        print(f"已排除   : {ok}")
    print(f"JSON 快照: {snap_path}")
    print(f"详细报告 : {report_path}")


def _print_quick_summary(snap_path: Path) -> None:
    snap = json.loads(snap_path.read_text(encoding="utf-8"))
    meta = snap.get("meta") or {}
    s = snap.get("system") or {}
    print(f"\n=== 快速体检摘要：{meta.get('computer')} ({meta.get('user')}, admin={meta.get('is_admin')}) ===")
    print(f"OS   : {s.get('os_caption')} (Build {s.get('os_build')}) | RAM {s.get('ram_free_gb')}/{s.get('ram_total_gb')} GB 可用 | Uptime {s.get('uptime_hours')}h")
    for d in snap.get("drives") or []:
        print(f"盘符 : {d['drive']} 总={d['total_gb']}GB 已用={d['used_gb']}GB 可用={d['free_gb']}GB ({d['used_pct']}%)")
    for g in snap.get("gpus") or []:
        print(f"显卡 : {g['name']} | ver={g['driver_ver']} | inf={g.get('inf_name')} | status={g['status']} (err={g['error_code']})")
    bad = snap.get("problem_devices") or []
    print(f"异常设备: {len(bad)} 个" + ("" if not bad else " -> " + ", ".join(f"{x['name']}({x['error_code']})" for x in bad[:5])))
    busy = snap.get("busy_cleanup_procs") or []
    print(f"后台清理进程: {'空闲' if not busy else ', '.join(x['name'] for x in busy)}")
    ev = snap.get("critical_events_7d") or []
    print(f"近 7 天严重/错误日志: {len(ev)} 条")
    proxy = ((snap.get("network") or {}).get("system_proxy")) or {}
    print(f"系统代理: {'开启 ' + str(proxy.get('server')) if proxy.get('enabled') else '关闭'}")
    print(f"JSON 快照: {snap_path}")


def cmd_local(args: argparse.Namespace) -> int:
    out_dir = Path(args.out_dir) if args.out_dir else None
    mode = args.mode
    if mode in ("checkup", "perf"):
        p_snap = run_local_payload("perf", out_dir=out_dir)
        p_md, analysis = _write_perf_report(p_snap, out_dir=out_dir)
        _print_perf_summary(p_snap, p_md, analysis)
    if mode in ("checkup", "quick"):
        q_snap = run_local_payload("quick", out_dir=out_dir)
        _print_quick_summary(q_snap)
    if mode == "audio":
        a_snap = run_local_payload("audio", out_dir=out_dir)
        a_md, a_res = _write_audio_report(a_snap, out_dir=out_dir, with_meter=getattr(args, "meter", False))
        _print_audio_summary(a_snap, a_md, a_res)
    if mode == "scan" or (mode == "checkup" and args.with_scan):
        c_snap = run_local_payload("cdrive", skip_dism=args.skip_dism, out_dir=out_dir)
        p_md, p_fc, p_gc = _write_reports(c_snap, out_dir=out_dir)
        print("\n[完成] 本机 C 盘只读扫描三件套已生成：")
        print(f"  - JSON 快照   : {c_snap}")
        print(f"  - 详细报告 MD : {p_md}")
        print(f"  - 勾选确认卡  : {p_fc}")
        print(f"  - 清理护栏卡  : {p_gc}")
    return 0


def cmd_friends(args: argparse.Namespace) -> int:
    from .config_friends import CONFIG_FRIENDS_PATH, add_friend, parse_friends, update_friend_field

    if args.friends_cmd == "list":
        entries = parse_friends()
        if not entries:
            print(f"未在 {CONFIG_FRIENDS_PATH} 找到朋友条目。")
            return 0
        print(f"{'ID/别名':<20} {'IP':<16} {'USER':<15} {'HostKeyAlias':<15} 备注")
        print("-" * 82)
        for e in entries:
            print(f"{'/'.join(e.aliases):<20} {e.host:<16} {e.user:<15} {e.host_key_alias:<15} {e.comment}")
        return 0
    if args.friends_cmd == "add":
        e = add_friend(args.id, user=args.user, ip=args.ip, short_alias=args.alias, comment=args.note)
        print(f"已添加：{e.primary_id} (别名: {', '.join(e.aliases)}) -> {e.host} User={e.user} HostKeyAlias={e.host_key_alias}")
        return 0
    if args.friends_cmd == "set-user":
        e = update_friend_field(args.id, "User", args.user)
        print(f"已更新 {e.primary_id} User = {e.user}")
        return 0
    if args.friends_cmd == "set-ip":
        e = update_friend_field(args.id, "HostName", args.ip)
        print(f"已更新 {e.primary_id} HostName = {e.host}")
        return 0
    return 1


def cmd_probe(args: argparse.Namespace) -> int:
    from .config_friends import find_friend
    from .probe import probe_ssh_banner

    e = find_friend(args.target)
    host = e.host if e else args.target
    port = e.port if e else 22
    res = probe_ssh_banner(host, port)
    print(f"目标    : {args.target} ({host}:{port})")
    print(f"状态    : {res.status}")
    print(f"Banner  : {res.banner or '(无)'}")
    print(f"Ping    : {'通' if res.ping_ok else '不通'}" + (f" ({res.ping_ms} ms)" if res.ping_ms is not None else ""))
    print(f"说明    : {res.note}")
    return 0 if res.status == "SSH_READY" else 2


def cmd_verify_exit(args: argparse.Namespace) -> int:
    from .config_friends import find_friend
    from .probe import probe_ssh_banner

    e = find_friend(args.target)
    host = e.host if e else args.target
    port = e.port if e else 22
    res = probe_ssh_banner(host, port)
    if res.status == "SSH_READY":
        print(f"[警告] {args.target} ({host}) 仍检测到 SSH 服务开启：{res.banner}")
        print("请提醒对方双击 stop-support.bat 后再复核。")
        return 2
    if res.ping_ok:
        print(f"[PASS] 已安全撤场：{args.target} ({host}) EasyTier 仍在线，但 SSH-2.0- banner 已消失。")
    else:
        print(f"[PASS*] {args.target} ({host}) 无 SSH banner 且当前 ping 不通（对方可能已关机或断开 EasyTier）。")
    return 0


def cmd_quick(args: argparse.Namespace) -> int:
    snap_path = run_remote_payload(args.target, "quick", skip_probe=args.no_probe)
    _print_quick_summary(snap_path)
    return 0


def cmd_perf(args: argparse.Namespace) -> int:
    snap_path = run_remote_payload(args.target, "perf", skip_probe=args.no_probe)
    p_md, analysis = _write_perf_report(snap_path)
    _print_perf_summary(snap_path, p_md, analysis)
    return 0


def cmd_audio(args: argparse.Namespace) -> int:
    snap_path = run_remote_payload(args.target, "audio", skip_probe=args.no_probe)
    a_md, analysis = _write_audio_report(snap_path, with_meter=False)
    _print_audio_summary(snap_path, a_md, analysis)
    return 0


def cmd_scan(args: argparse.Namespace) -> int:
    snap_path = run_remote_payload(args.target, "cdrive", skip_dism=args.skip_dism, skip_probe=args.no_probe)
    p_md, p_fc, p_gc = _write_reports(snap_path)
    print("\n[完成] 已生成三件套报告：")
    print(f"  - JSON 快照   : {snap_path}")
    print(f"  - 详细报告 MD : {p_md}")
    print(f"  - 朋友勾选卡  : {p_fc}")
    print(f"  - 清理护栏卡  : {p_gc}")
    return 0


def cmd_analyze(args: argparse.Namespace) -> int:
    snap_path = Path(args.snapshot)
    out_dir = Path(args.out_dir) if args.out_dir else None
    snap = json.loads(snap_path.read_text(encoding="utf-8"))
    if snap.get("type") == "perf":
        p_md, analysis = _write_perf_report(snap_path, out_dir=out_dir)
        _print_perf_summary(snap_path, p_md, analysis)
        return 0
    if snap.get("type") == "audio_usb":
        a_md, analysis = _write_audio_report(snap_path, out_dir=out_dir, with_meter=False)
        _print_audio_summary(snap_path, a_md, analysis)
        return 0
    p_md, p_fc, p_gc = _write_reports(snap_path, out_dir=out_dir)
    print("[完成] 离线分析已输出：")
    print(f"  - 详细报告 MD : {p_md}")
    print(f"  - 朋友勾选卡  : {p_fc}")
    print(f"  - 清理护栏卡  : {p_gc}")
    return 0


def cmd_diff(args: argparse.Namespace) -> int:
    before = json.loads(Path(args.before).read_text(encoding="utf-8"))
    after = json.loads(Path(args.after).read_text(encoding="utf-8"))
    d = diff_snapshots(before, after)
    md = render_diff_markdown(d)
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(md, encoding="utf-8", newline="\n")
        print(f"已写入 Diff 报告: {out}")
    print(md)
    has_alert = bool(d["guardrail_alerts"] or d["missing_drivers"])
    return 2 if has_alert else 0


def cmd_render_patient_kit(args: argparse.Namespace) -> int:
    from .patient_kit import render_patient_kit

    openssh_zip = Path(args.openssh_zip) if args.openssh_zip else None
    out_zip = Path(args.out) if args.out else None
    built = render_patient_kit(
        pubkey_file=Path(args.pubkey_file).expanduser(),
        subnet_cidr=args.subnet,
        openssh_zip=openssh_zip.expanduser() if openssh_zip else None,
        out_zip=out_zip,
        allow_no_openssh_zip=args.allow_no_openssh_zip,
    )
    size_str = f"{built.stat().st_size / (1024 * 1024):.2f} MB" if built.stat().st_size >= 1024 * 1024 else f"{built.stat().st_size / 1024:.1f} KB"
    print(f"[DONE] 已生成受助端协助包: {built} ({size_str})")
    print("[PASS] UTF-8 BOM + CRLF、PowerShell 语法与 SHA256 manifest 均已写入。")
    return 0


def cmd_kit(args: argparse.Namespace) -> int:
    from .kit import DESKTOP_ZIP, check_ps1_syntax, ensure_ps1_bom, pack_kit

    if args.kit_cmd == "check":
        fixed = ensure_ps1_bom()
        if fixed:
            print("已补齐 UTF-8 BOM/CRLF: " + ", ".join(fixed))
        errs = check_ps1_syntax()
        if errs:
            print("[FAIL] 检查发现问题：")
            for err in errs:
                print("  - " + err)
            return 1
        print("[PASS] payloads/ 与 templates/（及可选本地 kit/）所有 .ps1 均带 UTF-8 BOM 且通过 PowerShell 语法校验。")
        return 0
    if args.kit_cmd == "pack":
        zip_path = pack_kit(copy_to_desktop=not args.no_desktop)
        print(f"[DONE] 已打包: {zip_path} ({zip_path.stat().st_size / (1024 * 1024):.2f} MB)")
        if not args.no_desktop:
            print(f"[DONE] 已同步至桌面: {DESKTOP_ZIP}")
        return 0
    return 1


def cmd_pack_local(args: argparse.Namespace) -> int:
    from .standalone import DESKTOP_STANDALONE_ZIP, pack_standalone

    out = Path(args.out) if args.out else None
    zip_path = pack_standalone(out_path=out, copy_to_desktop=not args.no_desktop)
    print(f"[DONE] 已生成纯净义诊包（本机自诊 + 远程义诊教程模板）: {zip_path} ({zip_path.stat().st_size / 1024:.1f} KB)")
    print("[PASS] 隐私脱敏门禁与独立解压运行测试均已通过。")
    if not args.no_desktop:
        print(f"[DONE] 已同步至桌面: {DESKTOP_STANDALONE_ZIP}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="cyberbox", description="赛博老中医 · cyber-pulse CLI (Windows 望闻问切只读义诊箱)")
    sub = p.add_subparsers(dest="cmd", required=True)

    lp = sub.add_parser("local", help="本机直跑只读体检（无需 SSH，专为本地 Agent CLI 设计）")
    lp.add_argument(
        "mode",
        nargs="?",
        default="checkup",
        choices=("checkup", "perf", "quick", "audio", "scan"),
        help="checkup(默认: perf+quick) | perf(望:卡顿与设置审计) | quick(闻:系统快检) | audio(音频与USB外设拓扑) | scan(切:单遍C盘扫描)",
    )
    lp.add_argument("--with-scan", action="store_true", help="在 checkup 基础上顺带执行单遍 C 盘扫描")
    lp.add_argument("--skip-dism", action="store_true", help="C 盘扫描跳过较慢的 DISM 分析")
    lp.add_argument("--meter", action="store_true", help="在 audio 模式下顺带执行 2.5 秒桌面 Core Audio 实时峰值采样")
    lp.add_argument("--out-dir", default=None, help="自定义输出目录（默认 reports/local）")

    ap = sub.add_parser("analyze", help="离线分析已有 JSON 快照（支持 perf 与 cdrive）")
    ap.add_argument("snapshot")
    ap.add_argument("--out-dir", default=None)

    dp = sub.add_parser("diff", help="对比清理前后两份 JSON 快照（禁区/驱动监护）")
    dp.add_argument("before")
    dp.add_argument("after")
    dp.add_argument("--out", default=None)

    if HAS_REMOTE_MODULES:
        fp = sub.add_parser("friends", help="管理远程协助朋友档案")
        fsub = fp.add_subparsers(dest="friends_cmd", required=True)
        fsub.add_parser("list", help="列出已登记朋友")
        fa = fsub.add_parser("add", help="新增朋友")
        fa.add_argument("id")
        fa.add_argument("--user", default="Administrator")
        fa.add_argument("--ip", default=None)
        fa.add_argument("--alias", default=None)
        fa.add_argument("--note", default="")
        fu = fsub.add_parser("set-user", help="更新朋友 Windows 用户名")
        fu.add_argument("id")
        fu.add_argument("user")
        fi = fsub.add_parser("set-ip", help="更新朋友 EasyTier IP")
        fi.add_argument("id")
        fi.add_argument("ip")

        pp = sub.add_parser("probe", help="真 SSH-2.0- banner 探活（防 EasyTier 假阳性）")
        pp.add_argument("target")

        ve = sub.add_parser("verify-exit", help="撤场复核（确认 SSH banner 已消失）")
        ve.add_argument("target")

        qp = sub.add_parser("quick", help="远端只读快速体检")
        qp.add_argument("target")
        qp.add_argument("--no-probe", action="store_true")

        pfp = sub.add_parser("perf", help="远端只读卡顿与系统设置审计")
        pfp.add_argument("target")
        pfp.add_argument("--no-probe", action="store_true")

        aup = sub.add_parser("audio", help="远端只读音频链路与 USB 外设拓扑审计")
        aup.add_argument("target")
        aup.add_argument("--no-probe", action="store_true")

        sp = sub.add_parser("scan", help="远端单遍只读 C 盘扫描 + 三件套报告")
        sp.add_argument("target")
        sp.add_argument("--skip-dism", action="store_true")
        sp.add_argument("--no-probe", action="store_true")

    if HAS_PATIENT_KIT_MODULE:
        rpk = sub.add_parser("render-patient-kit", help="从空白模板注入主治端自己的公钥与虚拟网段，生成受助端协助包")
        rpk.add_argument("--pubkey-file", required=True, help="主治端自己的 SSH .pub 公钥路径（带末尾唯一注释 tag）")
        rpk.add_argument("--subnet", default="10.188.188.0/24", help="主治端自定义的 EasyTier 虚拟网段（默认 10.188.188.0/24）")
        rpk.add_argument("--openssh-zip", default=None, help="微软官方 Win32-OpenSSH OpenSSH-Win64.zip 本地路径")
        rpk.add_argument("--out", default=None, help="输出的 zip 路径（默认 dist/patient-support-kit-v1.0.0.zip）")
        rpk.add_argument("--allow-no-openssh-zip", action="store_true", help="允许不打包离线 OpenSSH-Win64.zip（仅当受助机已有系统 OpenSSH 时使用）")

    if HAS_KIT_MODULE:
        kp = sub.add_parser("kit", help="仓库内置远程协助包自检与打包")
        ksub = kp.add_subparsers(dest="kit_cmd", required=True)
        ksub.add_parser("check", help="检查并补齐 .ps1 UTF-8 BOM/CRLF + 语法校验")
        kpk = ksub.add_parser("pack", help="生成 manifest.json 并打包远程协助 zip")
        kpk.add_argument("--no-desktop", action="store_true")

    if HAS_STANDALONE_MODULE:
        plp = sub.add_parser("pack-local", help="打包给朋友本机 Agent CLI 的纯净脱敏版义诊箱（含远程义诊自举教程与模板）")
        plp.add_argument("--out", default=None)
        plp.add_argument("--no-desktop", action="store_true")

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    dispatch = {
        "local": cmd_local,
        "analyze": cmd_analyze,
        "diff": cmd_diff,
        "friends": cmd_friends,
        "probe": cmd_probe,
        "verify-exit": cmd_verify_exit,
        "quick": cmd_quick,
        "perf": cmd_perf,
        "audio": cmd_audio,
        "scan": cmd_scan,
        "render-patient-kit": cmd_render_patient_kit,
        "kit": cmd_kit,
        "pack-local": cmd_pack_local,
    }
    try:
        return dispatch[args.cmd](args)
    except Exception as exc:
        print(f"[错误] {exc}", file=sys.stderr)
        return 1
