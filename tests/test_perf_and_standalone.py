from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

from cyberbox.audio_usb import analyze_audio_usb_snapshot, render_audio_usb_report
from cyberbox.perf import analyze_perf_snapshot, render_perf_report, sanitize_proxy_display
from cyberbox.standalone import FORBIDDEN_PERSONAL_PATTERN, REPO_ROOT, pack_standalone


def _base_perf_snapshot() -> dict:
    return {
        "schema_version": "1.0",
        "type": "perf",
        "collected_at": "2026-12-31T10:30:00+08:00",
        "meta": {
            "computer": "DEMO-PC",
            "user": "Player",
            "is_admin": True,
            "is_elevated": True,
            "elapsed_sec": 3.2,
        },
        "system": {
            "os_caption": "Microsoft Windows 11 Pro",
            "os_version": "10.0.26100",
            "os_build": "26100",
            "ram_total_gb": 32.0,
            "ram_free_gb": 21.5,
            "commit_used_gb": 12.4,
            "commit_limit_gb": 36.8,
            "commit_pct": 33.7,
            "nonpaged_pool_mb": 420.0,
            "ram_sticks": [
                {"locator": "DIMM_A2", "capacity_gb": 16.0, "speed_mhz": 6000, "configured_mhz": 6000},
                {"locator": "DIMM_B2", "capacity_gb": 16.0, "speed_mhz": 6000, "configured_mhz": 6000},
            ],
            "uptime_hours": 12.4,
        },
        "power_cpu": {
            "scheme_guid": "381b4222-f694-41f0-9685-ff5bb260df2e",
            "scheme_name": "平衡",
            "overlay_ac_guid": "00000000-0000-0000-0000-000000000000",
            "ac_online": True,
            "max_cpu_pct_ac": 100,
            "max_cpu_pct_dc": 100,
            "min_cpu_pct_ac": 5,
            "min_cpu_pct_dc": 5,
            "boost_mode_ac": 2,
            "core_park_min_ac": 100,
            "pcie_aspm_ac": 0,
            "cpu_name": "Intel Core i7-13700K",
            "cpu_cores": 16,
            "cpu_threads": 24,
            "base_clock_mhz": 3400,
            "current_clock_mhz": 5100,
        },
        "storage_io": {
            "physical_disks": [
                {
                    "disk_number": "0",
                    "friendly_name": "NVMe SSD 1TB",
                    "media_type": "SSD",
                    "bus_type": "NVMe",
                    "health": "Healthy",
                    "status": "OK",
                    "size_gb": 931.5,
                    "temperature_c": 44,
                    "wear_pct": 2,
                    "read_errors": 0,
                    "write_errors": 0,
                    "read_lat_max_ms": 25,
                    "write_lat_max_ms": 30,
                    "flush_lat_max_ms": 15,
                },
                {
                    "disk_number": "1",
                    "friendly_name": "Archive HDD 2TB",
                    "media_type": "HDD",
                    "bus_type": "SATA",
                    "health": "Healthy",
                    "status": "OK",
                    "size_gb": 1863.0,
                },
            ],
            "logical_drives": [
                {
                    "drive": "C:",
                    "label": "System",
                    "fs": "NTFS",
                    "total_gb": 500.0,
                    "used_gb": 220.0,
                    "free_gb": 280.0,
                    "used_pct": 44.0,
                    "disk_number": "0",
                    "media_type": "SSD",
                    "bus_type": "NVMe",
                    "physical_name": "NVMe SSD 1TB",
                },
                {
                    "drive": "E:",
                    "label": "Archive",
                    "fs": "NTFS",
                    "total_gb": 1863.0,
                    "used_gb": 600.0,
                    "free_gb": 1263.0,
                    "used_pct": 32.2,
                    "disk_number": "1",
                    "media_type": "HDD",
                    "bus_type": "SATA",
                    "physical_name": "Archive HDD 2TB",
                },
            ],
            "pagefiles": [
                {
                    "name": "C:\\pagefile.sys",
                    "drive": "C:",
                    "media_type": "SSD",
                    "allocated_mb": 4915,
                    "current_mb": 128,
                    "peak_mb": 512,
                }
            ],
            "temp_path": "C:\\Users\\Player\\AppData\\Local\\Temp\\",
            "temp_drive": "C:",
            "temp_media_type": "SSD",
            "trim_query_raw": "NTFS DisableDeleteNotify = 0",
            "wsearch_status": "Running",
            "wsearch_start": "Automatic",
        },
        "display_gpu": {
            "screens": [
                {
                    "device_name": "\\\\.\\DISPLAY1",
                    "adapter_name": "NVIDIA GeForce RTX 4070",
                    "width": 2560,
                    "height": 1440,
                    "current_hz": 165,
                    "max_hz_at_current_res": 165,
                    "max_hz_overall": 165,
                }
            ],
            "gpus": [
                {
                    "name": "NVIDIA GeForce RTX 4070",
                    "driver_ver": "32.0.16.2147",
                    "driver_date": "2026-11-28",
                    "status": "OK",
                    "error_code": 0,
                    "current_hz": 165,
                    "max_hz": 165,
                }
            ],
            "hags_hw_sch_mode": 2,
            "mpo_overlay_test_mode": None,
            "gamedvr_enabled": 0,
            "app_capture_enabled": 0,
            "bg_recording_enabled": 0,
            "auto_game_mode": 1,
        },
        "security_bg": {
            "hypervisor_present": True,
            "vbs_status": 2,
            "hvci_running": True,
            "security_services_running": [2],
            "antivirus_products": [
                {"name": "Windows Defender", "product_state": 397568, "active": True}
            ],
            "total_process_count": 185,
            "top_cpu_procs": [
                {"name": "explorer", "pid": 1200, "cpu_s": 42.1, "ram_mb": 190.0, "handles": 1800}
            ],
            "top_handle_procs": [],
            "flagged_background_suites": [],
        },
        "events_network": {
            "stutter_event_groups_14d": [],
            "events_query_ok": True,
            "events_truncated": False,
            "events_oldest": "",
            "wininet_proxy_enabled": False,
            "wininet_proxy_server": "",
            "wininet_local_listening": None,
            "env_proxy": "",
            "env_proxy_local_listening": None,
        },
    }


