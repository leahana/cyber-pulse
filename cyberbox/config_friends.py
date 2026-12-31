from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import re
from typing import List, Optional

REPO_ROOT = Path(__file__).resolve().parent.parent
HOST_OVERRIDE_PATH = REPO_ROOT / ".cyberbox-host.json"

DEFAULT_PROFILE = {
    "ssh_config_name": "config.cyberclinic",
    "known_hosts_file": "~/.ssh/known_hosts_cyberclinic",
    "identity_file": "~/.ssh/id_ed25519_cyberclinic",
    "subnet_prefix": "10.188.188.",
}


def load_host_profile() -> dict[str, str]:
    profile = dict(DEFAULT_PROFILE)
    if HOST_OVERRIDE_PATH.exists():
        try:
            custom = json.loads(HOST_OVERRIDE_PATH.read_text(encoding="utf-8"))
            for k in DEFAULT_PROFILE:
                if isinstance(custom.get(k), str) and custom[k].strip():
                    profile[k] = custom[k].strip()
        except Exception:
            pass
    return profile


_ACTIVE = load_host_profile()
CONFIG_FRIENDS_PATH = Path.home() / ".ssh" / _ACTIVE["ssh_config_name"]
KNOWN_HOSTS_FILE = _ACTIVE["known_hosts_file"]
IDENTITY_FILE = _ACTIVE["identity_file"]
SUBNET_PREFIX = _ACTIVE["subnet_prefix"]


@dataclass
class FriendEntry:
    aliases: List[str]
    host: str = ""
    user: str = ""
    host_key_alias: str = ""
    port: int = 22
    comment: str = ""

    @property
    def primary_id(self) -> str:
        return self.aliases[0] if self.aliases else ""


def parse_friends(path: Path = CONFIG_FRIENDS_PATH) -> List[FriendEntry]:
    if not path.exists():
        return []
    entries: List[FriendEntry] = []
    by_alias: dict[str, FriendEntry] = {}
    current_blocks: List[FriendEntry] = []
    last_comment = ""

    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line:
            last_comment = ""
            continue
        if line.startswith("#"):
            text = line.lstrip("#").strip()
            if text and not text.startswith("Host ") and not re.match(
                r"^(Port|HostName|HostKeyAlias|User|IdentityFile|IdentitiesOnly|StrictHostKeyChecking|UserKnownHostsFile|ConnectTimeout|ServerAlive|ProxyJump)\b",
                text,
            ):
                last_comment = text
            continue

        m = re.match(r"^Host\s+(.+)$", line, flags=re.IGNORECASE)
        if m:
            aliases = m.group(1).split()
            current_blocks = []
            if len(aliases) >= 3:
                # Shared options block (e.g., Host alice p2-pc bob p3-pc ...)
                for a in aliases:
                    e = by_alias.get(a)
                    if e:
                        current_blocks.append(e)
            else:
                primary = aliases[0]
                e = by_alias.get(primary)
                if not e:
                    e = FriendEntry(aliases=aliases, comment=last_comment)
                    entries.append(e)
                    for a in aliases:
                        by_alias[a] = e
                else:
                    for a in aliases:
                        if a not in e.aliases:
                            e.aliases.append(a)
                        by_alias[a] = e
                    if last_comment and not e.comment:
                        e.comment = last_comment
                current_blocks = [e]
            last_comment = ""
            continue

        if not current_blocks:
            continue

        parts = line.split(None, 1)
        if len(parts) < 2:
            continue
        key, val = parts[0].lower(), parts[1].strip()
        for e in current_blocks:
            if key == "hostname":
                e.host = val
            elif key == "user":
                e.user = val
            elif key == "hostkeyalias":
                e.host_key_alias = val
            elif key == "port":
                try:
                    e.port = int(val)
                except ValueError:
                    pass
    return [e for e in entries if e.host]


def find_friend(target: str, path: Path = CONFIG_FRIENDS_PATH) -> Optional[FriendEntry]:
    t = target.strip().lower()
    for e in parse_friends(path):
        if any(a.lower() == t for a in e.aliases):
            return e
    return None


