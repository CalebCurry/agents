# Build an AI Agent in Python from Scratch

A small AI agent built step by step with no agent framework: a model, a list of messages, tools, and a loop. It manages a shopping list that it keeps in a Markdown file (`shopping.md`).

## What's inside

- `src/agent/__init__.py`: the agent
  - an OpenAI-compatible client (works with a local model or a hosted one like Claude)
  - tool definitions with `pydantic_function_tool`
  - the chat loop (you type, it answers)
  - the agent loop (it keeps calling tools until it has an answer)
  - streaming output
- `src/agent/shopping.py`: the tools: `read_file` and `write_file` (plus the earlier in-memory `add_items` and `get_items`)
- `shopping.md`: an example list the agent wrote

## Setup

You need [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/CalebCurry/agents.git
cd agents/agent-from-scratch
uv sync
```

Create a `.env` file in the project folder. Use one of these blocks:

```bash
# local model (llama.cpp / the Llama app)
BASE_URL=http://localhost:9931/v1
MODEL=Qwen/Qwen3-4B-GGUF:Q4_K_M
API_KEY=none

# hosted model (Claude)
# BASE_URL=https://api.anthropic.com/v1
# MODEL=claude-opus-5-5
# API_KEY=your-key-here
```

`.env` is in `.gitignore`. Never commit your API key.

## Run

```bash
uv run agent
```

```txt
You: add eggs, milk and 2 avocados
I added eggs, milk, and 2 avocados to your list.
You: put the produce in its own section
...
You: exit
```

Then open `shopping.md` to see what the agent wrote.

## How it works

1. Your message is added to `messages`, the whole conversation so far. The model remembers nothing between calls, so we send the full list every time.
2. We call the model with the messages and the tool definitions.
3. If the reply has no tool calls, it's the answer: print it and wait for your next message.
4. If it asks for tools, we run each one, add each result as a `tool` message, and call the model again.
5. Repeat until the model answers without asking for tools. That's the agent loop.

The model never runs anything itself. It only asks; your code does the work.
