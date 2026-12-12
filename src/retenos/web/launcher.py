"""Start the web UI on demand, or reuse one that is already running."""

from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.request
import webbrowser

import uvicorn

from retenos.service import Retenos
from retenos.web.app import create_app, instance_id

HOST = "127.0.0.1"
PORT_RANGE = 20

_lock = threading.Lock()
_running: dict[str, str] = {}


def _probe(port: int) -> str:
    """'free', 'self' (a Retenos UI for the same data), or 'busy'."""
    try:
        with urllib.request.urlopen(f"http://{HOST}:{port}/api/health", timeout=0.6) as resp:
            data = json.loads(resp.read().decode())
            return "self" if data.get("app") == "retenos" else "busy"
    except urllib.error.HTTPError:
        return "busy"
    except (urllib.error.URLError, ConnectionError, TimeoutError, OSError):
        return "free"
    except ValueError:
        return "busy"


def _same_instance(port: int, expected: str) -> bool:
    try:
        with urllib.request.urlopen(f"http://{HOST}:{port}/api/health", timeout=0.6) as resp:
            return json.loads(resp.read().decode()).get("instance") == expected
    except Exception:
        return False


def _server(service: Retenos, port: int) -> uvicorn.Server:
    # log_config=None keeps uvicorn off stdout, which the MCP stdio transport owns.
    config = uvicorn.Config(
        create_app(service),
        host=HOST,
        port=port,
        log_config=None,
        access_log=False,
        log_level="warning",
    )
    return uvicorn.Server(config)


def ensure_ui(service: Retenos, open_browser: bool = True) -> str:
    """Return the UI URL, starting a background server if none is running."""
    key = instance_id(service)
    with _lock:
        url = _running.get(key)
        if url is None:
            url = _find_or_start(service, key)
            _running[key] = url
    if open_browser:
        webbrowser.open(url)
    return url


def _find_or_start(service: Retenos, key: str) -> str:
    base = service.settings.port
    for port in range(base, base + PORT_RANGE):
        state = _probe(port)
        if state == "self" and _same_instance(port, key):
            return f"http://{HOST}:{port}/"
        if state != "free":
            continue
        server = _server(service, port)
        thread = threading.Thread(target=server.run, name="retenos-ui", daemon=True)
        thread.start()
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline and thread.is_alive():
            if server.started:
                return f"http://{HOST}:{port}/"
            time.sleep(0.05)
    raise RuntimeError(f"Could not start the web UI on ports {base}-{base + PORT_RANGE - 1}.")


def serve_forever(service: Retenos, open_browser: bool = True) -> None:
    """Run the UI in the foreground (the `retenos ui` command)."""
    key = instance_id(service)
    base = service.settings.port
    for port in range(base, base + PORT_RANGE):
        state = _probe(port)
        if state == "self" and _same_instance(port, key):
            url = f"http://{HOST}:{port}/"
            print(f"Retenos is already running at {url}")
            if open_browser:
                webbrowser.open(url)
            return
        if state == "free":
            url = f"http://{HOST}:{port}/"
            print(f"Retenos UI: {url}  (Ctrl+C to stop)")
            if open_browser:
                threading.Timer(0.8, webbrowser.open, args=(url,)).start()
            _server(service, port).run()
            return
    raise SystemExit(f"No free port in {base}-{base + PORT_RANGE - 1}.")
