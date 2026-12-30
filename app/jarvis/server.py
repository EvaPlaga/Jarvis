import argparse
import threading
import time
import webbrowser

import uvicorn

from .app import create_app
from .auth import Auth


def main() -> None:
    parser = argparse.ArgumentParser(prog="python app")
    parser.add_argument("--netzwerk", action="store_true", help="auch für andere Geräte im WLAN erreichbar")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--browser", action="store_true", help="öffnet Jarvis nach dem Start im Browser")
    args = parser.parse_args()
    app = create_app()
    server = uvicorn.Server(uvicorn.Config(
        app, host="0.0.0.0" if args.netzwerk else "127.0.0.1", port=args.port))
    if args.browser:
        threading.Thread(target=open_browser, args=(server, app.state.auth, args.port), daemon=True).start()
    server.run()


def open_browser(server: uvicorn.Server, auth: Auth, port: int) -> None:
    while not server.started:
        time.sleep(0.1)
    # Der Teil nach # bleibt im Browser und wird nicht übertragen.
    code = f"#code={auth.setup_code}" if auth.needs_setup() else ""
    webbrowser.open(f"http://localhost:{port}/{code}")
