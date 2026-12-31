# 贡献指南（Contributing to cyber-pulse）

欢迎一起丰富「赛博老中医」的诊断规则、假性卡顿证据链与联机排障医案！为了确保工具在朋友的 Windows 10 / Windows 11 个人电脑上始终**安全、只读、零翻车**，提交 Pull Request 前请遵守以下工程规范。

---

## 一、不可妥协的三大原则

1. **探针必须 100% 只读**：`payloads/` 下的采集脚本绝对不能包含删除文件、修改注册表、重启服务、调用 `SetVCPFeature` 或更改电源/网络配置的操作。
2. **零第三方 Python 依赖**：核心 CLI（`cyberbox/`）与离线分诊模块（`clinic/`）仅使用 Python 3.11+ 标准库，确保任何装有 Python 的 Windows 电脑无需 `pip install` 即可直跑。
3. **MIT 许可证洁净度**：本仓库采用 **MIT License**。严禁从 `GPL`、`AGPL`、`CC BY-NC-SA`、`PolyForm Noncommercial` 或无明确许可证（All Rights Reserved）的项目中复制代码、正则表达式、规则描述或提示词原文。参考公开技术文档或宽松协议（MIT / BSD / Apache-2.0）项目时，请独立验证并在必要处保留合规归属说明。

---

## 二、Windows PowerShell 5.1 跨版本兼容铁律

受助朋友的电脑默认运行的是 Windows 自带的 **Windows PowerShell 5.1（`powershell.exe`）**，而非 PowerShell 7（`pwsh`）。修改或新增任何 `.ps1` 文件时必须满足：

1. **编码必须为 `UTF-8 with BOM + CRLF`**：无 BOM 的 UTF-8 中文脚本在中文 Windows PS 5.1 下会被当作 GBK 解析并直接报语法错误。修改后请运行：
   ```powershell
   python -X utf8 cyberbox.py kit check
   ```
   该命令会自动补齐 UTF-8 BOM + CRLF 并调用本机 PowerShell AST 语法解析器校验。
2. **避免大型 `[ordered]@{}` 字面量与单元素数组退化**：
   - 在 Win10 PS 5.1 中，优先使用 `New-Object System.Collections.Specialized.OrderedDictionary` 逐键赋值；
   - 函数返回数组时统一写 `return ,($list.ToArray())`，防止 `ConvertTo-Json` 将 0/1 元素数组退化为标量或 `{}`。
3. **外部命令行工具输出编码**：类似 `dism.exe` 的原生命令行工具按系统 OEM 代码页（如中文 `936`）输出字节，读取时需显式指定 `InstalledUICulture.TextInfo.OEMCodePage`。

---

## 三、如何贡献新规则与新信号

### 1. 扩充 C 盘清理规则或系统禁区（[`rules/default_rules.json`](rules/default_rules.json)）
- **系统硬禁区 / 个人核心资产（`guardrails`）**：一旦误删会导致软件损坏、聊天记录丢失、工程草稿损毁或本地大模型/容器数据丢失的目录（如 `WinSxS`、`Windows\Installer`、`xwechat_files`、`.ollama\models`、`JianyingPro Drafts`），必须优先加入 `guardrails`。
- **三级可评估目录（`rules`）**：
  - `tier: 1`：明确可再生的纯更新残留、临时目录（仍需用户勾选确认）；
  - `tier: 2`：可重建但有重编译或重新下载成本的缓存（如显卡着色器、`uv`/`pip`/`npm`/`ms-playwright` 缓存，或必须在软件内部清理的缓存）；
  - `tier: 3`：与个人使用习惯强相关的目录（如崩溃转储 `CrashDumps`、模型缓存、游戏录屏、桌面/下载目录），必须由本人逐一核实。
- 新增规则 ID 后，请同步检查 [`clinic/triage.json`](clinic/triage.json) 的 `buckets` 映射，并运行 `python -X utf8 -m clinic.build` 重新生成离线页。

### 2. 扩充离线报错分诊信号（[`clinic/triage.json`](clinic/triage.json)）
- `signals` 中的正则表达式必须**同时兼容 Python `re`（`ASCII + IGNORECASE`）与浏览器 JavaScript `RegExp`**（避免使用仅 Python 支持的正则语法）。
- 在 [`clinic/test_clinic.py`](clinic/test_clinic.py) 中同时补充命中正例与防误报负例。

---

## 四、提交前必跑的本地验收清单

在仓库根目录依次运行以下命令并确认全绿：

```powershell
# 1. PowerShell UTF-8 BOM + CRLF 与 AST 语法校验
python -B -X utf8 cyberbox.py kit check

# 2. 构建离线单页 HTML 与 AstrBot 私聊插件包
python -B -X utf8 -m clinic.build

# 3. 运行全部离线单元测试（探针分析器、规则库、纯净打包隐私门禁、分诊状态机）
python -B -X utf8 -m unittest -v clinic.test_clinic
python -B -X utf8 -m unittest discover -s tests -v

# 4. 验证纯净本地 Agent 包导出与解压自检
python -B -X utf8 cyberbox.py pack-local --no-desktop

# 5. （可选，装有 Playwright 时）运行多视口无头浏览器端到端回归测试
node clinic/test_browser.cjs
```
