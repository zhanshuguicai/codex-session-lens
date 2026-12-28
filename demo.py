"""Deterministic synthetic logs for a disposable demo."""

import json
import random
from datetime import datetime, timedelta, timezone


def generate(root):
    rng = random.Random(1922)
    titles = [
        "画布渲染性能排查",
        "图书检索与索引优化",
        "数据可视化原型",
        "修复跨午夜统计",
        "整理发布说明",
        "移动端布局走查",
        "构建脚本重构",
        "文档示例校验",
    ]
    qs = [
        "检查帧率突然下降的原因。",
        "检索结果能否支持按日期排序？",
        "帮我对比两种图表的可读性。",
        "零点前后各一条记录，请检查分日逻辑。",
        "把这次改动写成三条更新说明。",
        "看一下窄屏下的导航和长标题。",
        "拆分安装与打包脚本。",
        "核对 README 的示例和命令。",
    ]
    now = datetime.now().astimezone()
    index = []
    for j, title in enumerate(titles):
        ident = f"00000000-0000-4000-8000-{j + 1:012d}"
        index.append(json.dumps(dict(id=ident, thread_name=title), ensure_ascii=False))
        folder = root / ("archived_sessions" if j >= 6 else "sessions")
        folder.mkdir(exist_ok=True)
        with (folder / f"rollout-demo-{ident}.jsonl").open(
            "w", encoding="utf8"
        ) as file:
            total = 0
            for day in reversed(range(86)):
                if day > 1 and rng.random() > 0.56:
                    continue
                dt = now.replace(
                    hour=9 + j, minute=rng.randrange(50), second=0, microsecond=0
                ) - timedelta(days=day)
                if day == 0:
                    dt = now.replace(hour=0, minute=0, second=0, microsecond=0)

                def emit(k, **p):
                    nonlocal dt
                    stamp = min(dt, now).astimezone(timezone.utc).isoformat()
                    obj = dict(
                        timestamp=stamp,
                        type="event_msg"
                        if k in ["task_started", "token_count", "task_complete"]
                        else "response_item",
                        payload=dict(type=k, **p),
                    )
                    file.write(json.dumps(obj, ensure_ascii=False) + "\n")
                    dt += timedelta(seconds=2)

                emit("task_started", turn_id=f"{ident}-{day}")
                file.write(
                    json.dumps(
                        dict(
                            timestamp=dt.isoformat(),
                            type="turn_context",
                            payload=dict(model=["gpt-6.3-astra", "gpt-6.2-sol"][j % 2]),
                        )
                    )
                    + "\n"
                )
                emit(
                    "message",
                    role="user",
                    content=[dict(type="input_text", text=qs[j])],
                )
                emit(
                    "message",
                    role="assistant",
                    phase="commentary",
                    content=[
                        dict(
                            type="output_text",
                            text="先核对样例的输入范围，再检查边界情况。",
                        )
                    ],
                )
                emit(
                    "function_call",
                    call_id="demo",
                    name="read_file",
                    arguments="README.md",
                )
                emit("function_call_output", call_id="demo", output="sample")
                for _ in range(rng.randint(2, 10)):
                    a = rng.randint(1800, 32000) * (1 + (7 - j) // 3)
                    b = rng.randint(300, 1900)
                    total += a + b
                    last = dict(
                        input_tokens=a,
                        cached_input_tokens=int(a * rng.uniform(0.35, 0.98)),
                        output_tokens=b,
                        reasoning_output_tokens=b // 3,
                        total_tokens=a + b,
                    )
                    emit(
                        "token_count",
                        info=dict(
                            last_token_usage=last,
                            total_token_usage=dict(total_tokens=total),
                        ),
                    )
                emit(
                    "message",
                    role="assistant",
                    phase="final_answer",
                    content=[
                        dict(
                            type="output_text",
                            text=f"演示任务「{title}」已完成。这里的时间、调用与用量均为合成示例。",
                        )
                    ],
                )
                emit("task_complete")
    (root / "session_index.jsonl").write_text("\n".join(index), encoding="utf8")


def meter_demo(path):
    with path.open("w", encoding="utf8") as out:
        for i in range(15):
            out.write(
                json.dumps(
                    dict(
                        timestamp=(
                            datetime.now().astimezone() - timedelta(days=i)
                        ).isoformat(),
                        source="Example",
                        model="claude-opus-5-5",
                        session_id="demo",
                        request_id=str(i),
                        input_tokens=45000,
                        cache_read_tokens=32000,
                        output_tokens=5000,
                    )
                )
                + "\n"
            )
