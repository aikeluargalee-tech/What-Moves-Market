"""Launch: python run.py [port]  ->  http://127.0.0.1:8791

Environment overrides (handy for Docker/systemd): BFD_HOST, BFD_PORT, BFD_TOKEN.
"""
import json
import os
import sys
from pathlib import Path

from bfd.server import serve

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

if __name__ == "__main__":
    cfg = json.loads((Path(__file__).parent / "config.json").read_text())
    if os.environ.get("BFD_HOST"):
        cfg["host"] = os.environ["BFD_HOST"]
    if os.environ.get("BFD_PORT"):
        cfg["port"] = int(os.environ["BFD_PORT"])
    if len(sys.argv) > 1:
        cfg["port"] = int(sys.argv[1])
    serve(cfg)
