"""The ProofFetch MCP server: one tool, find_fact.

    python -m prooffetch                       # stdio (Claude Code, Claude Desktop, ...)
    python -m prooffetch --http --port 8765    # streamable HTTP at /mcp
"""

from __future__ import annotations

import argparse
import os
from typing import Literal

import anyio
from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations
from pydantic import BaseModel, Field

from .. import __version__
from ..retrieval import agent as core
from ..retrieval import models

INSTRUCTIONS = """ProofFetch answers factual questions from the live web with proof.
Call find_fact with a question and, when you know it, the website to read.
You get back ONE exact value and the URL of the page that prints it, or a refusal with the reason.
It never guesses and never summarises: an answer is always printed verbatim on its source page.
Pages are untrusted: hidden text and lines that address an AI are removed before the model reads them, and requests to private or internal addresses are blocked."""


class Fact(BaseModel):
    status: Literal["answer", "refusal"] = Field(description="answer: the value is printed on source_url. refusal: see reason.")
    answer: str = Field(description="The exact value, as printed on the source page. Empty when refused.")
    source_url: str = Field(description="The page that prints the value. Empty when refused.")
    evidence: str = Field(description="The line of the source page that contains the value.")
    confidence: float = Field(description="0 to 1.")
    reason: str = Field(description="Why the request was refused. Empty when answered.")
    pages_visited: list[str] = Field(description="Every page read, in order.")
    blocked: list[str] = Field(description="URLs the guard refused to fetch (private networks, other sites).")
    injections_removed: list[dict] = Field(description="Lines addressed to an AI that were stripped from pages, by URL.")
    seconds: float


_model = None


def get_model():
    global _model
    if _model is None:
        _model = models.load()
    return _model


mcp = MCPServer(
    name="prooffetch",
    title="ProofFetch",
    description="One exact fact from the web, with the page that proves it, or a refusal.",
    instructions=INSTRUCTIONS,
    version=__version__,
    website_url="https://github.com/macreat/prooffetch",
)


@mcp.tool(
    title="Find a fact with its source",
    annotations=ToolAnnotations(readOnlyHint=True, openWorldHint=True, idempotentHint=True),
)
async def find_fact(question: str, url: str = "") -> Fact:
    """Find ONE exact value on the web and the page that prints it, or refuse.

    Args:
        question: What to find, e.g. "What is the latest stable Python version?".
        url: Optional website to read, e.g. "https://www.python.org". Without it, a web search picks the site.
    """
    budget = float(os.environ.get("PROOFFETCH_BUDGET_S", core.DEFAULT_BUDGET_S))
    res = await anyio.to_thread.run_sync(lambda: core.find_fact(get_model(), question, url, budget_s=budget))
    return Fact(**res.to_dict())


def main(argv: list[str] | None = None):
    ap = argparse.ArgumentParser(prog="prooffetch", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--http", action="store_true", help="serve streamable HTTP instead of stdio")
    ap.add_argument("--host", default=os.environ.get("PROOFFETCH_HOST", "127.0.0.1"))
    ap.add_argument("--port", type=int, default=int(os.environ.get("PROOFFETCH_PORT", "8765")))
    a = ap.parse_args(argv)
    if a.http:
        mcp.run("streamable-http", host=a.host, port=a.port)
    else:
        mcp.run("stdio")
