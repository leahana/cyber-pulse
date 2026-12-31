from __future__ import annotations

from dataclasses import dataclass
import re
import socket
import subprocess
import time
from typing import Optional


@dataclass
class ProbeResult:
    host: str
    port: int
    status: str  # SSH_READY | SSH_CLOSED_HOST_UP | OFFLINE_OR_CLOSED
    banner: str
    tcp_ms: Optional[float]
    ping_ok: bool
    ping_ms: Optional[float]
    note: str = ""


def _ping(host: str, timeout_ms: int = 1200) -> tuple[bool, Optional[float]]:
    try:
        proc = subprocess.run(
            ["ping", "-n", "1", "-w", str(timeout_ms), host],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="ignore",
            timeout=5,
        )
        out = proc.stdout or ""
        ok = proc.returncode == 0 and ("TTL=" in out.upper())
        rtt = None
        m = re.search(r"[=<]\s*(\d+)\s*ms", out, flags=re.IGNORECASE)
        if m:
            rtt = float(m.group(1))
        return ok, rtt
    except Exception:
        return False, None


def probe_ssh_banner(host: str, port: int = 22, timeout_s: float = 3.5) -> ProbeResult:
    """Verify real SSH-2.0- banner instead of trusting TCP handshake (EasyTier no-tun false positives)."""
    ping_ok, ping_ms = _ping(host)
    banner = ""
    tcp_ms: Optional[float] = None
    note = ""

    t0 = time.perf_counter()
    try:
        with socket.create_connection((host, port), timeout=timeout_s) as sock:
            sock.settimeout(timeout_s)
            data = sock.recv(256)
            tcp_ms = round((time.perf_counter() - t0) * 1000, 1)
            if data:
                first_line = data.split(b"\n", 1)[0].decode("ascii", errors="replace").strip()
                banner = first_line
                if first_line.startswith("SSH-2.0-"):
                    return ProbeResult(
                        host=host,
                        port=port,
                        status="SSH_READY",
                        banner=banner,
                        tcp_ms=tcp_ms,
                        ping_ok=ping_ok,
                        ping_ms=ping_ms,
                        note="检测到真实 SSH-2.0- banner，可安全连接",
                    )
                note = f"端口有响应但非 SSH banner: {first_line!r}"
            else:
                note = "TCP 握手成功但返回空字节（EasyTier 无网卡栈常见假阳性）"
    except socket.timeout:
        note = "读取 SSH banner 超时"
    except ConnectionRefusedError:
        note = "端口拒绝连接（sshd 未开启或防火墙拦截）"
    except OSError as exc:
        note = f"连接失败: {exc}"

    if ping_ok:
        status = "SSH_CLOSED_HOST_UP"
    else:
        status = "OFFLINE_OR_CLOSED"

    return ProbeResult(
        host=host,
        port=port,
        status=status,
        banner=banner,
        tcp_ms=tcp_ms,
        ping_ok=ping_ok,
        ping_ms=ping_ms,
        note=note,
    )
