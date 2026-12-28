# API 等值估算和外部来源

## 读数

所有价格为美元，单价按每百万 token。单次请求先分项再加总，展示时才舍入。计量均值仍按 token 数计算。用量页顶部是所选日期和来源的合计，日期或会话选中后的金额在「当前明细」中。会话页顶部显示本窗、本轮估价。明细可按金额排序。未识别的模型、缺失计量和异常分项保留原用量，金额待定。星号表示已知部分之和。CSV 中未定价的整组金额留空，并另列未估次数。

普通输入 = 总输入 − 缓存读 − 短期写入 − 长期写入。各类数量乘对应单价，再加输出乘输出单价，最后除以一百万。推理已包含于输出。每次请求根据总输入量（含缓存）判定是否进入长上下文价格。Codex 记录的 cache_write_input_tokens 按总输入中的短期写入估算。Claude Code 的 input_tokens 视为普通输入，缓存读取和创建单独相加，未给出创建时长的部分按短期估算。

默认取 2026-12-28 的标准文本 API 公开参考价。用于按当前费率比较工作量，不重建历史账单。订阅、服务档位、快速模式、批处理、折扣、最低收费、税、工具和媒体费用均未参与估算。模型标签相同的第三方服务会用同名参考价。浏览器本地可通过「单价设置」按模型覆盖五个单价和长上下文阈值。设置只对当前浏览器和网址（含端口）生效，不写回日志。未知模型可手动填写，无法确定型号的请求共用 unknown。

费率来源见 [OpenAI API Pricing](https://developers.openai.com/api/docs/pricing/) 和 [Claude API Pricing](https://platform.claude.com/docs/en/about-claude/pricing)。[GPT-6.2 Astra](https://developers.openai.com/api/docs/models/gpt-6.2-astra)、[GPT-6 Astra](https://developers.openai.com/api/docs/models/gpt-6-astra)、[GPT-6.1 Sol](https://developers.openai.com/api/docs/models/gpt-6.1-sol)、[GPT-5.6 Sol](https://developers.openai.com/api/docs/models/gpt-5.6-sol)、[GPT-5.4](https://developers.openai.com/api/docs/models/gpt-5.4) 只预置普通价格，超过 272,000 输入的旧型号请求保留待定。GPT-5.4 如含写缓存也需自行定价。代码中的价格表和估算逻辑见 [prices.js](prices.js)。没有联网自动更新。

## 可选来源

默认只读 Codex。Windows 便携包可运行 Multi.cmd 同时汇总默认 Claude Code 项目目录。源码运行示例：

```sh
python -B -X utf8 server.py --claude
python -B -X utf8 server.py --claude "/path/to/.claude/projects"
python -B -X utf8 server.py --events examples/usage.jsonl
python -B -X utf8 server.py --claude --events other.jsonl --events another.jsonl
```

Claude Code 读取 projects 下按行存储的 assistant 计量，分段重复按 requestId 合并，缺失时回退到消息 ID。若同一 ID 有多条计量取最后一次。缓存创建按短、长两档处理。会话代号由来源和会话标识生成。其他来源通过 JSONL 适配。外部数据都只进用量总览，按会话与日期分组，展开查看逐笔模型、时间、用量和估价。程序不收集外部消息正文作为展示内容，也不建立外部聊天副本。外部来源按活动会话处理。

## JSONL 适配协议

将 [示例](examples/usage.jsonl) 复制到本机私有目录，按真实日志转换，每次完成一个模型请求追加一个 UTF-8 JSON 对象和换行。传入 --events 文件路径。不要把同一批请求同时通过原生与通用接口接入。

| 字段 | 约定 |
|---|---|
| source | 来源名，如 MyAgent，字母数字及 . _ : / -，使用独立来源名 |
| timestamp | 带时区的 ISO 8601，如 2026-12-24T14:02:00+08:00 |
| session_id | 非空字符串，稳定标识同一会话 |
| request_id | 非空字符串，同一来源下全局唯一。多个文件有重复时按时间取新记录 |
| model | 费率键，精确匹配 |
| input_tokens | 普通输入，不含缓存读和写 |
| output_tokens | 输出总数，已包含推理 |
| cache_read_tokens | 可选，读取缓存量 |
| cache_write_tokens / cache_write_long_tokens | 可选，短期 / 长期缓存创建量 |
| reasoning_tokens | 可选，输出中推理的数量 |

计数为非负整数，缺省可选项按 0。不要传递密钥、提示词、内部推理或工具载荷。接口只需要这些统计字段。未按协议转换的其他软件原始日志无法直接导入。
