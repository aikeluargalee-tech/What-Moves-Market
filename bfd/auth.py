"""Optional shared-token access control for the dashboard server (stdlib only)."""
from __future__ import annotations

import hmac
import ipaddress
from http.cookies import SimpleCookie
from urllib.parse import parse_qs, urlsplit

COOKIE = "bfd_token"
LOGIN_PAGE = b"""<!doctype html><meta charset=utf-8><title>BTC Factor Monitor - sign in</title>
<body style="background:#0d1117;color:#e6edf3;font:15px system-ui;display:grid;place-items:center;height:100vh;margin:0">
<form method=get action=/ style="display:grid;gap:10px;width:320px"><b>BTC Factor Monitor</b>
<input name=token type=password placeholder="Access token" autofocus style="padding:8px;border-radius:6px;border:1px solid #2a3140;background:#161b22;color:#e6edf3">
<button style="padding:8px;border-radius:6px;border:1px solid #2a3140;background:#21262d;color:#e6edf3">Sign in</button></form></body>"""


def is_loopback(host: str) -> bool:
    if host in ("localhost", ""):
        return host == "localhost"
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def check_request(token: str | None, headers, path: str) -> tuple[str, str | None]:
    """Returns (verdict, clean_path).
    verdict: 'ok' (authorised) | 'set_cookie' (valid ?token= in URL: set cookie and redirect to clean_path) | 'denied'."""
    if not token:
        return "ok", None
    auth = headers.get("Authorization", "")
    if auth.startswith("Bearer ") and hmac.compare_digest(auth[7:].encode(), token.encode()):
        return "ok", None
    ck = SimpleCookie()
    try:
        ck.load(headers.get("Cookie", ""))
    except Exception:  # noqa: BLE001
        pass
    if COOKIE in ck and hmac.compare_digest(ck[COOKIE].value.encode(), token.encode()):
        return "ok", None
    parts = urlsplit(path)
    q = parse_qs(parts.query).get("token", [""])[0]
    if q and hmac.compare_digest(q.encode(), token.encode()):
        return "set_cookie", parts.path or "/"
    return "denied", None


def cookie_header(token: str, secure: bool) -> str:
    return f"{COOKIE}={token}; Path=/; HttpOnly; SameSite=Strict; Max-Age=2592000" + ("; Secure" if secure else "")
