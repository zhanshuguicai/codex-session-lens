"""Codex Session Lens • local read-only log viewer. Python 3.11+"""

import json
import os
import re
import secrets
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parent
DEMO = False
HOME = Path.home() / ".codex"
PORT = 18738
HOST = "127.0.0.1:" + str(PORT)
URL = "http://" + HOST
KEY = secrets.token_urlsafe(32)
LOCK = threading.Lock()
ID = re.compile(r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$", re.I)
USAGE = [
    "input_tokens",
    "cached_input_tokens",
    "output_tokens",
    "reasoning_output_tokens",
    "total_tokens",
]
FILES = [
    "AGENTS.md",
    "README.md",
    "SKILL.md",
    "MEMORY.md",
    "HANDOFF.md",
    "CONTRIBUTING.md",
]
SENSITIVE = re.compile(
    r'(?i)(?:\b(?:sk-[a-z0-9_-]{14,}|gh[pousr]_[a-z0-9_]{12,})|(?:bearer\s+|(?:api[_-]?key|token|password|passwd|secret|authorization|cookie|密码|密钥)[\'"]?\s*[:=]\s*[\'"]?)[^\s,;"\']{4,})'
)


def clean(s):
    s = re.sub(r"<oai-mem-citation>[\s\S]*?</oai-mem-citation>", "", s)
    s = re.sub(r"data:[^,\s]+;base64,[\w+/=]+", "[媒体]", s)
    return SENSITIVE.sub("[已遮盖]", s).strip()


def files():
    out = {}
    for label in ["sessions", "archived_sessions"]:
        d = HOME / label
        for p in d.rglob("rollout-*.jsonl"):
            try:
                i = p.stem[-36:]
                if (
                    ID.fullmatch(i)
                    and p.is_file()
                    and p.resolve().is_relative_to(d.resolve())
                    and not p.is_symlink()
                ):
                    out.setdefault(i, (p, label != "sessions"))
            except OSError:
                pass
    return out


def catalog():
    titles = {}
    try:
        with (HOME / "session_index.jsonl").open("rb") as f:
            for l in f:
                try:
                    obj = json.loads(l)
                    titles[obj["id"]] = clean(str(obj.get("thread_name") or ""))[:96]
                except (ValueError, KeyError, TypeError):
                    pass
    except OSError:
        pass
    res = []
    for i, (p, old) in files().items():
        try:
            res.append(
                dict(
                    id=i,
                    title=titles.get(i) or "会话 · " + i[-6:],
                    updated=int(p.stat().st_mtime),
                    archive=old,
                )
            )
        except OSError:
            pass
    return sorted(res, key=lambda t: -t["updated"])


def tool(p):
    # Preserve only tool identifiers and explicit references to a few known filenames.
    name = p.get("name", "tool")
    name = (
        name
        if isinstance(name, str) and re.fullmatch(r"[\w./:-]{1,128}", name)
        else "tool"
    )
    src = str(p.get("input") or p.get("arguments") or "")[:100000]
    names = list(dict.fromkeys(re.findall(r"\btools\.([a-zA-Z]\w{1,98})\s*\(", src)))[
        :8
    ]
    if names:
        name += " › " + ", ".join(names)
    refs = [
        s
        for s in FILES
        if re.search(r"(?<![\w.-])" + re.escape(s) + r"(?![\w.-])", src, re.I)
    ]
    return name, refs


def visible(p):
    role = p.get("role")
    if role not in ("user", "assistant"):
        return ""
    if role == "assistant" and p.get("phase") not in (
        None,
        "final_answer",
        "commentary",
    ):
        return ""
    out = []
    for x in p.get("content", []):
        if not isinstance(x, dict):
            continue
        if x.get("type") == "input_image" and role == "user":
            out.append("[图片]")
            continue
        if x.get("type") != ("input_text" if role == "user" else "output_text"):
            continue
        s = x.get("text", "").strip()
        if role == "user" and s.startswith(
            (
                "# AGENTS.md instructions",
                "<environment_context>",
                "<permissions instructions>",
                "<app-context>",
                "<turn_aborted>",
                "<instructions>",
                "<INSTRUCTIONS>",
                "<in-app-browser-context",
                "<skills_instructions>",
                "<collaboration_mode>",
                "<subagent_notification>",
                "<user_instructions>",
                "<system-reminder>",
                "<developer_message>",
                "<multi_agent",
                "<context_summary>",
                "<session_context>",
            )
        ):
            continue
        if s:
            out.append(clean(s))
    return "\n".join(out)


class Reader:
    def __init__(self, path):
        self.path = path
        self.pos = 0
        self.turns = []
        self.prev = None
        self.calls = {}
        self.skipped = 0
        self.last = 0
        self.current = None
        self.model = "unknown"

    def new(self, ts):
        t = dict(
            time=ts,
            events=[],
            usage=[0] * 5,
            n=0,
            status="进行中",
            q="",
            refs=[],
            calls=0,
            final="",
            issues=0,
        )
        self.turns.append(t)
        self.current = t
        self.calls = {}
        return t

    def parse(self, o):
        p = o.get("payload", {})
        ts = o.get("timestamp", "")
        if not isinstance(p, dict):
            return
        k = p.get("type")
        t = self.current
        if o["type"] == "turn_context":
            self.model = adapters.label(p.get("model"))
            return
        if o["type"] == "event_msg":
            if k == "task_started":
                if t and t["status"] == "进行中":
                    t["status"] = "未见结束记录"
                self.new(ts)
                return
            if k == "token_count":
                u = p.get("info") or {}
                v = u.get("last_token_usage") or {}
                tot = (u.get("total_token_usage") or {}).get("total_tokens")
                if tot is not None and tot == self.prev:
                    return
                self.prev = tot
                if t is None or not v or not isinstance(v.get("total_tokens"), int):
                    return
                a = [int(v.get(x) or 0) for x in USAGE]
                t["usage"] = [x + y for x, y in zip(t["usage"], a)]
                t["n"] += 1
                write = int(v.get("cache_write_input_tokens") or 0)
                t["events"].append(
                    dict(
                        k="usage",
                        ts=ts,
                        a=a,
                        bill=[self.model, a[0], a[1], a[2], write, 0],
                    )
                )
                return
            if t is None:
                return
            if k in ("task_complete", "turn_aborted"):
                t["status"] = "已完成" if k == "task_complete" else "已中止"
                if (
                    k == "task_complete"
                    and not t["final"]
                    and isinstance(p.get("last_agent_message"), str)
                ):
                    t["final"] = clean(p["last_agent_message"])
                    t["events"].append(dict(k="final", ts=ts, s=t["final"]))
            return
        if o["type"] != "response_item":
            return
        if k == "message":
            msg = visible(p)
            if not msg:
                return
            if p["role"] == "user":
                if t is None or t["status"] != "进行中" or t["final"]:
                    t = self.new(ts)
                t["q"] += ("\n" if t["q"] else "") + msg
                k = "user"
            elif t is None:
                return
            elif p.get("phase") == "commentary":
                k = "progress"
            else:
                k = "final"
                t["final"] = msg
            t["events"].append(dict(k=k, s=msg, ts=ts))
        elif t and k in (
            "function_call",
            "custom_tool_call",
            "web_search_call",
            "image_generation_call",
            "local_shell_call",
            "mcp_tool_call",
        ):
            name, refs = tool(p)
            e = dict(
                k="tool",
                ts=ts,
                s=name if name != "tool" else k,
                refs=refs,
                state="调用",
            )
            for ref in refs:
                if ref not in t["refs"]:
                    t["refs"].append(ref)
            t["calls"] += 1
            t["events"].append(e)
            if p.get("call_id"):
                self.calls[p["call_id"]] = e
        elif k in (
            "function_call_output",
            "custom_tool_call_output",
            "mcp_tool_call_output",
        ):
            e = self.calls.pop(p.get("call_id"), None)
            if e:
                e["state"] = "已返回"
                e["end"] = ts

    def accept(self, b):
        return (
            b'"turn_context"' in b[:160]
            or b'"event_msg"' in b[:160]
            or b'"response_item"' in b[:160]
        )

    def refresh(self):
        st = self.path.stat()
        if st.st_size < self.pos or (
            st.st_size == self.pos and self.last and self.last != st.st_mtime_ns
        ):
            self.__init__(self.path)
        if self.pos == st.st_size:
            return
        self.last = st.st_mtime_ns
        with self.path.open("rb") as f:
            f.seek(self.pos)
            while True:
                b = f.readline(4194304)
                if not b:
                    break
                if not b.endswith(b"\n"):
                    if len(b) < 4194304:
                        break
                    while b and not b.endswith(b"\n"):
                        b = f.readline(1048576)
                    if not b:
                        break
                    self.skipped += 1
                    self.pos = f.tell()
                    continue
                self.pos = f.tell()
                if not self.accept(b):
                    continue
                if any(
                    z in b[:180]
                    for z in (b'"reasoning"', b'"compaction"', b'"encrypted_reasoning"')
                ):
                    continue
                try:
                    self.parse(json.loads(b))
                except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
                    self.skipped += 1

    def view(self, index=-1):
        ts = [(i, t) for i, t in enumerate(self.turns) if t["q"]]
        short = [
            dict(
                i=i,
                time=t["time"],
                q=t["q"][:84],
                status=t["status"],
                usage=t["usage"],
                bill=[e["bill"] for e in t["events"] if e["k"] == "usage"],
                n=t["n"],
                calls=t["calls"],
            )
            for i, t in ts
        ]
        i, t = next(((j, x) for j, x in ts if j == index), ts[-1] if ts else (-1, None))
        return dict(
            turns=short,
            selected=i,
            turn=t,
            offset=self.pos,
            skipped=self.skipped,
            totals=[sum(t["usage"][j] for _, t in ts) for j in range(5)],
            missing=sum(not t["n"] for _, t in ts),
        )


import ledger, adapters

meter = adapters.Meter()

book = ledger.build(Reader, visible, files, catalog)
reader = None


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def reply(self, status, data=b"", mime="application/json; charset=utf-8"):
        if not isinstance(data, bytes):
            data = json.dumps(data, ensure_ascii=False).encode("utf8", "replace")
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        for k, v in {
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "X-Frame-Options": "DENY",
            "Cross-Origin-Resource-Policy": "same-origin",
            "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none' ",
        }.items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        global reader
        try:
            if (
                self.headers.get("Host") != HOST
                or self.headers.get("Origin", URL) != URL
            ):
                return self.reply(403)
            r = urlsplit(self.path)
            args = parse_qs(r.query)
            if r.path in ("/", "/usage", "/timeline"):
                return self.reply(
                    200,
                    (
                        ROOT
                        / (
                            "usage.html"
                            if r.path != "/" and r.path != "/timeline"
                            else "index.html"
                        )
                    )
                    .read_bytes()
                    .replace(b"__nonce__", KEY.encode())
                    .replace(
                        b"__mode__", ("演示数据" if DEMO else "本机记录").encode()
                    ),
                    "text/html; charset=utf-8",
                )
            if r.path in (
                "/app.js",
                "/style.css",
                "/usage.js",
                "/usage.css",
                "/prices.js",
            ):
                return self.reply(
                    200,
                    (ROOT / r.path[1:]).read_bytes(),
                    "text/"
                    + ("javascript" if r.path.endswith(".js") else "css")
                    + "; charset=utf-8",
                )
            if (
                self.headers.get("X-Lens-Local") != KEY
                or self.headers.get("Sec-Fetch-Site", "same-origin") != "same-origin"
            ):
                return self.reply(403)
            if r.path == "/api/progress":
                return self.reply(200, book.progress)
            if r.path == "/api/usage":
                return self.reply(200, meter.merge(book.get()))
            if r.path == "/api/detail":
                try:
                    index = int(args.get("i", ["-1"])[0])
                except ValueError:
                    return self.reply(400)
                return self.reply(
                    200,
                    (
                        meter.detail
                        if args.get("id", [""])[0].startswith("ext-")
                        else book.detail
                    )(args.get("id", [""])[0], index, args.get("day", [""])[0]),
                )
            with LOCK:
                if r.path == "/api/catalog":
                    data = catalog()
                elif r.path == "/api/thread":
                    ident = args.get("id", [""])[0]
                    entry = files().get(ident)
                    if not entry:
                        return self.reply(404)
                    if not reader or reader.path != entry[0]:
                        reader = Reader(entry[0])
                    if (
                        args.get("offset") == [str(reader.pos)]
                        and reader.pos == reader.path.stat().st_size
                        and reader.last == reader.path.stat().st_mtime_ns
                    ):
                        return self.reply(200, {"same": True})
                    reader.refresh()
                    data = reader.view(int(args.get("i", ["-1"])[0]))
                else:
                    return self.reply(404)
            self.reply(200, data)
        except (ConnectionError, BrokenPipeError):
            pass
        except Exception:
            self.reply(500, {"error": "本地读取失败"})


def run():
    import argparse
    import contextlib
    import tempfile

    global URL, HOST, HOME, DEMO, meter
    parser = argparse.ArgumentParser(
        description="Codex Session Lens • local read-only dashboard"
    )
    parser.add_argument(
        "--port", type=int, default=PORT, help="loopback port, 0 selects a free port"
    )
    parser.add_argument("--no-browser", action="store_true")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--home", type=Path, help="Codex data root")
    group.add_argument(
        "--demo", action="store_true", help="temporary synthetic sessions only"
    )
    parser.add_argument(
        "--claude",
        type=Path,
        nargs="?",
        const=Path.home() / ".claude/projects",
        help="also meter Claude Code projects (no chat content)",
    )
    parser.add_argument(
        "--events",
        type=Path,
        action="append",
        default=[],
        help="generic normalized usage JSONL",
    )
    args = parser.parse_args()
    if args.demo and (args.claude or args.events):
        parser.error("demo is isolated")
    if args.claude and not args.claude.is_dir():
        parser.error("Claude projects folder not found")
    if any(not p.is_file() for p in args.events):
        parser.error("events file not found")
    meter = adapters.Meter(args.claude, args.events)
    if not 0 <= args.port <= 65535:
        parser.error("port must be between 0 and 65535")
    DEMO = args.demo
    with contextlib.ExitStack() as ctx:
        if DEMO:
            import demo

            HOME = Path(ctx.enter_context(tempfile.TemporaryDirectory()))
            demo.generate(HOME)
            sample = HOME / "sample.jsonl"
            demo.meter_demo(sample)
            meter = adapters.Meter(None, [sample])
        else:
            HOME = (
                Path(args.home or os.getenv("CODEX_HOME") or HOME)
                .expanduser()
                .resolve()
            )
        try:
            srv = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
        except OSError as exc:
            if exc.errno not in (48, 98, 10048):
                raise
            srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        ctx.enter_context(srv)
        HOST = "127.0.0.1:" + str(srv.server_port)
        URL = "http://" + HOST
        print(
            "Codex Session Lens 1.1.0",
            "DEMO" if DEMO else "LOCAL",
            URL + "/usage",
            flush=True,
        )
        print("Press Ctrl+C to quit. Keep this window open.", flush=True)
        if not args.no_browser:
            threading.Timer(0.45, lambda: webbrowser.open(URL + "/usage")).start()
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    run()
