import copy
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from zipfile import ZipFile

from .build import CONTENTS, PLUGIN, build_page, build_plugin
from .engine import (
    GROUP,
    MAX_CASES,
    MENU,
    TTL,
    UNKNOWN,
    USAGE,
    Clinic,
    classify,
    parse_disk,
)
from .offline import local_review, read, snapshot_command

GUEST = ("sample", "bot", "guest")
SAMPLES = Path(__file__).resolve().parents[1] / "samples"


class ClinicTests(unittest.TestCase):
    def setUp(self):
        self.now = 0
        self.clinic = Clinic(lambda: self.now)

    def send(self, body, key=GUEST, private=True):
        return self.clinic.handle(body, key, private=private)

    def test_command_menu_and_groups(self):
        self.assertEqual(self.send(""), MENU)
        self.assertEqual(self.send("日志 0x80070070", private=False), GROUP)
        self.assertEqual(self.send("C盘 100 4", private=False), GROUP)
        self.assertFalse(self.clinic.cases)
        self.assertIn("身份", self.send("C盘 100 4", key=("platform", "", "u")))

    def test_only_fixed_signals(self):
        for case, expected in [
            ("0x80070070", "space"),
            ("no space left on device", "space"),
            ("错误码0x80070070请重试", "space"),
            ("0x80070005", "denied"),
            ("0x80070020", "busy"),
            ("ENOENT", "missing"),
            ("请求超时", "timeout"),
            ("WinHTTP error 12007", "dns"),
            ("Kernel-Power 41", "restart"),
            ("BUGCHECKCODE 123", "restart"),
            ("WinHTTP 12002", "timeout"),
            ("0x88890010", "audio-service"),
            ("未安装音频输出设备", "audio-endpoint"),
            ("USB 控制器资源不足", "usb-resource"),
            ("设备描述符请求失败", "usb-enum"),
            ("窗口局部黑屏", "display-shader-cursor"),
            ("鼠标移到副屏直接消失", "display-shader-cursor"),
        ]:
            with self.subTest(case=case):
                self.assertEqual(classify(case), (expected,))
        for value in ("41", "12007", "0x800700701", "not_ENOSPC", "some other error"):
            self.assertEqual(classify(value), ())
        self.assertIn(UNKNOWN, self.send("线索 unknown"))
        self.assertIn("无法识别", self.send("线索 foo"))

    def test_sensitive_input_never_echoed(self):
        marker = "UNIQUE_PRIVATE_MARKER"
        for prefix in (
            "日志 Bearer ",
            "日志 cookie=",
            "日志 C:\\Users\\",
            "日志 " + "a" * 2500,
        ):
            message = self.send(prefix + marker)
            self.assertIn("跳过", message)
            self.assertNotIn(marker, message)
            self.assertFalse(self.clinic.cases)
        self.assertNotIn(marker, self.send("日志 " + marker + " ENOSPC"))
        self.assertNotIn(marker, repr(self.clinic.cases))
        self.assertNotIn(marker, self.send("还没好"))

    def test_restart_has_priority(self):
        for cmd in ("日志 ENOSPC BSOD", "线索 space restart"):
            self.assertIn("异常重启", self.send(cmd))
            reply = self.send("C盘 200 3.5")
            self.assertIn("暂缓清理", reply)
            self.assertNotIn("清理建议", reply)

    def test_before_after_handoff(self):
        self.send("日志 ENOSPC")
        self.assertIn("10%", self.send("C盘 200 3.5"))
        self.assertIn("原基线", self.send("C盘 200 6"))
        self.assertIn("不一致", self.send("复查 400 15"))
        self.assertIn("+11.50 GB", self.send("复查 200 15"))
        self.assertIn("-2.00 GB", self.send("复查 200 1.50"))
        note = self.send("还没好")
        self.assertIn("空间不足", note)
        self.assertIn("-2.00 GB", note)
        self.assertIn("未自动转发", note)
        self.assertFalse(self.clinic.cases)
        self.assertIn("不存在", self.send("复查 200 10"))

    def test_solved_or_cancelled(self):
        self.send("日志 ENOENT")
        self.assertIn("结案", self.send("解决了"))
        self.assertFalse(self.clinic.cases)
        self.send("C盘 200 0")
        self.send("结束")
        self.assertFalse(self.clinic.cases)
        self.assertIn("没有有效", self.send("解决了"))

    def test_malformed_disk_commands(self):
        for body in (
            "C盘 -2 1",
            "C盘 10 11",
            "复查 0 0",
            "C盘 10 NaN",
            "C盘 inf 3",
            "C盘 1 0.001",
            "c盘 1e3 10",
            "C盘 10 1 apps=11",
            "复查 200 5 apps=1",
            "C盘 10 5 apps=1 apps=2",
            "C盘 10 1 private=1",
            "C盘 10 1 apps=1 a b c",
        ):
            self.assertEqual(self.send(body), USAGE)
        self.assertFalse(self.clinic.cases)
        self.assertIn("0.00", self.send("c盘 200 0"))

    def test_isolated_by_sender_and_adapter(self):
        self.send("C盘 200 0")
        for key in (
            ("sample", "bot", "another"),
            ("sample", "bot2", "guest"),
            ("other", "bot", "guest"),
        ):
            self.assertIn("不存在", self.send("复查 200 10", key))
        self.assertEqual(self.send("结束", private=False), GROUP)
        self.assertIn("+10.00", self.send("复查 200 10"))

    def test_expiry_and_bounds(self):
        self.send("C盘 100 2")
        self.now += TTL - 1
        self.assertIn("+2.00 GB", self.send("复查 100 4"))
        self.now += 1
        self.assertIn("不存在", self.send("复查 100 4"))
        for index in range(MAX_CASES + 1):
            self.send("日志 BSOD", key=("app", "bot", str(index)))
        self.assertEqual(len(self.clinic.cases), MAX_CASES)
        self.assertNotIn(("app", "bot", "0"), self.clinic.cases)


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        self.before = read(SAMPLES / "sample_before.json")
        self.after = read(SAMPLES / "sample_after.json")

    def test_real_fixture(self):
        first = snapshot_command(self.before)
        total, free, hints = parse_disk(first.split()[2:], review=False)
        self.assertEqual((total, free), (200, Decimal("38.32")))
        self.assertEqual(hints["shader"], Decimal("12.65"))
        notes = "\n".join(local_review(self.before, self.after))
        self.assertIn("+68.52", notes)
        self.assertIn("迁移", notes)
        self.assertIn("缺失", notes)
        output = first + notes
        for private in (
            self.before["meta"]["computer"],
            self.before["meta"]["user"],
            "\\",
        ):
            self.assertNotIn(private, output)
        bot = Clinic()
        replies = [
            bot.handle(cmd.split(" ", 1)[1], GUEST, private=True)
            for cmd in (first, snapshot_command(self.after, True))
        ]
        self.assertIn("不代表可释放量", replies[0])
        self.assertIn("+68.52", replies[1])

    def test_reject_incomparable(self):
        with self.assertRaises(ValueError):
            local_review(self.after, self.before)
        for field in ("meta", "capacity", "collected", "type", "duplicate", "free"):
            changed = copy.deepcopy(self.after)
            c = next(d for d in changed["drives"] if d["drive"] == "C:")
            if field == "meta":
                changed["meta"]["computer"] += "-other"
            if field == "capacity":
                c["total_gb"] += 1
                c["used_gb"] += 1
            if field == "collected":
                changed["collected_at"] = self.before["collected_at"]
            if field == "type":
                changed["type"] = "other"
            if field == "duplicate":
                changed["drives"].append(c)
            if field == "free":
                c["free_gb"] = -1
            with self.subTest(field=field), self.assertRaises(ValueError):
                local_review(self.before, changed)

    def test_package_allowlist(self):
        with tempfile.TemporaryDirectory() as td:
            folder = Path(td)
            first = build_plugin(folder).read_bytes()
            self.assertEqual(first, build_plugin(folder).read_bytes())
            with ZipFile(build_plugin(folder)) as z:
                self.assertIsNone(z.testzip())
                self.assertEqual(
                    z.namelist(), [PLUGIN + "/" + name for name in CONTENTS]
                )
                self.assertNotIn(
                    "cyberbox.", z.read(PLUGIN + "/engine.py").decode("utf8")
                )
            html = build_page(folder).read_text(encoding="utf8")
            self.assertIn("connect-src 'none'", html)
            self.assertNotIn("CLINIC_DATA", html)
            self.assertNotIn("CLINIC_SCRIPT", html)
            self.assertNotIn(self.before["meta"]["computer"], html)


if __name__ == "__main__":
    unittest.main()
