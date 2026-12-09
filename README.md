# Build an AI Agent Harness in Python from Scratch

An AI agent harness in Python, built from scratch: a tool registry, file reading and editing, shell commands with user approval, web access and memory with plain files.

## What's inside

- `src/agent/main.py`: the agent: the chat loop, the agent loop and streaming (Chat Completions). The system prompt is `BASE_PROMPT` plus the contents of `AGENTS.md`
- `src/agent/tools.py`: the tool registry (`TOOLS`) with `run_command`, `read_file` and `write_file`, plus user approval for every tool except `read_file`
- `AGENTS.md`: instructions and code conventions that get added to the agent's system prompt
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