class PerfAndStandaloneTests(unittest.TestCase):
    def test_healthy_snapshot_rules_out_ram_and_has_no_false_positives(self) -> None:
        snap = _base_perf_snapshot()
        res = analyze_perf_snapshot(snap)
        self.assertEqual(res["findings"], [])
        self.assertTrue(any("非内存容量不足" in r and "总提交内存" in r for r in res["ruled_out"]))
        md = render_perf_report(snap, res)
        self.assertIn("未检出明显的高危静态设置错误", md)
        self.assertIn("165 Hz", md)

    def test_detects_common_stutter_misconfigurations(self) -> None:
        snap = _base_perf_snapshot()
        snap["power_cpu"]["max_cpu_pct_ac"] = 99
        snap["power_cpu"]["overlay_ac_guid"] = "961cc777-2547-4f9d-8174-7d86181b8a7a"
        snap["storage_io"]["pagefiles"] = [
            {"name": "E:\\pagefile.sys", "drive": "E:", "media_type": "HDD", "allocated_mb": 16384, "current_mb": 2048, "peak_mb": 4096}
        ]
        snap["display_gpu"]["screens"][0]["current_hz"] = 60
        snap["security_bg"]["antivirus_products"].append(
            {"name": "ThirdParty Guard", "product_state": 266240, "active": True}
        )
        snap["events_network"]["wininet_proxy_enabled"] = True
        snap["events_network"]["wininet_proxy_server"] = "http://" + "user1:supersecret" + "@127.0.0.1:7890?tok=abc"
        snap["events_network"]["wininet_local_listening"] = False
        snap["events_network"]["stutter_event_groups_14d"] = [
            {"provider": "stornvme", "id": 129, "level": 3, "count": 4, "latest": "2026-12-31 09:00:00", "sample_msg": "Reset to device"}
        ]

        res = analyze_perf_snapshot(snap)
        ids = {f["id"] for f in res["findings"]}
        self.assertIn("cpu-max-throttled", ids)
        self.assertIn("power-overlay-efficiency", ids)
        self.assertIn("pagefile-on-hdd", ids)
        self.assertIn("low-refresh-\\\\.\\DISPLAY1", ids)
        self.assertIn("dual-active-antivirus", ids)
        self.assertIn("dead-wininet-proxy", ids)
        self.assertIn("event-disk-io-reset", ids)

        md = render_perf_report(snap, res)
        self.assertIn("[高嫌疑]", md)
        self.assertIn("99%", md)
        self.assertIn("E:\\pagefile.sys", md)
        # Ensure proxy credentials and query string are redacted
        self.assertNotIn("supersecret", md)
        self.assertNotIn("tok=abc", md)
        self.assertIn("http://***@127.0.0.1:7890", md)

    def test_unknown_power_commit_charge_and_event_truncation_honesty(self) -> None:
        raw_socks = "socks5://" + "bob:pw123" + "@127.0.0.1:1080?x=1"
        self.assertEqual(sanitize_proxy_display(raw_socks), "socks5://***@127.0.0.1:1080")
        snap = _base_perf_snapshot()
        snap["power_cpu"]["max_cpu_pct_ac"] = -1  # Unknown / unreadable
        snap["system"]["commit_used_gb"] = 35.0
        snap["system"]["commit_limit_gb"] = 36.8
        snap["system"]["commit_pct"] = 95.1
        snap["system"]["ram_sticks"][0]["configured_mhz"] = 4800
        snap["events_network"]["events_truncated"] = True
        snap["events_network"]["events_oldest"] = "2026-12-31 08:00:00"

        res = analyze_perf_snapshot(snap)
        ids = {f["id"] for f in res["findings"]}
        self.assertIn("commit-charge-pressure", ids)
        # Must NOT claim 100% CPU max state in ruled_out when max_cpu_pct_ac is -1
        self.assertFalse(any("最大处理器状态: 100%" in r for r in res["ruled_out"]))
        self.assertTrue(any("PROCTHROTTLEMAX" in n and "未知" in n for n in res["notes"]))
        # Must NOT claim full 14-day disk-reset absence when truncated
        self.assertFalse(any("近 14 天有效系统日志范围内未见磁盘超时重置" in r for r in res["ruled_out"]))
        self.assertTrue(any("未满 14 天" in n for n in res["notes"]))
        self.assertTrue(any("4800 MT/s < 模块标称 6000 MT/s" in n for n in res["notes"]))

    def test_audio_usb_analyzer_and_rules_guardrails(self) -> None:
        audio_snap = {
            "schema_version": "1.0",
            "type": "audio_usb",
            "collected_at": "2026-12-31T12:00:00+08:00",
            "meta": {"computer": "DEMO-PC", "user": "Player", "session_id": 1, "interactive": True, "elapsed_sec": 0.8},
            "system": {"os_caption": "Microsoft Windows 11 Pro", "os_build": "26100", "uptime_hours": 8.0},
            "services": {"audiosrv_status": "Running", "endpoint_builder_status": "Running", "audiodg_handles": 6200},
            "render_endpoints": [
                {"endpoint_name": "OLED Monitor", "adapter_name": "NVIDIA High Definition Audio", "transport": "display_dp_hdmi", "sysfx_disabled": None},
                {"endpoint_name": "Headset", "adapter_name": "USB Wireless Headset", "transport": "usb_or_wireless_dongle", "sysfx_disabled": True},
            ],
            "capture_endpoints": [],
            "pnp_usb_nodes": [
                {"class": "USB", "friendly_name": "通用 USB 集线器", "status": "OK", "instance_id": "USB\\VID_1A40&PID_0101\\1", "parent_id": "USB\\ROOT_HUB30\\0", "children_count": 0, "problem_code": 0, "retry_count": 0},
                {"class": "MEDIA", "friendly_name": "Broken Virtual Audio", "status": "Error", "instance_id": "ROOT\\MEDIA\\0001", "parent_id": "", "children_count": 0, "problem_code": 28, "retry_count": 2},
            ],
            "events": {"audio_operational_48h_sample_count": 12, "usb_audio_warnings_48h": []},
        }
        res = analyze_audio_usb_snapshot(audio_snap)
        f_ids = {f["id"] for f in res["findings"]}
        self.assertIn("pnp-device-problem-28", f_ids)
        self.assertIn("usb-enumeration-retries", f_ids)
        notes_joined = "\n".join(res["notes"])
        self.assertIn("3.5mm", notes_joined)
        self.assertIn("纯充电口", notes_joined)
        self.assertIn("audiodg.exe", notes_joined)
        md = render_audio_usb_report(audio_snap, res)
        self.assertIn("音频链路与 USB 外设拓扑脉案", md)

        rules_data = json.loads((REPO_ROOT / "rules" / "default_rules.json").read_text(encoding="utf-8"))
        by_id = {r["id"]: r for r in rules_data["rules"]}
        self.assertEqual(by_id["crash-dumps"]["tier"], 3)
        self.assertIn("Win+Ctrl+Shift+B", by_id["nvidia-dxcache"]["action"])
        for expected_id in ("uv-cache", "playwright-browsers", "huggingface-hub", "desktop-review", "downloads-review"):
            self.assertIn(expected_id, by_id)

    def test_dxcache_orphaned_nvph_and_mixed_multimon_remote_cursor_hook(self) -> None:
        # 1. Healthy DXCache with >1MB shader slabs must NOT false-positive
        healthy = _base_perf_snapshot()
        healthy["display_gpu"]["nvidia_dxcache"] = {
            "exists": True,
            "total_files": 143,
            "nvph_count": 143,
            "bin_toc_count": 0,
            "large_slab_count": 9,
            "total_mb": 1144.08,
            "dir_modified_after_boot": True,
            "dir_newer_than_files": False,
        }
        res_ok = analyze_perf_snapshot(healthy)
        self.assertEqual(res_ok["findings"], [])

        # 2. Online-deleted DXCache leaving only locked small .nvph headers + mixed dual screen + GameViewer hook
        broken = _base_perf_snapshot()
        broken["display_gpu"]["screens"] = [
            {
                "device_name": "\\\\.\\DISPLAY1",
                "adapter_name": "NVIDIA GeForce RTX",
                "pos_x": 0,
                "pos_y": 0,
                "width": 2560,
                "height": 1440,
                "scale_pct": 100,
                "current_hz": 144,
                "max_hz_at_current_res": 144,
                "max_hz_overall": 144,
            },
            {
                "device_name": "\\\\.\\DISPLAY2",
                "adapter_name": "NVIDIA GeForce RTX",
                "pos_x": 2560,
                "pos_y": 0,
                "width": 2560,
                "height": 1440,
                "scale_pct": 125,
                "current_hz": 59,
                "max_hz_at_current_res": 60,
                "max_hz_overall": 60,
            },
        ]
        broken["display_gpu"]["nvidia_dxcache"] = {
            "exists": True,
            "total_files": 36,
            "nvph_count": 36,
            "bin_toc_count": 0,
            "large_slab_count": 0,
            "total_mb": 2.25,
            "dir_modified_after_boot": True,
            "dir_newer_than_files": True,
        }
        broken["security_bg"]["flagged_background_suites"] = [
            {"name": "GameViewer", "count": 2, "ram_mb": 145.0, "cpu_s": 18.4}
        ]

        res_bad = analyze_perf_snapshot(broken)
        bad_ids = {f["id"] for f in res_bad["findings"]}
        self.assertIn("dxcache-orphaned-after-online-clean", bad_ids)
        self.assertIn("mixed-multimon-remote-cursor-hook", bad_ids)
        md = render_perf_report(broken, res_bad)
        self.assertIn("Win + Ctrl + Shift + B", md)
        self.assertIn("125%", md)

    def test_standalone_pack_is_sanitized_and_supports_remote_kit_bootstrap(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            zip_out = tmp_path / "standalone.zip"
            built = pack_standalone(out_path=zip_out, copy_to_desktop=False)
            self.assertTrue(built.exists())

            with zipfile.ZipFile(built, "r") as zf:
                names = set(zf.namelist())
                self.assertIn("cyber-pulse-local/AGENTS.md", names)
                self.assertIn("cyber-pulse-local/CLAUDE.md", names)
                self.assertIn("cyber-pulse-local/README.md", names)
                self.assertIn("cyber-pulse-local/LICENSE", names)
                self.assertIn("cyber-pulse-local/docs/REMOTE-CLINIC-GUIDE.md", names)
                self.assertIn("cyber-pulse-local/payloads/audio_usb_audit.ps1", names)
                self.assertIn("cyber-pulse-local/cyberbox/audio_usb.py", names)
                self.assertIn("cyber-pulse-local/templates/patient-kit-template/enable-ssh.ps1", names)
                self.assertIn("cyber-pulse-local/templates/patient-kit-template/patient-easytier.example.toml", names)
                self.assertIn("cyber-pulse-local/cyberbox/patient_kit.py", names)
                self.assertIn("cyber-pulse-local/cyberbox/config_friends.py", names)
                self.assertIn("cyber-pulse-local/cyberbox/probe.py", names)
                # Ensure author's host override and personal kit are NEVER included
                self.assertNotIn("cyber-pulse-local/.cyberbox-host.json", names)
                self.assertNotIn("cyber-pulse-local/kit/enable-ssh.ps1", names)
                for n in names:
                    self.assertIsNone(FORBIDDEN_PERSONAL_PATTERN.search(n))
                zf.extractall(tmp_path / "unz")

            unz_root = tmp_path / "unz" / "cyber-pulse-local"

            # 1. Verify offline perf analyze works inside extracted standalone package
            sample_perf = tmp_path / "perf.json"
            sample_perf.write_text(json.dumps(_base_perf_snapshot()), encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, "-B", "-X", "utf8", "cyberbox.py", "analyze", str(sample_perf), "--out-dir", str(tmp_path / "out")],
                cwd=unz_root,
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=20,
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr or proc.stdout)
            self.assertTrue((tmp_path / "out" / "perf-report.md").exists())

            # 2. Verify friend's Agent CLI can render a patient-support-kit.zip from clean templates!
            mock_pub = tmp_path / "doctor_ed25519.pub"
            mock_pub.write_text(
                "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIMockKeyForUnitTestingOnly1234567890abcdef my-clinic-doc\n",
                encoding="utf-8",
            )
            rendered_zip = tmp_path / "rendered_patient_kit.zip"
            proc_kit = subprocess.run(
                [
                    sys.executable,
                    "-B",
                    "-X",
                    "utf8",
                    "cyberbox.py",
                    "render-patient-kit",
                    "--pubkey-file",
                    str(mock_pub),
                    "--subnet",
                    "10.199.199.0/24",
                    "--allow-no-openssh-zip",
                    "--out",
                    str(rendered_zip),
                ],
                cwd=unz_root,
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=30,
            )
            self.assertEqual(proc_kit.returncode, 0, msg=proc_kit.stderr or proc_kit.stdout)
            self.assertTrue(rendered_zip.exists())

            with zipfile.ZipFile(rendered_zip, "r") as kzf:
                en_bytes = kzf.read("support-kit/enable-ssh.ps1")
                self.assertTrue(en_bytes.startswith(b"\xef\xbb\xbf"), "Rendered enable-ssh.ps1 must have UTF-8 BOM")
                en_txt = en_bytes.decode("utf-8-sig")
                self.assertIn("10.199.199.0/24", en_txt)
                self.assertIn("10.199.199.*", en_txt)
                self.assertIn("my-clinic-doc", en_txt)
                self.assertNotIn("{{", en_txt)
                mf = json.loads(kzf.read("support-kit/manifest.json").decode("utf-8"))
                self.assertEqual(mf["subnet"], "10.199.199.0/24")
                self.assertEqual(mf["key_tag"], "my-clinic-doc")


if __name__ == "__main__":
    unittest.main()
