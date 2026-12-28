# Starting Codex Session Lens

当用户要求启动项目时，在本目录按以下步骤操作。仅查看代码或文档时按用户的实际要求处理。

1. 默认在本机运行。Windows x64 便携版优先用 `runtime\python.exe -I -B -X utf8 server.py --no-browser`。源码版使用 Python 3.11+，运行 `python -B -X utf8 server.py --no-browser` 或 `python3 -B -X utf8 server.py --no-browser`。标准库即可。
2. 根据用户选择添加 `--demo` 或 `--home <Codex root>`。演示模式使用临时合成会话。日常默认读取 CODEX_HOME 或 ~/.codex。需要空闲端口可加 `--port 0`。
3. 用宿主支持的长时间进程运行，保留进程句柄。读取控制台输出的本机网址，只请求该网址的 /usage 页面，核对 HTTP 200 和页面标题 Codex Session Lens。验证时无需输出本机对话或请求数据。将实际网址和停止方法交给用户，支持时直接打开该页面。
4. 仅监听本机回环地址。保护本机对话、密钥、请求头与临时数据。无需联网、调用模型、修改 Codex 配置、创建会话或上传记录。缺少 Python 时推荐 Windows x64 便携版或由用户指定合适的运行环境。

## Optional usage adapters

By default show Codex only. When the user requests Claude Code usage, append --claude or --claude <projects-directory>. Use --events <usage.jsonl> for normalized third-party usage. See PRICING.md for fields and price assumptions. Keep real logs, exports, custom prices and credentials outside the repository. Estimated API value is not a subscription bill.

## Development

- Use synthetic fixtures for tests, screenshots and debugging. Run `python -B -X utf8 -m unittest` from this directory. When Node is available, check `node --check app.js` and `node --check usage.js`.
- Keep daily aggregation and the chronological viewer consistent. Document any differences in inclusion rules.
- Keep browser assets local. Release packaging uses the explicit allowlist in package_release.py. Inspect archives before publication.
