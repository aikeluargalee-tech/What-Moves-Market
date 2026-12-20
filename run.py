"""Launch: python run.py  ->  http://127.0.0.1:8765"""
import json
import sys
from pathlib import Path

from bfd.server import serve

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

if __name__ == "__main__":
    cfg = json.loads((Path(__file__).parent / "config.json").read_text())
    if len(sys.argv) > 1:
        cfg["port"] = int(sys.argv[1])
    serve(cfg)
