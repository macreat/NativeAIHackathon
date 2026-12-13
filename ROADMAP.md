# Roadmap

Goal: a live MCP endpoint and a demo, submitted by **Sunday, December 13, 09:30 Bogota time (UTC-5)**.
Submissions close at 11:00.

| # | Milestone | Target | Done when | Status |
| --- | --- | --- | --- | --- |
| 1 | Skeleton | Fri 14:00 | An MCP client can call `find_fact` and get a stub response | Done: real answers, not a stub (stdio and HTTP) |
| 2 | Retrieval and sandbox | Fri 20:00 | A real question returns a value and its source, fetched inside the sandbox | Partly: real answers with sources and an SSRF-guarded local fetcher; the sandbox is not wired yet |
| 3 | Evals | Sat 09:00 | 20 answerable, 5 unanswerable, and 3 prompt-injection cases are scored | Not started; 3 injection and 1 unanswerable fixture cases are in the offline tests |
| 4 | Deploy | Sat 15:00 | The public endpoint answers and is listed on Wellknown | Partly: public endpoint and web demo live through a Cloudflare tunnel; Dockerfile ready; not listed on Wellknown |
| 5 | Demo | Sat 24:00 | An agent answers with citations, end to end | Done: web demo with four live cases, and a 3-minute narrated video |
| 6 | Submit | Sun 09:30 | Repo, endpoint, video, slides, and cover are submitted | Assets ready (repo, endpoint, video, slides, cover); submission on lablab in progress |

## Out of scope

- Summaries or multi-value answers.
- Pages that need a login.
- A web interface.

If time runs short, cut the demo polish first and the proof check never.
