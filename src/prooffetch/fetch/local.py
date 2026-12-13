"""Fetchers turn a URL into a parsed page. The agent never touches the network itself.

`LocalFetcher` fetches in-process behind the SSRF guard: every URL and every
redirect hop must resolve to a public address, and must stay on the sites the
request is allowed to read.
A sandboxed fetcher (the page fetched and parsed inside an isolated sandbox with
an egress allowlist) plugs in through the same `fetch(url, timeout)` method.
"""

from __future__ import annotations

import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Protocol

from . import page as pagemod
from .guard import BlockedURL, check_url

MAX_BYTES = 3_000_000
MAX_REDIRECTS = 5
USER_AGENT = "Mozilla/5.0 (compatible; ProofFetch/0.1; +https://github.com/macreat/prooffetch)"


def log(*args):
    print(time.strftime("%H:%M:%S"), "[fetch]", *args, file=sys.stderr, flush=True)


class Fetcher(Protocol):
    def fetch(self, url: str, timeout: float) -> dict | None:
        """Return {"url", "title", "text", "links"} or None. Never raises."""


def site_of(url: str) -> str:
    host = (urllib.parse.urlsplit(url).hostname or "").lower()
    return host[4:] if host.startswith("www.") else host


class _GuardedRedirects(urllib.request.HTTPRedirectHandler):
    def __init__(self, check):
        self.check = check

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        self.check(newurl)  # raises BlockedURL: the hop is never followed
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class LocalFetcher:
    def __init__(self, allowed_sites: set[str] | None = None, trusted_hosts: frozenset[str] = frozenset()):
        # allowed_sites: None means "any public site"; otherwise hosts (without www.) the request may read.
        self.allowed_sites = allowed_sites
        self.trusted_hosts = trusted_hosts
        self.blocked: list[str] = []

    def check(self, url: str) -> str:
        if self.allowed_sites is not None and site_of(url) not in self.allowed_sites:
            raise BlockedURL(f"{site_of(url)} is outside the allowed sites {sorted(self.allowed_sites)}")
        return check_url(url, self.trusted_hosts)

    def fetch(self, url: str, timeout: float) -> dict | None:
        try:
            self.check(url)
            opener = urllib.request.build_opener(_GuardedRedirects(self.check))
            opener.addheaders = []
            req = urllib.request.Request(url, headers={
                "User-Agent": USER_AGENT,
                "Accept": "text/html,application/pdf,text/plain;q=0.9,*/*;q=0.5",
            })
            with opener.open(req, timeout=max(0.5, timeout)) as r:
                final = r.geturl()
                ctype = r.headers.get("Content-Type") or ""
                raw = r.read(MAX_BYTES)
        except BlockedURL as e:
            log(f"blocked {url}: {e}")
            self.blocked.append(f"{url}: {e}")
            return None
        except (urllib.error.URLError, OSError, ValueError) as e:
            log(f"fetch {url}: {e}")
            return None
        return pagemod.parse(final, ctype, raw)
