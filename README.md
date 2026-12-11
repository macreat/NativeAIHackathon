# ProofFetch

An MCP server that gives AI agents one exact value plus the page that proves it, or refuses.

> Status: planning. Nothing is runnable yet. See the [roadmap](ROADMAP.md).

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

## How it will work

1. **Fetch** pages inside a sandbox that can only reach the target domain.
2. **Find** the passage most likely to hold the value.
3. **Prove** that the value is printed on the page, or refuse.

Planned stack: Python, the MCP SDK, Gemini, and Sandcovery.

## Contributing

Pick a workstream and follow [CONTRIBUTING.md](CONTRIBUTING.md).

## Prior work

The retrieval core will build on [amd-ai-league](https://github.com/macreat/amd-ai-league).
The MCP server, sandboxed fetcher, evals, and demo will be new.
