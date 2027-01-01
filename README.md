<h1 align="center">
  <img src="docs/cyber-pulse.svg" alt="" width="420"><br>
  赛博老中医
</h1>

<p align="center">
  <strong>cyber-pulse</strong> · Windows 只读体检工具<br>
  查游戏掉帧、C 盘占用和音频故障
</p>

<p align="center">
  <a href="https://github.com/leahana/cyber-pulse/releases/latest"><img alt="最新版本" src="https://img.shields.io/github/v/release/leahana/cyber-pulse?color=096952"></a>
  <a href="https://github.com/leahana/cyber-pulse/actions/workflows/ci.yml"><img alt="持续集成" src="https://github.com/leahana/cyber-pulse/actions/workflows/ci.yml/badge.svg"></a>
  <a href="LICENSE"><img alt="MIT 许可证" src="https://img.shields.io/badge/License-MIT-096952.svg"></a>
</p>

<p align="center">
  <a href="https://github.com/leahana/cyber-pulse/releases/latest"><strong>下载最新版</strong></a> ·
  <a href="#按症状排查">按症状排查</a> ·
  <a href="#帮朋友把脉">帮朋友把脉</a>
</p>

## 快速开始

**离线查报错**　[下载分诊页][offline]，双击后输入错误码或选择日志。无需 Python，文件留在本机。

**给电脑体检**　需要 Windows 10 / 11 和 Python 3.11+，无需安装第三方包。

- **双击运行**　[下载本机体检包][release]（`cyber-pulse-local-*.zip`），解压后双击 `run-local-checkup.bat`。
- **命令行运行**　在解压目录或仓库根目录打开 PowerShell，执行以下命令。

```powershell
python -X utf8 cyberbox.py local
```

默认运行性能检查（`perf`）和系统快检（`quick`）。打开 `reports/local/` 下的 `*-perf-report.md`，查看异常和已排除项。未采集到的项目按未知处理。

> **默认只读**，不会自动清理文件或更改设置。报告可能包含私人路径，请勿公开原始快照或转储文件。[安全说明](SECURITY.md)

## 按症状排查

点击症状查看医案。要单独检查一项，把参数加在 `python -X utf8 cyberbox.py local` 后面。

| 症状与医案 | 参数与检查重点 |
| :--- | :--- |
| [A · 游戏掉帧、窗口卡顿][case-a] | `perf` 核对刷新率、电源设置和提交内存上限 |
| [B · C 盘快满了][case-b] | `scan` 找到大目录，核对受保护目录和在用驱动 |
| [C · 反复蓝屏][case-c] | `quick` 查系统事件，再结合崩溃转储排查 |
| [D · 开代理后语音插件失声][case-d] | `audio` 查播放设备，再看插件缓存和代理规则 |
| [E · 显示器或音响没声音][case-e] | `audio --meter` 测播放峰值，再核对接线和静音开关 |
| [F · 耳机断连、扩展坞失灵][case-f] | `audio` 查 USB 连接层级、扩展坞端口和设备错误 |
| [G · 桌面文件太多，不敢搬][case-g] | `quick` 看各盘余量，搬动前核对快捷方式和插件路径 |
| [H · 清缓存后黑屏或丢光标][case-h] | `perf` 查 DXCache 残留索引、双屏缩放和远控进程 |

<details>
<summary><strong>听不到声音？边播放边检测</strong></summary>

让音乐或视频持续播放，再运行以下命令。`--meter` 会采样约 2.5 秒的播放峰值。

```powershell
python -X utf8 cyberbox.py local audio --meter
```

如果目标设备有播放峰值，却听不到声音，先确认音响线插在主机还是显示器上，再检查对应设备的音量和静音开关。

</details>

<details>
<summary><strong>C 盘空间告急？先扫描，再对比两次快照</strong></summary>

```powershell
python -X utf8 cyberbox.py local scan --skip-dism
```

`--skip-dism` 跳过耗时较长的 DISM 分析。扫描会生成 JSON 快照、详细报告、勾选确认卡和清理护栏卡。目录占用大并不代表可以安全删除。

用仓库里的[两份样例](samples/)试试 `diff`，无需扫描本机。

```powershell
python -X utf8 cyberbox.py diff samples/sample_before.json samples/sample_after.json
```

样例中，C 盘多出 **68.52 GB** 可用空间，D 盘同时多用了 **5.05 GB**，部分文件可能只是换了位置。实际复查时，依次换成同一台电脑整理前和整理后的 `*-cdrive.json` 路径，核对受保护目录和在用驱动有无异常变化。

</details>

## 帮朋友把脉

朋友说「一进游戏就卡」，先问一句「一直不流畅，还是偶尔定住几秒？」再决定从哪项检查开始。

