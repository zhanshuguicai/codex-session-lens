# Codex Session Lens

在自己电脑上查看 Codex 每天用了多少 token，找出消耗最高的会话，点进具体请求核对输入、公开进度、工具与答复。支持活动和归档对话，界面为中文。

[下载 Windows x64 便携包](https://github.com/zhanshuguicai/codex-session-lens/releases/download/v1.1.0/codex-session-lens-1.1.0-windows-x64.zip) · [所有发行文件与校验值](https://github.com/zhanshuguicai/codex-session-lens/releases) · [给 Agent 的启动说明](AGENTS.md)

![用量日历与会话排名，合成数据](docs/dashboard.png)

## 1.1 新增

- 单价设置、按模型和来源分项的 API 等值估算、日期及会话金额排行、逐次估价和 CSV 金额列。可在本地覆盖单价，未定价用量单独标记。
- 可选 Claude Code 计量适配和通用 JSONL。Windows 上使用 Multi.cmd 或在命令行附加 --claude。其他工具可按[计价与数据接口](PRICING.md)生成计量文件。默认 Start.cmd 仍只读 Codex。
- 对话正文与过程视图只向 Codex 开放。图中使用合成记录。

## 打开方式

**Windows x64**　完整解压带 `windows-x64` 的 ZIP 后，双击 `Start.cmd`。保持命令窗口开启，浏览器会打开本机用量页。想先试用可双击 `Demo.cmd`，这个入口只生成临时合成记录。结束使用时在命令窗口按 Ctrl+C。GitHub 的 Code → Download ZIP 是纯源码。

**源码与 Agent**　使用 Python 3.11 或更高版本，只需标准库。在项目根目录运行下面其中一条命令。macOS 和 Linux 通常使用 `python3`。也可以把项目目录交给 Agent，告诉它「按 AGENTS.md 在本机启动，返回网址」。

```sh
python -B -X utf8 server.py
python -B -X utf8 server.py --demo
python -B -X utf8 server.py --no-browser --port 0
python -B -X utf8 server.py --home "/path/to/.codex"
```

默认仅监听 `127.0.0.1:18738`。端口已被占用时尝试空闲端口，以控制台输出为准。浏览器与服务需要在同一台电脑。数据目录依次采用 `--home`、环境变量 `CODEX_HOME` 和 `~/.codex`。选择包含 sessions 子目录的根目录。启动和使用均无需 API 密钥或模型调用。

## 三种查法

1. **昨天哪次请求消耗最高？** 点「昨天」和「定位请求」。按单次峰值定位到所属轮次，展开表格中最高的一笔排在前面。长任务累计开销另有「当日轮次总量最高」排序。
2. **哪些会话平均每次更贵？** 在日历下把排行切到「均值 ↓」或「均值 ↑」。日期、会话和请求组联动排列。均值为该组总 token 除以有效计量次数，按未舍入的值排序，缺失项靠后。百分比始终指总量占比。可单独改变明细排序。
3. **这次为何这么长？** 选日期、会话，再展开请求明细，点击「打开这轮完整过程」。查看可见输入、进度、工具调用、最终回复和逐次计量。回看历史会自动暂停跟随。工具名与常用文件名属于调用线索，返回事件本身无法证明执行成功。

![会话时间线，合成数据](docs/timeline.png)

首页可选日期范围、活动或归档。热度日历最多显示最近 52 周，明细和总量覆盖所选范围。CSV 每行代表某天某个会话中的一轮，含总量、均值、单次峰值和输入输出分项。会话临时代号仅用于本次导出。文件省略标题、原始会话 ID 和消息正文，时间与用量仍可能具有辨识度。

## 统计边界

- 根据本机 `sessions`、`archived_sessions` 下的 rollout JSONL 文件和可选的 `session_index.jsonl` 建立内存索引。首次加载大型目录可能需要数十秒。此后增量更新。总览在前台且未展开明细时每分钟刷新，过程页跟随时每 3 秒检查。
- 每笔取 `token_count.info.last_token_usage`，按记录写入时的本机日期分日。总量包含输入与输出，缓存属于输入，推理属于输出，未缓存输入取输入减缓存。每次计量可能只是同一轮里的一个模型请求。补充消息可以共用同一轮。
- 跳过同一会话相邻重复的累计值。跨文件使用轮次 ID、计量序号和五个用量字段去重。缺少标识、分支、迁移或日志格式变化可能影响统计。超过 4 MiB 的单行和解析异常会跳过。未写入本机的请求无法计入。
- 总览包含缺少可见提问的用量。单窗页只合计有可见输入的轮次。网页底部列出数据覆盖与例外数量。账单、订阅额度和实际金额需另行核对。

## 隐私

页面仅访问本机服务，依赖均在本地。程序按需读取日志，在内存中维护选中对话和统计索引。公开进度来自助手可见消息。内部推理、隐藏指令、原始工具参数和工具返回正文均不展示。常见凭据有基础遮盖，仍请按私人记录管理。回环端口面向可信本机环境，与您共用电脑的人或本机程序可能访问页面，避免转发端口、公开部署或分享真实截图。

## 测试与打包

在源码目录运行 `python -B -X utf8 -m unittest`。测试只用临时合成数据。Node.js 可用时另跑 `node test_prices.js`。运行 `python package_release.py` 在 dist 生成两种 ZIP 与 SHA256SUMS.txt。首次构建会从 Python 官方站点下载固定版本的嵌入式运行时，校验 SHA-256 后打包。详见 [第三方说明](THIRD_PARTY.md)。Windows 启动包未做发行者代码签名。此项目独立维护，与 OpenAI 无官方隶属关系。
