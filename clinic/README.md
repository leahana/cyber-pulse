# 赛博义诊

朋友说“装不上”，你先让他得到一条可验证的排查建议。重试能装上就结案，仍然失败就把简短小结交给你。这个例子把聊天入口、排查规则和复查数据分开，方便换成下一个功能。

## 不接机器人也能试

双击 [cyberclinic.html](../dist/cyberclinic.html)，不需要 Python、登录、管理员权限或网络。点“安装失败” → “继续看 C 盘” → “还没好，生成求助小结”。示例中可用空间由 3.50 GB 变成 15.00 GB。软件是否装好要靠重试确认。

发给朋友时只发这份 HTML。可以附上这段话。

> 用浏览器打开，点“查报错”，选一份日志或填错误码。C 盘空间问题可直接点“看 C 盘”，在“此电脑”里看总容量和可用容量。先试页面建议，没解决就把求助小结补全发我。请别发原日志、快照、账号和私人路径。

本地页接受一份不超过 2 MiB 的 `.log` / `.txt`（UTF-8、带 BOM 的 UTF-16、GB18030），或一到两份把脉箱 `cdrive 1.0` JSON（每份不超过 8 MiB）。文本框上限 16000 个字符。两个快照按采集时间排序，必须同电脑名、同总容量、采集时间有效且不同。跨设备重名仍可能误配，请本人确认。页面无自动上传、遥测或本地数据库，关闭前可点“清空”。主动复制的内容会进入系统剪贴板。

## 装入 AstrBot

1. 在独立测试实例的插件管理里上传 [astrbot_plugin_cyberclinic.zip](../dist/astrbot_plugin_cyberclinic.zip)。也可把 ZIP 里的 `astrbot_plugin_cyberclinic` 目录解到 `data/plugins/`，让 `main.py` 位于该目录第一层，然后重载插件。插件不需要模型、额外 Python 包、SSH、云端服务或把脉箱控制端。可参考 [AstrBot 插件开发指南](https://docs.astrbot.app/dev/star/guides/simple.html)。
2. 在测试适配器上启用插件，示例用 `/` 唤醒前缀。先在私聊发 `/clinic` 或 `/义诊`。群里只应看到私聊提示。如果账号没有私聊权限，直接给朋友离线页。真实平台需要分别配置应用和收发权限。
3. 用以下合成指令走一轮，每行单独发送。最后一条可以换成 `/clinic 解决了`。任何时候发 `/clinic 结束` 可以放弃这一轮。

```text
/clinic 日志 0x80070070
/clinic C盘 200 3.5
/clinic 复查 200 15
/clinic 还没好
```

日志仅发脱敏错误码或页面生成的 `/clinic 线索 space` 等指令。页面提供的每条指令要单独复制。不要把 HTML、原始日志或快照发给机器人。插件不会打开消息附件，不提供远程控制、自动清盘或自动转发。未命中义诊命令的消息仍由原机器人的其他功能处理。聊天平台、适配器、宿主日志和其他插件可能保留原消息，误发后的“结束”无法撤回消息。

## 怎样看结果

- 规则覆盖异常重启、空间不足、文件占用、访问被拒绝、路径缺失、域名解析失败和超时。只显示最多三类线索，优先提示第一类，匹配不到就请求补充上下文。关键词可能误命中，不能确定根因。错误含义可查 [Windows 系统错误码](https://learn.microsoft.com/en-us/windows/win32/debug/system-error-codes--0-499-) 和 [WinHTTP 错误表](https://learn.microsoft.com/en-us/windows/win32/winhttp/error-messages)。
- 反复蓝屏先保留诊断材料，复核原始事件。单独的 [事件 41](https://learn.microsoft.com/en-us/troubleshoot/windows-client/performance/event-id-41-restart) 不足以判断电源故障。容量较小时，按 [Windows 存储建议](https://support.microsoft.com/zh-cn/windows/experience/storage-filemanagement/free-up-drive-space-in-windows) 逐项预览，下载、个人文件、故障转储与驱动请保留。10% 是本例的提醒线。
- 每类最多取一个最大目录，只传前三类。目录可能重叠并包含个人数据，不能加总当作可释放容量。前后差值只说明可用空间的变化。手填的两组数或两条私聊指令无法核实电脑身份。
- 每个适配器实例和发送人只有一轮。首次受理后一小时过期，最多保留 256 轮，满时淘汰最早一轮。插件只在单进程内存保存平台和发送人标识、时间、分类与容量，后续接诊时清理过期记录。结束、结案、生成求助小结或重启会清除相应记录。多实例需把同一用户的消息发给同一个进程。

## 本地复现

在 `friend-cyber-checkup` 根目录执行。本地工具使用 Python 3.11 及以上，插件集成测试使用 Python 3.12。源代码仓库不包含 `dist/` 产物，先打包。

```powershell
python -X utf8 -m clinic.build
python -X utf8 -m clinic.offline samples/sample_before.json samples/sample_after.json
python -X utf8 -m clinic.offline
```

第二条用现有 `cyberbox.analyzer` 与 `cyberbox.diff` 复查。项目样例可用空间增加 68.52 GB，同时 D 盘占用增加，可能包含迁移。只把以 `/clinic` 开头的行复制到聊天里。保护目录、驱动和扫描缺项留在本地核对。第三条打开本机模拟私聊，输入 `/quit` 退出。

```powershell
python -X utf8 -m unittest -v clinic.test_clinic
node clinic/test_browser.cjs
python -X utf8 clinic/verify_astrbot.py
```

浏览器测试需要 Playwright 与 Chromium、Chrome 或 Edge。最后一条在装有 AstrBot 4.30.5 及插件运行依赖的独立环境中执行，使用临时目录、实际插件管理器、唤醒与分发流程，以及模拟的 QQ 官方、Telegram、飞书消息。未连接真实账号，未实测平台权限、网络投递和长期运行。升级版本后请重跑。

## 再拼一个功能

| 想改的部分 | 修改位置 | 验证方法 |
| --- | --- | --- |
| 增加一种报错 | `triage.json` 的 `signals`，按优先级排，使用 Python 和 JS 都支持的正则 | 各加一条命中和不应命中的示例，重新打包 |
| 改初诊、追问和结案 | `engine.py` 的 `Clinic.handle` | 用 `clinic.offline` 跑一轮并检查换人、过期及取消 |
| 换聊天平台 | 参照 `main.py` 传入指令正文、用户标识和私聊状态 | 发同一组指令，检查群消息不回显、其他人不能复查 |
| 改朋友看到的操作 | `clinic.template.html` 和 `clinic.js` | 跑浏览器测试，核对输出指令能被真实插件接受 |

第一轮可只邀请三位愿意试用的朋友。每次只记问题类型、能否独立开始、原操作能否完成、人工介入分钟数和卡住的步骤，不收集身份与原日志。未回复单列，不能当作解决。先修最常见的卡点。若很多人都需要同一步人工复核，再试着说明人工服务包含什么、要等多久、费用多少，观察真实选择。试用数据本身不能证明付费需求。
