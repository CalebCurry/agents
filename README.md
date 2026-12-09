# Build an AI Agent Harness in Python from Scratch (starting point)

This is the starting point for the harness video: the small agent from the earlier videos. It manages a shopping list in `shopping.md` with two tools, `read_file` and `write_file`. In the video we turn it into a real agent harness: a tool registry, file editing, shell commands with approval, web access and memory with plain files.

## What's inside

- `src/agent/main.py`: the agent: tools, the chat loop, the agent loop and streaming (Chat Completions)
- `src/agent/shopping.py`: the tools, `read_file` and `write_file`
- `shopping.md`: an example list the agent wrote

## Setup

You need [uv](https://docs.astral.sh/uv/).

```bash
git clone -b harness-start https://github.com/CalebCurry/agents.git
cd agents
uv sync
cp .env.example .env
```

Then edit `.env` for your model. The default is a local model served by llama.cpp:

```bash
llama-server -hf Qwen/Qwen3-4B-GGUF:Q4_K_M --port 9931
```

Or use the Claude block in `.env.example` with your API key. `.env` is in `.gitignore`. Never commit your API key.

## Run

```bash
uv run agent
```

```txt
You: add eggs, milk and 2 avocados
```

## Optional: a database for the agent to use

Later in the video the agent works with a Postgres database through its shell tool. If you want to follow along, start one with Docker:

```bash
docker run -d --name recipes-db -e POSTGRES_PASSWORD=postgres -p 5434:5432 pgvector/pgvector:pg19
```

The agent runs SQL with `docker exec`, so you don't need `psql` installed:

```bash
docker exec -i recipes-db psql -U postgres -c "SELECT 5 + 5;"
```
