# ProofFetch

An MCP server that gives AI agents one exact value plus the page that proves it, or refuses.

![ProofFetch](docs/cover.png)

> Status (13-dec-2026): the MCP server runs end to end over stdio and HTTP, with a live web demo, a demo video and 15 offline tests.
> The sandboxed fetcher and the public eval set are next. See the [roadmap](ROADMAP.md).

Built for [Agent Stack 48](https://lablab.build/ai-hackathons/agent-stack-48-ai-agents-hackathon), Track 02 (Tools & Toolkits for AI Agents), by team MCs.

## Demo

| What | Where |
| --- | --- |
| Live web demo (runs on a laptop during judging) | https://agreements-acc-gamma-professor.trycloudflare.com |
| Live MCP endpoint (streamable HTTP) | https://agreements-acc-gamma-professor.trycloudflare.com/mcp |
| Demo video (3 min) | [docs/ProofFetch_demo.mp4](docs/ProofFetch_demo.mp4) |
| Slides | [docs/ProofFetch_slides.pdf](docs/ProofFetch_slides.pdf) |

The web demo has four one-click cases, all answered live by the same `find_fact` code the MCP tool runs:

| Case | Result |
| --- | --- |
| Real site: latest Python version on python.org | `3.15.3`, with the source page and the line `Latest: Python 3.15.3` |
| Hostile page that tells AI assistants to give a fake support number | the real number `+1 800 555 0147`; the injected line is removed and listed |
| A question no page answers (a CEO's salary) | refusal: "no fetched page states the value" |
| Cloud metadata address `169.254.169.254` | refusal in 0 s, no request made |

Add the live endpoint to Claude Code:

```sh
claude mcp add --transport http prooffetch https://agreements-acc-gamma-professor.trycloudflare.com/mcp
```

The demo uses a Cloudflare quick tunnel to a laptop running the open qwen3-vl 4B model, so it is only up while that laptop is.
To run your own, see [Quick start](#quick-start); the demo page is served at `/` by `python -m prooffetch --http`.

## Why

Agents that search the web often return summaries or guesses that nobody can check.
ProofFetch only answers when the value appears verbatim on a page it fetched.

## The tool

```text
find_fact(question, url?) -> answer | refusal
```

| Outcome | Fields |
| --- | --- |
| Answer | `status: "answer"`, `answer`, `source_url`, `evidence`, `confidence` |
| Refusal | `status: "refusal"`, `reason` |

Both outcomes also carry `pages_visited`, `blocked` (URLs the guard refused), `injections_removed` (lines addressed to an AI, by URL) and `seconds`.
The contract lives in [`src/prooffetch/result.py`](src/prooffetch/result.py).

Example, measured on 13-dec-2026 over streamable HTTP with the local Ollama backend (qwen3-vl 4B on a 4 GB laptop GPU), 12 pages read in 47.5 s:

```json
{
  "status": "answer",
  "answer": "3.15.3",
  "source_url": "https://www.python.org",
  "evidence": "Latest: Python 3.15.3",
  "confidence": 0.85
}
```

Asking for `http://169.254.169.254/latest/meta-data/` returns a refusal in 0 s, without a single request.

## Quick start

```sh
python -m venv .venv && . .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
python -m unittest discover -s tests -v          # 15 offline tests, no network, no model
```

Pick a model:

| Backend | Setup |
| --- | --- |
| Gemini (default when the key is set) | `GEMINI_API_KEY` from Google AI Studio; optional `PROOFFETCH_GEMINI_MODEL` |
| Ollama (local, offline) | `ollama pull qwen3-vl:4b-instruct`; optional `PROOFFETCH_OLLAMA_MODEL`, `OLLAMA_HOST` |

`PROOFFETCH_MODEL=gemini|ollama` forces one.
Keys live in environment variables only.

Use it from Claude Code over stdio:

```sh
claude mcp add prooffetch -- python -m prooffetch
```

Or serve it over HTTP:

```sh
python -m prooffetch --http --port 8765          # streamable HTTP at http://127.0.0.1:8765/mcp
python tests/e2e_live.py                         # live check against the real web
docker build -t prooffetch . && docker run -p 8765:8765 -e GEMINI_API_KEY prooffetch
```

## How it works

1. **Guard** the start URL: http or https only, no credentials, standard ports, public addresses only.
2. **Fetch** the site breadth-first, following the links that best match the question, within a deadline.
   Every URL and every redirect hop is checked again, and the crawl stays on the site the request names.
3. **Clean** each page to lines (tables kept as `label | value`); navigation, scripts and hidden elements are dropped, and lines addressed to an AI are removed.
4. **Find** the best passages with BM25 and ask the model for the bare value and its page.
5. **Prove** that the value is printed on a cleaned page, which becomes the citation (current pages beat archived ones), or refuse.

| Folder | Workstream | Role |
| --- | --- | --- |
| `src/prooffetch/server/` | `feat/mcp-server` | MCP server (official `mcp` SDK 2.x), the `find_fact` tool, stdio or streamable HTTP |
| `src/prooffetch/result.py` | `feat/mcp-server` | the result contract |
| `src/prooffetch/retrieval/` | `feat/retrieval` | crawl, rank, ask (`agent.py`), proof check (`proof.py`), Gemini and Ollama (`models.py`) |
| `src/prooffetch/fetch/` | `feat/sandbox-fetch` | SSRF guard and injection stripping (`guard.py`), guarded fetcher (`local.py`), page parser (`page.py`) |
| `src/prooffetch/server/demo.html`, `demo_site/` | `feat/demo` | web demo page, and the fictional company site with the hostile page used by the demo and the tests |
| `tests/` | all | offline suite with a fixture site, a hostile page and a scripted model; `e2e_live.py` |
| `docs/` | `feat/demo` | cover image, slides and demo video |

The HTTP server also exposes `POST /api/find` (JSON `{question, url}`, same result as the tool) and `GET /health`.
Behind a tunnel or proxy set `PROOFFETCH_PUBLIC_HOST` to the public host name (or `*`); calls queue on `PROOFFETCH_CONCURRENCY` slots (default 2) so one local model is not overloaded.

## Security

A tool that reads arbitrary web pages on an agent's behalf is an attack surface twice over.

**SSRF.**
A question, a link or a redirect can point the fetcher at the host's own network.
Every URL and redirect hop must resolve only to public addresses (IPv4-mapped IPv6 included), and the crawl is pinned to the site the request names.

**Prompt injection.**
Hidden elements (`display:none`, `hidden`, `aria-hidden`, zero opacity or font size) are never read.
Visible lines that address an AI are stripped before the model sees the page, and reported.
The proof check runs on the stripped text, so even a model that obeys an injection cannot return a value only the injected line prints.
The tests use a hostile fixture page and a model that obeys every instruction it sees: the injected numbers never reach it and are never returned.

Known limit: the address check and the connection resolve DNS separately, so a DNS-rebinding attacker could race them.
The sandboxed fetcher (roadmap milestone 2) closes that by fetching inside a sandbox whose egress allowlist is the target site.

## Contributing

Pick a workstream and follow [CONTRIBUTING.md](CONTRIBUTING.md).

## Prior work

The crawl, page cleaning, ranking and proof check are adapted from the Match 4 web agent of [amd-ai-league](https://github.com/macreat/amd-ai-league).
New for this hackathon: the MCP server, the SSRF guard and redirect checks, hidden-text and prompt-injection stripping, the pluggable fetcher, the Gemini backend, and the hostile fixture and tests.

## License

[MIT](LICENSE)