**朋友没装 Python**，发给他[离线分诊页][offline]和[使用说明](clinic/README.md)。如果试过页面建议仍没解决，让他发回脱敏的「求助小结」。也可以通过 [AstrBot 私聊分诊](clinic/README.md#装入-astrbot)。

**朋友用的是 Codex、Claude Code 或 Antigravity**，让他在体检包目录打开智能体，发这段话。

> 请先读 `AGENTS.md`，再运行 `python -X utf8 cyberbox.py local`。请用实测数据说明发现了什么、排除了什么、下一步怎么验证。未经我逐项确认，不要改设置或清理文件。

### 远程协助

用 EasyTier 和临时 OpenSSH 帮朋友远程排查前，请读完 [四诊规范](AGENTS.md) 和 [远程协助手册](docs/REMOTE-CLINIC-GUIDE.md)。双方先确认范围，由电脑主人手动启动临时协助包。改设置或清理文件前，逐项说明风险和回滚方法，取得本人同意。

<details>
<summary><strong>已完成组网和授权？展开远程检查命令</strong></summary>

用已登记的朋友代号替换 `friend1`。先验证 SSH 连接，再按症状选择检查项目。

```powershell
python -X utf8 cyberbox.py probe friend1
```

```powershell
python -X utf8 cyberbox.py perf friend1
python -X utf8 cyberbox.py quick friend1
python -X utf8 cyberbox.py audio friend1
python -X utf8 cyberbox.py scan friend1 --skip-dism
```

</details>

**结束后，双方确认断开。** 朋友双击 `stop-support.bat`，你将 `friend1` 换成实际代号，运行下面的命令确认 SSH 服务不再响应。

```powershell
python -X utf8 cyberbox.py verify-exit friend1
```

## 开发与贡献

[贡献指南](CONTRIBUTING.md) · [路线图](ROADMAP.md) · [安全策略](SECURITY.md) · [MIT 许可证](LICENSE)

<details>
<summary><strong>源码导航与本地验证</strong></summary>

- [命令行入口](cyberbox.py) 和 [分析器](cyberbox/) 负责采集调度、报告生成与快照对比。
- [PowerShell 探针](payloads/) 和 [空间规则](rules/default_rules.json) 定义检查项与受保护目录。
- [离线分诊](clinic/) 包含单页生成器和 AstrBot 插件。[受助端模板](templates/patient-kit-template/) 用于打包临时远程协助工具。

在仓库根目录运行以下命令，检查 PowerShell 脚本，构建离线页和插件，再执行两组单元测试。

```powershell
python -B -X utf8 cyberbox.py kit check
python -B -X utf8 -m clinic.build
python -B -X utf8 -m unittest -v clinic.test_clinic
python -B -X utf8 -m unittest discover -s tests -v
```

最后，打包带离线页的本机体检包。默认在 `dist/` 和桌面各放一份，加 `--no-desktop` 可跳过桌面副本。

```powershell
python -X utf8 cyberbox.py pack-local
```

</details>

<details>
<summary><strong>相关开源工具</strong></summary>

- [disk-butler](https://github.com/YGTQ3/disk-butler) 可视化浏览 NTFS 磁盘占用。
- [PulseDiagnostics](https://github.com/Regncreative/PulseDiagnostics) 浏览 Windows 事件日志。
- [EasyTier](https://github.com/EasyTier/EasyTier) 用于虚拟组网，[RustDesk](https://github.com/rustdesk/rustdesk) 提供图形化远程桌面。

</details>

[release]: https://github.com/leahana/cyber-pulse/releases/latest
[offline]: https://github.com/leahana/cyber-pulse/releases/latest/download/cyberclinic.html
[case-a]: docs/REMOTE-CLINIC-GUIDE.md#剧本-a高配电脑日常卡顿--内存够用但总觉得哪里设置不对
[case-b]: docs/REMOTE-CLINIC-GUIDE.md#剧本-b游戏-pc-c-盘告急与并发清理监护
[case-c]: docs/REMOTE-CLINIC-GUIDE.md#剧本-c反复蓝屏bsodminidump-快速定性
[case-d]: docs/REMOTE-CLINIC-GUIDE.md#剧本-d游戏插件--在线-tts-无声与-clash--mihomo-按需分流
[case-e]: docs/REMOTE-CLINIC-GUIDE.md#剧本-e显示器--外接音响突然无声的全链路只读定界
[case-f]: docs/REMOTE-CLINIC-GUIDE.md#剧本-f24ghz-无线游戏耳机断连爆音与-usb-拓展台不识别
[case-g]: docs/REMOTE-CLINIC-GUIDE.md#剧本-g40gb既乱又不敢动的桌面与用户目录无损瘦身
[case-h]: docs/REMOTE-CLINIC-GUIDE.md#剧本-h在线清理显卡着色器dxcache后窗口黑块--异构双屏副屏鼠标消失
