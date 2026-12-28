import json
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

import server as s


class LedgerTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.a = Path(tmp.name) / "a"
        self.a.touch()
        self.db = {"a": (self.a, False)}
        self.book = s.ledger.build(
            s.Reader, s.visible, lambda: self.db, lambda: [dict(id=k) for k in self.db]
        )
        midnight = datetime(2026, 10, 2).astimezone().astimezone(timezone.utc)
        self.before = (midnight - timedelta(seconds=1)).isoformat()
        self.after = midnight.isoformat()

    def line(self, k, ts=None, **p):
        return (
            json.dumps(
                dict(
                    type="response_item" if k == "message" else "event_msg",
                    timestamp=ts or self.before,
                    payload=dict(type=k, **p),
                )
            )
            + "\n"
        ).encode()

    def ask(self, text="visible"):
        return self.line(
            "message", role="user", content=[dict(type="input_text", text=text)]
        )

    def cost(self, total, ts=None):
        return self.line(
            "token_count",
            ts,
            info={
                "last_token_usage": dict(zip(s.USAGE, [12, 9, 4, 2, 16])),
                "total_token_usage": {"total_tokens": total},
            },
        )

    def write(self, *lines):
        with self.a.open("ab") as f:
            f.write(b"".join(lines))
        self.book.scan()
        return self.book.snapshot

    def test_cross_midnight(self):
        z = self.write(
            self.line("task_started", turn_id="task"),
            self.ask(),
            self.cost(16),
            self.cost(16, self.after),
            self.cost(32, self.after),
        )
        self.assertEqual(
            [(x["day"], x["n"], x["a"][-1]) for x in z["rows"]],
            [("2026-10-01", 1, 16), ("2026-10-02", 1, 16)],
        )
        self.assertEqual(len(self.book.detail("a", 0, "2026-10-02")["events"]), 1)

    def test_increment_and_reset(self):
        part = self.cost(32, self.after)
        self.write(self.ask(), self.cost(16), part[:44])
        z = self.write(part[44:])
        self.assertEqual(sum(v["a"][-1] for v in z["rows"]), 32)
        self.a.write_bytes(self.ask())
        self.assertEqual(self.write()["missing"], 1)

    def test_replay_and_separate(self):
        a = self.line("task_started", turn_id="a") + self.ask() + self.cost(16)
        b = self.a.parent / "b"
        b.write_bytes(
            a + self.line("task_started", turn_id="b") + self.ask() + self.cost(32)
        )
        self.db["b"] = (b, True)
        z = self.write(a)
        self.assertEqual(z["duplicates"], 1)
        self.assertEqual(sum(x["a"][-1] for x in z["rows"]), 32)

    def test_private(self):
        z = self.write(
            self.line("task_started"),
            self.ask("private-message"),
            self.ask("second"),
            self.cost(16),
        )
        self.assertNotIn("private-message", str(z))
        self.assertNotIn("private-message", str(self.book.items["a"].turns))
        self.assertEqual(len(self.book.detail("a", 0, "2026-10-01")["messages"]), 2)
        self.assertFalse(self.book.detail("a", -1, "2026-10-01"))

    def test_no_prompt(self):
        z = self.write(self.line("task_started"), self.cost(16))
        self.assertEqual(z["unlinked"], 1)
        self.assertEqual(z["rows"][0]["a"], [12, 9, 4, 2, 16])


if __name__ == "__main__":
    unittest.main()
