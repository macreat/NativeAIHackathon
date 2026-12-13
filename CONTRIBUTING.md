# Contributing

`main` always works.
Each workstream has one branch, one owner, and its own folder, so people can work in parallel without conflicts.

## Workstreams

| Merge order | Branch | Owns | Delivers | Owner |
| --- | --- | --- | --- | --- |
| 1 | `feat/mcp-server` | `src/prooffetch/server/`, `src/prooffetch/result.py`, `pyproject.toml` | Project setup, result types, `find_fact` stub | macreat |
| 2 | `feat/retrieval` | `src/prooffetch/retrieval/` | Ranking, extraction, proof check | macreat |
| 3 | `feat/sandbox-fetch` | `src/prooffetch/fetch/` | Sandboxed fetcher with a domain allowlist | macreat |
| 4 | `feat/evals` | `evals/` | Test questions and scoring | open |
| 5 | `feat/demo` | `demo/`, `deploy/` | Deployment, agent demo, submission assets | open |

Claim a workstream by putting your GitHub username in the Owner column.
Working solo? Take the branches in merge order.

Merge `feat/mcp-server` first: it defines the result types in the [README](README.md#the-tool) that everyone else uses.
The others can start now against that contract and merge whenever they are ready.

## Workflow

```bash
git clone https://github.com/macreat/NativeAIHackathon
cd NativeAIHackathon
git switch feat/retrieval        # your workstream

# work, commit, then sync before opening a pull request
git fetch origin
git merge origin/main
git push
```

1. Open a pull request into `main` as soon as something works.
2. Get one review from another contributor, or review your own diff if you are solo.
3. Squash and merge, then keep the branch only if the workstream has more to do.
4. To continue after a squash merge, start a new branch from `main`, such as `feat/retrieval-2`.

## Rules

- Never push directly to `main`.
- Keep pull requests small, and resolve conflicts on your branch.
- Ask the owner before editing another workstream's folder.
- Changing the `find_fact` contract needs its own pull request and a heads-up to everyone.
- Never commit keys; use environment variables.
- Feature freeze is Saturday 24:00 Bogota time. After that, only fixes.
