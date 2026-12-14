# AI Agents in Python from Scratch

Code for my videos on building AI agents in Python with no agent framework. Each folder is its own project with its own `pyproject.toml`, so `cd` into one and run `uv sync`.

| Folder | Video | What it is |
| --- | --- | --- |
| [`agent-from-scratch`](agent-from-scratch) | Build an AI Agent in Python from Scratch | A shopping-list agent: the model, messages, tools and the agent loop. |
| [`rag`](rag) | RAG in Python from Scratch | The agent finds recipes with file search, then Postgres full-text search, then vector search with pgvector. |
| [`rag-openai-responses`](rag-openai-responses) | (same as `rag`) | The finished RAG project translated one to one from Chat Completions to OpenAI's Responses API. |
| [`harness`](harness) | Build an AI Agent Harness in Python from Scratch | The `curry` harness: tools, approval, AGENTS.md, saved sessions, MCP, and an example web UI. |

## Branches

`main` has every finished project in its own folder. The other branches hold one video's project at the repo root, so you can clone the starting point and build along:

| Branch | Video | What it is |
| --- | --- | --- |
| `rag-start` | RAG in Python from Scratch | Starting point: the shopping-list agent plus recipes to search. |
| `rag-done` | RAG in Python from Scratch | Finished: file search, Postgres full-text search and pgvector vector search. |
| `harness-start` | Build an AI Agent Harness in Python from Scratch | Starting point: a small runnable agent with minimal dependencies. |
| `harness-done` | Build an AI Agent Harness in Python from Scratch | Finished: the `curry` harness with tools, approval, AGENTS.md, saved sessions, MCP, and an example web UI. |

```bash
git clone -b harness-start https://github.com/CalebCurry/agents.git
```
