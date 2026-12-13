"""Turn a fetched HTML, PDF or text response into clean page text.

Table rows are kept as "label | value" lines, navigation text is dropped but its
links are kept, and scripts, styles and hidden templates are skipped.
Standard library only (plus pypdf for PDFs), so it can run inside a sandbox.

Adapted from the Match 4 web agent of github.com/macreat/amd-ai-league.
"""

from __future__ import annotations

import html
import io
import re
import urllib.parse
from html.parser import HTMLParser

BLOCK_TAGS = {"p", "div", "section", "article", "main", "li", "ul", "ol", "dl", "dt", "dd", "br", "hr",
              "h1", "h2", "h3", "h4", "h5", "h6", "header", "footer", "table", "thead", "tbody",
              "blockquote", "pre", "address", "figcaption", "form"}
SKIP_TAGS = {"script", "style", "noscript", "template", "svg", "iframe", "head"}
CHROME_TAGS = {"nav"}  # navigation: follow its links, but keep its text out of passages
VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
_HIDDEN_STYLE = re.compile(r"display\s*:\s*none|visibility\s*:\s*hidden|font-size\s*:\s*0(?![.\d])|opacity\s*:\s*0(?![.\d])", re.I)


def is_hidden(attrs: dict) -> bool:
    """Text a human never sees is where injected instructions hide: skip it."""
    if "hidden" in attrs or (attrs.get("aria-hidden") or "").lower() == "true":
        return True
    return bool(_HIDDEN_STYLE.search(attrs.get("style") or ""))


class PageParser(HTMLParser):
    def __init__(self, base_url: str):
        super().__init__(convert_charrefs=True)
        self.base = base_url
        self.lines: list[str] = []
        self.cur: list[str] = []
        self.row: list[str] | None = None
        self.cell: list[str] | None = None
        self.skip = 0
        self.chrome = 0
        self.links: list[tuple[str, str]] = []
        self.link_href: str | None = None
        self.link_text: list[str] = []
        self.title = ""
        self.in_title = False
        self.hidden_tag: str | None = None  # an element no reader sees (display:none, hidden, aria-hidden)
        self.hidden_depth = 0

    def _flush(self):
        line = re.sub(r"\s+", " ", "".join(self.cur)).strip()
        if line and not self.chrome:
            self.lines.append(line)
        self.cur = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "title":
            self.in_title = True
        if self.hidden_tag:
            if tag == self.hidden_tag:
                self.hidden_depth += 1
            return
        if tag not in VOID_TAGS and is_hidden(a):
            self._flush()
            self.hidden_tag, self.hidden_depth = tag, 1
            return
        if tag in SKIP_TAGS:
            self.skip += 1
            return
        if tag in CHROME_TAGS:
            self._flush()
            self.chrome += 1
        if tag == "base" and a.get("href"):
            self.base = urllib.parse.urljoin(self.base, a["href"])
        if tag == "a" and a.get("href"):
            self.link_href = urllib.parse.urljoin(self.base, a["href"])
            self.link_text = [a.get("title") or "", a.get("aria-label") or ""]
        if tag == "tr":
            self._flush()
            self.row = []
        elif tag in ("td", "th"):
            self.cell = []
        elif tag in BLOCK_TAGS:
            self._flush()
        if tag == "img" and a.get("alt"):
            self._text(f" {a['alt']} ")
        if tag == "meta" and (a.get("name") or "").lower() == "description" and a.get("content"):
            self.lines.append(a["content"].strip())

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False
        if self.hidden_tag:
            if tag == self.hidden_tag:
                self.hidden_depth -= 1
                if not self.hidden_depth:
                    self.hidden_tag = None
            return
        if tag in SKIP_TAGS:
            self.skip = max(0, self.skip - 1)
            return
        if tag == "a" and self.link_href:
            self.links.append((self.link_href, re.sub(r"\s+", " ", " ".join(self.link_text)).strip()))
            self.link_href = None
        if tag in ("td", "th") and self.cell is not None and self.row is not None:
            self.row.append(re.sub(r"\s+", " ", "".join(self.cell)).strip())
            self.cell = None
        elif tag == "tr" and self.row is not None:
            cells = [c for c in self.row if c]
            if cells and not self.chrome:
                self.lines.append(" | ".join(cells))
            self.row = None
        elif tag in BLOCK_TAGS:
            self._flush()
        if tag in CHROME_TAGS:
            self._flush()
            self.chrome = max(0, self.chrome - 1)

    def handle_data(self, data):
        if self.in_title:
            self.title += data
        if self.skip or self.hidden_tag:
            return
        if self.link_href is not None:
            self.link_text.append(data)
        self._text(data)

    def _text(self, data):
        if self.cell is not None:
            self.cell.append(data)
        else:
            self.cur.append(data)

    def close(self):
        super().close()
        self._flush()


def parse(url: str, content_type: str, raw: bytes) -> dict | None:
    """Return {"url", "title", "text", "links"} or None if the body is unreadable."""
    ctype = (content_type or "").lower()
    if "pdf" in ctype or url.lower().endswith(".pdf"):
        try:
            from pypdf import PdfReader

            reader = PdfReader(io.BytesIO(raw))
            if reader.is_encrypted:
                return None
            text = "\n".join((p.extract_text() or "") for p in reader.pages)
        except Exception:
            return None
        return {"url": url, "title": url.rsplit("/", 1)[-1], "text": text, "links": []}
    charset = "utf-8"
    m = re.search(r"charset=([\w-]+)", ctype)
    if m:
        charset = m.group(1)
    try:
        body = raw.decode(charset, "replace")
    except LookupError:
        body = raw.decode("utf-8", "replace")
    if "html" not in ctype and "<html" not in body[:2000].lower():
        return {"url": url, "title": url, "text": body, "links": []}
    p = PageParser(url)
    try:
        p.feed(body)
        p.close()
    except Exception:  # malformed markup: keep what was parsed
        pass
    return {"url": url, "title": html.unescape(p.title).strip(), "text": "\n".join(p.lines), "links": p.links}
