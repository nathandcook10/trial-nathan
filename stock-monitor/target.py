"""Read-only Target availability lookups.

Target product pages load availability from Target's "RedSky" JSON API; we call
that same endpoint once per product per check instead of downloading the full
page. Nothing here logs in, adds to cart, or checks out.
"""

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any, Optional

REDSKY_BASE = "https://redsky.target.com/redsky_aggregations/v1/web/"
DEFAULT_ENDPOINT = "product_fulfillment_v1"
# Public key embedded in target.com's own page JavaScript. It changes rarely;
# if it stops working we re-read it from a product page (see find_api_key).
DEFAULT_API_KEY = "9f36aeafbe60771e321a7cc95a78140772ab3e96"

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/128.0 Safari/537.36"
)
TIMEOUT_SECONDS = 20

IN_STOCK_STATUSES = {"IN_STOCK", "LIMITED_STOCK", "PRE_ORDER_SELLABLE"}
OUT_OF_STOCK_STATUSES = {
    "OUT_OF_STOCK",
    "UNAVAILABLE",
    "PRE_ORDER_UNSELLABLE",
    "DISCONTINUED",
}

_TCIN_RE = re.compile(r"/A-(\d{5,10})(?:[/?#]|$)")
_API_KEY_RES = [
    re.compile(r'"apiKey"\s*:\s*"([0-9a-f]{40})"'),
    re.compile(r'\\"apiKey\\"\s*:\s*\\"([0-9a-f]{40})\\"'),
    re.compile(r"[?&]key=([0-9a-f]{40})"),
]


class TargetError(Exception):
    def __init__(self, message: str, http_status: Optional[int] = None):
        super().__init__(message)
        self.http_status = http_status


class RateLimited(TargetError):
    """429, or a 403 that looks like bot protection. Back off everything."""

    def __init__(self, message: str, http_status: int, retry_after: Optional[int]):
        super().__init__(message, http_status)
        self.retry_after = retry_after


class BadApiKey(TargetError):
    pass


@dataclass
class Availability:
    in_stock: Optional[bool]  # None = response had no status we understand
    status: Optional[str]
    http_status: int


def extract_tcin(url: str) -> str:
    """Target item id. '?preselect=' wins because it names the specific variant."""
    parsed = urllib.parse.urlparse(url)
    preselect = urllib.parse.parse_qs(parsed.query).get("preselect", [""])[0]
    if preselect.isdigit():
        return preselect
    m = _TCIN_RE.search(parsed.path)
    if not m:
        raise ValueError(f"Can't find a Target item id (/A-12345678) in URL: {url}")
    return m.group(1)


def _find_key(obj: Any, key: str) -> Any:
    """Depth-first search for the first value stored under `key`."""
    if isinstance(obj, dict):
        if key in obj:
            return obj[key]
        children = obj.values()
    elif isinstance(obj, list):
        children = obj
    else:
        return None
    for child in children:
        found = _find_key(child, key)
        if found is not None:
            return found
    return None


def classify_status(status: Optional[str]) -> Optional[bool]:
    if not status:
        return None
    s = status.upper()
    if s in IN_STOCK_STATUSES:
        return True
    if s in OUT_OF_STOCK_STATUSES:
        return False
    if "OUT_OF_STOCK" in s or "UNAVAILABLE" in s or "UNSELLABLE" in s:
        return False
    if s.startswith("IN_STOCK"):
        return True
    return None


def parse_online_availability(payload: dict) -> tuple:
    """Return (in_stock, raw_status) for online (ship-to-home) availability."""
    shipping = _find_key(payload, "shipping_options")
    status = shipping.get("availability_status") if isinstance(shipping, dict) else None
    if status is None:
        status = _find_key(payload, "availability_status")
    in_stock = classify_status(status)
    fulfillment = _find_key(payload, "fulfillment")
    if in_stock and isinstance(fulfillment, dict) and fulfillment.get("sold_out") is True:
        return False, f"{status}+SOLD_OUT"
    return in_stock, status


def _http_get(url: str, headers: dict) -> tuple:
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_SECONDS) as resp:
            return resp.status, resp.read().decode("utf-8", "replace"), resp.headers
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace") if e.fp else ""
        return e.code, body, e.headers
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise TargetError(f"network error: {e}") from e


def _mentions_api_key(body: str) -> bool:
    b = body[:1000].lower()
    return "api key" in b or "apikey" in b or '"key"' in b


def _retry_after(headers) -> Optional[int]:
    try:
        return int(headers.get("Retry-After")) if headers else None
    except (TypeError, ValueError):
        return None


class TargetClient:
    def __init__(self, api_key: str = DEFAULT_API_KEY, endpoint: str = DEFAULT_ENDPOINT,
                 zip_code: str = "", state: str = "", store_id: str = "",
                 http_get=_http_get):
        self.api_key = api_key
        self.endpoint = endpoint
        self.zip_code = zip_code
        self.state = state
        self.store_id = store_id
        self._http_get = http_get

    def _headers(self, referer: str, accept: str) -> dict:
        return {
            "User-Agent": USER_AGENT,
            "Accept": accept,
            "Accept-Language": "en-US,en;q=0.9",
            "Origin": "https://www.target.com",
            "Referer": referer,
        }

    def check(self, tcin: str, product_url: str) -> Availability:
        params = {
            "key": self.api_key,
            "tcin": tcin,
            "is_bot": "false",
            "channel": "WEB",
            "page": f"/p/A-{tcin}",
        }
        if self.zip_code:
            params["zip"] = self.zip_code
        if self.state:
            params["state"] = self.state
        if self.store_id:
            params["store_id"] = self.store_id
            params["required_store_id"] = self.store_id
        url = REDSKY_BASE + self.endpoint + "?" + urllib.parse.urlencode(params)
        status, body, headers = self._http_get(url, self._headers(product_url, "application/json"))

        if status == 429:
            raise RateLimited("rate limited (429)", status, _retry_after(headers))
        if status == 401 or (status in (400, 403) and _mentions_api_key(body)):
            raise BadApiKey(f"API key rejected ({status})", status)
        if status == 403:
            raise RateLimited("forbidden (403) - likely bot protection", status, _retry_after(headers))
        if status == 404:
            raise TargetError("item not found (404) - check the URL/TCIN", status)
        if status >= 400:
            raise TargetError(f"HTTP {status}: {body[:200]}", status)

        try:
            payload = json.loads(body)
        except json.JSONDecodeError as e:
            raise TargetError(f"non-JSON response: {body[:120]!r}", status) from e
        if payload.get("errors") and not payload.get("data"):
            raise TargetError(f"API error: {json.dumps(payload['errors'])[:200]}", status)

        in_stock, raw = parse_online_availability(payload)
        return Availability(in_stock=in_stock, status=raw, http_status=status)

    def find_api_key(self, product_url: str) -> Optional[str]:
        """Fetch one product page and read the API key Target's own JS uses."""
        status, body, _ = self._http_get(
            product_url, self._headers(product_url, "text/html,application/xhtml+xml")
        )
        if status >= 400:
            return None
        for rx in _API_KEY_RES:
            m = rx.search(body)
            if m:
                return m.group(1)
        return None
