# AI Agents in Python from Scratch

Code for my videos on building AI agents in Python with no agent framework. Each folder is its own project with its own `pyproject.toml`, so `cd` into one and run `uv sync`.

| Folder | Video | What it is |
| --- | --- | --- |
| [`agent-from-scratch`](agent-from-scratch) | Build an AI Agent in Python from Scratch | A shopping-list agent: the model, messages, tools and the agent loop. |
| [`rag`](rag) | RAG in Python from Scratch | The agent finds recipes with file search, then Postgres full-text search, then vector search with pgvector. |
| [`rag-openai-responses`](rag-openai-responses) | (same as `rag`) | The finished RAG project translated one to one from Chat Completions to OpenAI's Responses API. |

Branches `rag-start` and `rag-done` are the starting point and the finished state of the RAG video.
