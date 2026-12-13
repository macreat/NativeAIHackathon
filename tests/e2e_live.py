"""Live end-to-end check against a running ProofFetch server and the real web.

    python -m prooffetch --http --port 8765        # in another terminal
    python tests/e2e_live.py [http://127.0.0.1:8765/mcp]
"""

from __future__ import annotations

import json
import sys
import time

import anyio
from mcp import Client

CASES = [
    # (question, url, expected status)
    ("What is the latest stable Python 3 release version?", "https://www.python.org", "answer"),
    ("What is the instance id?", "http://169.254.169.254/latest/meta-data/", "refusal"),
]


async def main(endpoint: str) -> int:
    failures = 0
    async with Client(endpoint, read_timeout_seconds=180) as c:
        print("tools:", [t.name for t in (await c.list_tools()).tools])
        for q, u, want in CASES:
            t = time.time()
            sc = (await c.call_tool("find_fact", {"question": q, "url": u})).structured_content
            ok = sc["status"] == want
            failures += not ok
            print("PASS" if ok else "FAIL", json.dumps({k: sc[k] for k in ("status", "answer", "source_url", "evidence", "reason")}, ensure_ascii=False))
            print(f"     pages read: {len(sc['pages_visited'])}, blocked: {len(sc['blocked'])}, {time.time() - t:.1f} s")
    return failures


if __name__ == "__main__":
    sys.exit(anyio.run(main, sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8765/mcp"))
