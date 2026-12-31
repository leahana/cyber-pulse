# 🩺 赛博老中医 · cyber-pulse

[![CI](https://github.com/leahana/cyber-pulse/actions/workflows/ci.yml/badge.svg)](https://github.com/leahana/cyber-pulse/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/leahana/cyber-pulse?color=096952)](https://github.com/leahana/cyber-pulse/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-096952.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B%20(Zero%20Deps)-3776AB.svg)](cyberbox.py)
[![Windows 10/11](https://img.shields.io/badge/Windows-10%20%2F%2011%20(PS%205.1%2B)-0078D6.svg)](payloads/)
[![Default Mode](https://img.shields.io/badge/Mode-100%25%20Read--Only%20Default-2ea44f.svg)](SECURITY.md)

> **朋友负责开黑，你负责拿手头最强的 AI 给他的电脑号脉。**

每个联机开黑小队里，几乎都有一个懂点电脑、愿意帮朋友折腾的人。

晚上九点，四个人已经在语音频道就位，最后一个人发来一张模糊的任务管理器截图：

> - *「我这电脑配置明明比你还高，怎么进游戏就掉帧、拖窗口还发涩？」*
> - *「C 盘又红了，桌面塞了四十多个 G，里面还有启动器和插件，我哪敢乱删？」*
> - *「刚才还好好的，更新完系统显示器音响怎么突然没声了？」*
> - *「无线耳机就在脸前还爆音断连，插到桌面拓展台上灯亮了，电脑却不认！」*
> - *「昨天莫名蓝屏两次；今天开了代理，游戏能上了，语音 TTS 插件又哑了……」*

以前，你只能靠微信来回发截图盲猜，或者开远程桌面抢他鼠标乱翻设置，生怕不小心删坏他的游戏存档。

现在，**`cyber-pulse`（赛博老中医）** 把你手头的高级 AI 智能体（**`Codex` / `Claude Code` / `Antigravity` / `agy-cli`**）变成一套**默认 100% 严格只读、讲实测证据、不抢键鼠、诊毕无痕撤场**的 Windows 望闻问切义诊箱。

朋友不需要买顶级大模型订阅，不需要懂什么是 COM 音频峰值、Single-TT USB 集线器、分页文件介质、Minidump 栈或 NTFS 目录联接。他只需要在修好后回到语音频道说一句——

**「有声了，也不卡了。来，开吧。」**

---

## 一、望 · 闻 · 问 · 切 四诊合参架构

我们不做“第 101 个黑盒一键清理/一键改注册表大师”，只做**双向实测举证（既抓真病灶，也拿数据排除冤案）**的听诊器：

```mermaid
flowchart LR
    Ask["【问】clinic 零联网单页 HTML\n& AstrBot 私聊脱敏分诊"] --> Route{"按场景选坐诊方式"}
    Route -->|"本机自诊 / 朋友带回快照"| Probe["【望 + 闻】只读载荷采集\nperf · quick · audio"]
    Route -->|"亲友隔空悬丝诊脉"| Remote["EasyTier 独立虚拟网\n+ 临时限定子网 OpenSSH"]
    Remote --> Probe
    Probe --> Report["双向举证脉案\n检出异常 + 已排除无辜项"]
    Report --> Cut["【切】scan 单遍 C 盘脉象\n+ 本人勾选确认"]
    Cut --> Guard["复诊 diff 禁区与驱动护栏\n+ verify-exit 双向剪线撤场"]
```

- **【望 · 观气色】`perf` 假性卡顿与设置错配审计**：高刷屏委屈在 `60Hz`、独显主机误插核显口、`PROCTHROTTLEMAX=99%` 锁死睿频、最佳能效滑块、`pagefile.sys` 落入机械硬盘、物理内存充足但**提交内存（Commit Charge）**逼近上限、双杀软实时互扫、残留**死代理端口**阻塞。
- **【闻 · 听异响】`quick` & `audio` 系统日志与外设拓扑听诊**：近 14 天 `disk 129/153` 掉盘重置、`Display 4101` 显卡驱动恢复、`WHEA` 总线告警；Windows Core Audio 实时播放峰值、活动音频端点与 USB 集线器父子拓扑、`ProblemCode` / 枚举重试计数。
- **【问 · 问主诉】[`clinic/`](clinic/README.md) 零外联离线分诊**：单文件 `cyberclinic.html`（`CSP connect-src 'none'`，无需 Python 与网络）提取脱敏线索，配合可选 AstrBot 私聊插件 `/clinic` 完成初诊与空间复查。
- **【切 · 悬丝脉】`scan` / `diff` 空间护栏与远程悬丝诊脉**：C# 单遍只读扫描跳过重解析点循环，严守系统/微信/本地模型/剪映草稿等 **16 类硬禁区**，清理前后 `diff` 监护在用驱动与禁区完整性；远程模式仅对虚拟子网临时开放 `Manual` 态 OpenSSH，诊毕双击卸载并用 `verify-exit` 校验 `SSH-2.0-` Banner 消失。

---

## 二、八大联机救火医案版图

> `A～F` 与 `H` 均已配备自动化只读采集载荷与确定性分析器；`E～H` 同时在 [`docs/REMOTE-CLINIC-GUIDE.md`](docs/REMOTE-CLINIC-GUIDE.md) 中沉淀了完整问诊与恢复剧本。

| 医案 | 朋友的原话 | 老中医实际核查的证据链 | 入口命令 / 剧本 |
|---|---|---|---|
| **A · 高配电脑假性卡顿** | 「配置比你还高，怎么进游戏就掉帧？」 | 电源滑块、`99%` 睿频锁、`60Hz` 刷新率错配、`pagefile` 落 HDD、提交内存上限、死代理端口、`disk 129/153` | `local perf` / [剧本 A](docs/REMOTE-CLINIC-GUIDE.md) |
| **B · C 盘爆红清理监护** | 「C 盘红了，哪些能删不伤存档？」 | 显卡/虚幻着色器（含清后必重启防失步）、启动器补丁、非在用旧版 `DriverStore`、16 项禁区保护、`before/after diff` 校验 | `local scan` + `diff` / [剧本 B](docs/REMOTE-CLINIC-GUIDE.md) |
| **C · 疑难蓝屏定性** | 「又蓝了，每次报错代码还不一样！」 | `BugCheck 1001` 与 `Minidump` 栈模块分布（固定第三方 `.sys` vs 跨存储/图形/内存随机炸指向内存 XMP 不稳） | `local quick` / [剧本 C](docs/REMOTE-CLINIC-GUIDE.md) |
| **D · 网游与代理打架** | 「开代理游戏能上，TTS 语音却哑了！」 | 先查插件本地音频缓存排除“假网络故障”，再按序配置 Clash 增量分流（Steam 下载与游戏进程直连，插件源前置代理） | `local audio` / [剧本 D](docs/REMOTE-CLINIC-GUIDE.md) |
| **E · 显示器/音响失声** | 「音量明明开着，音响怎么突然没声？」 | `audio --meter` 实时峰值区分“系统未播出 vs 下游硬件未响”、无内置喇叭显示器背面 3.5mm 外接音响问诊、OSD/DDC 静音 | `local audio --meter` / [剧本 E](docs/REMOTE-CLINIC-GUIDE.md) |
| **F · 无线耳机与拓展台** | 「耳机爆音断连，插拓展台亮灯却不认！」 | USB 父子拓扑、2.4GHz 鼠标/USB 3.0 射频隔离、Single-TT 集线器单声卡带宽上限、**拓展台纯供电口 vs 数据口**、C转A 翻转 180° | `local audio` / [剧本 F](docs/REMOTE-CLINIC-GUIDE.md) |
| **G · 桌面重资产瘦身** | 「桌面四十多个 G，有游戏插件不敢动！」 | 拆解桌面四重冲突角色、核查运行进程与插件硬编码 JSON、全盘水位热/温/冷三层无损校验搬迁、`mklink /J` 与 `00_临时中转` 防复胖 | `local quick` + `scan` / [剧本 G](docs/REMOTE-CLINIC-GUIDE.md) |
| **H · 窗口发黑与副屏无鼠标** | 「刚清完 C 盘，窗口变黑、鼠标移到副屏没了！」 | `DXCache` 在线清理后常驻进程锁死孤立 `.nvph` 索引与已删数据失步 + 异构刷新率/DPI 双屏 MPO 光标层失效 + 远控串流钩子驻留 | `local perf` / [剧本 H](docs/REMOTE-CLINIC-GUIDE.md) |

---

## 三、三级渐进上手指南（零第三方依赖）

环境要求：Windows 10 / 11，Python `3.11+`（仅用标准库，**无需 `pip install` 任何包**）。

### 模式 L1：纯小白零安装（单文件离线网页 + 可选机器人私聊）

```powershell
# 生成 dist/cyberclinic.html 与 dist/astrbot_plugin_cyberclinic.zip
python -X utf8 -m clinic.build
```
直接把生成的单文件 `dist/cyberclinic.html` 发给朋友双击用浏览器打开即可查报错码、对比前后 C 盘空间并生成脱敏求助小结（详见 [`clinic/README.md`](clinic/README.md)）。

### 模式 L2：本机直跑 / 导出纯净包给朋友的 Agent CLI

**1. 在本机直接体检（或配合本仓库 [`AGENTS.md`](AGENTS.md) 让你的 Agent CLI 自动解读）：**
```powershell
# 望+闻：卡顿与设置错配审计 + 系统快检（约 5~15 秒，输出至 reports/local/）
python -X utf8 cyberbox.py local

# 音频链路与 USB 外设拓扑只读诊断（--meter 附加 2.5 秒桌面播放峰值采样）
python -X utf8 cyberbox.py local audio --meter

# 切：单遍 C 盘只读扫描（输出 JSON + 详细报告 + 勾选确认卡 + 禁区护栏卡）
python -X utf8 cyberbox.py local scan --skip-dism

# 复诊：清理前后快照对比（校验禁区完好性与在用驱动未丢失）
python -X utf8 cyberbox.py diff <清理前-cdrive.json> <清理后-cdrive.json>
```

**2. 朋友电脑上也有 `Codex` / `Claude Code` / `agy-cli`？一键打个纯净包发给他：**
```powershell
python -X utf8 cyberbox.py pack-local
```
自动通过隐私门禁与解压自检，在 `dist/` 与桌面生成 `cyber-pulse-local-v1.2.1.zip`（自带四诊 `AGENTS.md`、离线 `cyberclinic.html` 与远程自举模板）。

### 模式 L3：隔空“悬丝诊脉”（EasyTier + 临时限定子网 OpenSSH）

当你准备用自己的高级智能体远程帮朋友看疑难杂症时，请让你的 Agent CLI 先完整阅读 **[`AGENTS.md`](AGENTS.md)** 与 **[`docs/REMOTE-CLINIC-GUIDE.md`](docs/REMOTE-CLINIC-GUIDE.md)**：

```powershell
# 1. 生成你自己的专用义诊密钥对（末尾注释 tag 用于撤场时精准卸载公钥）
ssh-keygen -t ed25519 -f "$HOME\.ssh\id_ed25519_cyberclinic" -C "cyberclinic-doctor"

# 2. 从空白模板注入你的公钥与独立虚拟网段，打包受助端临时协助包（内置离线 OpenSSH 兜底与中文管理员通用 SID 权限修复）
python -X utf8 cyberbox.py render-patient-kit `
  --pubkey-file "$HOME\.ssh\id_ed25519_cyberclinic.pub" `
  --subnet "10.188.188.0/24" `
  --openssh-zip "<微软官方 OpenSSH-Win64.zip 路径>"

# 3. 登记朋友档案并校验真实 SSH-2.0- Banner（防 EasyTier 用户态栈 22 端口假阳性）
python -X utf8 cyberbox.py friends add friend1 --user <对方USER> --ip 10.188.188.20
python -X utf8 cyberbox.py probe friend1

# 4. 隔空只读号脉（自动上传随机 run_id 载荷并在 finally 清理远端临时文件）
python -X utf8 cyberbox.py perf friend1
python -X utf8 cyberbox.py quick friend1
python -X utf8 cyberbox.py audio friend1
python -X utf8 cyberbox.py scan friend1 --skip-dism

# 5. 诊毕剪线：朋友双击 stop-support.bat 后，主治端双向验证 SSH 服务已彻底关闭
python -X utf8 cyberbox.py verify-exit friend1
```

---

## 四、老中医的四条规矩（安全边界）

1. **先号脉，再开方**：每条判断必须指明日志、配置或实测字段依据，并同时列出已排除的正常项；未采集到的字段诚实标为未知。
2. **先问清，再定论**：软件看不见的音响接线、拓展台机械开关、C转A 转接头方向与日常软件启动习惯，同样是关键证据。
3. **检查默认只读，动刀逐项确认**：诊断结果只提供证据，不授予修改权限。未经本人逐项同意，绝不删文件、卸载驱动、改注册表或切电源计划。
4. **朋友的电脑归朋友**：零预置凭据、零后台常驻被控端、不公开原始 `reports/` 快照，诊毕主动撤场复核（详见 [`SECURITY.md`](SECURITY.md)）。

---

## 五、目录结构与本地验证

```text
cyber-pulse/
├── AGENTS.md                  # 供 Codex / Claude Code / Antigravity 阅读的望闻问切四诊规范
├── cyberbox.py                # 零依赖统一 CLI 入口
├── cyberbox/                  # 分析引擎（perf / audio_usb / analyzer / diff / probe / patient_kit / standalone）
├── payloads/                  # Win10/11 PS 5.1 兼容只读载荷（UTF-8 with BOM + CRLF）
├── rules/default_rules.json   # 16 类硬禁区 + 44 条实战三级清理规则库
├── clinic/                    # 零外联离线分诊单页 HTML 生成器与 AstrBot 私聊插件
├── templates/                 # 受助端临时 OpenSSH 空白协助包与防撞 EasyTier 配置模板
├── docs/REMOTE-CLINIC-GUIDE.md# 远程自举避坑手册与 A～H 八大实战排障剧本
├── samples/ & tests/          # 脱敏合成样例与自动化单元测试
├── SECURITY.md / CONTRIBUTING.md / ROADMAP.md / LICENSE
```

运行全套离线回归测试：
```powershell
python -B -X utf8 cyberbox.py kit check
python -B -X utf8 -m clinic.build
python -B -X utf8 -m unittest -v clinic.test_clinic
python -B -X utf8 -m unittest discover -s tests -v
```

---

## 六、生态互补与致谢

`cyber-pulse` 专注于**证据化只读诊断、Agent 协同问诊与亲友无痕悬丝协助**。在特定场景下，推荐与以下优秀开源工具配合使用：
- 需要底层 NTFS MFT 秒级图形化空间树浏览：可配合 [YGTQ3/disk-butler](https://github.com/YGTQ3/disk-butler)（MIT）；
- 需要独立桌面端 Windows 事件日志智能浏览：可参考 [Regncreative/PulseDiagnostics](https://github.com/Regncreative/PulseDiagnostics)（MIT）；
- 需要去中心化免账号虚拟组网或图形化远程桌面接管：推荐 [EasyTier/EasyTier](https://github.com/EasyTier/EasyTier) 与 [rustdesk/rustdesk](https://github.com/rustdesk/rustdesk)。

## 许可证（License）

本项目基于 **[MIT License](LICENSE)** 开源。
