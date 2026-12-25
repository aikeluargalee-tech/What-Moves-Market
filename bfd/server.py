"""Stdlib HTTP server + background collector threads."""
from __future__ import annotations

import json
import os
import sys
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import collectors as C
from .auth import LOGIN_PAGE, check_request, cookie_header, is_loopback
from .http import get_json

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "bfd" / "static"

# Evidence-stack layers from the articles: (key, label, principal question, card names feeding it)
LAYERS = [
    ("macro", "Macro", "Is the environment favourable?", ["macro", "exhaustion"]),
    ("onchain", "On-chain", "Are holders accumulating or distributing?", ["onchain"]),
    ("etf", "ETF", "Is investment demand strengthening?", ["etf"]),
    ("derivs", "Derivatives", "Is the market dangerously leveraged?", ["derivs", "liqs"]),
    ("technical", "Technical", "Where are the critical levels?", ["technical"]),
    ("orderflow", "Order flow", "What are buyers and sellers doing right now?", ["orderflow", "book"]),
    ("eac", "EAC", "Can the move sustain itself?", ["eac", "ccam"]),
]
SLOW = {"macro", "onchain", "etf", "technical"}
RANK = {"red": 3, "yellow": 2, "green": 1, "grey": 0}


class Store:
    def __init__(self):
        self.lock = threading.Lock()
        self.cards: dict[str, dict] = {}

    def put(self, name, card=None, error=None):
        with self.lock:
            prev = self.cards.get(name, {})
            if error:
                prev = dict(prev)
                prev["error"] = error
                prev["error_ts"] = C.now_ms()
                self.cards[name] = prev
            else:
                card = dict(card)
                card["ts"] = C.now_ms()
                card["error"] = None
                self.cards[name] = card

    def snapshot(self):
        with self.lock:
            return json.loads(json.dumps(self.cards))


def runner(name, fn, interval, ctx, store):
    while True:
        try:
            store.put(name, fn(ctx))
        except Exception as e:  # noqa: BLE001
            store.put(name, error=f"{type(e).__name__}: {e}")
            if ctx.cfg.get("debug"):
                traceback.print_exc()
        time.sleep(interval)


def build_state(ctx, store):
    cards = store.snapshot()
    now = C.now_ms()
    for c in cards.values():
        c["age_s"] = (now - c["ts"]) / 1000 if c.get("ts") else None
    layers = []
    for key, label, q, names in LAYERS:
        tones = []
        for n in names:
            c = cards.get(n)
            if c and c.get("tone"):
                # a card that has not refreshed for 5 intervals is stale
                limit = C.COLLECTORS[n][1] * 5 + 30
                tones.append("grey" if (c.get("age_s") or 1e9) > limit and n not in ("etf",) else c["tone"])
        t = "grey"
        if tones:
            real = [x for x in tones if x != "grey"]
            t = max(real, key=lambda x: RANK[x]) if real else "grey"
        layers.append({"key": key, "label": label, "question": q, "tone": t})
    lt = {l["key"]: l["tone"] for l in layers}
    slow_green = sum(1 for k in SLOW if lt[k] == "green")
    fast_bad = [k for k in ("orderflow", "eac") if lt[k] == "red"]
    divergence = None
    if slow_green >= 3 and fast_bad:
        divergence = ("Divergence: slow layers (macro/on-chain/ETF/technical) are mostly supportive but "
                      f"{' and '.join(fast_bad)} is adverse. The broader thesis may be intact while the immediate move is vulnerable.")
    price = (cards.get("orderflow") or {}).get("price")
    return {"now": now, "price": price, "layers": layers, "cards": cards, "divergence": divergence,
            "eac_state": ctx.eac_state, "suggested_resistance": (cards.get("technical") or {}).get("suggested_resistance"),
            "candidates": (cards.get("technical") or {}).get("candidates") or []}


def make_handler(ctx, store):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):  # quiet
            pass

        def _send(self, code, body, ctype="application/json"):
            b = body if isinstance(body, bytes) else body.encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(b)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(b)

        def _gate(self) -> bool:
            """True if the request may proceed; otherwise a response has already been sent."""
            verdict, clean = check_request(TOKEN, self.headers, self.path)
            if verdict == "ok":
                return True
            if verdict == "set_cookie":
                secure = self.headers.get("X-Forwarded-Proto", "") == "https"
                self.send_response(302)
                self.send_header("Set-Cookie", cookie_header(TOKEN, secure))
                self.send_header("Location", clean)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return False
            time.sleep(0.5)  # slow down guessing
            if self.path.startswith("/api/"):
                self._send(401, json.dumps({"error": "unauthorised"}))
            else:
                self._send(401, LOGIN_PAGE, "text/html; charset=utf-8")
            return False

        def do_GET(self):
            if self.path == "/healthz":
                return self._send(200, "ok", "text/plain")
            if not self._gate():
                return
            if self.path.startswith("/api/state"):
                return self._send(200, json.dumps(build_state(ctx, store)))
            if self.path in ("/", "/index.html"):
                return self._send(200, (STATIC / "index.html").read_bytes(), "text/html; charset=utf-8")
            return self._send(404, "not found", "text/plain")

        def do_POST(self):
            if not self._gate():
                return
            n = min(int(self.headers.get("Content-Length") or 0), 4096)
            try:
                body = json.loads(self.rfile.read(n) or b"{}")
            except Exception:  # noqa: BLE001
                return self._send(400, json.dumps({"error": "bad json"}))
            if self.path == "/api/eac/arm":
                try:
                    r = float(body["resistance"])
                    assert r > 0
                except Exception:  # noqa: BLE001
                    return self._send(400, json.dumps({"error": "resistance must be a positive number"}))
                ctx.arm(r)
                return self._send(200, json.dumps({"ok": True}))
            if self.path == "/api/eac/disarm":
                ctx.disarm()
                return self._send(200, json.dumps({"ok": True}))
            if self.path == "/api/ccam/clear":
                ctx.clear_ccam()
                return self._send(200, json.dumps({"ok": True}))
            return self._send(404, json.dumps({"error": "not found"}))
    return H


TOKEN: str | None = None


def serve(cfg):
    global TOKEN
    TOKEN = os.environ.get("BFD_TOKEN") or cfg.get("auth_token") or None
    if not is_loopback(cfg["host"]) and not TOKEN and os.environ.get("BFD_ALLOW_INSECURE") != "1":
        sys.exit("Refusing to listen on a non-loopback address without an access token.\n"
                 "Set BFD_TOKEN (e.g. python -c \"import secrets;print(secrets.token_urlsafe(32))\"), "
                 "or BFD_ALLOW_INSECURE=1 if a reverse proxy/VPN already protects it.")
    ctx = C.Ctx(cfg, ROOT)
    try:
        d = get_json(f"{C.OKX}/public/instruments", {"instType": "SWAP", "instId": cfg["okx_inst"]})
        ctx.ctval = float(d["data"][0]["ctVal"])
    except Exception:  # noqa: BLE001
        pass
    store = Store()
    for name, (fn, interval) in C.COLLECTORS.items():
        threading.Thread(target=runner, args=(name, fn, interval, ctx, store), daemon=True, name=name).start()
    srv = ThreadingHTTPServer((cfg["host"], cfg["port"]), make_handler(ctx, store))
    print(f"BTC Factor Dashboard: http://{cfg['host']}:{cfg['port']}  "
          f"[{'token required' if TOKEN else 'no auth'}]  (Ctrl+C to stop)", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
