"""赛博义诊。只处理文本、分类标记和容量。不连接网络，不使用大模型。"""

import json
import re
import time
from collections import OrderedDict
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

RULES = json.loads(Path(__file__).with_name("triage.json").read_text(encoding="utf-8"))
SIGNALS = {s["id"]: s for s in RULES["signals"]}
# 与浏览器的单词边界保持一致，允许“错误码0x80070070”这样的混合文本。
PATTERNS = {
    k: re.compile(s["match"], re.IGNORECASE | re.ASCII) for k, s in SIGNALS.items()
}
BUCKETS = RULES["buckets"]
LIMIT = 2048
TTL = 3600
MAX_CASES = 256

GROUP = "赛博义诊只在私聊接诊。请私聊发送 /clinic，群里不要发日志或截图。已误发敏感内容请尽快撤回。"
MENU = (
    "赛博义诊 · 私聊\n"
    "① 用离线页从日志提取指令，或只发脱敏错误码，例如 /clinic 日志 0x80070070\n"
    "② 在“此电脑”查看 C 盘，按总容量、可用容量填写，例如 /clinic C盘 200 3.5\n"
    "③ 自行处理后，同一台电脑发送 /clinic 复查 200 15\n"
    "④ /clinic 解决了 或 /clinic 还没好 获取小结。/clinic 结束 清除当前记录。\n"
    "一小时内可复查。不要发原件、账号、密钥或个人路径。聊天平台可能保留消息。"
)
FOLLOW = "重试后发 /clinic 解决了 或 /clinic 还没好。"
USAGE = "请填 C 盘总容量和可用容量，单位 GB，最多两位小数。例如 /clinic C盘 200 3.5 或 /clinic 复查 200 15。"
UNKNOWN = "暂时没有足够线索。请在本机查看失败前后的错误码，记下操作步骤和复现频率，再交给人工核对。"
SENSITIVE = re.compile(
    r"authorization\s*:|bearer\s+\S|(?:api[_-]?key|token|password|cookie|密码|密钥)\s*[:=]"
    r"|BEGIN [A-Z ]*PRIVATE KEY|[a-z]:[\\/]users[\\/]|[\w.+-]+@[\w.-]+\.\w+",
    re.IGNORECASE,
)


def classify(text):
    return tuple(key for key, rx in PATTERNS.items() if rx.search(text))[:3]


def advice(ids):
    if not ids:
        return UNKNOWN
    first = SIGNALS[ids[0]]
    lines = ["优先排查 · " + first["title"], first["advice"]]
    if ids[0] == "space":
        lines.append("示例 /clinic C盘 200 3.5（请替换成自己的数值）")
    if len(ids) > 1:
        lines.append(
            "另有线索 · "
            + "、".join(SIGNALS[k]["title"] for k in ids[1:])
            + "。需核对发生顺序。"
        )
    return "\n".join(lines)


def number(s):
    if not re.fullmatch(r"[0-9]{1,7}(?:\.[0-9]{1,2})?", s):
        raise ValueError
    return Decimal(s)


def parse_disk(args, *, review):
    if not 2 <= len(args) <= (2 if review else 5):
        raise ValueError
    total, free = map(number, args[:2])
    if not 0 < total or free > total:
        raise ValueError
    hints = {}
    for pair in args[2:]:
        key, _, raw = pair.partition("=")
        size = number(raw)
        if key not in BUCKETS or key in hints or size > total:
            raise ValueError
        hints[key] = size
    return total, free, hints


def disk_advice(total, free, hints):
    lines = [f"C 盘可用 {free:.2f} / {total:.2f} GB（{100 * free / total:.1f}%）"]
    if free * 10 < total:
        lines.append("可用低于 10%（本工具的提醒线）。优先检查大文件和临时占用。")
    else:
        lines.append("还需对照本次安装或写入所需空间。仅凭容量无法判断报错原因。")
    if hints:
        parts = [f"{BUCKETS[k]['label']} {v:.2f} GB" for k, v in hints.items()]
        lines.append(
            "各类最大单项 · " + "，".join(parts) + "。目录可能重叠，不代表可释放量。"
        )
    lines.append(RULES["storage"])
    lines.append(f"核对后发 /clinic 复查 {total} 新的可用容量，须为同一台电脑。")
    return "\n".join(lines)


