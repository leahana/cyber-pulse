"""本地分析把脉箱快照。用 python -X utf8 -m clinic.offline [前.json] [后.json]。"""

import argparse
import json
import sys
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from cyberbox.analyzer import analyze_snapshot, collect_all_paths
from cyberbox.diff import diff_snapshots

from .engine import BUCKETS, Clinic, number


def drive(snapshot):
    if snapshot.get("type") != "cdrive" or str(snapshot.get("schema_version")) != "1.0":
        raise ValueError("不支持的把脉箱快照")
    (c,) = [d for d in snapshot["drives"] if d["drive"] == "C:"]
    total, free, used = (number(str(c[k])) for k in ("total_gb", "free_gb", "used_gb"))
    if total <= 0 or free > total or abs(total - free - used) > Decimal("0.03"):
        raise ValueError("容量异常")
    return total, free


def snapshot_command(snapshot, review=False):
    total, free = drive(snapshot)
    if review:
        return f"/clinic 复查 {total} {free}"
    analysis = analyze_snapshot(snapshot)
    largest = {}
    for items in analysis["tiers"].values():
        for item in items:
            if not item["path"].lower().startswith("c:\\"):
                continue
            for key, group in BUCKETS.items():
                if item["id"] in group["ids"] and 0 < item["gb"] <= total:
                    largest[key] = max(largest.get(key, 0), item["gb"])
    top = sorted(largest, key=lambda k: (-largest[k], k))[:3]
    return f"/clinic C盘 {total} {free}" + "".join(
        f" {k}={largest[k]:.2f}" for k in top
    )


def local_review(before, after):
    if drive(before)[0] != drive(after)[0]:
        raise ValueError("总容量不一致")
    machine = before["meta"]["computer"]
    if (
        not isinstance(machine, str)
        or not machine.strip()
        or machine != after["meta"]["computer"]
    ):
        raise ValueError("设备不一致")

    def collected(data):
        return datetime.fromisoformat(data["collected_at"])

    if collected(before) >= collected(after):
        raise ValueError("采集时间顺序异常")
    diff = diff_snapshots(before, after)
    delta = next(
        row["free_delta"] for row in diff["drive_deltas"] if row["drive"] == "C:"
    )
    warnings = [f"仅供本地复核 · C 盘可用净变化 {delta:+.2f} GB"]
    if diff["migration_hint"]:
        warnings.append("同时观察到 D 盘占用增长，可能包含迁移。")
    paths = collect_all_paths(after)
    missing = 0
    for row in analyze_snapshot(before)["guardrails"]:
        missing += row["path"].lower() not in paths
    alerts = sum(row["path"].lower() in paths for row in diff["guardrail_alerts"])
    if alerts:
        warnings.append(f"有 {alerts} 项保护目录明显减少，请暂停操作并核实。")
    if (
        missing
        or not after.get("breakdown")
        or any(
            (s.get("scan_stats") or {}).get("skipped_errors", 0)
            for s in (before, after)
        )
    ):
        warnings.append("部分明细缺失或扫描有跳过项，不能据此认定文件丢失或全部完好。")
    if diff["missing_drivers"]:
        warnings.append("先前在用的驱动未在复查清单中找到，请检查采集范围和设备状态。")
    if diff["tier3_changes"]:
        warnings.append("待确认的个人内容有变化或缺测，需本人核对。")
    return warnings


def read(path):
    with path.open("rb") as source:
        data = source.read(8 * 1024 * 1024 + 1)
    if len(data) > 8 * 1024 * 1024:
        raise ValueError("快照过大")
    return json.loads(data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path, nargs="?")
    parser.add_argument("after", type=Path, nargs="?")
    args = parser.parse_args()
    if args.before:
        try:
            before = read(args.before)
            output = [snapshot_command(before)]
            if args.after:
                after = read(args.after)
                notes = local_review(before, after)
                output.extend([snapshot_command(after, True), *notes])
        except (
            ValueError,
            TypeError,
            KeyError,
            AttributeError,
            OSError,
            OverflowError,
            RecursionError,
        ):
            print(
                "无法分析。请检查快照格式、大小（≤8 MiB）、设备、容量和时间顺序。",
                file=sys.stderr,
            )
            return 1
        print("\n".join(output))
        return 0

    clinic = Clinic()
    print("本地模拟私聊。只用脱敏输入，输入 /quit 退出。")
    for line in sys.stdin:
        line = line.strip()
        if line == "/quit":
            break
        cmd, _, value = line.partition(" ")
        if cmd in ("/clinic", "/义诊"):
            print(
                clinic.handle(value, ("local", "demo", "me"), private=True), flush=True
            )
        else:
            print("发 /clinic 打开菜单。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
