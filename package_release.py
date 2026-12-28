"""Build an allowlisted source snapshot and Windows x64 portable release."""

import hashlib
import io
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DIST = ROOT / "dist"
VERSION = "1.1.0"
RUNTIME = "https://www.python.org/ftp/python/3.14.11/python-3.14.11-embed-amd64.zip"
SHA = "52b9775fe08eb7344068fb2ea161482cd78fdccbbe921603271cd60aaaec5964"
BASE = f"codex-session-lens-{VERSION}"
APP = "server.py adapters.py prices.js PRICING.md Multi.cmd examples/usage.jsonl demo.py ledger.py style.css app.js usage.css usage.js index.html usage.html Start.cmd Demo.cmd README.md AGENTS.md THIRD_PARTY.md docs/dashboard.png docs/timeline.png".split()
SOURCES = "test_meter.py test_prices.js test_view.py test_ledger.py test_app.py package_release.py .gitignore .gitattributes".split()


def package(portable):
    name = BASE + ("-windows-x64" if portable else "-source")
    dest = DIST / (name + ".zip")
    with zipfile.ZipFile(
        dest, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=8
    ) as z:
        for filename in APP + ([] if portable else SOURCES):
            data = (ROOT / filename).read_bytes()
            if filename.endswith(".cmd"):
                data = data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
            z.writestr(name + "/" + filename, data)
        if portable:
            cache = DIST / "embed.zip"
            if not cache.exists():
                with urllib.request.urlopen(RUNTIME, timeout=100) as r:
                    cache.write_bytes(r.read())
            data = cache.read_bytes()
            if hashlib.sha256(data).hexdigest() != SHA:
                raise ValueError("Python archive SHA-256 mismatch")
            with zipfile.ZipFile(io.BytesIO(data)) as runtime:
                for f in runtime.namelist():
                    b = runtime.read(f)
                    if f == "python314._pth":
                        b += b"\r\n..\r\n"
                    z.writestr(name + "/runtime/" + f, b)
    return dest


if __name__ == "__main__":
    DIST.mkdir(exist_ok=True)
    artifacts = [package(False), package(True)]
    sums = "".join(
        hashlib.sha256(p.read_bytes()).hexdigest() + "  " + p.name + "\n"
        for p in artifacts
    )
    (DIST / "SHA256SUMS.txt").write_text(sums, encoding="ascii", newline="\n")
    print(sums)
