from __future__ import annotations

from collections import defaultdict
import json
from pathlib import Path
import re
from typing import Any, Dict, List, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_RULES_PATH = REPO_ROOT / "rules" / "default_rules.json"


def _fmt_gb(num_bytes: float) -> str:
    return f"{num_bytes / (1024 ** 3):.2f} GB"


def _gb_from_bytes(num_bytes: int) -> float:
    return round(num_bytes / (1024 ** 3), 2)


def load_rules(path: Path = DEFAULT_RULES_PATH) -> Dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def collect_all_paths(snapshot: Dict[str, Any]) -> Dict[str, Dict[str, int]]:
    """Flatten all measured path stats in snapshot into {norm_path: {bytes, files}}."""
    merged: Dict[str, Dict[str, int]] = {}

    def put(p: str, b: int, f: int) -> None:
        if not p:
            return
        norm = p.rstrip("\\")
        if len(norm) == 2 and norm[1] == ":":
            norm += "\\"
        prev = merged.get(norm.lower())
        if prev is None or b > prev["bytes"]:
            merged[norm.lower()] = {"path": norm, "bytes": int(b), "files": int(f)}

    for p, st in (snapshot.get("exact_buckets") or {}).items():
        put(p, st.get("bytes", 0), st.get("files", 0))

    bd = snapshot.get("breakdown") or {}
    for sec in ("c_root", "users_root", "windows", "program_files", "program_files_x86", "program_data", "driver_repo_top"):
        for item in (bd.get(sec) or []):
            put(item.get("path", ""), item.get("bytes", 0), item.get("files", 0))

    for _, usec in (bd.get("users") or {}).items():
        for sec in ("top", "appdata_l1", "local", "roaming", "locallow", "downloads"):
            for item in (usec.get(sec) or []):
                put(item.get("path", ""), item.get("bytes", 0), item.get("files", 0))

    return merged


def parse_dism_summary(raw: str) -> Dict[str, str]:
    info: Dict[str, str] = {}
    if not raw:
        return info
    patterns = {
        "reclaimable": r"(Backups and Disabled Features|备份和已禁用功能)\s*:\s*(.+)",
        "reclaimable_pkgs": r"(Number of Reclaimable Packages|可回收程序包数)\s*:\s*(\d+)",
        "cleanup_recommended": r"(Component Store Cleanup Recommended|建议清理组件存储)\s*:\s*(.+)",
        "actual_size": r"(Actual Size of Component Store|组件存储的实际大小)\s*:\s*(.+)",
    }
    for key, pat in patterns.items():
        m = re.search(pat, raw, flags=re.IGNORECASE)
        if m:
            info[key] = m.group(2).strip()
    return info


