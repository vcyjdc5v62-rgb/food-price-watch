import json
import os
import sys
import threading
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

BASE = Path(__file__).parent
PORT = int(os.environ.get("PORT", "8000"))
CLIENT_ID = os.environ.get("YAHOO_CLIENT_ID", "")
CACHE_TTL = 1 * 3600  # remote snapshot refreshes at most hourly

VC_SID = os.environ.get("VC_SID", "3789335")
VC_PID = os.environ.get("VC_PID", "892759628")
VC_BASE = "https://ck.jp.ap.valuecommerce.com/servlet/referral"
GITHUB_PRICES_URL = "https://raw.githubusercontent.com/vcyjdc5v62-rgb/food-price-watch/main/prices.json"


def affiliate_url(url):
    if not url or url.startswith(VC_BASE):
        return url
    return f"{VC_BASE}?sid={VC_SID}&pid={VC_PID}&vc_url={urllib.parse.quote(url, safe='')}"


def with_affiliate_links(data):
    out = dict(data)
    items = []
    for it in data.get("items", []):
        it = dict(it)
        it["url"] = affiliate_url(it.get("url", ""))
        items.append(it)
    out["items"] = items
    return out

QUERIES = [
    ("米・穀物", "コシヒカリ 5kg"),
    ("乳製品・卵", "明治おいしい牛乳 900ml"),
    ("乳製品・卵", "生卵 10個入り"),
    ("パン", "食パン 6枚"),
    ("インスタント麺", "カップヌードル 日清"),
    ("お菓子", "ポテトチップス うすしお カルビー"),
    ("飲料", "コカ・コーラ 500ml 24本"),
    ("飲料", "伊右衛門 2L"),
    ("乳製品・卵", "明治ブルガリアヨーグルト"),
    ("大豆・納豆", "おかめ納豆"),
    ("冷凍食品", "味の素 冷凍餃子"),
    ("野菜・果物", "バナナ 訳あり"),
]

_cache = {"data": None, "at": 0}
_lock = threading.Lock()


def log(msg):
    print(msg, file=sys.stderr, flush=True)


def load_snapshot():
    try:
        return json.loads((BASE / "prices.json").read_text(encoding="utf-8"))
    except Exception:
        return {"source": "Yahoo!ショッピング 商品検索API", "fetched_at": "", "items": []}


def fetch_remote_snapshot():
    """Fetch the latest prices.json pushed to GitHub (public repo).
    Returns the parsed dict, or None on any failure (caller falls back
    to the local snapshot, so a GitHub outage never breaks the site)."""
    try:
        req = urllib.request.Request(GITHUB_PRICES_URL, headers={"User-Agent": "food-price-watch/1.0"})
        with urllib.request.urlopen(req, timeout=10) as r:
            data = json.loads(r.read().decode("utf-8"))
    except Exception as e:
        log(f"[remote] fetch failed: {type(e).__name__}: {e}")
        return None
    if not isinstance(data, dict) or not data.get("items") or not data.get("fetched_at"):
        log("[remote] fetched data invalid (no items/fetched_at); ignoring")
        return None
    return data


def fetch_prices():
    items = []
    for category, q in QUERIES:
        params = urllib.parse.urlencode(
            {"appid": CLIENT_ID, "query": q, "results": 5, "sort": "-score"}
        )
        url = "https://shopping.yahooapis.jp/ShoppingWebService/V3/itemSearch?" + params
        req = urllib.request.Request(url, headers={"User-Agent": "food-price-watch/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                data = json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            try:
                body = e.read().decode("utf-8", "replace")[:300]
            except Exception:
                body = ""
            log(f"[fetch] query={q!r} HTTP {e.code} {e.reason}: {body}")
            continue
        except Exception as e:
            log(f"[fetch] query={q!r} error: {type(e).__name__}: {e}")
            continue
        pick = None
        for h in data.get("hits", []):
            if h.get("inStock") and h.get("price"):
                pick = h
                break
        if pick:
            items.append(
                {
                    "category": category,
                    "query": q,
                    "name": pick.get("name", ""),
                    "price": pick.get("price"),
                    "store": (pick.get("seller") or {}).get("name", ""),
                    "url": pick.get("url", ""),
                    "jan_code": pick.get("janCode") or "",
                }
            )
        time.sleep(1.1)
    return {
        "source": "Yahoo!ショッピング 商品検索API",
        "fetched_at": time.strftime("%Y-%m-%d", time.localtime()),
        "items": items,
    }


def get_prices():
    now = time.time()
    with _lock:
        if _cache["data"] and now - _cache["at"] < CACHE_TTL:
            return _cache["data"]
        if CLIENT_ID:
            try:
                data = fetch_prices()
                if data["items"]:
                    _cache["data"], _cache["at"] = data, now
                    return data
                log("[prices] fetch completed but returned 0 items; serving snapshot")
            except Exception:
                log("[prices] fetch failed:\n" + traceback.format_exc())
        else:
            log("[prices] YAHOO_CLIENT_ID is not set; serving snapshot")
        remote = fetch_remote_snapshot()
        if remote:
            _cache["data"], _cache["at"] = remote, now
            return remote
        log("[prices] remote snapshot unavailable; serving local snapshot")
        _cache["data"] = load_snapshot()
        _cache["at"] = now
        return _cache["data"]


SECURITY_HEADERS = {
    "Content-Security-Policy": "default-src 'self'; script-src 'self' https://www.googletagmanager.com; style-src 'self'; img-src 'self' data: https://www.google-analytics.com; connect-src 'self' https://www.google-analytics.com https://region1.google-analytics.com https://analytics.google.com https://www.googletagmanager.com; frame-ancestors 'none'; base-uri 'self'",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
}

STATIC = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/styles.css": ("styles.css", "text/css; charset=utf-8"),
}


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, body, ctype):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        for k, v in SECURITY_HEADERS.items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urllib.parse.urlparse(self.path).path
        if path == "/health":
            return self._send(200, b"ok", "text/plain")
        if path == "/api/prices":
            body = json.dumps(with_affiliate_links(get_prices()), ensure_ascii=False).encode("utf-8")
            return self._send(200, body, "application/json; charset=utf-8")
        if path in STATIC:
            name, ctype = STATIC[path]
            f = BASE / name
            if f.exists():
                return self._send(200, f.read_bytes(), ctype)
        self._send(404, b"not found", "text/plain")

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    log(f"[startup] YAHOO_CLIENT_ID set: {bool(CLIENT_ID)} (length={len(CLIENT_ID)})")
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
