Every response please start with >
Python code is in src/agent
Keep track of any code conventions in agents.md

## Code Conventions

### Project & tooling
- Python >= 3.14, managed with uv (`uv sync`, `uv run agent`). Build backend: uv_build.
- src layout: package lives in `src/agent/`, entry point `agent = "agent.main:main"`.
- Dependencies: openai, pydantic, python-dotenv. Keep the dependency list small.
- Config comes from `.env` via `load_dotenv()`, read with `os.environ["NAME"]` (fail fast if missing).
  Required vars: BASE_URL, MODEL, API_KEY. Never commit `.env`; keep `.env.example` updated.

### Style
- Imports: stdlib first, then third-party, then local (`from agent.x import y`), blank line between groups.
- Absolute imports from the `agent` package.
- Module-level constants are UPPER_SNAKE_CASE (BASE_URL, BASE_PROMPT, TOOLS, NO_APPROVAL_NEEDED).
- Functions and variables are snake_case; Pydantic models are PascalCase.
- Use `pathlib.Path` for file work, not `open()`.
- Short, plain lowercase comments explaining intent (e.g. `# for the agent loop`, `# permissions`).
- Type hints are light: used on `main() -> None` and message lists, not required on simple tool functions.
- Keep code simple and flat: small functions, no classes beyond Pydantic models, no extra abstraction.

### Tools (src/agent/tools.py)
- Each tool = a Pydantic `BaseModel` (arguments + docstring as the tool description)
  plus a plain snake_case function with the same name.
- Register tools in the `TOOLS` dict: `"name": (Model, function)`.
- `schemas()` builds the tool list with `pydantic_function_tool(model, name=name)`.
- Tool functions always return a string (results go straight back to the model),
  including errors (e.g. "<path> does not exist") instead of raising.
- Shell commands: `subprocess.run(..., shell=True, capture_output=True, text=True, timeout=120, check=False)`,
  return `"exit code - {code}: {stdout}{stderr}"`.

### Permissions
- Every tool needs user approval unless it is listed in `NO_APPROVAL_NEEDED` (currently only read_file).
- `approve()` prints the arguments (long values cut at 500 chars) and asks `Allow? [y/N]`.
  Only "y" or "yes" approves; anything else is a denial; free text is sent back to the model as instructions.

### Agent loop (src/agent/main.py)
- Uses the OpenAI Chat Completions API with streaming (`client.chat.completions.stream`).
- System prompt = `BASE_PROMPT` + contents of `AGENTS.md`.
- Outer loop: chat with the user (`exit` quits). Inner loop: keep calling the model
  until it responds without tool calls.
- Tool results are appended as `{"role": "tool", "tool_call_id": ..., "content": result}`.

### Notes
- Keep the "What's inside" section of README.md up to date when files in src/agent change.
