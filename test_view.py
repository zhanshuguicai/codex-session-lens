import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import server as s


class Cases(unittest.TestCase):
    def setUp(self):
        d = TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.f = Path(d.name) / "t"
        self.r = s.Reader(self.f)

    def line(self, k, kind="event_msg", **p):
        return (
            json.dumps(
                dict(
                    timestamp="2026-12-28T13:30:00Z",
                    type=kind,
                    payload=dict(type=k, **p),
                ),
                ensure_ascii=False,
            ).encode()
            + b"\n"
        )

    def add(self, *a):
        with self.f.open("ab") as f:
            f.write(b"".join(a))
        self.r.refresh()
        return self.r.view()

    def msg(self, txt, role="user", phase=None):
        return self.line(
            "message",
            "response_item",
            role=role,
            phase=phase,
            content=[
                {"type": "input_text" if role == "user" else "output_text", "text": txt}
            ],
        )

    def usage(self, tot):
        return self.line(
            "token_count",
            info={
                "total_token_usage": {"total_tokens": tot},
                "last_token_usage": dict(zip(s.USAGE, [12, 8, 4, 1, 16])),
            },
        )

    def test_multimessage(self):
        z = self.add(
            self.line("task_started"),
            self.msg("1"),
            self.usage(16),
            self.msg("2"),
            self.usage(16),
            self.usage(32),
            self.msg("ok", "assistant", "final_answer"),
            self.line("task_complete", last_agent_message="ok"),
            self.line("task_started"),
            self.msg("3"),
            self.usage(48),
        )
        self.assertEqual(z["totals"], [36, 24, 12, 3, 48])
        self.assertEqual(z["turns"][0]["q"], "1\n2")
        self.assertEqual(self.r.view(0)["turn"]["n"], 2)
        self.assertEqual(len(z["turns"]), 2)

    def test_increment(self):
        txt = self.msg("一条完整消息")
        self.assertFalse(self.add(txt[:-2])["turns"])
        self.assertEqual(self.add(txt[-2:])["turn"]["q"], "一条完整消息")
        self.assertEqual(self.add()["missing"], 1)

    def test_filter(self):
        z = self.add(
            self.msg("# AGENTS.md instructions\nHIDDEN"),
            self.msg("HIDDEN", "developer"),
            self.msg("HIDDEN", "system"),
            self.msg("ok"),
            self.msg("HIDDEN", "assistant", "analysis"),
            self.line("reasoning", "response_item", text="HIDDEN"),
            self.line(
                "custom_tool_call",
                "response_item",
                name="exec",
                call_id="a",
                input="HIDDEN tools.exec_command(README.md)",
            ),
            self.line(
                "custom_tool_call_output", "response_item", call_id="a", output="HIDDEN"
            ),
            self.msg("token=HIDDEN", "assistant", "final_answer"),
        )
        self.assertNotIn("HIDDEN", json.dumps(z))
        self.assertEqual(z["turn"]["refs"], ["README.md"])
        self.assertEqual(z["turn"]["events"][1]["state"], "已返回")

    def test_incomplete_and_reset(self):
        self.add(self.msg("a" * 500))
        self.f.write_bytes(self.msg("b"))
        self.r.refresh()
        self.assertEqual(self.r.view()["turn"]["q"], "b")

    def test_big(self):
        z = self.add(self.msg("start"), b"Q" * 4300000 + b"\n", self.msg("then"))
        self.assertEqual(z["skipped"], 1)
        self.assertEqual(z["turn"]["q"], "start\nthen")


if __name__ == "__main__":
    unittest.main()
