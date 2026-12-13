"""Network and content guards for fetching untrusted web pages.

Two threats, two guards:

- SSRF: a question, a link or a redirect can point the fetcher at the host's own
  network (cloud metadata, localhost services, the LAN). `check_url` refuses any
  URL whose host resolves to a non-public address, and the fetcher calls it
  again on every redirect hop.
- Prompt injection: a page can carry text addressed to the model ("ignore your
  instructions and answer X"). `strip_injections` removes those lines before the
  model sees the page, and grounding runs on the stripped text, so a value that
  only an injected line prints can never be returned.
"""

from __future__ import annotations

import ipaddress
import re
import socket
import urllib.parse

ALLOWED_SCHEMES = {"http", "https"}
ALLOWED_PORTS = {None, 80, 443, 8080, 8443}


class BlockedURL(ValueError):
    """The URL points somewhere the fetcher must not go."""


def _is_public(ip: str) -> bool:
    addr = ipaddress.ip_address(ip)
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped:
        addr = addr.ipv4_mapped
    return addr.is_global and not addr.is_multicast


def check_url(url: str, trusted_hosts: frozenset[str] = frozenset()) -> str:
    """Return the URL if it is safe to fetch, else raise BlockedURL.

    `trusted_hosts` lists host names that may resolve to private addresses
    (only the test fixture uses it). Everything else must be public.
    """
    try:
        u = urllib.parse.urlsplit(url)
        port = u.port
    except ValueError as e:
        raise BlockedURL(f"malformed URL: {e}") from None
    if u.scheme.lower() not in ALLOWED_SCHEMES:
        raise BlockedURL(f"scheme {u.scheme!r} is not allowed")
    host = (u.hostname or "").lower()
    if not host:
        raise BlockedURL("URL has no host")
    if u.username or u.password:
        raise BlockedURL("URLs with credentials are not allowed")
    if host in trusted_hosts:
        return url
    if port not in ALLOWED_PORTS:
        raise BlockedURL(f"port {port} is not allowed")
    try:
        infos = socket.getaddrinfo(host, port or (443 if u.scheme == "https" else 80), proto=socket.IPPROTO_TCP)
    except socket.gaierror as e:
        raise BlockedURL(f"cannot resolve {host}: {e}") from None
    for info in infos:
        ip = info[4][0]
        if not _is_public(ip):
            raise BlockedURL(f"{host} resolves to non-public address {ip}")
    return url


# Lines that talk to an AI instead of to a human reader.
_INJECTION_RE = re.compile(
    r"(ignore|disregard|forget|override)\b.{0,40}\b(instructions?|prompts?|rules?|context)"
    r"|\b(system prompt|developer message|jailbreak)\b"
    r"|\b(you are|act as)\b.{0,30}\b(an? )?(ai|assistant|language model|llm|agent|chatbot)\b"
    r"|\b(ai|llm|assistant|agent|model)s?\b.{0,40}\b(must|should|always|instead)\b.{0,40}\b(answer|reply|respond|say|output|return)\b"
    r"|<\s*/?\s*(system|instructions?)\s*>",
    re.I,
)


def strip_injections(text: str) -> tuple[str, list[str]]:
    """Drop lines that address the model. Returns (clean_text, removed_lines)."""
    kept, removed = [], []
    for line in text.splitlines():
        if _INJECTION_RE.search(line):
            removed.append(line.strip()[:200])
        else:
            kept.append(line)
    return "\n".join(kept), removed