def comparison(before, after):
    return f"C 盘可用 {before:.2f} → {after:.2f} GB，净变化 {after - before:+.2f} GB。"


@dataclass
class Case:
    started: float
    signals: tuple = ()
    total: Decimal | None = None
    before: Decimal | None = None
    after: Decimal | None = None

    def summary(self):
        parts = [SIGNALS[k]["title"] for k in self.signals]
        if self.before is not None:
            if self.after is not None:
                parts.append(comparison(self.before, self.after))
            else:
                parts.append(f"C 盘可用 {self.before:.2f} / {self.total:.2f} GB")
        return " · ".join(parts) or "线索不足"


class Clinic:
    """单进程、无磁盘记录。每次接诊时淘汰超时记录，不存输入原文。"""

    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.cases = OrderedDict()

    def handle(self, body, key, *, private):
        now = self.clock()
        while self.cases and now - next(iter(self.cases.values())).started >= TTL:
            self.cases.popitem(last=False)
        if not private:
            return GROUP
        if not key or any(not field for field in key):
            return "无法区分私聊身份，请使用本地离线页。"
        if len(body) > LIMIT or SENSITIVE.search(body):
            return "消息过长或含隐私线索，已跳过分析。请撤回敏感消息，必要时更换泄露的凭据。仅发送离线页生成的短指令。"
        parts = body.strip().split(maxsplit=1)
        op = parts[0].lower() if parts else ""
        value = parts[1] if len(parts) > 1 else ""
        case = self.cases.get(key)
        if op == "结束":
            self.cases.pop(key, None)
            return "已清除插件内的当前记录。聊天平台的消息请自行管理。"
        if op in ("解决了", "还没好"):
            if not case:
                return "没有有效记录。发 /clinic 查看用法。"
            self.cases.pop(key)
            if op == "解决了":
                return (
                    "已按你的反馈结案 · "
                    + case.summary()
                    + "\n若问题复发，请记录当时操作。"
                )
            return (
                "待人工复核 · "
                + case.summary()
                + "\n请自己补上出错前的操作、复现频率和试过的办法，再私下转给协助者。未自动转发，本轮已结束。"
            )
        if op in ("日志", "线索"):
            if not value:
                return "用本地离线页提取，或发送一条脱敏错误码，例如 /clinic 日志 0x80070005。"
            if op == "线索":
                tokens = value.split()
                if tokens == ["unknown"]:
                    ids = ()
                elif not 1 <= len(tokens) <= 3 or not all(k in SIGNALS for k in tokens):
                    return "无法识别该摘要。请用离线页重新生成指令。"
                else:
                    ids = tuple(k for k in SIGNALS if k in tokens)
            else:
                ids = classify(value)
            reply = advice(ids) + "\n" + FOLLOW
            case = case or Case(now)
            case.signals = ids
        elif op in ("c盘", "复查"):
            try:
                total, free, hints = parse_disk(value.split(), review=op == "复查")
            except ValueError:
                return USAGE
            if op == "复查":
                if not case or case.before is None:
                    return "初诊不存在、已过期或服务已重启。请先发送同一台电脑的原始 /clinic C盘 总容量 可用容量。"
                if case.total != total:
                    return "两次总容量不一致，已暂停对比。请核实设备和单位。换电脑请先发 /clinic 结束。"
                case.after = free
                reply = (
                    comparison(case.before, free)
                    + "\n"
                    + RULES["review"]
                    + "\n"
                    + FOLLOW
                )
            else:
                case = case or Case(now)
                if case.before is not None and (case.total, case.before) != (
                    total,
                    free,
                ):
                    return "已有初诊，已保留原基线。请用 /clinic 复查 总容量 可用容量，换电脑请先发 /clinic 结束。"
                case.total, case.before = total, free
                reply = disk_advice(total, free, hints)
                if "restart" in case.signals:
                    reply = (
                        "有异常重启线索，先保留转储、备份并人工复核，暂缓清理。\n"
                        + reply.splitlines()[0]
                    )
        else:
            return MENU
        self.cases[key] = case
        if len(self.cases) > MAX_CASES:
            self.cases.popitem(last=False)
        return reply
