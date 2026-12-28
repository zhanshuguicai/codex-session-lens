import json
import tempfile
import unittest
from pathlib import Path

import server as s
from adapters import Meter


class Meters(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.f = self.folder / "example.jsonl"
        self.base = dict(sessions={}, rows=[], failed=0, skipped=0)

    def test_claude(self):
        o = dict(
            sessionId="private",
            type="assistant",
            requestId="req",
            timestamp="2026-12-18T13:00:00Z",
            message=dict(
                content=["secret"],
                model="claude-opus-5-5",
                usage=dict(
                    input_tokens=10,
                    cache_creation_input_tokens=4,
                    cache_creation=dict(
                        ephemeral_1h_input_tokens=3, ephemeral_5m_input_tokens=1
                    ),
                    cache_read_input_tokens=5,
                    output_tokens=3,
                ),
            ),
        )
        first = json.dumps(o)
        o["message"]["usage"]["output_tokens"] = 9
        self.f.write_text(first + "\n" + json.dumps(o) + "\n", encoding="utf8")
        m = Meter(self.folder)
        d = m.merge(self.base)
        self.assertEqual(d["external"], 1)
        self.assertEqual(d["rows"][0]["a"], [19, 5, 9, 0, 28])
        self.assertEqual(d["rows"][0]["bill"][0][-2:], [1, 3])
        self.assertNotIn("private", str(d))
        self.assertNotIn("secret", str(d))

    def test_custom(self):
        self.f.write_bytes(
            (Path(__file__).parent / "examples/usage.jsonl").read_bytes()
        )
        m = Meter(None, [self.f])
        d = m.merge(self.base)
        self.assertEqual(d["rows"][0]["a"], [10000, 3000, 900, 200, 10900])
        with self.f.open("ab") as f:
            f.write(b"bad input\n")
        self.assertEqual(m.merge(self.base)["skipped"], 1)

    def test_model(self):
        items = [
            dict(type="event_msg", payload=dict(type="task_started")),
            dict(
                type="response_item",
                payload=dict(
                    type="message",
                    role="user",
                    content=[dict(type="input_text", text="test")],
                ),
            ),
        ]
        for i in range(2):
            items.extend(
                [
                    dict(type="turn_context", payload=dict(model=f"m-{i}")),
                    dict(
                        type="event_msg",
                        payload=dict(
                            type="token_count",
                            info=dict(
                                last_token_usage=dict(
                                    input_tokens=7, output_tokens=2, total_tokens=9
                                ),
                                total_token_usage=dict(total_tokens=9 * (i + 1)),
                            ),
                        ),
                    ),
                ]
            )
        self.f.write_text(
            "".join(
                json.dumps(dict(x, timestamp="2026-12-25T11:30:00Z")) + "\n"
                for x in items
            ),
            encoding="utf8",
        )
        r = s.Reader(self.f)
        r.refresh()
        self.assertEqual([b[0] for b in r.view()["turns"][0]["bill"]], ["m-0", "m-1"])
        store = s.ledger.build(
            s.Reader, s.visible, lambda: {"a": (self.f, False)}, lambda: [dict(id="a")]
        )
        self.assertEqual(store.get()["rows"][0]["bill"], r.view()["turns"][0]["bill"])
