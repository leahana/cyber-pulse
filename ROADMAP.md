# 演进路线图（Roadmap）

`cyber-pulse`（赛博老中医）坚持 **“默认 100% 只读、零第三方 Python 依赖、证据驱动、本人决策”** 的克制演进路线。

## 已完成里程碑（v1.0 ～ v1.2）

- [x] **v1.0**：单遍 C# `scan_cdrive.ps1` 只读扫描、三档分级与禁区护栏、清理前后 `diff` 监护、EasyTier + 临时限定子网 OpenSSH 远程协助与 `SSH-2.0-` Banner `probe` / `verify-exit` 双向撤场。
- [x] **v1.1**：高配电脑“假性卡顿”设置错配审计（`perf_audit.ps1` / `perf.py`）、零联网单页离线分诊 `cyberclinic.html` 与 AstrBot 私聊插件（`clinic/`）、脱敏纯净 Agent CLI 包导出（`pack-local`）与受助端空白模板自举渲染（`render-patient-kit`）。
- [x] **v1.2（开源首发版）**：
  - 合入《望闻问切四诊规范》与 A～G 七大联机救火实战剧本（新增显示器/外接音响失声、2.4GHz 无线耳机与拓展台拓扑、40GB+ 桌面重资产无损瘦身）；
  - 新增 `audio` 只读载荷（`payloads/audio_usb_audit.ps1` + `cyberbox/audio_usb.py` 含零依赖 Core Audio 实时峰值采样 `--meter`）；
  - 补齐提交内存（Commit Charge）、非分页池、内存条配置频率对比、代理 URL 凭据脱敏、未知电源值诚实标注与事件日志截断感知；
  - 扩充 AI 开发者与国内高频软件缓存/禁区规则及音频/USB 离线分诊信号。

---

## v1.3 计划：瞬时性能听诊与硬件链路深化

- [ ] **短窗口实时增量采样（`--sample-window`）**：在 `perf` 中支持可选的 1.5 秒双快照增量采样，计算物理磁盘实时 I/O 延迟、当前真正在消耗 CPU 的进程及 AI/开发工具孤儿进程树（区分启动以来累计 CPU 秒数与瞬时占用）。
- [ ] **显卡 PCIe 通道降速与显示拓扑深化**：只读读取 `DEVPKEY_PciDevice_CurrentLinkWidth` / `MaxLinkWidth`（识别显卡槽跑在 `x1`/`x4` 异常降速）与 `QueryDisplayConfig`（精确区分台式机误插核显口 vs 笔记本内屏混合显卡输出）。
- [ ] **可选显示器 DDC/CI 只读探针**：在支持 MCCS 的外接显示器上可选读取 VCP `0x62`（显示器自身音量）与 `0x8D`（显示器自身静音），辅助排查 DP/HDMI 外接音响无声。

---

## v1.4 计划：动态路径依赖保护与公开分享脱敏层

- [ ] **桌面与用户目录动态依赖审计器**：扫描桌面/下载目录前自动交叉核对运行进程路径、游戏启动器/插件 JSON 硬编码挂载路径、自启动项与 `.lnk` 快捷方式目标，生成 `keep_in_place` 动态保护清单。
- [ ] **白名单公开分享报告导出（`--share-safe`）**：基于严格字段白名单导出匿名化诊断 JSON/MD（剥离计算机名、用户名、卷标、完整硬件序列号与原始路径），方便受助者安全发往公开社区或第三方模型求助。
- [ ] **Windows 文件边界安全测试集**：覆盖 NTFS 目录联接（Junction）循环、OneDrive 云占位文件、短路径与嵌套禁区继承回归测试。
