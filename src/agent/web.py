"""A browser UI for curry: pick a folder, chat, and approve tool calls.

Run it from the repo:  uv run python -m agent.web
It reuses tools.py as-is (same tools, MCP servers and approval rules);
only the approval prompt moves from the terminal to the browser.
"""

import json
import os
import secrets
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from dotenv import load_dotenv
from openai import OpenAI

from agent import tools as harness

load_dotenv()

client = OpenAI(base_url=os.environ["BASE_URL"], api_key=os.environ["API_KEY"])
MODEL = os.environ["MODEL"]
PORT = 8765

BASE_PROMPT = """You are an assistant helping me with anything. Your replies are rendered as Markdown in a chat window:
use short paragraphs, bullet lists where they help, **bold** for key points, and fenced code blocks
with a language tag (```python, ```bash, ...) for any code, commands or file contents. Keep headings rare.
All commands should be safe to run. If you are unsure, ask the user. Never delete data (rm -rf etc).
Read files before changing them."""

# only pages we serve know this, so other websites can't drive the agent
TOKEN = secrets.token_urlsafe(16)

KINDS = {"run_command": "shell", "read_file": "read", "write_file": "write"}

state: dict = {"folder": None, "messages": [], "schemas": [], "tool_info": {}}
turn_lock = threading.Lock()
stop = threading.Event()
pending: dict = {}  # tool call id -> {"event": Event, "answer": str}
current: dict = {"emit": None, "call_id": None}


class Stopped(Exception):
    pass


def web_approve(name, arguments):
    """Replaces the terminal prompt: ask the browser and wait for the answer."""
    call_id = current["call_id"]
    pending[call_id] = {"event": threading.Event(), "answer": ""}
    current["emit"]({"type": "approval", "id": call_id})
    deadline = time.time() + 600  # no answer in 10 minutes = no
    while not pending[call_id]["event"].wait(0.2):
        if stop.is_set() or time.time() > deadline:
            break
    answer = pending.pop(call_id)["answer"]
    if stop.is_set():
        raise Stopped()
    return answer


harness.approve = web_approve


def save():
    session = Path(".curry/session.json")
    session.parent.mkdir(exist_ok=True)
    session.write_text(json.dumps(state["messages"]))


def system_message():
    agents_md = Path("AGENTS.md").read_text() if Path("AGENTS.md").exists() else ""
    return {"role": "system", "content": BASE_PROMPT + "\n\n" + agents_md}, bool(agents_md)


def connect_servers(servers):
    """Ask each MCP server for its tools, one at a time, so a server that's down doesn't block the rest."""
    harness.MCP_TOOLS.clear()
    harness.MCP_SERVERS = {}
    schemas = harness.schemas()
    built_in = len(schemas)
    status = []
    for name, server in servers.items():
        harness.MCP_SERVERS = {name: server}
        try:
            found = harness.schemas()[built_in:]
        except Exception as e:
            while isinstance(e, ExceptionGroup):  # async errors arrive wrapped
                e = e.exceptions[0]
            status.append({"name": name, "connected": False, "error": f"{type(e).__name__}: {e}", "tools": []})
            continue
        schemas += found
        tools = [{"name": f["function"]["name"], "description": f["function"]["description"]} for f in found]
        status.append({"name": name, "connected": True, "tools": tools})
    harness.MCP_SERVERS = servers
    state["schemas"] = schemas
    return status


def open_folder(path, resume):
    os.chdir(path)

    # MCP servers and AGENTS.md come from the chosen folder, like running curry there
    config = Path(".mcp.json")
    servers = json.loads(config.read_text())["mcpServers"] if config.exists() else {}
    mcp = connect_servers(servers)

    info = {}
    for name in harness.TOOLS:
        info[name] = {"kind": KINDS.get(name, "tool"), "approval": name not in harness.NO_APPROVAL_NEEDED}
    for name, server in harness.MCP_TOOLS.items():
        server_name = next(k for k, v in harness.MCP_SERVERS.items() if v is server)
        info[name] = {"kind": "mcp", "server": server_name, "approval": name not in harness.NO_APPROVAL_NEEDED}
    state["tool_info"] = info

    system, has_agents_md = system_message()
    messages = [system]
    session = Path(".curry/session.json")
    resumed = False
    if resume and session.exists():
        messages = json.loads(session.read_text())
        messages[0] = system
        resumed = True

    state["folder"] = str(Path.cwd())
    state["messages"] = messages
    return {
        "folder": state["folder"],
        "agentsMd": has_agents_md,
        "mcpServers": [m["name"] for m in mcp if m["connected"]],
        "mcp": mcp,
        "toolInfo": info,
        "model": MODEL,
        "resumed": resumed,
        "hasSession": session.exists(),
        "history": messages[1:],
    }


def run_turn(text, emit):
    messages = state["messages"]
    start = len(messages)
    messages.append({"role": "user", "content": text})
    current["emit"] = emit
    stop.clear()
    began = time.time()
    usage = {"input": 0, "output": 0}
    steps = 0
    try:
        while True:
            with client.chat.completions.stream(
                model=MODEL,
                messages=messages,
                tools=state["schemas"],
                stream_options={"include_usage": True},
            ) as stream:
                for event in stream:
                    if stop.is_set():
                        raise Stopped()
                    if event.type == "content.delta":
                        emit({"type": "text", "delta": event.delta})

            final = stream.get_final_completion()
            if final.usage:
                usage["input"] += final.usage.prompt_tokens
                usage["output"] += final.usage.completion_tokens
            message = final.choices[0].message
            messages.append(message.model_dump(exclude_none=True))
            if not message.tool_calls:
                break

            for call in message.tool_calls:
                if call.type != "function":
                    continue
                name, arguments = call.function.name, call.function.arguments
                emit({"type": "tool_call", "id": call.id, "name": name, "arguments": arguments})
                current["call_id"] = call.id
                t = time.time()
                result = harness.run_tool(name, arguments)
                steps += 1
                emit({
                    "type": "tool_result", "id": call.id, "output": result[:8000],
                    "chars": len(result), "ms": int((time.time() - t) * 1000),
                })
                messages.append({"role": "tool", "tool_call_id": call.id, "content": result})
                if stop.is_set():
                    raise Stopped()
            emit({"type": "thinking"})
            save()
        save()
        emit({"type": "done", "usage": usage, "steps": steps, "seconds": round(time.time() - began, 1)})
    except Stopped:
        del messages[start:]  # drop the unfinished turn so the history stays valid
        emit({"type": "stopped"})
    except Exception as e:
        del messages[start:]
        try:
            emit({"type": "error", "message": f"{type(e).__name__}: {e}"})
        except OSError:
            pass  # the browser went away


