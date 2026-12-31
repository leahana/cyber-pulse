from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import zipfile

REPO_ROOT = Path(__file__).resolve().parent.parent
TEMPLATE_DIR = REPO_ROOT / "templates" / "patient-kit-template"
DIST_DIR = REPO_ROOT / "dist"
BOM = b"\xef\xbb\xbf"

PUBKEY_RE = re.compile(r"^(ssh-(?:ed25519|rsa)|ecdsa-sha2-nistp\d+)\s+[A-Za-z0-9+/=]+\s+(\S+)$")
SUBNET24_RE = re.compile(r"^(\d{1,3}\.\d{1,3}\.\d{1,3})\.0/24$")


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _check_rendered_ps1(ps1_paths: list[Path]) -> None:
    ps_exe = shutil.which("powershell.exe") or shutil.which("pwsh")
    if not ps_exe:
        return
    for p in ps1_paths:
        cmd = (
            "$errs = $null; "
            f"[void][System.Management.Automation.Language.Parser]::ParseFile('{p}', [ref]$null, [ref]$errs); "
            "if ($errs -and $errs.Count -gt 0) { $errs | ForEach-Object { $_.Message }; exit 1 }"
        )
        res = subprocess.run([ps_exe, "-NoProfile", "-Command", cmd], capture_output=True, text=True, encoding="utf-8", errors="replace")
        if res.returncode != 0:
            raise RuntimeError(f"Rendered {p.name} failed PowerShell AST parse: {(res.stdout + res.stderr).strip()}")


def render_patient_kit(
    pubkey_file: Path,
    subnet_cidr: str = "10.188.188.0/24",
    openssh_zip: Path | None = None,
    out_zip: Path | None = None,
    allow_no_openssh_zip: bool = False,
) -> Path:
    """ deterministically render a doctor's own patient-support-kit.zip from clean templates."""
    if not TEMPLATE_DIR.exists():
        raise FileNotFoundError(f"Patient kit template directory missing: {TEMPLATE_DIR}")
    if not pubkey_file.exists():
        raise FileNotFoundError(f"SSH public key file not found: {pubkey_file}")

    pub_line = pubkey_file.read_text(encoding="utf-8").strip().splitlines()[0].strip()
    pm = PUBKEY_RE.match(pub_line)
    if not pm:
        raise ValueError(
            "公钥格式不合法或缺少末尾注释标签（tag）。请用 `ssh-keygen -t ed25519 -C \"cyberclinic-doctor\"` 生成带唯一 tag 的 `.pub` 公钥（切勿传入私钥！）。"
        )
    key_tag = pm.group(2)
    if len(key_tag) < 4:
        raise ValueError(f"公钥末尾注释 tag 过短 ({key_tag!r})，撤场清理需要至少 4 个字符的唯一标识。")

    sm = SUBNET24_RE.match(subnet_cidr.strip())
    if not sm:
        raise ValueError(f"虚拟网段目前需为标准 /24 格式（例如 10.188.188.0/24），当前输入: {subnet_cidr!r}")
    octets = [int(x) for x in sm.group(1).split(".")]
    if any(o < 0 or o > 255 for o in octets):
        raise ValueError(f"非法 IPv4 网段: {subnet_cidr!r}")
    wildcard = f"{sm.group(1)}.*"

    if openssh_zip is None and not allow_no_openssh_zip:
        raise ValueError(
            "请通过 --openssh-zip 指定从微软官方 Win32-OpenSSH Releases 下载的 OpenSSH-Win64.zip（若受助者电脑已自带系统 OpenSSH，可加 --allow-no-openssh-zip）。"
        )
    if openssh_zip is not None and not openssh_zip.exists():
        raise FileNotFoundError(f"未找到指定的 OpenSSH-Win64.zip: {openssh_zip}")

    ver = (TEMPLATE_DIR / "VERSION").read_text(encoding="utf-8").strip()
    replacements = {
        "{{EASYTIER_SUBNET_CIDR}}": subnet_cidr.strip(),
        "{{EASYTIER_SUBNET_WILDCARD}}": wildcard,
        "{{DOCTOR_SSH_PUBKEY}}": pub_line,
        "{{DOCTOR_KEY_TAG}}": key_tag,
    }

    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp) / "support-kit"
        stage.mkdir(parents=True, exist_ok=True)

        rendered_ps1: list[Path] = []
        include_files: list[Path] = []

        for name in (
            "VERSION",
            "start-support.bat",
            "stop-support.bat",
            "check-support.bat",
            "enable-ssh.ps1",
            "disable-ssh.ps1",
            "README-受助端说明.txt",
        ):
            src = TEMPLATE_DIR / name
            dst = stage / name
            text = src.read_text(encoding="utf-8-sig")
            for k, v in replacements.items():
                text = text.replace(k, v)

            if name.endswith(".ps1"):
                crlf_bytes = text.replace("\r\n", "\n").replace("\r", "\n").replace("\n", "\r\n").encode("utf-8")
                dst.write_bytes(BOM + crlf_bytes)
                rendered_ps1.append(dst)
            elif name.endswith(".bat"):
                crlf_ascii = text.replace("\r\n", "\n").replace("\r", "\n").replace("\n", "\r\n").encode("ascii")
                dst.write_bytes(crlf_ascii)
            else:
                dst.write_text(text, encoding="utf-8", newline="\n")
            include_files.append(dst)

        _check_rendered_ps1(rendered_ps1)

        if openssh_zip is not None:
            dst_ssh = stage / "OpenSSH-Win64.zip"
            shutil.copy2(openssh_zip, dst_ssh)
            include_files.append(dst_ssh)

        manifest = {
            "name": "patient-support-kit",
            "version": ver,
            "subnet": subnet_cidr.strip(),
            "key_tag": key_tag,
            "files": {p.name: _sha256(p) for p in include_files},
        }
        mf_path = stage / "manifest.json"
        mf_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
        include_files.append(mf_path)

        DIST_DIR.mkdir(parents=True, exist_ok=True)
        target_zip = out_zip or (DIST_DIR / f"patient-support-kit-v{ver}.zip")
        target_zip.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(target_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for p in include_files:
                comp = zipfile.ZIP_STORED if p.suffix.lower() == ".zip" else zipfile.ZIP_DEFLATED
                zf.write(p, arcname=f"support-kit/{p.name}", compress_type=comp)

    return target_zip
