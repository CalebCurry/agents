# RAG in Python from Scratch (OpenAI Responses API)

The same project as [`rag`](../rag), translated one to one from Chat Completions to OpenAI's **Responses API**. Only `src/agent/main.py` changed. Embeddings still use the embeddings endpoint, which is the same in both.

## What changed from Chat Completions

| Chat Completions (`rag`) | Responses (this folder) |
| --- | --- |
| `client.chat.completions.stream(messages=...)` | `client.responses.stream(input=...)` |
| system prompt is the first message | system prompt goes in `instructions=` |
| `pydantic_function_tool` | `pydantic_responses_function_tool` |
| reply is `choices[0].message`, tool calls in `message.tool_calls` | reply is `response.output`, a list of items; tool calls are items with `type == "function_call"` |
| append the assistant message | append every output item (`items += response.output`) |
| tool result: `{"role": "tool", "tool_call_id": ..., "content": ...}` | tool result: `{"type": "function_call_output", "call_id": ..., "output": ...}` |
| text deltas: `content.delta` | text deltas: `response.output_text.delta` |

**Which models work:** the chat model has to be served through an API that supports Responses, such as OpenAI. Claude's OpenAI-compatible endpoint supports Chat Completions only, so use the [`rag`](../rag) folder for Claude. Check your local server's docs before pointing this at a local model.

## About the project

The video builds retrieval up in three levels:

1. **Files:** list the recipe files and search them with `grep`.
2. **Database search:** Postgres full-text search (`to_tsvector`, `websearch_to_tsquery`, `ts_rank`, a GIN index).
3. **Vector search:** embed each recipe with an embedding model, store the vectors with pgvector, and search by meaning (cosine distance, HNSW index).

This folder is the finished state: vector search. The earlier versions are commented out at the bottom of `src/agent/recipes.py`.

## What's inside

- `src/agent/main.py`: the agent (tools, chat loop, agent loop, streaming), using the Responses API
- `src/agent/recipes.py`: `embed()`, `embed_recipes()` (fills in missing vectors) and `search_recipes()` (vector search)
- `src/agent/shopping.py`: `read_file` and `write_file`
- `src/agent/db.sql`: the `recipes` table, indexes and the 10 example recipes
- `recipes/`: the recipes as Markdown files (used by the file-search level)

## Setup

You need [uv](https://docs.astral.sh/uv/), Postgres with the [pgvector](https://github.com/pgvector/pgvector) extension, and an embedding model.

```bash
git clone https://github.com/CalebCurry/agents.git
cd agents/rag-openai-responses
uv sync
psql "$DATABASE_URL" -f src/agent/db.sql
```

Run an embedding model, for example with llama.cpp:

```bash
llama-server -hf nomic-ai/nomic-embed-text-v1.5-GGUF:Q8_0 --embeddings --port 9932
```

Create a `.env` file in this folder:

```bash
# chat model (needs the Responses API, e.g. OpenAI)
BASE_URL=https://api.openai.com/v1
MODEL=your-openai-model
API_KEY=your-key-here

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