def list_dirs(path):
    folder = Path(path).expanduser().resolve()
    dirs = []
    for child in sorted(folder.iterdir(), key=lambda p: p.name.lower()):
        if child.is_dir() and not child.name.startswith("."):
            dirs.append({
                "name": child.name,
                "path": str(child),
                "agentsMd": (child / "AGENTS.md").exists(),
                "mcp": (child / ".mcp.json").exists(),
                "session": (child / ".curry" / "session.json").exists(),
            })
    return {"path": str(folder), "parent": str(folder.parent), "home": str(Path.home()), "dirs": dirs[:500]}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def send_json(self, data, status=200):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def authorized(self):
        if self.headers.get("X-Token") != TOKEN:
            self.send_json({"error": "forbidden"}, 403)
            return False
        return True

    def read_body(self):
        length = int(self.headers.get("Content-Length", 0))
        return json.loads(self.rfile.read(length) or b"{}")

    def do_GET(self):
        url = urlparse(self.path)
        if url.path == "/":
            start = Path.home() / "cs" if (Path.home() / "cs").exists() else Path.home()
            html = PAGE.replace("__TOKEN__", TOKEN).replace("__START__", json.dumps(str(start)))
            body = html.encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif url.path == "/api/dirs":
            if not self.authorized():
                return
            path = parse_qs(url.query).get("path", [str(Path.home())])[0]
            try:
                self.send_json(list_dirs(path))
            except OSError as e:
                self.send_json({"error": str(e)}, 400)
        else:
            self.send_json({"error": "not found"}, 404)

    def do_POST(self):
        if not self.authorized():
            return
        data = self.read_body()

        if self.path == "/api/folder":
            if not turn_lock.acquire(blocking=False):
                return self.send_json({"error": "curry is busy. Stop it first."}, 409)
            try:
                self.send_json(open_folder(data["path"], data.get("resume", False)))
            except Exception as e:
                self.send_json({"error": f"{type(e).__name__}: {e}"}, 400)
            finally:
                turn_lock.release()

        elif self.path == "/api/new":
            if not turn_lock.acquire(blocking=False):
                return self.send_json({"error": "curry is busy. Stop it first."}, 409)
            try:
                state["messages"] = [system_message()[0]]
                self.send_json({"ok": True})
            finally:
                turn_lock.release()

        elif self.path == "/api/approve":
            item = pending.get(data.get("id"))
            if item:
                item["answer"] = data.get("answer", "")
                item["event"].set()
            self.send_json({"ok": bool(item)})

        elif self.path == "/api/stop":
            stop.set()
            self.send_json({"ok": True})

        elif self.path == "/api/chat":
            if state["folder"] is None:
                return self.send_json({"error": "Pick a folder first."}, 400)
            if not turn_lock.acquire(blocking=False):
                return self.send_json({"error": "curry is busy."}, 409)
            try:
                self.send_response(200)
                self.send_header("Content-Type", "application/x-ndjson")
                self.send_header("Cache-Control", "no-cache")
                self.end_headers()

                def emit(event):
                    self.wfile.write((json.dumps(event) + "\n").encode())
                    self.wfile.flush()

                run_turn(data["text"], emit)
            finally:
                turn_lock.release()
        else:
            self.send_json({"error": "not found"}, 404)