def analyze_driver_duplicates(snapshot: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Return (in_use_drivers, old_duplicate_candidates)."""
    pkgs = ((snapshot.get("driver_store") or {}).get("packages")) or []
    by_orig: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    in_use: List[Dict[str, Any]] = []
    for p in pkgs:
        if p.get("in_use"):
            in_use.append(p)
        orig = (p.get("original") or "").lower()
        if orig:
            by_orig[orig].append(p)

    # Match old duplicates sharing original inf name with at least one in-use driver
    repo_top = ((snapshot.get("breakdown") or {}).get("driver_repo_top")) or []
    candidates: List[Dict[str, Any]] = []
    for orig, group in by_orig.items():
        if len(group) < 2:
            continue
        if not any(x.get("in_use") for x in group):
            continue
        active = [x for x in group if x.get("in_use")]
        inactive = [x for x in group if not x.get("in_use")]
        for old in inactive:
            candidates.append({
                "published": old.get("published", ""),
                "original": orig,
                "provider": old.get("provider", ""),
                "class": old.get("class", ""),
                "version": old.get("version", ""),
                "date": old.get("date", ""),
                "size_mb": old.get("size_mb", 0.0),
                "kept_inf": ", ".join(a.get("published", "") for a in active),
            })

    candidates.sort(key=lambda x: (x.get("size_mb", 0.0), x.get("original", "")), reverse=True)
    # Also attach any large FileRepository folder note when needed (kept in report directly)
    _ = repo_top
    return in_use, candidates


def analyze_snapshot(snapshot: Dict[str, Any], rules_path: Path = DEFAULT_RULES_PATH) -> Dict[str, Any]:
    rules_doc = load_rules(rules_path)
    all_paths = collect_all_paths(snapshot)

    matched_items: List[Dict[str, Any]] = []
    matched_keys: set[str] = set()
    guardrail_items: List[Dict[str, Any]] = []

    compiled_guards = [(re.compile(g["pattern"], flags=re.IGNORECASE), g) for g in rules_doc.get("guardrails", [])]
    compiled_rules = [(re.compile(r["pattern"], flags=re.IGNORECASE), r) for r in rules_doc.get("rules", [])]

    for key, st in sorted(all_paths.items(), key=lambda kv: kv[1]["bytes"], reverse=True):
        path_str = st["path"]
        for gre, g in compiled_guards:
            if gre.search(path_str) and st["bytes"] > 0:
                guardrail_items.append({
                    "path": path_str,
                    "label": g["label"],
                    "bytes": st["bytes"],
                    "gb": _gb_from_bytes(st["bytes"]),
                    "files": st["files"],
                })
                break

        for rre, r in compiled_rules:
            if rre.search(path_str) and st["bytes"] >= 10 * 1024 * 1024:
                if key not in matched_keys:
                    matched_keys.add(key)
                    matched_items.append({
                        "id": r["id"],
                        "tier": int(r["tier"]),
                        "path": path_str,
                        "label": r["label"],
                        "action": r.get("action", ""),
                        "prevention": r.get("prevention", ""),
                        "bytes": st["bytes"],
                        "gb": _gb_from_bytes(st["bytes"]),
                        "files": st["files"],
                    })
                break

    matched_items.sort(key=lambda x: (x["tier"], -x["bytes"]))
    tiers: Dict[int, List[Dict[str, Any]]] = {1: [], 2: [], 3: []}
    for it in matched_items:
        tiers.setdefault(it["tier"], []).append(it)

    in_use_drivers, dup_drivers = analyze_driver_duplicates(snapshot)
    dism_info = parse_dism_summary(((snapshot.get("dism") or {}).get("raw")) or "")

    return {
        "tiers": tiers,
        "tier_totals_gb": {
            t: round(sum(i["bytes"] for i in items) / (1024 ** 3), 2)
            for t, items in tiers.items()
        },
        "guardrails": sorted(guardrail_items, key=lambda x: x["bytes"], reverse=True),
        "in_use_drivers": in_use_drivers,
        "duplicate_drivers": dup_drivers,
        "dism_info": dism_info,
    }


def render_reports(snapshot: Dict[str, Any], analysis: Dict[str, Any]) -> Tuple[str, str, str]:
    """Return (detailed_md, friend_card_txt, guardrail_card_txt)."""
    meta = snapshot.get("meta") or {}
    sys_info = snapshot.get("system") or {}
    stats = snapshot.get("scan_stats") or {}
    comp = meta.get("computer", "UNKNOWN")
    user = meta.get("user", "UNKNOWN")
    collected = snapshot.get("collected_at", "")
    drives = snapshot.get("drives") or []
    sf = snapshot.get("user_shell_folders") or {}

    # 1. Detailed Markdown Report
    md: List[str] = [
        f"# 赛博把脉报告：{comp}（{user}）",
        "",
        f"- **采集时间**：{collected}",
        f"- **系统**：{sys_info.get('os_caption', '')}（Build {sys_info.get('os_build', '')}）｜内存 `{sys_info.get('ram_total_gb', 0)} GB`",
        f"- **扫描耗时**：`{stats.get('elapsed_sec', 0)}s`（单遍扫描 `{stats.get('total_files', 0):,}` 文件 / `{stats.get('total_gb', 0)} GB`，跳过不可读 `{stats.get('skipped_errors', 0)}`）",
        f"- **性质**：**100% 只读采集**，未修改或删除目标电脑任何文件。",
        "",
        "## 一、磁盘与路径重定向现状",
        "",
        "| 盘符 | 总容量 | 已用 | 可用 | 使用率 |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for d in drives:
        md.append(
            f"| **{d.get('drive')}** | {d.get('total_gb')} GB | {d.get('used_gb')} GB | **{d.get('free_gb')} GB** | {d.get('used_pct')}% |"
        )

    redirected = [f"{k}=`{v}`" for k, v in sf.items() if v and not str(v).lower().startswith("c:\\")]
    if redirected:
        md.append("")
        md.append("- **已迁出 C 盘的用户目录**：" + "，".join(redirected))
    pfs = ((snapshot.get("pagefile_power") or {}).get("pagefiles")) or []
    if pfs:
        pf_str = "，".join(f"`{p.get('name')}`（{p.get('allocated_mb')} MB）" for p in pfs)
        md.append(f"- **虚拟内存**：{pf_str}")

    bd = snapshot.get("breakdown") or {}
    c_root = bd.get("c_root") or []
    if c_root:
        md.extend([
            "",
            "## 二、C 盘一级大头",
            "",
            "| 路径 | 体积 | 文件数 |",
            "| --- | ---: | ---: |",
        ])
        for it in c_root[:15]:
            md.append(f"| `{it.get('path')}` | **{it.get('gb')} GB** | {it.get('files', 0):,} |")

    # AppData L1 highlight (catches ACLOS etc.)
    for u_path, usec in (bd.get("users") or {}).items():
        l1 = usec.get("appdata_l1") or []
        if l1:
            md.extend(["", f"### `{u_path}\\AppData` 一级分布", "", "| 路径 | 体积 | 文件数 |", "| --- | ---: | ---: |"])
            for it in l1:
                md.append(f"| `{it.get('path')}` | {it.get('gb')} GB | {it.get('files', 0):,} |")

    # Rule-matched tiers
    tier_titles = {
        1: "三、Tier 1：零风险必清命中",
        2: "四、Tier 2：低风险缓存瘦身 & 防反弹",
        3: "五、Tier 3：需本人确认（保留 / 迁移 D 盘 / 删除）",
    }
    for t in (1, 2, 3):
        items = analysis["tiers"].get(t, [])
        tot = analysis["tier_totals_gb"].get(t, 0.0)
        md.extend(["", f"## {tier_titles[t]}（已匹配小计约 **{tot:.2f} GB**）", ""])
        if not items:
            md.append("- 未命中预置规则项（请结合下方大文件与 `AppData` 榜单人工复核）。")
            continue
        md.extend(["| 路径 | 体积 | 说明 | 建议动作 |", "| --- | ---: | --- | --- |"])
        for it in items:
            md.append(f"| `{it['path']}` | **{it['gb']:.2f} GB** | {it['label']} | {it['action']} |")

    # DriverStore duplicates
    dups = analysis["duplicate_drivers"]
    md.extend(["", "## 六、DriverStore 重复旧驱动候选（严禁手删 FileRepository）", ""])
    if dups:
        md.extend(["| 待核查旧包 | 原始名 | 版本 / 日期 | 提供商 | 对应在用包（保留） |", "| --- | --- | --- | --- | --- |"])
        for d in dups:
            sz = f" ({d['size_mb']} MB)" if d.get("size_mb") else ""
            md.append(
                f"| `{d['published']}`{sz} | `{d['original']}` | {d['version']} / {d['date']} | {d['provider']} | `{d['kept_inf']}` |"
            )
        md.append("")
        md.append("> 确认无误后仅用 `pnputil /delete-driver oemXX.inf`（**不加 `/force`**）逐个移除。")
    else:
        md.append("- 未检测到同 `Original Name` 且已有在用版本的旧驱动包。")

    # DISM
    dism_info = analysis["dism_info"]
    md.extend(["", "## 七、WinSxS / DISM 分析", ""])
    if dism_info:
        for k, v in dism_info.items():
            md.append(f"- `{k}`: **{v}**")
    elif (snapshot.get("dism") or {}).get("skipped"):
        md.append("- 本次已跳过 DISM 分析（`--skip-dism`）。")
    else:
        md.append("- 未解析到 DISM 结果。")

    # Large files top 25
    large = snapshot.get("large_files") or []
    if large:
        md.extend(["", "## 八、单文件 Top 25（>= 300 MB，已排除 WinSxS/System32）", "", "| 体积 | 路径 |", "| ---: | --- |"])
        for lf in large[:25]:
            md.append(f"| **{lf.get('gb')} GB** | `{lf.get('path')}` |")

    # Guardrails
    md.extend(["", "## 九、禁区基线（清理前后用于 Diff 校验）", "", "| 路径 | 基线体积 | 文件数 | 说明 |", "| --- | ---: | ---: | --- |"])
    for g in analysis["guardrails"]:
        md.append(f"| `{g['path']}` | {g['gb']:.2f} GB | {g['files']:,} | {g['label']} |")

    detailed_md = "\n".join(md) + "\n"

    # 2. Friend 1-minute checkbox card
    c_drive = next((d for d in drives if str(d.get("drive", "")).upper() == "C:"), None)
    c_line = f"C 盘当前已用 {c_drive['used_gb']} GB / 可用 {c_drive['free_gb']} GB（{c_drive['used_pct']}%）" if c_drive else ""
    fc: List[str] = [
        f"【{comp} C 盘把脉 · 一分钟勾选卡】",
        c_line,
        "",
        f"① 零风险垃圾（预计 ~{analysis['tier_totals_gb'].get(1, 0):.1f} GB，不含存档/聊天记录）：",
        "   [ ] 同意清理（旧更新包 / 补丁残留 / 崩溃转储 / 临时文件）",
    ]
    if dups:
        fc.append(f"   [ ] 同意用系统命令移除 {len(dups)} 个已被新版取代的旧驱动包")
    fc.extend([
        "",
        f"② 缓存瘦身（预计 ~{analysis['tier_totals_gb'].get(2, 0):.1f} GB，清后游戏首进会重编着色器）：",
        "   [ ] 同意清理 NVIDIA / DirectX 着色器缓存（顺手在 N 卡面板把上限设为 10 GB）",
    ])
    t3 = analysis["tiers"].get(3, [])
    if t3:
        fc.extend(["", "③ 需要你确认的项目（勾选「删 / 移 D 盘 / 留」）："])
        for it in t3:
            fc.append(f"   [ ] {it['label']}（{it['gb']:.2f} GB） -> 删 / 移D / 留")
    fc.extend(["", "注：聊天记录、书签密码、存档和系统核心文件默认全部保护不动。"])
    friend_card = "\n".join(fc) + "\n"

    # 3. Guardrail card (for friend or partner AI like Doubao)
    gc: List[str] = [
        f"【{comp} 清理安全护栏卡（给执行者 / 豆包 AI 的硬约束）】",
        "1. 绝对禁区（严禁手动删除、清空或整目录移动）：",
    ]
    for g in analysis["guardrails"]:
        gc.append(f"   - {g['path']}  ({g['gb']:.2f} GB / {g['files']:,} files) — {g['label']}")
    in_use_infs = sorted({d.get("published", "") for d in analysis["in_use_drivers"] if d.get("published")})
    if in_use_infs:
        gc.append("2. 在用驱动包白名单（绝不可删；旧驱动仅允许 `pnputil /delete-driver oemXX.inf`，严禁加 `/force` 或手删 FileRepository）：")
        # Group display compactly
        gc.append("   - " + ", ".join(in_use_infs[:40]) + (" ..." if len(in_use_infs) > 40 else ""))
    preventions = sorted({it["prevention"] for items in analysis["tiers"].values() for it in items if it.get("prevention")})
    if prev := preventions:
        gc.append("3. 防反弹提醒：")
        for p in prev:
            gc.append(f"   - {p}")
    gc.append("4. 游戏存档保护：清理 .ushaderprecache / .psol / .dmp 时只删指定扩展名，严禁整删 Saved / XIVLauncherCN 目录。")
    guardrail_card = "\n".join(gc) + "\n"

    return detailed_md, friend_card, guardrail_card
