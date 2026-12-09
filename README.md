# Build an Agent Harness from Scratch (starting point)

This is the starting point for the harness video. It's the finished agent from the RAG video: a shopping-list agent that can read and write files and find recipes with vector search. In the video we turn it into a real harness: a tool registry, file editing, shell commands with approval, web access and file-based memory.

## What's inside

- `src/agent/main.py`: the agent: tools, the chat loop, the agent loop and streaming (Chat Completions)
- `src/agent/shopping.py`: `read_file` and `write_file`
- `src/agent/recipes.py`: `embed()`, `embed_recipes()` and `search_recipes()` (vector search with pgvector)
- `src/agent/db.sql`: the `recipes` table, indexes and 10 example recipes
- `src/agent/seed.py`: creates the database and embeds the recipes (`uv run seed`)
- `compose.yaml`: Postgres with pgvector
- `recipes/`: the same recipes as Markdown files

## Setup

You need [uv](https://docs.astral.sh/uv/), Docker (or your own Postgres with pgvector) and [llama.cpp](https://github.com/ggml-org/llama.cpp) for the embedding model.

```bash
git clone -b harness-start https://github.com/CalebCurry/agents.git
cd agents
uv sync
cp .env.example .env      # then fill in your chat model
```

Start Postgres (port 5434, so it won't clash with a Postgres you already run):

```bash
docker compose up -d
```

Start the embedding model on its own port:

```bash
llama-server -hf nomic-ai/nomic-embed-text-v1.5-GGUF:Q8_0 --embeddings --port 9932
```

Create the table, add the recipes and embed them. It's safe to run again: it only adds what's missing.

```bash
uv run seed
```

## Run

```bash
uv run agent
```

```txt
You: plan a quick chicken dinner and add what I need to my list
```

`.env` is in `.gitignore`. Never commit your API key.