def suggest_next_ip(path: Path = CONFIG_FRIENDS_PATH, subnet_prefix: str = SUBNET_PREFIX) -> str:
    used_octets = []
    for e in parse_friends(path):
        if e.host.startswith(subnet_prefix):
            try:
                used_octets.append(int(e.host.split(".")[-1]))
            except ValueError:
                pass
    next_num = 20
    if used_octets:
        max_tens = max((o // 10) * 10 for o in used_octets if o >= 20)
        next_num = max_tens + 10
    while next_num in used_octets:
        next_num += 10
    return f"{subnet_prefix}{next_num}"


def add_friend(
    friend_id: str,
    user: str,
    ip: Optional[str] = None,
    short_alias: Optional[str] = None,
    comment: str = "",
    path: Path = CONFIG_FRIENDS_PATH,
    identity_file: str = IDENTITY_FILE,
    known_hosts_file: str = KNOWN_HOSTS_FILE,
    subnet_prefix: str = SUBNET_PREFIX,
) -> FriendEntry:
    if find_friend(friend_id, path):
        raise ValueError(f"Friend '{friend_id}' already exists in {path}")
    assigned_ip = ip or suggest_next_ip(path, subnet_prefix=subnet_prefix)
    aliases = [friend_id]
    if short_alias and short_alias not in aliases:
        aliases.append(short_alias)
    if not short_alias and assigned_ip.startswith(subnet_prefix):
        try:
            octet = int(assigned_ip.split(".")[-1])
            if octet >= 20 and octet % 10 == 0:
                auto_alias = f"f{octet // 10}-pc"
                if not find_friend(auto_alias, path):
                    aliases.append(auto_alias)
        except ValueError:
            pass

    path.parent.mkdir(parents=True, exist_ok=True)
    header = f"# {comment}" if comment else f"# {friend_id} PC"
    block = (
        f"\n{header}\n"
        f"Host {' '.join(aliases)}\n"
        f"    HostName {assigned_ip}\n"
        f"    HostKeyAlias {friend_id}-pc\n"
        f"    User {user}\n"
        f"    Port 22\n"
        f"    IdentityFile {identity_file}\n"
        f"    IdentitiesOnly yes\n"
        f"    StrictHostKeyChecking accept-new\n"
        f"    UserKnownHostsFile {known_hosts_file}\n"
        f"    ConnectTimeout 10\n"
        f"    ServerAliveInterval 30\n"
        f"    ServerAliveCountMax 3\n"
    )
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    if text and not text.endswith("\n"):
        text += "\n"
    path.write_text(text + block, encoding="utf-8", newline="\n")
    return FriendEntry(
        aliases=aliases,
        host=assigned_ip,
        user=user,
        host_key_alias=f"{friend_id}-pc",
        port=22,
        comment=comment,
    )


def update_friend_field(target: str, field: str, value: str, path: Path = CONFIG_FRIENDS_PATH) -> FriendEntry:
    entry = find_friend(target, path)
    if not entry:
        raise ValueError(f"Friend '{target}' not found in {path}")
    lines = path.read_text(encoding="utf-8").splitlines()
    in_target_block = False
    updated = False
    field_re = re.compile(rf"^(\s*{re.escape(field)}\s+)(.+)$", flags=re.IGNORECASE)

    for i, raw in enumerate(lines):
        stripped = raw.strip()
        m = re.match(r"^Host\s+(.+)$", stripped, flags=re.IGNORECASE)
        if m:
            block_aliases = m.group(1).split()
            in_target_block = entry.primary_id in block_aliases and len(block_aliases) <= 2
            continue
        if in_target_block:
            fm = field_re.match(raw)
            if fm:
                lines[i] = f"{fm.group(1)}{value}"
                updated = True
                break

    if not updated:
        raise RuntimeError(f"Could not find field '{field}' inside Host block for '{entry.primary_id}'")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return find_friend(entry.primary_id, path)  # type: ignore[return-value]
