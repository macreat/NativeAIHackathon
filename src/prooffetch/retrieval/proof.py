"""Is this value printed on this page? Token-boundary matching after light normalisation."""

from __future__ import annotations

import re


def norm_value(s: str) -> str:
    s = s.lower().replace("°", " ").strip()
    s = re.sub(r"\s+", " ", s)
    return s.strip(" .,:;\"'")


def value_in_text(value: str, text: str) -> bool:
    v = norm_value(value)
    if not v:
        return False
    t = text.lower().replace("°", " ")
    candidates = {v, v.replace(" ", "")}
    m = re.match(r"^([\d.,]+)\s*[a-z%]*$", v)  # "94 c" -> also try "94"
    if m:
        candidates.add(m.group(1))
    for c in candidates:
        pat = r"(?<![a-z0-9])" + r"\s*".join(re.escape(p) for p in c.split(" ")) + r"(?![a-z0-9]|\.\d)"
        if re.search(pat, t):
            return True
    return False
