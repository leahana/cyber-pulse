from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import zipfile

REPO_ROOT = Path(__file__).resolve().parent.parent
_LOCAL_KIT_DIR = REPO_ROOT / ".local" / "kit"
KIT_DIR = _LOCAL_KIT_DIR if _LOCAL_KIT_DIR.exists() else (REPO_ROOT / "kit")
PAYLOADS_DIR = REPO_ROOT / "payloads"
TEMPLATE_KIT_DIR = REPO_ROOT / "templates" / "patient-kit-template"
DIST_DIR = REPO_ROOT / "dist"
DESKTOP_ZIP = Path.home() / "Desktop" / "friend-support-kit.zip"

BOM = b"\xef\xbb\xbf"


def ensure_ps1_bom(directories: list[Path] | None = None) -> list[str]:
    """Ensure every .ps1 has UTF-8 BOM + CRLF and every .bat/.cmd has CRLF line endings."""
    targets = directories or [KIT_DIR, PAYLOADS_DIR, TEMPLATE_KIT_DIR]
    fixed: list[str] = []
    for d in targets:
        if not d.exists():
            continue
        for p in sorted(d.glob("*.ps1")):
            raw = p.read_bytes()
            has_bom = raw.startswith(BOM)
            body = raw[3:] if has_bom else raw
            text = body.decode("utf-8")
            norm_body = text.replace("\r\n", "\n").replace("\r", "\n").replace("\n", "\r\n").encode("utf-8")
            desired = BOM + norm_body
            if raw != desired:
                p.write_bytes(desired)
                fixed.append(str(p.relative_to(REPO_ROOT)))
        for p in sorted(list(d.glob("*.bat")) + list(d.glob("*.cmd"))):
            raw = p.read_bytes()
            text = raw.decode("utf-8")
            desired = text.replace("\r\n", "\n").replace("\r", "\n").replace("\n", "\r\n").encode("utf-8")
            if raw != desired:
                p.write_bytes(desired)
                fixed.append(str(p.relative_to(REPO_ROOT)))
    return fixed


def check_ps1_syntax(directories: list[Path] | None = None) -> list[str]:
    """Parse every .ps1 with Windows PowerShell 5.1 AST parser (fallback to pwsh)."""
    targets = directories or [KIT_DIR, PAYLOADS_DIR, TEMPLATE_KIT_DIR]
    ps_exe = shutil.which("powershell.exe") or shutil.which("pwsh")
    if not ps_exe:
        return ["(no PowerShell found to syntax-check)"]
    errors: list[str] = []
    for d in targets:
        if not d.exists():
            continue
        for p in sorted(d.glob("*.ps1")):
            raw = p.read_bytes()
            if not raw.startswith(BOM):
                errors.append(f"{p.name}: missing UTF-8 BOM")
            cmd = (
                "$errs = $null; "
                f"[void][System.Management.Automation.Language.Parser]::ParseFile('{p}', [ref]$null, [ref]$errs); "
                "if ($errs -and $errs.Count -gt 0) { $errs | ForEach-Object { $_.Message }; exit 1 }"
            )
            res = subprocess.run([ps_exe, "-NoProfile", "-Command", cmd], capture_output=True, text=True, encoding="utf-8", errors="replace")
            if res.returncode != 0:
                errors.append(f"{p.name}: {(res.stdout + res.stderr).strip()}")
    return errors


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def pack_kit(copy_to_desktop: bool = True) -> Path:
    ensure_ps1_bom()
    errs = check_ps1_syntax([KIT_DIR])
    if errs:
        raise RuntimeError("Kit PowerShell syntax/BOM check failed:\n" + "\n".join(errs))

    ver_file = KIT_DIR / "VERSION"
    version = ver_file.read_text(encoding="utf-8").strip() if ver_file.exists() else "0.0.0"

    include_names = [
        "VERSION",
        "start-support.bat",
        "stop-support.bat",
        "check-support.bat",
        "enable-ssh.ps1",
        "disable-ssh.ps1",
        "README-使用说明.txt",
        "OpenSSH-Win64.zip",
    ]
    files_hash: dict[str, str] = {}
    pack_paths: list[Path] = []
    for name in include_names:
        p = KIT_DIR / name
        if not p.exists():
            raise FileNotFoundError(f"Missing kit file: {p}")
        files_hash[name] = _sha256(p)
        pack_paths.append(p)

    manifest = {
        "name": "friend-support-kit",
        "version": version,
        "files": files_hash,
    }
    manifest_path = KIT_DIR / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    pack_paths.append(manifest_path)

    DIST_DIR.mkdir(parents=True, exist_ok=True)
    zip_out = DIST_DIR / f"friend-support-kit-v{version}.zip"
    with zipfile.ZipFile(zip_out, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for p in pack_paths:
            # Store OpenSSH-Win64.zip without double-compressing it
            compress = zipfile.ZIP_STORED if p.suffix.lower() == ".zip" else zipfile.ZIP_DEFLATED
            zf.write(p, arcname=p.name, compress_type=compress)

    if copy_to_desktop:
        shutil.copy2(zip_out, DESKTOP_ZIP)
    return zip_out
