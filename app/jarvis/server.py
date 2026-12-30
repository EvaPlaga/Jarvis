import argparse

import uvicorn

from .app import create_app


def main() -> None:
    parser = argparse.ArgumentParser(prog="python app")
    parser.add_argument("--netzwerk", action="store_true", help="auch für andere Geräte im WLAN erreichbar")
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args()
    uvicorn.run(create_app(), host="0.0.0.0" if args.netzwerk else "127.0.0.1", port=args.port)
