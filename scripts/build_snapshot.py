"""Build a static snapshot for GitHub Pages: runs every collector once and writes site/data/state.json + site/index.html.

Usage: python scripts/build_snapshot.py
Used by .github/workflows/pages.yml. Live-only features (EAC arming, order-book depth baseline) are not available in a snapshot.
"""
import json
import shutil
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from bfd import collectors as C  # noqa: E402
from bfd.http import get_json  # noqa: E402
from bfd.server import Store, build_state  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

cfg = json.loads((ROOT / "config.json").read_text())
ctx = C.Ctx(cfg, ROOT)
ctx.eac_state = {"resistance": None, "armed_ms": None, "anchor_ms": None, "anchor_close": None, "journaled": False}
try:
    ctx.ctval = float(get_json(f"{C.OKX}/public/instruments",
                               {"instType": "SWAP", "instId": cfg["okx_inst"]})["data"][0]["ctVal"])
except Exception as e:  # noqa: BLE001
    print("ctVal fallback:", e)

store = Store()


def run(name):
    fn, _ = C.COLLECTORS[name]
    try:
        store.put(name, fn(ctx))
        print("ok  ", name)
    except Exception as e:  # noqa: BLE001
        store.put(name, error=f"{type(e).__name__}: {e}")
        print("FAIL", name, e)


# order flow first (fills the 1m candle cache + perp buckets used by derivatives)
run("orderflow")
others = [n for n in C.COLLECTORS if n not in ("orderflow", "eac")]
threads = [threading.Thread(target=run, args=(n,)) for n in others]
[t.start() for t in threads]
[t.join() for t in threads]

state = build_state(ctx, store)
state["snapshot"] = True
state["generated_ms"] = C.now_ms()
state["cards"]["eac"] = {
    "tone": "grey", "phase": "snapshot", "headline": "Live-only: run the dashboard locally",
    "reading": "The event-anchored hour needs a running server to arm a resistance level and watch 1-minute closes. "
               "Run `python run.py` locally to use it.",
    "source": "n/a", "age_s": 0, "error": None,
}
for l in state["layers"]:
    if l["key"] == "eac":
        l["tone"] = "grey"

out = ROOT / "site"
(out / "data").mkdir(parents=True, exist_ok=True)
(out / "data" / "state.json").write_text(json.dumps(state))
shutil.copy(ROOT / "bfd" / "static" / "index.html", out / "index.html")
(out / ".nojekyll").write_text("")
print("snapshot written:", out)
