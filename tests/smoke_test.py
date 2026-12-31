"""Standard-library smoke test for the local static server."""

import importlib.util
import threading
from urllib.request import urlopen


def main() -> None:
    spec = importlib.util.spec_from_file_location("demo_server", "server.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    server = module.ThreadingHTTPServer(("127.0.0.1", 0), module.DemoRequestHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        port = server.server_address[1]
        health = urlopen(f"http://127.0.0.1:{port}/api/health", timeout=3).read().decode("utf-8")
        index = urlopen(f"http://127.0.0.1:{port}/", timeout=3).read().decode("utf-8")
        app = urlopen(f"http://127.0.0.1:{port}/static/app.js", timeout=3).read().decode("utf-8")
        assert '"ok": true' in health
        assert "社区善意安防" in index
        assert "function renderAll" in app
        print("smoke test passed")
    finally:
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    main()
