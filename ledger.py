"""In-memory index of local-day usage. Keeps offsets, never message text."""

import json
import threading
from collections import defaultdict
from datetime import datetime
from time import monotonic


def date(ts):
    dt = datetime.fromisoformat(ts)
    if not dt.tzinfo:
        raise ValueError("date lacks timezone")
    return dt.astimezone().isoformat(timespec="milliseconds")


def build(Reader, visible, files, catalog):
    class Slim(Reader):
        def __init__(self, path):
            super().__init__(path)
            self.start = 0
            self.extra = 0
            self.fork = False

        def new(self, ts):
            t = super().new(ts)
            t.update(uid=None, messages=[])
            return t

        def parse(self, o):
            p = o.get("payload", {})
            k = p.get("type") if isinstance(p, dict) else None
            if o["type"] == "turn_context":
                super().parse(o)
                return
            if o["type"] == "session_meta":
                self.fork = bool(p.get("forked_from_id"))
                return
            if o["type"] == "event_msg":
                if k == "task_started":
                    super().parse(o)
                    self.current["uid"] = p.get("turn_id")
                    return
                if k == "token_count":
                    if self.current is None:
                        self.new(o.get("timestamp", ""))
                    old = len(self.current["events"])
                    super().parse(o)
                    if old < len(self.current["events"]):
                        e = self.current["events"][-1]
                        try:
                            e["local"] = date(e["ts"])
                        except (ValueError, TypeError, OverflowError, OSError):
                            self.current["events"].pop()
                            self.extra += 1
                    return
                if k in ("turn_aborted", "task_complete") and self.current:
                    self.current["status"] = "结束"
            elif k == "message" and o["type"] == "response_item":
                if p.get("role") == "user" and visible(p):
                    t = self.current
                    if t is None or t["status"] != "进行中" or t["final"]:
                        t = self.new(o.get("timestamp", ""))
                    t["q"] = True
                    t["messages"].append((self.start, o.get("timestamp", "")))
                elif (
                    p.get("role") == "assistant"
                    and p.get("phase") in (None, "final_answer")
                    and self.current
                    and visible(p)
                ):
                    self.current["final"] = True

        def accept(self, b):
            self.start = self.pos - len(b)
            head = b[:220]
            return any(
                x in head
                for x in (
                    b'"session_meta"',
                    b'"turn_context"',
                    b'"token_count"',
                    b'"task_started"',
                    b'"task_complete"',
                    b'"turn_aborted"',
                    b'"message"',
                )
            )

    class Store:
        def __init__(self):
            self.items = {}
            self.lock = threading.Lock()
            self.ready = False
            self.progress = (0, 0)
            self.end = 0
            self.snapshot = {}

        def scan(self):
            paths = files()
            self.progress = (0, len(paths))
            fail = 0
            self.items = {k: v for k, v in self.items.items() if k in paths}
            for j, (key, (p, _)) in enumerate(paths.items()):
                try:
                    obj = self.items.get(key)
                    if obj is None or obj.path != p:
                        obj = self.items[key] = Slim(p)
                    obj.refresh()
                except OSError:
                    self.items.pop(key, None)
                    fail += 1
                self.progress = (j + 1, len(paths))
            self.snapshot = self.aggregate(fail)
            self.ready = True
            self.end = monotonic()

        def aggregate(self, fail):
            sessions = {o["id"]: o for o in catalog() if o["id"] in self.items}
            seen = set()
            dups = 0
            rows = []
            missing = 0
            invalid = 0
            empty = 0
            for key, r in sorted(
                self.items.items(), key=lambda kv: (kv[1].fork, kv[1].path.name)
            ):
                if key not in sessions:
                    continue
                invalid += r.extra + r.skipped
                for i, t in enumerate(r.turns):
                    grouped = defaultdict(list)
                    for n, e in enumerate(t["events"]):
                        e["kept"] = False
                        sig = (t["uid"], n, tuple(e["a"]))
                        if t["uid"] and sig in seen:
                            dups += 1
                            continue
                        if t["uid"]:
                            seen.add(sig)
                        e["kept"] = True
                        grouped[e["local"][:10]].append(
                            [e["local"], *e["a"], e["bill"]]
                        )
                    if not t["events"] and t["messages"]:
                        missing += 1
                        try:
                            grouped[date(t["messages"][0][1])[:10]] = []
                        except (ValueError, TypeError, OverflowError, OSError):
                            invalid += 1
                    for d, values in grouped.items():
                        a = [sum(x[j] for x in values) for j in range(1, 6)]
                        if not t["messages"]:
                            empty += len(values)
                        rows.append(
                            dict(
                                id=key,
                                i=i,
                                day=d,
                                ts=values[-1][0]
                                if values
                                else date(t["messages"][0][1]),
                                has=bool(t["messages"]),
                                n=len(values),
                                peak=max((x[5] for x in values), default=0),
                                bill=[x[6] for x in values],
                                a=a,
                            )
                        )
            return dict(
                sessions=sessions,
                rows=rows,
                duplicates=dups,
                skipped=invalid,
                missing=missing,
                unlinked=empty,
                failed=fail,
            )

        def get(self):
            with self.lock:
                if not self.ready or monotonic() - self.end > 4:
                    self.scan()
                return dict(
                    **self.snapshot,
                    today=datetime.now().date().isoformat(),
                    zone=datetime.now().astimezone().strftime("%Z %z"),
                )

        def detail(self, key, i, day):
            with self.lock:
                if key not in self.items or not 0 <= i < len(self.items[key].turns):
                    return {}
                r = self.items[key]
                t = r.turns[i]
                messages = []
                if (
                    not r.path.is_file()
                    or r.path.is_symlink()
                    or r.path.stat().st_size < r.pos
                ):
                    return {}
                with r.path.open("rb") as f:
                    for offset, ts in t["messages"]:
                        f.seek(offset)
                        o = json.loads(f.readline(4194304))
                        if o["timestamp"] == ts and o["payload"].get("role") == "user":
                            messages.append(dict(ts=ts, text=visible(o["payload"])))
                return dict(
                    messages=messages,
                    events=[
                        [e["local"], *e["a"], e["bill"]]
                        for e in t["events"]
                        if e.get("kept") and e["local"][:10] == day
                    ],
                )

    return Store()
