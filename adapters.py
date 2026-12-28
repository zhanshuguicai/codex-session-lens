"""Opt-in usage-only input adapters. Do not retain message bodies."""

import hashlib
import json
import re
import threading
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from ledger import date


def identifier(s):
    return hashlib.sha256(s.encode()).hexdigest()[:24]


def number(val):
    if val is None:
        return 0
    if type(val) != int or not 0 <= val <= 10**12:
        raise ValueError("invalid token count")
    return val


def label(s):
    if (
        not isinstance(s, str)
        or not re.fullmatch(r"[A-Za-z0-9._:/-]{1,100}", s)
        or re.match(r"(sk-|gh[pousr]_)", s)
    ):
        return "unknown"
    return s


def claude(o):
    if o.get("type") != "assistant":
        return
    msg = o["message"]
    u = msg.get("usage")
    if not u or msg.get("model") == "<synthetic>":
        return
    w = u.get("cache_creation") or {}
    long = number(w.get("ephemeral_1h_input_tokens"))
    short = number(w.get("ephemeral_5m_input_tokens"))
    created = number(u.get("cache_creation_input_tokens"))
    short += max(0, created - short - long)
    return dict(
        source="Claude Code",
        timestamp=o["timestamp"],
        session_id=o["sessionId"],
        request_id=o.get("requestId") or msg.get("id") or o.get("uuid"),
        model=msg.get("model"),
        input_tokens=u.get("input_tokens"),
        cache_read_tokens=u.get("cache_read_input_tokens"),
        cache_write_tokens=short,
        cache_write_long_tokens=long,
        output_tokens=u.get("output_tokens"),
    )


def standard(o):
    if not all(
        x in o
        for x in (
            "source",
            "session_id",
            "request_id",
            "timestamp",
            "model",
            "input_tokens",
            "output_tokens",
        )
    ):
        raise ValueError("missing field")
    return dict(o, source="JSONL / " + label(o["source"]))


def normalize(o):
    src = o["source"]
    stamp = date(o["timestamp"])
    if not all(
        isinstance(o.get(k), str) and o[k] for k in ("session_id", "request_id")
    ):
        raise ValueError("ids")
    i, c, w, l, out, think = [
        number(o.get(k))
        for k in [
            "input_tokens",
            "cache_read_tokens",
            "cache_write_tokens",
            "cache_write_long_tokens",
            "output_tokens",
            "reasoning_tokens",
        ]
    ]
    if think > out:
        raise ValueError("reasoning is included in output")
    inp = i + c + w + l
    sid = "ext-" + identifier(src + "\0" + o["session_id"])
    key = identifier(src + "\0" + o["request_id"])
    a = [inp, c, out, think, inp + out]
    return key, (sid, src, stamp, a, [label(o.get("model")), inp, c, out, w, l])


class MeterFile:
    def __init__(self):
        self.entries = {}
        self.skipped = 0
        self.pos = 0
        self.mtime = 0

    def refresh(self, path, convert):
        st = path.stat()
        if self.pos == st.st_size and self.mtime == st.st_mtime_ns:
            return
        if st.st_size <= self.pos:
            self.__init__()
        with path.open("rb") as f:
            f.seek(self.pos)
            while True:
                raw = f.readline(8 * 1024 * 1024)
                if not raw:
                    break
                if not raw.endswith(b"\n"):
                    if len(raw) == 8388608:
                        while raw and not raw.endswith(b"\n"):
                            raw = f.readline(1048576)
                        if not raw:
                            break
                        self.pos = f.tell()
                        self.skipped += 1
                        continue
                    # Accept a finished final JSON record even if the producer omitted LF.
                    try:
                        json.loads(raw)
                    except ValueError:
                        break
                self.pos = f.tell()
                if not raw.strip() or convert is claude and b'"assistant"' not in raw:
                    continue
                try:
                    row = convert(json.loads(raw))
                    if not row:
                        continue
                    key, entry = normalize(row)
                    self.entries[key] = entry
                except (
                    KeyError,
                    ValueError,
                    TypeError,
                    AttributeError,
                    OverflowError,
                    OSError,
                ):
                    self.skipped += 1
        self.mtime = st.st_mtime_ns


class Meter:
    def __init__(self, root=None, events=()):
        self.root = root
        self.events = events
        self.files = {}
        self.details = {}
        self.lock = threading.Lock()

    def merge(self, base):
        if not self.root and not self.events:
            return base
        with self.lock:
            paths = {Path(p): standard for p in self.events}
            fail = 0
            if self.root:
                if not self.root.is_dir():
                    fail += 1
                for p in self.root.rglob("*.jsonl"):
                    if (
                        p.is_file()
                        and p.resolve().is_relative_to(self.root.resolve())
                        and not p.is_symlink()
                    ):
                        paths[p] = claude
            entries = {}
            invalid = 0
            self.files = {p: v for p, v in self.files.items() if p in paths}
            for p, fn in sorted(paths.items()):
                try:
                    f = self.files.setdefault(p, MeterFile())
                    f.refresh(p, fn)
                    invalid += f.skipped
                    for key, entry in f.entries.items():
                        if key not in entries or datetime.fromisoformat(
                            entry[2]
                        ) >= datetime.fromisoformat(entries[key][2]):
                            entries[key] = entry
                except OSError:
                    fail += 1
            sessions = dict(base["sessions"])
            rows = list(base["rows"])
            details = {}
            sets = defaultdict(list)
            for key, (sid, src, stamp, a, bill) in entries.items():
                sessions[sid] = dict(
                    id=sid, title=src + " · " + sid[-6:], archive=False, source=src
                )
                sets[sid, stamp[:10]].append([stamp, *a, bill])
            for (sid, d), items in sets.items():
                items.sort()
                idx = int(d.replace("-", ""))
                details[sid, idx, d] = items
                rows.append(
                    dict(
                        id=sid,
                        i=idx,
                        day=d,
                        ts=items[-1][0],
                        has=False,
                        meter=True,
                        n=len(items),
                        peak=max(e[5] for e in items),
                        a=[sum(x[j] for x in items) for j in range(1, 6)],
                        bill=[e[6] for e in items],
                    )
                )
            self.details = details
            return dict(
                base,
                sessions=sessions,
                rows=rows,
                failed=base["failed"] + fail,
                skipped=base["skipped"] + invalid,
                external=len(entries),
            )

    def detail(self, key, index, d):
        with self.lock:
            return dict(messages=[], events=self.details.get((key, index, d), []))
