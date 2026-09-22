"""Pushover alerts."""

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from typing import Optional

from timeutil import is_overnight_pt, pretty_pt

PUSHOVER_URL = "https://api.pushover.net/1/messages.json"

NORMAL = 0
EMERGENCY = 2  # Pushover's "critical": repeats until acknowledged, can bypass quiet hours


def choose_priority(product_priority: str, when: datetime) -> int:
    """Critical for high-priority items between 11pm and 7am PT, normal otherwise."""
    if product_priority == "high" and is_overnight_pt(when):
        return EMERGENCY
    return NORMAL


class Pushover:
    def __init__(self, token: Optional[str] = None, user: Optional[str] = None,
                 retry: Optional[int] = None, expire: Optional[int] = None):
        self.token = token or os.environ.get("PUSHOVER_TOKEN", "")
        self.user = user or os.environ.get("PUSHOVER_USER", "")
        # Emergency priority: re-alert every `retry` seconds for up to `expire` seconds.
        self.retry = retry or int(os.environ.get("PUSHOVER_EMERGENCY_RETRY", "60"))
        self.expire = expire or int(os.environ.get("PUSHOVER_EMERGENCY_EXPIRE", "1800"))

    @property
    def configured(self) -> bool:
        return bool(self.token and self.user)

    def send(self, title: str, message: str, url: str, url_title: str, priority: int) -> None:
        if not self.configured:
            raise RuntimeError("PUSHOVER_TOKEN / PUSHOVER_USER not set")
        fields = {
            "token": self.token,
            "user": self.user,
            "title": title[:250],
            "message": message[:1024],
            "url": url[:512],
            "url_title": url_title[:100],
            "priority": str(priority),
        }
        if priority == EMERGENCY:
            fields["retry"] = str(max(30, self.retry))
            fields["expire"] = str(min(10800, self.expire))
        data = urllib.parse.urlencode(fields).encode()

        # A missed restock alert is the costliest failure here, so allow two quick
        # retries to Pushover (never to Target) on network errors / 5xx.
        last_error = None
        for delay in (0, 5, 15):
            if delay:
                time.sleep(delay)
            try:
                req = urllib.request.Request(PUSHOVER_URL, data=data, method="POST")
                with urllib.request.urlopen(req, timeout=20) as resp:
                    body = json.loads(resp.read() or b"{}")
                    if body.get("status") == 1:
                        return
                    raise RuntimeError(f"Pushover rejected message: {body}")
            except urllib.error.HTTPError as e:
                detail = e.read().decode("utf-8", "replace")[:300]
                last_error = RuntimeError(f"Pushover HTTP {e.code}: {detail}")
                if e.code < 500:
                    raise last_error from e  # bad token/user etc.; retrying won't help
            except (urllib.error.URLError, TimeoutError, OSError) as e:
                last_error = RuntimeError(f"Pushover network error: {e}")
        raise last_error

    def send_restock(self, name: str, url: str, product_priority: str, when: datetime) -> int:
        priority = choose_priority(product_priority, when)
        self.send(
            title=f"In stock: {name}",
            message=f"{name} is available online at Target (seen {pretty_pt(when)}).",
            url=url,
            url_title="Open on Target",
            priority=priority,
        )
        return priority
