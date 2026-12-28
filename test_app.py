"""Only synthetic data is used in these tests."""

import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import patch

import demo
import server as s


class App(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        srv = s.ThreadingHTTPServer(("127.0.0.1", 0), s.Handler)
        host = f"127.0.0.1:{srv.server_port}"
        self.base = "http://" + host
        config = patch.multiple(
            s,
            HOME=root,
            HOST=host,
            URL=self.base,
            reader=None,
            book=s.ledger.build(s.Reader, s.visible, s.files, s.catalog),
        )
        config.start()
        self.addCleanup(config.stop)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        self.header = {"X-Lens-Local": s.KEY}

    def req(self, path, headers=None):
        request = urllib.request.Request(
            self.base + path, headers=self.header if headers is None else headers
        )
        with urllib.request.urlopen(request, timeout=10) as res:
            return res.read()

    def test_empty(self):
        self.assertEqual(json.loads(self.req("/api/catalog")), [])
        self.assertEqual(json.loads(self.req("/api/usage"))["rows"], [])

    def test_demo(self):
        demo.generate(s.HOME)
        self.assertIn(s.KEY.encode(), self.req("/usage"))
        d = json.loads(self.req("/api/usage"))
        self.assertEqual(len(d["sessions"]), 8)
        self.assertNotIn("messages", str(d))
        row = d["rows"][0]
        q = f"?id={row['id']}&i={row['i']}&day={row['day']}"
        t = json.loads(self.req("/api/thread" + q))
        det = json.loads(self.req("/api/detail" + q))
        self.assertEqual(det["messages"][0]["text"], t["turn"]["q"])
        self.assertEqual(row["peak"], max(a[-1] for a in det["events"]))
        self.assertEqual(row["a"][4], sum(a[-1] for a in det["events"]))

    def test_access(self):
        for path, h, status in [
            ("/api/catalog", {}, 403),
            ("/api/catalog", dict(self.header, Origin="https://example.org"), 403),
            ("/api/catalog", dict(self.header, Host="example.org"), 403),
            ("/api/thread?id=../", self.header, 404),
            ("/api/config", self.header, 404),
        ]:
            with self.assertRaises(urllib.error.HTTPError) as e:
                self.req(path, h)
            e.exception.close()
            self.assertEqual(e.exception.code, status)


if __name__ == "__main__":
    unittest.main()
