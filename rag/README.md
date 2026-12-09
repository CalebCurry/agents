# RAG in Python from Scratch

The shopping-list agent from [`agent-from-scratch`](../agent-from-scratch), now able to find recipes. The video builds retrieval up in three levels:

1. **Files:** list the recipe files and search them with `grep`.
2. **Database search:** Postgres full-text search (`to_tsvector`, `websearch_to_tsquery`, `ts_rank`, a GIN index).
3. **Vector search:** embed each recipe with an embedding model, store the vectors with pgvector, and search by meaning (cosine distance, HNSW index).

This folder is the finished state: vector search. The earlier versions are commented out at the bottom of `src/agent/recipes.py`.

## What's inside

- `src/agent/main.py`: the agent (tools, chat loop, agent loop, streaming), using Chat Completions
- `src/agent/recipes.py`: `embed()`, `embed_recipes()` (fills in missing vectors) and `search_recipes()` (vector search)
- `src/agent/shopping.py`: `read_file` and `write_file`
- `src/agent/db.sql`: the `recipes` table, indexes and the 10 example recipes
- `recipes/`: the recipes as Markdown files (used by the file-search level)

## Setup

You need [uv](https://docs.astral.sh/uv/), Postgres with the [pgvector](https://github.com/pgvector/pgvector) extension, and an embedding model.

```bash
git clone https://github.com/CalebCurry/agents.git
cd agents/rag
uv sync
psql "$DATABASE_URL" -f src/agent/db.sql
```

Run an embedding model, for example with llama.cpp:

```bash
llama-server -hf nomic-ai/nomic-embed-text-v1.5-GGUF:Q8_0 --embeddings --port 9932
```

Create a `.env` file in this folder:

```bash
# chat model (local llama.cpp, or a hosted OpenAI-compatible API)
BASE_URL=http://localhost:9931/v1
MODEL=Qwen/Qwen3-4B-GGUF:Q4_K_M
API_KEY=none

# embedding model
EMBED_BASE_URL=http://localhost:9932/v1
EMBED_MODEL=nomic-embed-text-v1.5
EMBED_API_KEY=none

DATABASE_URL=postgresql://postgres:postgres@localhost:5432/postgres
```

`.env` is in `.gitignore`. Never commit your API keys.

## Run

```bash
uv run agent
```

On startup it embeds any recipe that doesn't have a vector yet. Then ask for something like "something quick with poultry" and it finds recipes by meaning, even when no words match.
