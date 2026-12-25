"""BTC News Radar public JSON reader (read-only; consumes published Pages JSON)."""
from __future__ import annotations

from datetime import datetime, timezone

from .http import get_json

DEFAULT_BASE = "https://aikeluargalee-tech.github.io/btc-news-radar/data"


def _parse_iso(ts: str | None) -> int | None:
    if not ts:
        return None
    try:
        return int(datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp() * 1000)
    except Exception:  # noqa: BLE001
        return None


def fetch_news(base_url: str = DEFAULT_BASE, now_ms: int | None = None, limit: int = 8) -> dict:
    """Fetch latest_news.json + collector_status.json and return normalized summary."""
    base = base_url.rstrip("/")
    news = get_json(f"{base}/latest_news.json", timeout=10)
    status = None
    try:
        status = get_json(f"{base}/collector_status.json", timeout=8)
    except Exception:  # noqa: BLE001
        pass

    cutoff_ms = (now_ms if now_ms is not None else int(datetime.now(timezone.utc).timestamp() * 1000)) + 300_000
    recent = []
    future_skipped = 0
    for it in news.get("items") or []:
        pub_ms = _parse_iso(it.get("published_at_utc")) or _parse_iso(it.get("first_seen_at_utc"))
        if pub_ms and pub_ms > cutoff_ms:
            future_skipped += 1
            continue
        src = it.get("source") or {}
        recent.append({
            "title": (it.get("title") or "(untitled)").replace("â€”", "—"),
            "publisher": (it.get("publisher") or src.get("name") or src.get("source_id") or "unknown").replace("â€”", "—"),
            "tier": src.get("tier") or "",
            "categories": it.get("category_candidates") or [],
            "url": it.get("canonical_url") or it.get("original_url") or "",
            "pub_ms": pub_ms,
            "commentary": bool(it.get("is_commentary_like")),
        })
    recent.sort(key=lambda x: x["pub_ms"] or 0, reverse=True)
    gen_ms = _parse_iso(news.get("generated_at_utc"))
    overall = (status or {}).get("overall_status") or news.get("collector_status") or "UNKNOWN"
    return {
        "overall_status": overall,
        "generated_ms": gen_ms,
        "healthy_sources": (status or {}).get("healthy_sources_count"),
        "enabled_sources": (status or {}).get("enabled_sources_count"),
        "failed_sources": (status or {}).get("failed_sources_count"),
        "stale_warning": bool((status or {}).get("stale_warning")),
        "items": recent[:limit],
        "future_skipped": future_skipped,
    }
