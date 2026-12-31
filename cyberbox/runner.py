from __future__ import annotations

from datetime import datetime
from pathlib import Path
import secrets
import shutil
import subprocess

REPO_ROOT = Path(__file__).resolve().parent.parent
PAYLOADS_DIR = REPO_ROOT / "payloads"
REPORTS_DIR = REPO_ROOT / "reports"

PAYLOAD_BY_MODE = {
    "quick": "quick_checkup.ps1",
    "cdrive": "scan_cdrive.ps1",
    "perf": "perf_audit.ps1",
    "audio": "audio_usb_audit.ps1",
}


def _run_cmd(cmd: list[str], timeout: int = 300) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)


def run_local_payload(
    mode: str,
    skip_dism: bool = False,
    out_dir: Path | None = None,
    timeout_s: int = 360,
) -> Path:
    """Run a read-only PowerShell payload directly on the local Windows host (zero SSH)."""
    if mode not in PAYLOAD_BY_MODE:
        raise ValueError(f"Unsupported mode: {mode}")

    ps_exe = shutil.which("powershell.exe") or shutil.which("pwsh")
    if not ps_exe:
        raise RuntimeError("未找到 powershell.exe 或 pwsh，无法在本机执行采集载荷。")

    payload_name = PAYLOAD_BY_MODE[mode]
    local_payload = PAYLOADS_DIR / payload_name
    if not local_payload.exists():
        raise FileNotFoundError(f"Payload not found: {local_payload}")

    target_dir = out_dir or (REPORTS_DIR / "local")
    target_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    local_out = target_dir / f"{stamp}-{mode}.json"

    cmd = [
        ps_exe,
        "-NoProfile",
        "-NonInteractive",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        str(local_payload),
        "-OutPath",
        str(local_out),
    ]
    if mode == "cdrive" and skip_dism:
        cmd.append("-SkipDism")

    print(f"[本机只读采集] 正在执行 {payload_name} ({mode}{' / skip-dism' if (mode == 'cdrive' and skip_dism) else ''}) ...")
    ex = _run_cmd(cmd, timeout=timeout_s)
    if ex.returncode != 0:
        raise RuntimeError(f"local execution failed: {ex.stderr.strip() or ex.stdout.strip()}")
    if ex.stderr and ex.stderr.strip() and "#< CLIXML" not in ex.stderr:
        print(f"[本机提示] {ex.stderr.strip()[:500]}")
    if not local_out.exists() or local_out.stat().st_size < 10:
        raise RuntimeError(f"生成的 JSON 快照为空或过小 ({local_out.stat().st_size if local_out.exists() else 0} bytes)")

    return local_out


def run_remote_payload(
    target: str,
    mode: str,
    skip_dism: bool = False,
    skip_probe: bool = False,
    timeout_s: int = 360,
) -> Path:
    if mode not in PAYLOAD_BY_MODE:
        raise ValueError(f"Unsupported mode: {mode}")

    from .config_friends import find_friend
    from .probe import probe_ssh_banner

    entry = find_friend(target)
    friend_id = entry.primary_id if entry else target
    probe_host = entry.host if entry else target
    probe_port = entry.port if entry else 22

    if not skip_probe:
        print(f"[探活] 正在校验 {friend_id} ({probe_host}:{probe_port}) SSH-2.0- banner ...")
        res = probe_ssh_banner(probe_host, probe_port)
        if res.status != "SSH_READY":
            raise RuntimeError(
                f"SSH 探活未通过 ({res.status}): {res.note} | ping_ok={res.ping_ok}"
            )
        print(f"[探活] OK: {res.banner} (tcp={res.tcp_ms}ms, ping={res.ping_ms}ms)")

    payload_name = PAYLOAD_BY_MODE[mode]
    local_payload = PAYLOADS_DIR / payload_name
    if not local_payload.exists():
        raise FileNotFoundError(f"Payload not found: {local_payload}")

    out_dir = REPORTS_DIR / friend_id
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    local_out = out_dir / f"{stamp}-{mode}.json"

    run_id = secrets.token_hex(4)
    remote_ps_scp = f"C:/Users/Public/cyberbox_{run_id}.ps1"
    remote_out_scp = f"C:/Users/Public/cyberbox_{run_id}.json"
    remote_ps_win = f"C:\\Users\\Public\\cyberbox_{run_id}.ps1"
    remote_out_win = f"C:\\Users\\Public\\cyberbox_{run_id}.json"

    try:
        print(f"[1/4] 上传只读载荷 {payload_name} -> {target}:{remote_ps_scp}")
        up = _run_cmd(["scp", "-q", str(local_payload), f"{target}:{remote_ps_scp}"], timeout=60)
        if up.returncode != 0:
            raise RuntimeError(f"scp upload failed: {up.stderr.strip() or up.stdout.strip()}")

        extra = " -SkipDism" if (mode == "cdrive" and skip_dism) else ""
        remote_cmd = (
            f"powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass "
            f"-File {remote_ps_win} -OutPath {remote_out_win}{extra}"
        )
        print(f"[2/4] 执行只读采集 ({mode}{' / skip-dism' if extra else ''}) ...")
        ex = _run_cmd(["ssh", target, remote_cmd], timeout=timeout_s)
        if ex.returncode != 0:
            raise RuntimeError(f"remote execution failed: {ex.stderr.strip() or ex.stdout.strip()}")
        if ex.stderr and ex.stderr.strip() and "#< CLIXML" not in ex.stderr:
            print(f"[远端提示] {ex.stderr.strip()[:500]}")

        print(f"[3/4] 拉回 JSON 快照 -> {local_out}")
        dl = _run_cmd(["scp", "-q", f"{target}:{remote_out_scp}", str(local_out)], timeout=90)
        if dl.returncode != 0:
            raise RuntimeError(f"scp download failed: {dl.stderr.strip() or dl.stdout.strip()}")
        if not local_out.exists() or local_out.stat().st_size < 10:
            raise RuntimeError(f"拉回的 JSON 快照为空或过小 ({local_out.stat().st_size if local_out.exists() else 0} bytes)")
    finally:
        print("[4/4] 清理远端临时文件 ...")
        _run_cmd(["ssh", target, f"del /q {remote_ps_win} {remote_out_win}"], timeout=30)

    return local_out
