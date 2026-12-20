"""Tiny stdlib HTTP JSON client with mirror fallback."""
from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request

UA = {"User-Agent": "Mozilla/5.0 (btc-factor-dashboard; read-only)"}


def get_json(url: str, params: dict | None = None, timeout: float = 8.0, retries: int = 1):
    if params:
        url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
    last: Exception | None = None
    for _ in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as e:  # noqa: BLE001 - surface the last error to caller
            last = e
            time.sleep(0.4)
    raise last  # type: ignore[misc]


def get_json_mirrors(bases: list[str], path: str, params: dict | None = None, timeout: float = 6.0):
    """Try each base URL in order (e.g. Binance mirrors); first success wins."""
    last: Exception | None = None
    for b in bases:
        try:
            return get_json(b.rstrip("/") + path, params, timeout=timeout, retries=0)
        except Exception as e:  # noqa: BLE001
            last = e
    raise last  # type: ignore[misc]
