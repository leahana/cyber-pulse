from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List

from .analyzer import analyze_snapshot, collect_all_paths


def _gb(b: int) -> float:
    return round(b / (1024 ** 3), 2)


def diff_snapshots(before: Dict[str, Any], after: Dict[str, Any]) -> Dict[str, Any]:
    b_drives = {d["drive"]: d for d in (before.get("drives") or [])}
    a_drives = {d["drive"]: d for d in (after.get("drives") or [])}
    drive_deltas: List[Dict[str, Any]] = []
    for drv in sorted(set(b_drives) | set(a_drives)):
        bd = b_drives.get(drv)
        ad = a_drives.get(drv)
        if bd and ad:
            drive_deltas.append({
                "drive": drv,
                "used_before": bd["used_gb"],
                "used_after": ad["used_gb"],
                "used_delta": round(ad["used_gb"] - bd["used_gb"], 2),
                "free_before": bd["free_gb"],
                "free_after": ad["free_gb"],
                "free_delta": round(ad["free_gb"] - bd["free_gb"], 2),
            })

    b_analysis = analyze_snapshot(before)
    a_paths = collect_all_paths(after)
    b_paths = collect_all_paths(before)

    # 1. Guardrail check (RED if shrunk significantly!)
    guardrail_alerts: List[Dict[str, Any]] = []
    for g in b_analysis["guardrails"]:
        key = g["path"].lower()
        cur = a_paths.get(key)
        cur_bytes = cur["bytes"] if cur else 0
        cur_files = cur["files"] if cur else 0
        delta_bytes = cur_bytes - g["bytes"]
        delta_files = cur_files - g["files"]
        # Alert if lost > 10MB or lost > 5 files
        if delta_bytes < -10 * 1024 * 1024 or delta_files < -5:
            guardrail_alerts.append({
                "path": g["path"],
                "label": g["label"],
                "before_gb": _gb(g["bytes"]),
                "after_gb": _gb(cur_bytes),
                "delta_gb": _gb(delta_bytes),
                "before_files": g["files"],
                "after_files": cur_files,
                "delta_files": delta_files,
            })

    # 2. In-use driver check (RED if any previously in_use inf disappeared)
    b_in_use = {d["published"]: d for d in b_analysis["in_use_drivers"] if d.get("published")}
    a_all_infs = {p.get("published", "") for p in ((after.get("driver_store") or {}).get("packages") or [])}
    missing_drivers = [
        {"published": inf, "original": d.get("original", ""), "devices": d.get("devices", [])}
        for inf, d in sorted(b_in_use.items())
        if inf not in a_all_infs
    ]

    # 3. Tier 3 change alert
    tier3_changes: List[Dict[str, Any]] = []
    for t3 in b_analysis["tiers"].get(3, []):
        cur = a_paths.get(t3["path"].lower())
        cur_bytes = cur["bytes"] if cur else 0
        delta_bytes = cur_bytes - t3["bytes"]
        if abs(delta_bytes) >= 20 * 1024 * 1024:
            tier3_changes.append({
                "path": t3["path"],
                "label": t3["label"],
                "before_gb": _gb(t3["bytes"]),
                "after_gb": _gb(cur_bytes),
                "delta_gb": _gb(delta_bytes),
            })

    # 4. Top shrunk paths (skip breakdown-only parent keys if after snapshot lacks breakdown)
    has_after_bd = bool(after.get("breakdown"))
    b_exact_keys = {k.rstrip("\\").lower() for k in (before.get("exact_buckets") or {})}
    shrunk: List[Dict[str, Any]] = []
    for key, bst in b_paths.items():
        if not has_after_bd and key not in b_exact_keys:
            continue
        ast = a_paths.get(key)
        abytes = ast["bytes"] if ast else 0
        diff_b = abytes - bst["bytes"]
        if diff_b <= -100 * 1024 * 1024:
            shrunk.append({
                "path": bst["path"],
                "before_gb": _gb(bst["bytes"]),
                "after_gb": _gb(abytes),
                "delta_gb": _gb(diff_b),
            })
    shrunk.sort(key=lambda x: x["delta_gb"])

    # Detect likely C->D migration hint
    c_delta = next((d["used_delta"] for d in drive_deltas if d["drive"].upper() == "C:"), 0.0)
    d_delta = next((d["used_delta"] for d in drive_deltas if d["drive"].upper() == "D:"), 0.0)
    migration_hint = ""
    if c_delta < -1.0 and d_delta > 0.5:
        migration_hint = f"检测到 C 盘减少 {abs(c_delta):.2f} GB 的同时 D 盘增加 {d_delta:.2f} GB（可能包含迁移备份而非真删除）。"

    return {
        "before_at": before.get("collected_at", ""),
        "after_at": after.get("collected_at", ""),
        "computer": (after.get("meta") or before.get("meta") or {}).get("computer", ""),
        "drive_deltas": drive_deltas,
        "migration_hint": migration_hint,
        "guardrail_alerts": guardrail_alerts,
        "missing_drivers": missing_drivers,
        "tier3_changes": tier3_changes,
        "top_shrunk": shrunk[:25],
    }


def render_diff_markdown(diff: Dict[str, Any]) -> str:
    lines = [
        f"# 赛博把脉清理监护 Diff：{diff.get('computer', '')}",
        "",
        f"- **基线时间**：{diff.get('before_at', '')}",
        f"- **复测时间**：{diff.get('after_at', '')}",
        "",
        "## 一、磁盘容量净变化",
        "",
        "| 盘符 | 已用变化 | 可用变化 | 复测后可用 |",
        "| --- | ---: | ---: | ---: |",
    ]
    for d in diff["drive_deltas"]:
        lines.append(
            f"| **{d['drive']}** | {d['used_delta']:+.2f} GB | {d['free_delta']:+.2f} GB | **{d['free_after']:.2f} GB** |"
        )
    if diff.get("migration_hint"):
        lines.extend(["", f"> 提示：{diff['migration_hint']}"])

    lines.extend(["", "## 二、禁区与在用驱动告警", ""])
    if not diff["guardrail_alerts"] and not diff["missing_drivers"]:
        lines.append("- **PASS**：禁区目录与在用 `oem*.inf` 驱动均未发生异常减少/丢失。")
    else:
        for a in diff["guardrail_alerts"]:
            lines.append(
                f"- **[禁区告警]** `{a['path']}`：{a['before_gb']:.2f} → {a['after_gb']:.2f} GB ({a['delta_gb']:+.2f} GB，文件数 {a['delta_files']:+d})"
            )
        for m in diff["missing_drivers"]:
            lines.append(
                f"- **[驱动丢失告警]** `{m['published']}` ({m['original']}) 已消失！原关联设备：{', '.join(m['devices'])}"
            )

    if diff["tier3_changes"]:
        lines.extend(["", "## 三、Tier 3 变动提醒（请核对是否均经本人确认）", ""])
        for t in diff["tier3_changes"]:
            lines.append(f"- `{t['path']}`：{t['before_gb']:.2f} → {t['after_gb']:.2f} GB ({t['delta_gb']:+.2f} GB)")

    if diff["top_shrunk"]:
        lines.extend(["", "## 四、明显瘦身路径 Top 25", "", "| 变化 | 清理前 | 清理后 | 路径 |", "| ---: | ---: | ---: | --- |"])
        for s in diff["top_shrunk"]:
            lines.append(f"| **{s['delta_gb']:+.2f} GB** | {s['before_gb']:.2f} GB | {s['after_gb']:.2f} GB | `{s['path']}` |")

    return "\n".join(lines) + "\n"
