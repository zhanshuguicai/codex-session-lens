# Runtime and attribution

The Windows x64 portable archive bundles the CPython 3.14.11 Windows embeddable distribution from the Python Software Foundation. See [release and checksums](https://www.python.org/downloads/release/python-31411/) and the bundled `runtime/LICENSE.txt` for license notices. The search path file `python314._pth` includes the parent application directory so the local modules are importable. Runtime binaries are unmodified.

The source archive contains no interpreter. Source execution uses the Python standard library. HTML, CSS and JavaScript run in your browser without CDN resources. The application is an independent viewer and is not an official OpenAI product.
