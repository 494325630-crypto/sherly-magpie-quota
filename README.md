# Sherly · Magpie 额度浮窗

给 Windows 上的 [Magpie](https://github.com/yetone/magpie) 用户做的独立桌面浮窗。用橡果和核桃看 Codex 还剩多少额度，单击展开所有订阅。界面为中文。项目由社区独立维护。

![收起状态，使用模拟数据](preview.png)

截图中的账号和额度均为模拟数据。

## 运行

需要 Windows、Python 3.11 或更新的兼容版本，以及已登录订阅的 Magpie 桌面版。已在 Python 3.14、PySide6 6.11.1 下验证。默认读取 `%LOCALAPPDATA%\Programs\magpie\magpie.com`。自定义安装请调整脚本开头的 `CLI` 路径。

下载并解压仓库，在解压目录打开 PowerShell，执行

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\pythonw.exe .\sherly_quota.pyw
```

以后只需最后一行。若没有出现窗口，改用同目录的 python.exe 启动脚本以查看错误。

## 看懂浮窗

- 每颗坚果代表 10%，橡果是 5 小时剩余，核桃是周剩余。以右侧百分比为准。
- 单击展开或收起，拖动定位，右键刷新或退出。超过五个账号时可滚轮翻页。
- 每 30 秒通过 Magpie 的 `accounts --json` 和 `quota --json` 查询本机数据。最近接单取自全局 lastServedAt，多任务并行时可能与当前会话不同。超过三分钟没有新接单时会提示无法确认。
- 仅统计已启用、数据有效、两个窗口均有余量的 Codex 账号。任一窗口剩余不超过 10% 时提示中断风险，不超过 20% 且备号也不足时提示长任务风险。建议仅供参考，浮窗不会切换账号或控制任务。
- 账号名称显示前三个字符。请在分享截图前检查隐私。浮窗只把窗口位置保存在本机设置中，不向其他服务上传账号数据。

## 可选桌宠

![Sherly 趴在地上眨眼的像素动画](sherly-blink.gif)

这是 Sherly 的三帧待机预览。完整动作图集仅保留在作者本机。

默认使用内置像素橡果。可将自己有权使用的透明图集命名为 `pet.png` 放在脚本旁，重启生效。缺少图集或尺寸不符合时使用默认图标。

图集尺寸 1536 × 2288，按 8 列 11 行排列，单帧 192 × 208。每行从左向右读取，依次为待机 6、右拖 8、左拖 8、招手 4、悬停 5、失败 8、等待 6、工作 6、检查 6、视线 8 + 8。视线从正上方开始顺时针排列。
