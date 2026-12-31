# 安全策略与义诊边界（Security Policy）

## 一、核心安全承诺（100% 默认只读）

`cyber-pulse`（赛博老中医）在设计上遵循严格的**最小权限与默认零改动**原则：

1. **所有采集载荷（`payloads/*.ps1`）与分析器（`cyberbox/*.py`）均为严格只读**：不会自动删除文件、不会修改注册表、不会切换电源计划或音频设备、不会关闭系统安全防护。
2. **离线分诊页（`cyberclinic.html`）零网络外联**：内置严格 CSP（`default-src 'none'; connect-src 'none'`），不上传任何文件，不含遥测或第三方统计脚本。
3. **零预置私人凭据**：本仓库不包含任何预设 SSH 密钥、组网密码、中继地址或受助人档案。所有远程协助密钥与虚拟网络均需由协助者在本机独立自举生成。

---

## 二、亲友远程协助（悬丝诊脉）伦理与撤场规范

当你使用本工具箱的远程模式协助亲友排查电脑问题时，必须遵守以下边界：

1. **明确知情同意**：受助端临时协助包（`start-support.bat`）必须由电脑主人本人知情并手动以管理员身份启动；任何超出只读采集的系统设置调整或文件清理，均须向本人展示实测依据、风险与回滚方式并获逐项同意。
2. **网络与凭据最小暴露**：
   - 使用独立、临时的虚拟局域网（如 EasyTier 独立网络），严禁开启子网代理（`proxy_networks`）；
   - 受助端 Windows 防火墙仅对虚拟网段放行 `TCP 22`，且 `sshd` 服务保持 `Manual`（重启电脑不自启）。
3. **诊毕双向撤场**：协助结束后，必须提醒受助人双击 `stop-support.bat` 关闭并禁用 `sshd`、移除防火墙规则与临时授权公钥，并由协助端运行 `python -X utf8 cyberbox.py verify-exit <friend-id>` 验证 `SSH-2.0-` Banner 已彻底消失。

---

## 三、严禁在公开 Issue / PR 上传未脱敏报告

`reports/` 目录下的本地原始体检快照（`*-quick.json`、`*-perf.json`、`*-cdrive.json`、`*-audio.json`）及系统故障转储（`.dmp`）可能包含：
- 真实计算机名、Windows 用户名、局域网 IP 与网卡名称；
- 个人目录结构、启动项路径及近期系统事件摘要。

**请勿将 `reports/` 下的原始 JSON/MD 报告或 `.dmp` 转储文件直接粘贴到公开的 GitHub Issue、Discussion 或 Pull Request 中。** 提交问题复现时，请参考 `samples/` 中的合成脱敏样例隐去机器名、用户名与私人路径。

---

## 四、安全漏洞上报（Reporting a Vulnerability）

如果你在本项目中发现以下任一安全隐患，**请勿直接提交公开 Issue**：
- 任何只读探针在预期之外产生了系统状态修改；
- 命令参数拼接、路径解析（如重解析点/Junction 穿透）或离线 HTML 存在代码注入/XSS 风险；
- 打包脚本（`pack-local` / `render-patient-kit`）存在隐私脱敏绕过风险。

请优先使用 GitHub 仓库的 **Private Vulnerability Reporting（Security Advisories → Report a vulnerability）** 私密提交复现步骤与影响范围。我们会在确认后尽快评估并发布修复补丁。