PAGE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>curry</title>
<style>
  /* palette: Course Catalyst's colors (emerald primary, pink secondary, its light and dark neutrals) */
  :root {
    --bg: hsl(150, 14%, 95%); --surface: #ffffff; --sunken: hsl(150, 12%, 91%);
    --ink: hsl(160, 22%, 9%); --ink-2: hsl(160, 10%, 28%); --muted: hsl(160, 7%, 42%);
    --line: hsl(150, 12%, 88%); --line-2: hsl(150, 10%, 80%);
    --accent: #059669; --accent-ink: #047857; --accent-soft: hsl(158, 55%, 92%);
    --btn: #047857; --btn-hover: #065f46; --btn-ink: #ffffff;
    --pink: #eb47b4; --pink-soft: #fde8f5;
    --ok: hsl(142, 72%, 29%); --ok-soft: hsl(142, 50%, 92%);
    --warn: hsl(32, 95%, 32%); --warn-soft: hsl(40, 90%, 92%);
    --bad: hsl(0, 72%, 42%); --bad-soft: hsl(0, 80%, 95%);
    --shell: hsl(240, 15%, 8%); --shell-ink: hsl(0, 0%, 92%);
    --k-shell: hsl(240, 10%, 25%); --k-read: #2a78d6; --k-write: #6250d6; --k-mcp: #eb47b4;
    --mono: ui-monospace, "SF Mono", SFMono-Regular, Menlo, monospace;
    --sans: -apple-system, BlinkMacSystemFont, "Inter", "Segoe UI", sans-serif;
    --shadow: 0 1px 3px rgba(16, 32, 24, .08);
    --shadow-lg: 0 6px 12px -2px rgba(16, 32, 24, .1), 0 3px 6px -3px rgba(16, 32, 24, .06);
  }
  @media (prefers-color-scheme: dark) {
    :root {
      --bg: hsl(240, 15%, 8%); --surface: hsl(240, 12%, 11%); --sunken: hsl(240, 10%, 16%);
      --ink: hsl(0, 0%, 98%); --ink-2: hsl(0, 0%, 75%); --muted: hsl(0, 0%, 57%);
      --line: hsl(240, 10%, 18%); --line-2: hsl(240, 10%, 25%);
      --accent: #10b981; --accent-ink: #34d399; --accent-soft: rgba(16, 185, 129, .14);
      --btn: #048660; --btn-hover: #047857; --btn-ink: #ffffff;
      --pink: hsl(320, 80%, 60%); --pink-soft: rgba(235, 71, 180, .14);
      --ok: hsl(142, 76%, 45%); --ok-soft: rgba(34, 197, 94, .13);
      --warn: hsl(38, 92%, 50%); --warn-soft: rgba(245, 158, 11, .12);
      --bad: hsl(0, 84%, 60%); --bad-soft: rgba(239, 68, 68, .13);
      --shell: hsl(240, 15%, 5%); --shell-ink: hsl(0, 0%, 90%);
      --k-shell: hsl(240, 10%, 30%); --k-read: #6cb6ff; --k-write: #a78bfa; --k-mcp: hsl(320, 80%, 60%);
      --shadow: 0 1px 3px rgba(0, 0, 0, .35);
      --shadow-lg: 0 6px 16px -2px rgba(0, 0, 0, .45);
    }
  }
  * { box-sizing: border-box; }
  html { color-scheme: light dark; }
  html, body { height: 100%; }
  body { margin: 0; font: 15px/1.55 var(--sans); color: var(--ink); background: var(--bg);
         display: grid; grid-template-columns: 300px 1fr; -webkit-font-smoothing: antialiased; }
  button { font: inherit; color: inherit; cursor: pointer; }
  svg { flex: none; }

  /* ---------- sidebar ---------- */
  aside { background: var(--surface); border-right: 1px solid var(--line); display: flex; flex-direction: column; min-height: 0; }
  .brand { display: flex; align-items: center; gap: 10px; padding: 18px 18px 14px; }
  .logo { width: 28px; height: 28px; border-radius: 8px; background: var(--btn); display: grid; place-items: center; color: #fff; font-weight: 800; font-size: 15px; }
  .brand b { font-size: 17px; letter-spacing: -0.02em; }
  .brand small { color: var(--muted); font-size: 12px; margin-left: auto; font-family: var(--mono); }
  .label { padding: 12px 18px 6px; font-size: 11px; font-weight: 600; letter-spacing: .07em; text-transform: uppercase; color: var(--muted); display: flex; align-items: center; }
  .label .link { margin-left: auto; text-transform: none; letter-spacing: 0; font-weight: 500; color: var(--muted); background: none; border: 0; padding: 0; font-size: 12px; }
  .label .link:hover { color: var(--ink); }
  .recent { padding: 0 10px; display: flex; flex-direction: column; gap: 1px; }
  .row { display: flex; align-items: center; gap: 9px; padding: 7px 8px; border-radius: 8px; font-size: 14px; cursor: pointer; border: 0; background: none; text-align: left; width: 100%; }
  .row:hover { background: var(--sunken); }
  .row.active { background: var(--accent-soft); color: var(--accent-ink); }
  .row .name { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .row .sub { color: var(--muted); font-size: 11px; font-family: var(--mono); }
  .row svg { color: var(--muted); }
  .row.active svg { color: var(--accent); }
  .tags { display: flex; gap: 4px; }
  .tag { font-size: 10px; font-weight: 600; padding: 1px 5px; border-radius: 4px; background: var(--sunken); color: var(--muted); letter-spacing: .02em; }
  .tag.mcp { background: var(--pink-soft); color: var(--pink); }
  .mcp-list { padding: 0 10px; max-height: 45vh; overflow: auto; }
  .mcp-list .status { width: 8px; height: 8px; margin: 0 4px 0 3px; border-radius: 50%; background: var(--bad); flex: none; }
  .mcp-list .status.on { background: var(--ok); box-shadow: 0 0 0 3px var(--ok-soft); }
  .mcp-list .row .chev { transition: transform .15s; }
  .mcp-list .open > .row .chev { transform: rotate(90deg); }
  .mcp-tools { display: none; margin: 2px 0 6px 15px; padding-left: 12px; border-left: 1px solid var(--line); }
  .mcp-list .open > .mcp-tools { display: block; max-height: 28vh; overflow: auto; }
  .mcp-tools div { padding: 3px 0; font: 12px/1.4 var(--mono); color: var(--ink-2); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .mcp-tools .err { color: var(--bad); white-space: normal; overflow-wrap: anywhere; }
  .mcp-none { padding: 2px 8px 6px; font-size: 13px; color: var(--muted); }
  .browser { flex: 1; min-height: 0; display: flex; flex-direction: column; margin-top: 4px; }
  .crumbs { padding: 0 18px 8px; display: flex; flex-wrap: wrap; gap: 2px; font: 12px var(--mono); color: var(--muted); }
  .crumbs button { border: 0; background: none; padding: 1px 3px; border-radius: 4px; color: var(--muted); font: inherit; }
  .crumbs button:hover { background: var(--sunken); color: var(--ink); }
  .crumbs button:last-child { color: var(--ink); font-weight: 600; }
  .filter { margin: 0 14px 8px; position: relative; }
  .filter input { width: 100%; font: inherit; font-size: 13px; padding: 7px 10px 7px 30px; border-radius: 8px; border: 1px solid var(--line); background: var(--bg); color: var(--ink); }
  .filter input:focus { outline: none; border-color: var(--accent); box-shadow: 0 0 0 3px var(--accent-soft); }
  .filter svg { position: absolute; left: 9px; top: 9px; color: var(--muted); }
  .dirs { flex: 1; overflow: auto; padding: 0 10px 8px; }
  .open-bar { border-top: 1px solid var(--line); padding: 14px 18px 18px; display: flex; flex-direction: column; gap: 10px; }
  .open-bar .target { font: 12px var(--mono); color: var(--ink-2); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .check { display: flex; align-items: center; gap: 8px; font-size: 13px; color: var(--ink-2); cursor: pointer; user-select: none; }
  .check input { accent-color: var(--accent); }
  .check.disabled { opacity: .45; cursor: default; }
  .btn { display: inline-flex; align-items: center; justify-content: center; gap: 7px; border-radius: 9px; padding: 8px 14px; font-size: 14px; font-weight: 500; border: 1px solid var(--line-2); background: var(--surface); }
  .btn:hover { background: var(--sunken); }
  .btn.primary { background: var(--btn); color: var(--btn-ink); border-color: var(--btn); }
  .btn.primary:hover { background: var(--btn-hover); border-color: var(--btn-hover); }
  .btn.ok { background: var(--btn); border-color: var(--btn); color: var(--btn-ink); }
  .btn.ok:hover { background: var(--btn-hover); border-color: var(--btn-hover); }
  .btn.ghost { border-color: transparent; background: none; color: var(--ink-2); }
  .btn.ghost:hover { background: var(--sunken); }
  .btn:disabled { opacity: .45; cursor: default; }
  kbd { font: 11px var(--mono); padding: 0 5px; border-radius: 4px; border: 1px solid currentColor; opacity: .6; }

  /* ---------- main ---------- */
  main { display: flex; flex-direction: column; min-width: 0; min-height: 0; }
  header { display: flex; align-items: center; gap: 14px; padding: 12px 24px; border-bottom: 1px solid var(--line); background: color-mix(in srgb, var(--bg) 85%, transparent); backdrop-filter: blur(8px); min-height: 60px; }
  header .title { min-width: 0; }
  header .title b { font-size: 15px; display: block; letter-spacing: -0.01em; }
  header .title span { font: 12px var(--mono); color: var(--muted); display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .chips { display: flex; gap: 6px; flex-wrap: wrap; margin-left: auto; align-items: center; }
  .chip { display: inline-flex; align-items: center; gap: 5px; font-size: 12px; padding: 3px 9px; border-radius: 999px; background: var(--surface); border: 1px solid var(--line); color: var(--ink-2); white-space: nowrap; }
  .chip .dot { width: 6px; height: 6px; border-radius: 50%; background: var(--muted); }
  .chip.on .dot { background: var(--accent); }
  .chip.mcp .dot { background: var(--pink); }

  #scroller { flex: 1; overflow: auto; scroll-behavior: smooth; }
  #log { max-width: 820px; margin: 0 auto; padding: 28px 24px 24px; display: flex; flex-direction: column; gap: 18px; }

  .welcome { margin: 12vh auto 0; text-align: center; max-width: 460px; }
  .welcome .logo { width: 48px; height: 48px; border-radius: 14px; font-size: 24px; margin: 0 auto 18px; }
  .welcome h1 { font-size: 24px; letter-spacing: -0.03em; margin: 0 0 8px; }
  .welcome p { color: var(--muted); margin: 0 0 22px; }
  .suggest { display: flex; flex-wrap: wrap; gap: 8px; justify-content: center; }
  .suggest button { border: 1px solid var(--line); background: var(--surface); border-radius: 999px; padding: 7px 14px; font-size: 13px; color: var(--ink-2); box-shadow: var(--shadow); transition: border-color .15s, color .15s, background .15s; }
  .suggest button:hover { border-color: var(--accent); color: var(--accent-ink); background: var(--accent-soft); }

  .turn-user { align-self: flex-end; max-width: 78%; background: var(--surface); border: 1px solid var(--line); padding: 10px 15px; border-radius: 16px 16px 4px 16px; white-space: pre-wrap; word-wrap: break-word; box-shadow: var(--shadow); }
  .turn-ai { display: flex; gap: 12px; align-items: flex-start; }
  .avatar { width: 26px; height: 26px; border-radius: 8px; background: var(--btn); color: #fff; display: grid; place-items: center; font-weight: 800; font-size: 13px; margin-top: 1px; flex: none; }
  .ai-body { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 10px; }
  .md { word-wrap: break-word; line-height: 1.65; }
  .md > :first-child { margin-top: 0; } .md > :last-child { margin-bottom: 0; }
  .md p { margin: 0 0 12px; }
  .md h1, .md h2, .md h3, .md h4 { line-height: 1.3; letter-spacing: -0.01em; margin: 20px 0 8px; }
  .md h1 { font-size: 20px; } .md h2 { font-size: 17px; } .md h3 { font-size: 15.5px; } .md h4 { font-size: 14.5px; color: var(--ink-2); }
  .md ul, .md ol { margin: 0 0 12px; padding-left: 22px; }
  .md li { margin: 3px 0; } .md li::marker { color: var(--muted); }
  .md strong { font-weight: 650; }
  .md a { color: var(--accent-ink); text-underline-offset: 2px; }
  .md hr { border: 0; border-top: 1px solid var(--line); margin: 18px 0; }
  .md blockquote { margin: 0 0 12px; padding: 2px 0 2px 14px; border-left: 3px solid var(--line-2); color: var(--ink-2); }
  .md :not(pre) > code { font: 0.87em var(--mono); background: var(--sunken); border: 1px solid var(--line); padding: 1px 5px; border-radius: 5px; }
  .md table { border-collapse: collapse; margin: 0 0 12px; font-size: 14px; display: block; overflow-x: auto; }
  .md th, .md td { border: 1px solid var(--line); padding: 6px 10px; text-align: left; vertical-align: top; }
  .md th { background: var(--sunken); font-weight: 600; }
  .code { margin: 0 0 12px; border-radius: 11px; overflow: hidden; background: var(--shell); border: 1px solid color-mix(in srgb, var(--shell) 70%, var(--line)); }
  .code-head { display: flex; align-items: center; justify-content: space-between; padding: 6px 8px 6px 14px; font: 11.5px var(--mono); color: color-mix(in srgb, var(--shell-ink) 55%, transparent); border-bottom: 1px solid rgba(255,255,255,.07); }
  .copy { display: inline-flex; align-items: center; gap: 5px; border: 0; background: rgba(255,255,255,.07); color: var(--shell-ink); font: 12px var(--sans); padding: 4px 9px; border-radius: 6px; }
  .copy:hover { background: rgba(255,255,255,.14); }
  .copy.done { color: #34d399; }
  .code pre { margin: 0; padding: 12px 14px 14px; overflow-x: auto; }
  .code code { font: 13px/1.6 var(--mono); color: var(--shell-ink); white-space: pre; tab-size: 4; }

  .typing { display: inline-flex; gap: 4px; padding: 8px 0; }
  .typing i { width: 6px; height: 6px; border-radius: 50%; background: var(--muted); animation: blink 1.2s infinite both; }
  .typing i:nth-child(2) { animation-delay: .2s; } .typing i:nth-child(3) { animation-delay: .4s; }
  @keyframes blink { 0%, 80%, 100% { opacity: .25; } 40% { opacity: 1; } }

  .meta { font-size: 12px; color: var(--muted); display: flex; gap: 12px; flex-wrap: wrap; }
  .notice { font-size: 13px; padding: 8px 12px; border-radius: 8px; background: var(--bad-soft); color: var(--bad); }
  .notice.soft { background: var(--sunken); color: var(--ink-2); }

  /* tool steps */
  .steps { display: flex; flex-direction: column; border: 1px solid var(--line); border-radius: 12px; background: var(--surface); overflow: hidden; box-shadow: var(--shadow); }
  .step { border-top: 1px solid var(--line); }
  .step:first-child { border-top: 0; }
  .step-head { display: flex; align-items: center; gap: 10px; padding: 9px 12px; cursor: pointer; user-select: none; }
  .step-head:hover { background: var(--sunken); }
  .kind { width: 24px; height: 24px; border-radius: 7px; display: grid; place-items: center; color: #fff; flex: none; }
  .kind.shell { background: var(--k-shell); } .kind.read { background: var(--k-read); } .kind.write { background: var(--k-write); } .kind.mcp { background: var(--k-mcp); } .kind.tool { background: var(--muted); }
  .step-title { flex: 1; min-width: 0; display: flex; align-items: baseline; gap: 8px; }
  .step-title .verb { font-weight: 600; font-size: 13.5px; white-space: nowrap; }
  .step-title .what { font: 12.5px var(--mono); color: var(--ink-2); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .step-right { display: flex; align-items: center; gap: 8px; font-size: 12px; color: var(--muted); }
  .badge { font-size: 11px; font-weight: 600; padding: 2px 8px; border-radius: 999px; display: inline-flex; align-items: center; gap: 4px; }
  .badge.ok { background: var(--ok-soft); color: var(--ok); }
  .badge.bad { background: var(--bad-soft); color: var(--bad); }
  .badge.wait { background: var(--warn-soft); color: var(--warn); }
  .badge.run { background: var(--sunken); color: var(--muted); }
  .spin { width: 12px; height: 12px; border: 2px solid currentColor; border-right-color: transparent; border-radius: 50%; animation: spin .7s linear infinite; }
  @keyframes spin { to { transform: rotate(360deg); } }
  .chev { color: var(--muted); transition: transform .15s; }
  .step.open .chev { transform: rotate(90deg); }
  .step-body { display: none; padding: 0 12px 12px 46px; flex-direction: column; gap: 10px; }
  .step.open .step-body { display: flex; }
  .sub-label { font-size: 11px; font-weight: 600; text-transform: uppercase; letter-spacing: .06em; color: var(--muted); margin-bottom: 4px; }
  .term { background: var(--shell); color: var(--shell-ink); border-radius: 9px; padding: 10px 12px; font: 12.5px/1.5 var(--mono); white-space: pre-wrap; word-break: break-word; max-height: 340px; overflow: auto; margin: 0; }
  .term .prompt { color: #10b981; user-select: none; }
  .kv { display: grid; grid-template-columns: max-content 1fr; gap: 4px 14px; font: 12.5px var(--mono); background: var(--sunken); border-radius: 9px; padding: 10px 12px; }
  .kv .k { color: var(--muted); } .kv .v { white-space: pre-wrap; word-break: break-word; max-height: 200px; overflow: auto; }
  .file { border: 1px solid var(--line); border-radius: 9px; overflow: hidden; }
  .file-head { font: 12px var(--mono); padding: 6px 10px; background: var(--sunken); color: var(--ink-2); display: flex; justify-content: space-between; }
  .file pre { margin: 0; padding: 8px 0; font: 12px/1.55 var(--mono); max-height: 300px; overflow: auto; counter-reset: ln; }
  .file pre span { display: block; padding: 0 12px 0 0; white-space: pre-wrap; word-break: break-word; }
  .file pre span::before { counter-increment: ln; content: counter(ln); display: inline-block; width: 38px; padding-right: 10px; text-align: right; color: var(--muted); user-select: none; }
  .more { font-size: 12px; color: var(--muted); }

  .approval { margin: 0 12px 12px; border: 1px solid color-mix(in srgb, var(--warn) 45%, transparent); background: var(--warn-soft); border-radius: 10px; padding: 12px; display: flex; flex-direction: column; gap: 10px; }
  .approval .q { font-weight: 600; font-size: 14px; display: flex; align-items: center; gap: 8px; color: var(--ink); }
  .approval .actions { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
  .approval input { flex: 1; min-width: 200px; font: inherit; font-size: 13px; padding: 7px 11px; border: 1px solid var(--line-2); border-radius: 9px; background: var(--surface); color: var(--ink); }
  .approval input:focus { outline: none; border-color: var(--accent); box-shadow: 0 0 0 3px var(--accent-soft); }

  /* composer */
  .composer-wrap { padding: 8px 24px 20px; }
  form#composer { max-width: 820px; margin: 0 auto; background: var(--surface); border: 1px solid var(--line-2); border-radius: 16px; box-shadow: var(--shadow-lg); padding: 10px 10px 10px 16px; display: flex; align-items: flex-end; gap: 10px; }
  form#composer:focus-within { border-color: var(--accent); box-shadow: 0 0 0 3px var(--accent-soft), var(--shadow); }
  textarea { flex: 1; border: 0; outline: none; resize: none; font: inherit; background: none; color: var(--ink); max-height: 220px; padding: 6px 0; line-height: 1.5; }
  .send { width: 36px; height: 36px; border-radius: 10px; border: 0; background: var(--btn); color: var(--btn-ink); display: grid; place-items: center; flex: none; }
  .send:disabled { opacity: .3; cursor: default; }
  .send.stop { background: var(--bad); color: #fff; }
  .hint { max-width: 820px; margin: 6px auto 0; font-size: 11.5px; color: var(--muted); display: flex; gap: 14px; padding: 0 4px; }
</style>
</head>
<body>
<aside>
  <div class="brand"><div class="logo">c</div><b>curry</b><small id="model"></small></div>

  <div id="recentWrap" hidden>
    <div class="label">Recent <button class="link" id="clearRecent">clear</button></div>
    <div class="recent" id="recent"></div>
  </div>

  <div id="mcpWrap" hidden>
    <div class="label">MCP servers</div>
    <div class="mcp-list" id="mcpList"></div>
  </div>

  <div class="browser">
    <div class="label">Browse</div>
    <div class="crumbs" id="crumbs"></div>
    <div class="filter">
      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg>
      <input id="filter" placeholder="Filter folders" autocomplete="off">
    </div>
    <div class="dirs" id="dirs"></div>
  </div>

  <div class="open-bar">
    <div class="target" id="target"></div>
    <label class="check" id="resumeLabel"><input type="checkbox" id="resume"> Resume the saved session</label>
    <button class="btn primary" id="open">Open in curry</button>
  </div>
</aside>

<main>
  <header>
    <div class="title"><b id="hTitle">No folder open</b><span id="hPath">Pick a folder on the left to start</span></div>
    <div class="chips" id="chips"></div>
    <button class="btn ghost" id="newChat" hidden title="Start over (the saved session is replaced on your next message)">
      <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M12 5v14M5 12h14"/></svg>New chat</button>
  </header>

  <div id="scroller"><div id="log"></div></div>

  <div class="composer-wrap">
    <form id="composer">
      <textarea id="input" rows="1" placeholder="Open a folder to start chatting" disabled></textarea>
      <button class="send" id="send" type="submit" disabled title="Send">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M12 19V5M5 12l7-7 7 7"/></svg>
      </button>
    </form>
    <div class="hint"><span><kbd>Enter</kbd> send</span><span><kbd>Shift</kbd>+<kbd>Enter</kbd> new line</span><span><kbd>Esc</kbd> stop</span><span><kbd>Y</kbd>/<kbd>N</kbd> approve or deny</span></div>
  </div>
</main>

<script>
const TOKEN = "__TOKEN__";
const H = { "Content-Type": "application/json", "X-Token": TOKEN };
const $ = (id) => document.getElementById(id);
const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
const esc = (s) => s.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

const ICON = {
  shell: '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="m5 7 5 5-5 5M12 18h7"/></svg>',
  read: '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z"/><path d="M14 3v6h6M8 13h8M8 17h5"/></svg>',
  write: '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z"/></svg>',
  mcp: '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 2v6M15 2v6M7 8h10v4a5 5 0 0 1-10 0zM12 17v5"/></svg>',
  tool: '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3"/></svg>',
  folder: '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"><path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/></svg>',
  up: '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 14 4 9l5-5"/><path d="M4 9h11a5 5 0 0 1 0 10h-3"/></svg>',
  chev: '<svg class="chev" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="m9 6 6 6-6 6"/></svg>',
  shield: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3 4 6v6c0 5 3.5 8 8 9 4.5-1 8-4 8-9V6z"/></svg>',
  send: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M12 19V5M5 12l7-7 7 7"/></svg>',
  stop: '<svg width="13" height="13" viewBox="0 0 24 24" fill="currentColor"><rect x="5" y="5" width="14" height="14" rx="2.5"/></svg>',
};

/* ---------- state ---------- */
let browsing = __START__;
let selected = null;           // folder picked in the browser
let session = null;            // the open folder's info
let busy = false;
let dirCache = [];
const steps = {};              // tool call id -> step element

/* ---------- markdown: line by line, everything escaped first, so model output can't inject HTML ---------- */
const COPY_ICON = '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15V6a2 2 0 0 1 2-2h9"/></svg>';
function md(src) {
  const lines = src.replace(/\r/g, "").split("\n");
  const out = [];
  const isFence = (l) => /^\s*(```|~~~)/.test(l);
  const isList = (l) => /^\s*([-*+]|\d+[.)])\s+/.test(l);
  const isTableSep = (l) => /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/.test(l);
  const special = (l, next) => isFence(l) || /^\s*#{1,4}\s/.test(l) || /^\s*>/.test(l) || isList(l) || /^\s*(-{3,}|\*{3,})\s*$/.test(l) || (l.includes("|") && next !== undefined && isTableSep(next));
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    if (isFence(line)) {
      const lang = line.trim().replace(/^(```|~~~)/, "").trim().split(/\s+/)[0] || "";
      const code = []; i++;
      while (i < lines.length && !/^\s*(```|~~~)\s*$/.test(lines[i])) code.push(lines[i++]);
      i++;  // closing fence (or the end while streaming)
      out.push(`<div class="code"><div class="code-head"><span>${esc(lang || "text")}</span><button class="copy" type="button">${COPY_ICON}Copy</button></div><pre><code>${esc(code.join("\n"))}</code></pre></div>`);
      continue;
    }
    const h = line.match(/^\s*(#{1,4})\s+(.*)/);
    if (h) { out.push(`<h${h[1].length}>${inline(h[2])}</h${h[1].length}>`); i++; continue; }
    if (/^\s*(-{3,}|\*{3,})\s*$/.test(line)) { out.push("<hr>"); i++; continue; }
    if (/^\s*>/.test(line)) {
      const q = []; while (i < lines.length && /^\s*>/.test(lines[i])) q.push(lines[i++].replace(/^\s*>\s?/, ""));
      out.push(`<blockquote>${md(q.join("\n"))}</blockquote>`); continue;
    }
    if (line.includes("|") && i + 1 < lines.length && isTableSep(lines[i + 1])) {
      const cells = (l) => l.trim().replace(/^\||\|$/g, "").split("|").map((c) => inline(c.trim()));
      const head = cells(line); i += 2;
      const rows = []; while (i < lines.length && lines[i].includes("|") && lines[i].trim()) rows.push(cells(lines[i++]));
      out.push("<table><thead><tr>" + head.map((c) => `<th>${c}</th>`).join("") + "</tr></thead><tbody>" +
        rows.map((r) => "<tr>" + r.map((c) => `<td>${c}</td>`).join("") + "</tr>").join("") + "</tbody></table>");
      continue;
    }
    if (isList(line)) {
      const ordered = /^\s*\d/.test(line);
      const items = [];
      while (i < lines.length && (isList(lines[i]) || (/^\s{2,}\S/.test(lines[i]) && items.length))) {
        if (isList(lines[i])) items.push(lines[i].replace(/^\s*([-*+]|\d+[.)])\s+/, ""));
        else items[items.length - 1] += " " + lines[i].trim();
        i++;
      }
      const tag = ordered ? "ol" : "ul";
      out.push(`<${tag}>` + items.map((t) => `<li>${inline(t)}</li>`).join("") + `</${tag}>`);
      continue;
    }
    if (!line.trim()) { i++; continue; }
    const para = [];
    while (i < lines.length && lines[i].trim() && !special(lines[i], lines[i + 1])) para.push(lines[i++]);
    if (!para.length) para.push(lines[i++]);
    out.push(`<p>${para.map(inline).join("<br>")}</p>`);
  }
  return out.join("");
}
function inline(text) {
  const codes = [];
  let t = esc(text).replace(/`([^`]+)`/g, (_, c) => { codes.push(c); return "\u0000" + (codes.length - 1) + "\u0000"; });
  t = t.replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noreferrer">$1</a>')
       .replace(/(^|[\s(])(https?:\/\/[^\s<)]+)/g, '$1<a href="$2" target="_blank" rel="noreferrer">$2</a>')
       .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
       .replace(/(^|[^*\w])\*([^*\s][^*]*?)\*(?!\w)/g, "$1<em>$2</em>")
       .replace(/(^|[^\w])_([^_\s][^_]*?)_(?!\w)/g, "$1<em>$2</em>");
  return t.replace(/\u0000(\d+)\u0000/g, (_, n) => `<code>${codes[+n]}</code>`);
}

/* copy buttons: one listener for every code block, including ones re-rendered while streaming */
document.addEventListener("click", async (e) => {
  const btn = e.target.closest(".copy"); if (!btn) return;
  const code = btn.closest(".code").querySelector("code").textContent;
  try { await navigator.clipboard.writeText(code); }
  catch { const t = document.createElement("textarea"); t.value = code; document.body.append(t); t.select(); document.execCommand("copy"); t.remove(); }
  btn.classList.add("done"); btn.innerHTML = COPY_ICON + "Copied";
  setTimeout(() => { btn.classList.remove("done"); btn.innerHTML = COPY_ICON + "Copy"; }, 1500);
});

/* ---------- folder browser ---------- */
async function browse(path) {
  const r = await fetch("/api/dirs?path=" + encodeURIComponent(path), { headers: H });
  const data = await r.json();
  if (data.error) return;
  browsing = data.path; dirCache = data.dirs;
  $("filter").value = "";
  renderCrumbs(data.path, data.home);
  renderDirs(data.parent);
  select(data.path, data.dirs.length >= 0 ? null : null);
}
function renderCrumbs(path, home) {
  const c = $("crumbs"); c.innerHTML = "";
  let shown = path, base = "";
  if (path.startsWith(home)) { shown = "~" + path.slice(home.length); base = home; }
  const parts = shown.split("/").filter(Boolean);
  let acc = shown.startsWith("~") ? base : "";
  parts.forEach((p, i) => {
    if (i === 0 && p === "~") { acc = home; } else { acc += "/" + p; }
    const target = acc;
    const b = el("button", null, p); b.onclick = () => browse(target); c.append(b);
    if (i < parts.length - 1) c.append(el("span", null, "/"));
  });
}
function renderDirs(parent) {
  const list = $("dirs"); list.innerHTML = "";
  const q = $("filter").value.trim().toLowerCase();
  if (!q) {
    const up = el("button", "row"); up.innerHTML = ICON.up; up.append(el("span", "name", "Up one level"));
    up.onclick = () => browse(parent); list.append(up);
  }
  for (const d of dirCache.filter((d) => d.name.toLowerCase().includes(q))) {
    const row = el("button", "row"); row.innerHTML = ICON.folder; row.append(el("span", "name", d.name));
    const tags = el("span", "tags");
    if (d.mcp) tags.append(el("span", "tag mcp", "MCP"));
    if (d.agentsMd) tags.append(el("span", "tag", "AGENTS"));
    if (d.session) tags.append(el("span", "tag", "SESSION"));
    row.append(tags);
    row.onclick = () => browse(d.path);
    row.ondblclick = () => openFolder(d.path);
    list.append(row);
  }
}
$("filter").oninput = () => renderDirs(browsing.split("/").slice(0, -1).join("/") || "/");
$("filter").onkeydown = (e) => {
  if (e.key === "Enter") { const first = $("dirs").querySelector(".row:not(:first-child), .row"); const match = dirCache.find((d) => d.name.toLowerCase().includes($("filter").value.trim().toLowerCase())); if (match) browse(match.path); }
};
function select(path) {
  selected = path;
  const short = path.replace(/^\/Users\/[^/]+/, "~");
  $("target").textContent = short;
  const d = dirCache; // nothing else to show
}

/* ---------- recent folders ---------- */
const recentKey = "curry.recent";
const getRecent = () => JSON.parse(localStorage.getItem(recentKey) || "[]");
function pushRecent(path) { localStorage.setItem(recentKey, JSON.stringify([path, ...getRecent().filter((p) => p !== path)].slice(0, 6))); renderRecent(); }
function renderRecent() {
  const items = getRecent(); $("recentWrap").hidden = !items.length;
  const list = $("recent"); list.innerHTML = "";
  for (const p of items) {
    const row = el("button", "row" + (session && session.folder === p ? " active" : ""));
    row.innerHTML = ICON.folder;
    row.append(el("span", "name", p.split("/").pop() || p));
    row.append(el("span", "sub", p.replace(/^\/Users\/[^/]+/, "~").split("/").slice(-2, -1)[0] || ""));
    row.title = p;
    row.onclick = () => openFolder(p);
    list.append(row);
  }
}
$("clearRecent").onclick = () => { localStorage.removeItem(recentKey); renderRecent(); };

/* ---------- open a folder ---------- */
$("open").onclick = () => openFolder(selected);
async function openFolder(path) {
  if (busy) return;
  $("open").disabled = true; $("open").textContent = "Connecting...";
  const r = await fetch("/api/folder", { method: "POST", headers: H, body: JSON.stringify({ path, resume: $("resume").checked }) });
  const data = await r.json();
  $("open").disabled = false; $("open").textContent = "Open in curry";
  if (data.error) { flash(data.error); return; }
  session = data; $("resume").checked = false;
  pushRecent(data.folder);
  $("model").textContent = data.model;
  $("hTitle").textContent = data.folder.split("/").pop() || data.folder;
  $("hPath").textContent = data.folder.replace(/^\/Users\/[^/]+/, "~");
  const chips = $("chips"); chips.innerHTML = "";
  const tools = Object.keys(data.toolInfo).length;
  chips.append(chip(tools + " tools", "on"));
  for (const s of data.mcpServers) {
    const n = Object.values(data.toolInfo).filter((t) => t.server === s).length;
    chips.append(chip(s + " · " + n, "mcp"));
  }
  renderMcp(data.mcp);
  chips.append(chip(data.agentsMd ? "AGENTS.md" : "no AGENTS.md", data.agentsMd ? "on" : ""));
  $("newChat").hidden = false;
  $("log").innerHTML = "";
  if (data.history.length) { renderHistory(data.history); $("log").append(el("div", "notice soft", "Resumed the saved session. New messages continue it.")); }
  else welcome();
  $("input").disabled = false; $("send").disabled = false;
  $("input").placeholder = "Ask curry anything about " + (data.folder.split("/").pop() || "this folder") + "...";
  $("input").focus(); scrollDown();
}
function renderMcp(servers) {
  $("mcpWrap").hidden = false;
  const list = $("mcpList"); list.innerHTML = "";
  if (!servers.length) { list.append(el("div", "mcp-none", "None in this folder")); return; }
  for (const s of servers) {
    const box = el("div", "open");
    const row = el("button", "row"); row.type = "button"; row.setAttribute("aria-expanded", "true");
    row.append(el("span", "status" + (s.connected ? " on" : "")), el("span", "name", s.name));
    row.append(el("span", "sub", s.connected ? s.tools.length + (s.tools.length === 1 ? " tool" : " tools") : "not connected"));
    row.insertAdjacentHTML("beforeend", ICON.chev);
    row.title = s.connected ? "Connected" : "Not connected";
    row.onclick = () => row.setAttribute("aria-expanded", box.classList.toggle("open"));
    const tools = el("div", "mcp-tools");
    if (!s.connected) tools.append(el("div", "err", s.error));
    for (const t of s.tools) { const line = el("div", null, t.name); line.title = t.description || t.name; tools.append(line); }
    box.append(row, tools); list.append(box);
  }
}
function chip(text, cls) { const c = el("span", "chip " + (cls || "")); c.append(el("span", "dot"), document.createTextNode(text)); return c; }
function flash(text) { const n = el("div", "notice", text); $("log").append(n); scrollDown(); }

function welcome() {
  const w = el("div", "welcome");
  w.innerHTML = '<div class="logo">c</div>';
  w.append(el("h1", null, "What should we do in " + (session.folder.split("/").pop() || "here") + "?"));
  w.append(el("p", null, "curry can read files, run commands and use this folder's MCP tools. Anything that changes something asks you first."));
  const s = el("div", "suggest");
  const ideas = ["What's in this folder?", "Summarize the README", "What changed in git recently?"];
  if (session.agentsMd) ideas.splice(1, 0, "What does AGENTS.md tell you?");
  if (session.mcpServers.length) ideas.push("What can you do with " + session.mcpServers[0] + "?");
  for (const i of ideas) { const b = el("button", null, i); b.onclick = () => send(i); s.append(b); }
  w.append(s); $("log").append(w);
}

$("newChat").onclick = async () => {
  if (busy) return;
  await fetch("/api/new", { method: "POST", headers: H, body: "{}" });
  $("log").innerHTML = ""; welcome(); $("input").focus();
};

/* ---------- chat rendering ---------- */
const scrollDown = () => { const s = $("scroller"); requestAnimationFrame(() => { s.scrollTop = s.scrollHeight; }); };

function userTurn(text) { $("log").querySelector(".welcome")?.remove(); $("log").append(el("div", "turn-user", text)); scrollDown(); }

function aiTurn() {
  const t = el("div", "turn-ai"); const a = el("div", "avatar", "c"); const body = el("div", "ai-body");
  t.append(a, body); $("log").append(t);
  return { body, text: null, raw: "", stepsBox: null, typing: null };
}
function setTyping(turn, on) {
  if (on && !turn.typing) { turn.typing = el("div", "typing"); turn.typing.innerHTML = "<i></i><i></i><i></i>"; turn.body.append(turn.typing); scrollDown(); }
  if (!on && turn.typing) { turn.typing.remove(); turn.typing = null; }
}
function addText(turn, delta) {
  setTyping(turn, false);
  if (!turn.text) { turn.text = el("div", "md"); turn.raw = ""; turn.body.append(turn.text); turn.stepsBox = null; }
  turn.raw += delta; turn.text.innerHTML = md(turn.raw); scrollDown();
}

function describe(name, args) {
  const info = (session && session.toolInfo[name]) || { kind: "tool" };
  let parsed = {}; try { parsed = JSON.parse(args || "{}"); } catch { parsed = { arguments: args }; }
  if (name === "run_command") return { kind: "shell", verb: "Run", what: parsed.command || "", parsed, info };
  if (name === "read_file") return { kind: "read", verb: "Read", what: parsed.path || "", parsed, info };
  if (name === "write_file") {
    const lines = (parsed.content || "").split("\n").length;
    return { kind: "write", verb: "Write", what: (parsed.path || "") + "  ·  " + lines + " lines", parsed, info };
  }
  if (info.kind === "mcp") return { kind: "mcp", verb: name, what: info.server + (Object.keys(parsed).length ? "  ·  " + Object.entries(parsed).map(([k, v]) => k + "=" + (typeof v === "string" ? v : JSON.stringify(v))).join(" ") : ""), parsed, info };
  return { kind: info.kind || "tool", verb: name, what: "", parsed, info };
}

function stepEl(turn, id, name, args) {
  setTyping(turn, false);
  if (!turn.stepsBox) { turn.stepsBox = el("div", "steps"); turn.body.append(turn.stepsBox); turn.text = null; }
  const d = describe(name, args);
  const step = el("div", "step");
  const head = el("div", "step-head");
  const k = el("div", "kind " + d.kind); k.innerHTML = ICON[d.kind] || ICON.tool;
  const title = el("div", "step-title"); title.append(el("span", "verb", d.verb), el("span", "what", d.what));
  const right = el("div", "step-right");
  const badge = el("span", "badge run"); badge.innerHTML = '<span class="spin"></span>running';
  right.append(badge); right.insertAdjacentHTML("beforeend", ICON.chev);
  head.append(k, title, right);
  head.onclick = () => step.classList.toggle("open");
  const body = el("div", "step-body");
  body.append(argsView(name, d));
  step.append(head, body);
  step._badge = badge; step._right = right; step._body = body; step._d = d;
  turn.stepsBox.append(step); steps[id] = step; scrollDown();
  return step;
}

function argsView(name, d) {
  const wrap = el("div");
  if (d.kind === "shell") {
    const pre = el("pre", "term"); pre.innerHTML = '<span class="prompt">$ </span>' + esc(d.parsed.command || ""); wrap.append(pre);
  } else if (d.kind === "write") {
    const f = el("div", "file"); const lines = (d.parsed.content || "").split("\n");
    const head = el("div", "file-head"); head.append(el("span", null, d.parsed.path || ""), el("span", null, lines.length + " lines"));
    const pre = el("pre"); for (const l of lines.slice(0, 400)) pre.append(el("span", null, l || " "));
    f.append(head, pre); wrap.append(f);
    if (lines.length > 400) wrap.append(el("div", "more", "... " + (lines.length - 400) + " more lines"));
  } else {
    const keys = Object.keys(d.parsed);
    if (!keys.length) { wrap.append(el("div", "more", "No arguments")); return wrap; }
    const kv = el("div", "kv");
    for (const key of keys) { const v = d.parsed[key]; kv.append(el("div", "k", key), el("div", "v", typeof v === "string" ? v : JSON.stringify(v, null, 2))); }
    wrap.append(kv);
  }
  return wrap;
}

function setBadge(step, cls, html) { step._badge.className = "badge " + cls; step._badge.innerHTML = html; }

function askApproval(id) {
  const step = steps[id]; if (!step) return;
  setBadge(step, "wait", "needs approval");
  step.classList.add("open");
  const box = el("div", "approval");
  const q = el("div", "q"); q.innerHTML = ICON.shield;
  const verbs = { shell: "Run this command?", write: "Write this file?", mcp: "Call " + step._d.verb + " on " + (step._d.info.server || "the server") + "?" };
  q.append(document.createTextNode(verbs[step._d.kind] || "Allow " + step._d.verb + "?"));
  const actions = el("div", "actions");
  const allow = el("button", "btn ok"); allow.type = "button"; allow.innerHTML = "Allow <kbd>Y</kbd>";
  const deny = el("button", "btn"); deny.type = "button"; deny.innerHTML = "Deny <kbd>N</kbd>";
  const input = el("input"); input.placeholder = "...or tell curry what to do instead";
  actions.append(allow, deny, input); box.append(q, actions);
  step.after(box);
  const answer = (text) => {
    if (box._done) return; box._done = true; box.remove(); pendingApproval = null;
    setBadge(step, "run", '<span class="spin"></span>running');
    fetch("/api/approve", { method: "POST", headers: H, body: JSON.stringify({ id, answer: text }) });
  };
  allow.onclick = () => answer("y");
  deny.onclick = () => answer(input.value.trim() || "n");
  input.onkeydown = (e) => { if (e.key === "Enter" && input.value.trim()) { e.preventDefault(); answer(input.value.trim()); } e.stopPropagation(); };
  pendingApproval = { allow: () => answer("y"), deny: () => answer("n"), box };
  allow.focus(); scrollDown();
}
let pendingApproval = null;

function finishStep(id, output, chars, ms) {
  const step = steps[id]; if (!step) return;
  step.classList.remove("open");
  const denied = output.startsWith("The user denied");
  const time = ms == null ? "" : ms < 1000 ? ms + " ms" : (ms / 1000).toFixed(1) + " s";
  if (denied) setBadge(step, "bad", "denied");
  else setBadge(step, "ok", '<svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round"><path d="m5 12 5 5 9-10"/></svg>' + (time || "done"));
  const out = el("div");
  out.append(el("div", "sub-label", denied ? "Your answer" : "Output · " + chars.toLocaleString() + " characters" + (chars > output.length ? " (showing " + output.length.toLocaleString() + ")" : "")));
  const pre = el("pre", "term"); pre.textContent = output || "(empty)"; out.append(pre);
  step._body.append(out);
}

function renderHistory(history) {
  let turn = null;
  for (const m of history) {
    if (m.role === "user") { userTurn(m.content); turn = null; }
    else if (m.role === "assistant") {
      if (!turn) turn = aiTurn();
      if (m.content) addText(turn, m.content);
      for (const c of m.tool_calls || []) stepEl(turn, c.id, c.function.name, c.function.arguments);
    } else if (m.role === "tool") finishStep(m.tool_call_id, m.content.slice(0, 8000), m.content.length, null);
  }
}

/* ---------- sending ---------- */
function setBusy(on) {
  busy = on;
  const b = $("send");
  b.classList.toggle("stop", on); b.innerHTML = on ? ICON.stop : ICON.send; b.title = on ? "Stop" : "Send";
  $("input").disabled = on; $("newChat").disabled = on; $("open").disabled = on;
  if (!on) $("input").focus();
}

async function send(text) {
  text = (text || "").trim(); if (!text || busy || !session) return;
  $("input").value = ""; autosize();
  userTurn(text);
  const turn = aiTurn(); setTyping(turn, true); setBusy(true);
  try {
    const r = await fetch("/api/chat", { method: "POST", headers: H, body: JSON.stringify({ text }) });
    if (!r.ok) { const d = await r.json(); setTyping(turn, false); turn.body.append(el("div", "notice", d.error)); }
    else {
      const reader = r.body.getReader(); const dec = new TextDecoder(); let buf = "";
      while (true) {
        const { value, done } = await reader.read(); if (done) break;
        buf += dec.decode(value, { stream: true });
        let i; while ((i = buf.indexOf("\n")) >= 0) { const line = buf.slice(0, i); buf = buf.slice(i + 1); if (line) handle(turn, JSON.parse(line)); }
      }
    }
  } catch (err) { setTyping(turn, false); turn.body.append(el("div", "notice", String(err))); }
  setTyping(turn, false);
  if (pendingApproval) { pendingApproval.box.remove(); pendingApproval = null; }
  setBusy(false); scrollDown();
}

function handle(turn, ev) {
  if (ev.type === "text") addText(turn, ev.delta);
  else if (ev.type === "tool_call") stepEl(turn, ev.id, ev.name, ev.arguments);
  else if (ev.type === "approval") askApproval(ev.id);
  else if (ev.type === "tool_result") finishStep(ev.id, ev.output, ev.chars, ev.ms);
  else if (ev.type === "thinking") setTyping(turn, true);
  else if (ev.type === "done") {
    const m = el("div", "meta");
    const tok = (n) => n >= 1000 ? (n / 1000).toFixed(1) + "k" : n;
    if (ev.steps) m.append(el("span", null, ev.steps + (ev.steps === 1 ? " tool call" : " tool calls")));
    m.append(el("span", null, tok(ev.usage.input) + " in · " + tok(ev.usage.output) + " out tokens"));
    m.append(el("span", null, ev.seconds + " s"));
    turn.body.append(m);
  } else if (ev.type === "stopped") {
    setTyping(turn, false);
    for (const s of turn.body.querySelectorAll(".badge.run, .badge.wait")) { s.className = "badge bad"; s.textContent = "stopped"; }
    turn.body.append(el("div", "notice soft", "Stopped. This turn was dropped from the session, so you can ask again."));
  } else if (ev.type === "error") { setTyping(turn, false); turn.body.append(el("div", "notice", ev.message)); }
  scrollDown();
}

function stopTurn() { if (busy) fetch("/api/stop", { method: "POST", headers: H, body: "{}" }); }

$("composer").onsubmit = (e) => { e.preventDefault(); busy ? stopTurn() : send($("input").value); };
function autosize() { const t = $("input"); t.style.height = "auto"; t.style.height = Math.min(t.scrollHeight, 220) + "px"; }
$("input").oninput = autosize;
$("input").onkeydown = (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send($("input").value); } };

document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && busy) { e.preventDefault(); stopTurn(); return; }
  if (!pendingApproval || e.target.tagName === "INPUT" || e.target.tagName === "TEXTAREA" || e.metaKey || e.ctrlKey) return;
  if (e.key === "y" || e.key === "Y") { e.preventDefault(); pendingApproval.allow(); }
  if (e.key === "n" || e.key === "N") { e.preventDefault(); pendingApproval.deny(); }
});

/* ---------- start ---------- */
renderRecent();
browse(browsing);
(function empty() {
  const w = el("div", "welcome");
  w.innerHTML = '<div class="logo">c</div>';
  w.append(el("h1", null, "Pick a folder to run curry in"));
  w.append(el("p", null, "Browse on the left, or double-click a folder to open it. Folders tagged MCP or AGENTS bring their own tools and instructions."));
  $("log").append(w);
})();
</script>
</body>
</html>
"""


def main():
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    url = f"http://127.0.0.1:{PORT}/"
    print(f"curry web UI at {url}")
    webbrowser.open(url)
    server.serve_forever()


if __name__ == "__main__":
    main()
