# Build an AI Agent Harness in Python from Scratch

An AI agent harness in Python, built from scratch: a tool registry, file reading and editing, shell commands with user approval, web access and memory with plain files.

## What's inside

- `src/agent/main.py`: the agent: the chat loop, the agent loop and streaming (Chat Completions). The system prompt is `BASE_PROMPT` plus the contents of `AGENTS.md`
- `src/agent/tools.py`: the tool registry (`TOOLS`) with `run_command`, `read_file`, `write_file` and `edit_file`, plus user approval for every tool except `read_file`. It also loads MCP servers from `.mcp.json` and adds their tools
- `src/agent/web.py`: an example web UI for the same harness: pick a folder, chat, and approve tool calls in the browser
- `.mcp.json`: the MCP servers to connect to (same format as Claude Code). Values like `${COURSE_CATALYST_KEY}` come from `.env`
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
uv run curry
```

```txt
You: add eggs, milk and 2 avocados
```

To run it from any folder as `curry`, install it as a tool (run this again after any `uv add`, so the installed copy gets the new packages):

```bash
uv tool install --editable . --force
cd ~/some/project
curry            # new chat
curry --resume   # continue the chat saved in .curry/session.json
```

The agent works in the folder you start it from: it reads that folder's `AGENTS.md` and `.mcp.json`.

### Editing files

`edit_file(path, old_text, new_text)` replaces one exact literal match in an existing UTF-8 file and prints and returns a unified diff after the edit. Include enough surrounding text to make `old_text` unique. Empty, missing or repeated matches leave the file unchanged, as does replacement text that cannot be UTF-8 encoded. Matching does not normalize case, whitespace or line endings, and untouched content keeps its original newlines. Use an empty `new_text` to delete text.

Edits require the same approval as file writes and shell commands. Only `read_file` skips approval.

## Tests

From this folder, run:

```bash
uv run --with pytest pytest -q tests/test_tools.py
```

This supplies pytest for the test command without adding it to the agent's runtime dependencies.

## Example web UI

A browser version of the same harness: the same tools, MCP servers and approval rules, with replies rendered as Markdown and each tool call shown as a step you can expand.

```bash
uv run python -m agent.web
```

It opens http://127.0.0.1:8765/. Pick a folder on the left (double-click opens it), tick "Resume the saved session" to continue that folder's `.curry/session.json`, then chat. Commands, file writes and MCP calls wait for you to click Allow or Deny (or press Y / N). Esc stops a turn. It only listens on 127.0.0.1. Stop it with Ctrl+C.

## Optional: a database for the agent to use

Later in the video the agent works with a Postgres database through its shell tool. If you want to follow along, start one with Docker:

```bash
docker run -d --name recipes-db -e POSTGRES_PASSWORD=postgres -p 5434:5432 pgvector/pgvector:pg19
```

The agent runs SQL with `docker exec`, so you don't need `psql` installed:

```bash
docker exec -i recipes-db psql -U postgres -c "SELECT 5 + 5;"
```
